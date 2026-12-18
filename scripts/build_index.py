"""Build the search index from the transcripts folder.

Cuts every transcript into overlapping windows of about a minute, saves them in
search-index/chunks.sqlite with a keyword index, and saves a meaning vector for
each window in search-index/vectors.npy. Run it again after new transcripts.
"""
import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

import os

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app.terms import terms  # noqa: E402  the right spelling of terms Whisper got wrong
DATA = Path(os.environ.get("BJJ_DATA", HERE.parent / "data"))
MODEL = "BAAI/bge-large-en-v1.5"
LINE = re.compile(r"^\[(\d+):(\d\d):(\d\d) to (\d+):(\d\d):(\d\d)\] (.*)$")


def secs(h, m, s):
    return int(h) * 3600 + int(m) * 60 + int(s)


def read_transcript(path):
    head, lines = {}, []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.startswith("# "):
            k, _, v = raw[2:].partition(": ")
            head[k] = v
            continue
        m = LINE.match(raw)
        if m:
            lines.append((secs(*m.group(1, 2, 3)), secs(*m.group(4, 5, 6)), m.group(7).strip()))
    return head, lines


def windows(lines, size=60, step=30):
    """Windows of about `size` seconds that start every `step` seconds."""
    out, i = [], 0
    while i < len(lines):
        start = lines[i][0]
        j = i
        while j < len(lines) and lines[j][1] - start <= size:
            j += 1
        j = max(j, i + 1)
        out.append((start, lines[j - 1][1], " ".join(t for _, _, t in lines[i:j])))
        if j >= len(lines):
            break
        k = i + 1
        while k < j and lines[k][0] - start < step:
            k += 1
        i = k
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcripts", default=str(DATA / "transcripts"))
    ap.add_argument("--index", default=str(DATA / "search-index"))
    ap.add_argument("--batch", type=int, default=128)
    a = ap.parse_args()

    root, idx = Path(a.transcripts), Path(a.index)
    idx.mkdir(exist_ok=True)
    t0 = time.time()

    rows = []  # (video_id, start, end, text)
    videos = []  # (id, rel, source, length, damaged)
    # my own library first and public videos after, so adding public ones never moves a clip's id,
    # which saved clips, tags and plans point at
    paths = sorted(root.rglob("*.txt"), key=lambda p: (p.relative_to(root).parts[0] == "YouTube", p))
    for vid, path in enumerate(paths):
        head, lines = read_transcript(path)
        rel = path.relative_to(root).as_posix()
        videos.append((vid, rel[:-4], head.get("source", ""), head.get("length", ""), head.get("damaged", "")))
        for s, e, t in windows(lines):
            rows.append((vid, s, e, terms().fix(t)))
    print(f"{len(videos)} transcripts, {len(rows)} windows")

    db_path = idx / "chunks.sqlite"
    # windows that havent changed keep their vectors, so adding videos only embeds the new ones
    reuse = 0
    if db_path.is_file() and (idx / "vectors.npy").is_file():
        old = sqlite3.connect(db_path)
        old_texts = [r[0] for r in old.execute("select text from chunks order by id")]
        old.close()
        while reuse < min(len(old_texts), len(rows)) and old_texts[reuse] == rows[reuse][3]:
            reuse += 1
        old_vecs = np.array(np.load(idx / "vectors.npy", mmap_mode="r")[:reuse])  # a copy, so the file can be replaced
        print(f"reusing {reuse} vectors, embedding {len(rows) - reuse}")
    tmp = idx / "chunks.sqlite.part"
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        create table videos(id integer primary key, rel text, source text, length text, damaged text);
        create table chunks(id integer primary key, video integer, start integer, end integer, text text);
        create virtual table fts using fts5(text, content='chunks', content_rowid='id', tokenize='porter unicode61');
    """)
    db.executemany("insert into videos values (?,?,?,?,?)", videos)
    db.executemany("insert into chunks values (?,?,?,?,?)", [(i, *r) for i, r in enumerate(rows)])
    db.execute("insert into fts(rowid, text) select id, text from chunks")
    db.commit()
    db.close()

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL, device="cuda")
    model.half()
    texts = [r[3] for r in rows[reuse:]]
    if texts:
        new = model.encode(texts, batch_size=a.batch, normalize_embeddings=True,
                           show_progress_bar=True, convert_to_numpy=True).astype(np.float16)
        vecs = np.concatenate([old_vecs, new]) if reuse else new
    else:
        vecs = old_vecs
    np.save(idx / "vectors.part.npy", vecs)

    (idx / "vectors.part.npy").replace(idx / "vectors.npy")
    tmp.replace(db_path)
    (idx / "info.json").write_text(json.dumps({"model": MODEL, "videos": len(videos), "windows": len(rows),
                                                "built": time.strftime("%Y-%m-%d %H:%M")}, indent=1))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
