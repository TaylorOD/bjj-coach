"""Turn the saved OutlierDB pages into a small searchable database of competition moments.

Sequences are moments in real matches, tagged with what happened. Their pages dont carry the video,
but the match page does, so a sequence gets its video from the match with the same "A vs B" title.
Resources are breakdowns and lessons, and carry their own video and start time.

    python scripts/build_examples.py

If the full export is there (outlierdb/export/matches.jsonl, every match with all its clips, notes and
times) that gets used, since its better than the pages. Otherwise it falls back to pages.jsonl.
"""
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.terms import norm, terms  # noqa: E402

DATA = Path(os.environ.get("BJJ_DATA", Path(__file__).resolve().parents[2] / "bjj-transcripts")) / "outlierdb"


def secs(t):
    n = 0
    for part in t.split(":"):
        n = n * 60 + int(part)
    return n


def tag_words(tags):
    """Hashtags run words together, like #frontheadlockentry. Spell out the moves hiding in them."""
    out = []
    squashed = {n.replace(" ", ""): n for names in terms().moves.values() for n in map(norm, names) if len(n) > 3}
    for t in tags:
        out += [name for flat, name in squashed.items() if flat in t]
    return " ".join(dict.fromkeys(out))


SCHEMA = """
    create table ex (id text primary key, kind text, title text, who text, tags text, description text,
                     youtube text, start integer, end integer, url text);
    create virtual table ex_fts using fts5(title, who, tags, words, description, content='');
"""


def add(db, row, tags):
    db.execute("insert or ignore into ex values (?,?,?,?,?,?,?,?,?,?)", row)
    if db.execute("select changes()").fetchone()[0]:
        db.execute("insert into ex_fts (rowid, title, who, tags, words, description) values (last_insert_rowid(),?,?,?,?,?)",
                   (row[2], row[3], " ".join(tags), tag_words(tags), row[5]))
        return 1
    return 0


def build_export(matches, out):
    """Each match carries its video and every clip in it, so no title guessing is needed."""
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    n = 0
    for line in matches.open(encoding="utf-8"):
        if not line.strip():
            continue
        m = json.loads(line)
        yt = m.get("videoId") or "" if "youtu" in (m.get("videoURL") or "") else ""
        match = m.get("footageType") == "Competition"
        who = m["title"] if match else (m.get("instructor") or "")
        for c in m.get("clips") or []:
            tags = [t for t in c.get("hashtags") or [] if t not in ("resource", "technique")]
            start = c.get("startingTimestamp")
            end = c.get("endingTimestamp") or (start + 60 if start is not None else None)
            note = (c.get("note") or "").rstrip("\u2026 ").strip()
            n += add(db, (c["id"], "sequence" if match else "resource", m["title"], who, " ".join(tags), note,
                          yt, start, end, c.get("url") or m.get("url")), tags)
    db.commit()
    playable = db.execute("select count(*) from ex where youtube != ''").fetchone()[0]
    print(f"{n} examples, {playable} with a video to play")


def build(pages, out):
    rows = [json.loads(l) for l in pages.open(encoding="utf-8") if l.strip()]
    matches = {}
    for r in rows:
        if r["kind"] == "match":
            matches.setdefault(r["title"], []).append(r)
    video = {t: m[0]["youtube"] for t, m in matches.items() if len(m) == 1}  # a rematch has two, so we cant tell

    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    n = 0
    for r in rows:
        if r["kind"] == "match":
            continue
        title = r["title"]
        tags = re.findall(r"#(\w+)", title)
        times = re.search(r"\((\d+(?::\d+)+)(?:\s*\W\s*(\d+(?::\d+)+))?\)\s*$", title)
        name = re.sub(r"\s*#\w+", "", re.sub(r"\s*\([\d:\s\W]+\)\s*$", "", title)).strip()
        start = r.get("start")
        if start is None and times:
            start = secs(times.group(1))
        end = secs(times.group(2)) if times and times.group(2) else (start + 60 if start is not None else None)
        if r["kind"] == "sequence":
            who, yt = name, video.get(name, "")
        else:
            who = (re.search(r"(?:by|like|with)\s+([A-Z][\w.']+(?:\s+[A-Z][\w.']+)+)", name) or [None, ""])[1]
            yt = r["youtube"]
        db.execute("insert into ex values (?,?,?,?,?,?,?,?,?,?)",
                   (r["id"], r["kind"], name, who, " ".join(tags), r["description"].rstrip("\u2026 ").strip(),
                    yt, start, end, r["url"]))
        db.execute("insert into ex_fts (rowid, title, who, tags, words, description) values (last_insert_rowid(),?,?,?,?,?)",
                   (name, who, " ".join(tags), tag_words(tags), r["description"]))
        n += 1
    db.commit()
    playable = db.execute("select count(*) from ex where youtube != ''").fetchone()[0]
    print(f"{n} examples, {playable} with a video to play")


if __name__ == "__main__":
    export = DATA / "export" / "matches.jsonl"
    if export.exists():
        build_export(export, DATA / "examples.sqlite")
    else:
        build(DATA / "pages.jsonl", DATA / "examples.sqlite")
