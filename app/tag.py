"""Tags clips so the home page can show shelves like "Back / Submissions" without anyone searching.

Every other one minute window gets a position, what kind of moment it is, a short title and a
score for how useful it is to watch on its own. Windows overlap by 30 seconds, so every other
one covers each video once.

Run it once after building the index. It picks up where it left off if stopped:
    python -m app.tag            all of them
    python -m app.tag --limit 400   just a few, to try it
"""
import argparse
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config

POSITIONS = ["standing", "closed guard", "open guard", "half guard", "leg entanglement", "guard passing",
             "side control", "mount", "back", "turtle", "north south", "other"]
KINDS = ["submission", "sweep", "pass", "escape", "takedown", "control", "transition", "defense", "concept"]

PROMPT = f"""You label clips from jiu jitsu instructional videos. Each clip is about one minute of transcript.
For every clip give:
position: where it happens, one of {", ".join(POSITIONS)}
kind: what it teaches, one of {", ".join(KINDS)}
title: the technique in 2 to 6 plain words, like "kimura from closed guard" or "framing to escape mount"
score: 1 to 5, how useful the clip is to watch by itself. 5 is a clear technique explanation. 1 is intro,
outro, chit chat, or talk that makes no sense without the rest of the video.
The transcripts are speech to text, so names and terms can be misspelled. Use the right spelling.
Moves have English, Japanese, Portuguese and Spanish names. In titles use the usual English name most people know,
like americana not keylock or ude garami, rear naked choke not mata leao, armbar not juji gatame,
triangle not sankaku, unless the clip is about the name itself.
Answer with JSON only: {{"clips": [{{"id": 12, "position": "...", "kind": "...", "title": "...", "score": 4}}, ...]}}"""

BATCH = 20


def open_db(state_dir):
    db = sqlite3.connect(Path(state_dir) / "tags.sqlite", check_same_thread=False)
    with db:
        db.execute("create table if not exists tags (clip integer primary key, position text, kind text, "
                   "title text, score integer)")
    return db


def windows_to_tag(index_db):
    """Every other window of every video, in order."""
    out, last = [], {}
    for cid, vid in index_db.execute("select id, video from chunks order by video, start"):
        n = last.get(vid, -1) + 1
        last[vid] = n
        if n % 2 == 0:
            out.append(cid)
    return out


def clean(tag):
    pos = str(tag.get("position", "")).lower().strip()
    kind = str(tag.get("kind", "")).lower().strip()
    try:
        score = max(1, min(5, int(tag.get("score", 1))))
    except (TypeError, ValueError):
        score = 1
    return (pos if pos in POSITIONS else "other", kind if kind in KINDS else "concept",
            str(tag.get("title", "")).strip().lower()[:80], score)


def tag_batch(client, model, extra, rows):
    clips = "\n\n".join(f"clip {cid} ({course}):\n{text[:1200]}" for cid, course, text in rows)
    r = client.chat.completions.create(model=model, temperature=0, response_format={"type": "json_object"},
                                       messages=[{"role": "system", "content": PROMPT},
                                                 {"role": "user", "content": clips}], **extra)
    text = r.choices[0].message.content
    text = text[text.find("{"):text.rfind("}") + 1]  # local models sometimes think out loud first
    got = {}
    for t in json.loads(text).get("clips", []):
        try:
            got[int(t["id"])] = clean(t)
        except (KeyError, TypeError, ValueError):
            continue
    return got


def main():
    from openai import OpenAI

    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=0, help="only tag this many, to try it")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()

    index_db = sqlite3.connect(config.DATA_DIR / "search-index" / "chunks.sqlite", check_same_thread=False)
    videos = {r[0]: r[1] for r in index_db.execute("select id, rel from videos")}
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    db = open_db(config.STATE_DIR)
    done = {r[0] for r in db.execute("select clip from tags")}
    todo = [c for c in windows_to_tag(index_db) if c not in done]
    if args.limit:
        todo = todo[::max(1, len(todo) // args.limit)][:args.limit]  # spread across the library
    print(f"{len(done)} tagged already, {len(todo)} to go with {config.LLM_MODEL}", flush=True)

    client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=300)
    lock, count, failed, t0 = threading.Lock(), [0], [0], time.time()

    def run(batch):
        rows = []
        with lock:
            for cid in batch:
                vid, text = index_db.execute("select video, text from chunks where id=?", (cid,)).fetchone()
                rows.append((cid, " / ".join(videos[vid].split("/")[:-1]), text))
        for attempt in range(3):
            try:
                got = tag_batch(client, config.LLM_MODEL, config.LLM_EXTRA, rows)
                break
            except Exception as e:
                if attempt == 2:
                    with lock:
                        failed[0] += len(batch)
                    print(f"  gave up on a batch: {type(e).__name__}: {str(e)[:200]}", flush=True)
                    return
                time.sleep(5 * (attempt + 1))
        with lock, db:
            db.executemany("insert or replace into tags values (?, ?, ?, ?, ?)",
                           [(cid, *got[cid]) for cid in batch if cid in got])
            count[0] += len(batch)
            if count[0] % (BATCH * 25) == 0 or count[0] == len(todo):
                rate = count[0] / (time.time() - t0)
                print(f"  {count[0]}/{len(todo)}, about {(len(todo) - count[0]) / rate / 60:.0f} min left", flush=True)

    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(run, batches))
    total = db.execute("select count(*) from tags").fetchone()[0]
    print(f"done. {total} clips tagged, {failed[0]} failed (run it again to retry those)", flush=True)


if __name__ == "__main__":
    main()
