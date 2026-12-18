"""Bring a new OutlierDB style export into examples.sqlite, carefully.

    python scripts/import_examples.py preview path/to/export.jsonl
    python scripts/import_examples.py run path/to/export.jsonl
    python scripts/import_examples.py list
    python scripts/import_examples.py review
    python scripts/import_examples.py undo [import number]

preview reads the file and the database and prints what an import would do, without writing anything:
new and updated matches and clips, duplicates inside the file, matches with no video link, and matches
with no clips. The file can be JSON lines (one match a line), a JSON list of matches, or {"matches": [...]}.

run does it. Clips and matches are matched on the export's own ids, so running the same file again changes
nothing, and anything saved in the app still points at the same clip. Nothing missing from the file gets
deleted. Every row it adds or changes is logged with what was there before, so undo takes back just that
import. A clip whose note changed gets flagged, and review lists those. Copy examples.sqlite to the NAS after.

Exports are private data, so keep them in BJJ_DATA (outlierdb/export), never in the repo.
"""
import json
import os
import time
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_examples import EVENTS, GI, event_of, tag_words  # noqa: E402,F401

DATA = Path(os.environ.get("BJJ_DATA", Path(__file__).resolve().parents[2] / "bjj-transcripts")) / "outlierdb"
SKIP_TAGS = ("resource", "technique")


def read(path):
    """The matches in an export file, whatever shape it comes in."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                data = data.get("matches") or data.get("data") or [data]
            return [m for m in data if isinstance(m, dict)]
        except json.JSONDecodeError:
            pass  # JSON lines start with { too
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def clip_row(m, c):
    """A clip as the database keeps it: the fields an import can change."""
    start = c.get("startingTimestamp")
    end = c.get("endingTimestamp") or (start + 60 if start is not None else None)
    yt = m.get("videoId") or "" if "youtu" in (m.get("videoURL") or "") else ""
    return {"title": m.get("title") or "", "tags": " ".join(t for t in c.get("hashtags") or [] if t not in SKIP_TAGS),
            "description": (c.get("note") or "").rstrip("… ").strip(), "youtube": yt, "start": start, "end": end}


def preview(matches, db):
    """What importing these matches would do. Reads only."""
    have_ex = {r[0]: dict(zip(("title", "tags", "description", "youtube", "start", "end"), r[1:])) for r in
               db.execute("select id, title, tags, description, youtube, start, end from ex")} if db else {}
    try:
        have_m = {r[0] for r in db.execute("select id from matches")} if db else set()
    except sqlite3.OperationalError:
        have_m = set()
    out = Counter()
    seen_clips, seen_matches, spots = Counter(), Counter(), Counter()
    samples = {k: [] for k in ("new", "updated", "duplicate", "missing link", "empty")}

    def note(kind, text):
        if len(samples[kind]) < 3:
            samples[kind].append(text)

    for m in matches:
        mid = m.get("id") or m.get("title") or ""
        seen_matches[mid] += 1
        if seen_matches[mid] > 1:
            out["duplicate matches"] += 1
            note("duplicate", f"match {m.get('title')} is in the file twice")
            continue
        out["matches"] += 1
        if m.get("footageType") == "Competition":
            out["new matches" if mid not in have_m else "known matches"] += 1
        if not (m.get("videoURL") or "").strip():
            out["missing links"] += 1
            note("missing link", m.get("title") or mid)
        clips = m.get("clips") or []
        if not clips:
            out["empty clip lists"] += 1
            note("empty", m.get("title") or mid)
        for c in clips:
            cid = c.get("id")
            if not cid:
                out["clips without an id"] += 1
                continue
            seen_clips[cid] += 1
            if seen_clips[cid] > 1:
                out["duplicate clips"] += 1
                note("duplicate", f"clip {cid} is in the file twice")
                continue
            row = clip_row(m, c)
            spot = (row["youtube"] or row["title"], row["start"])
            spots[spot] += 1
            if row["start"] is not None and spots[spot] > 1:
                out["same moment twice"] += 1
                note("duplicate", f"{row['title']} at {row['start']}s has two clips")
            old = have_ex.get(cid)
            if old is None:
                out["new clips"] += 1
                note("new", f"{row['title']}: {row['description'][:60]}")
            elif any((old[k] or "") != (row[k] or "") if k in ("title", "tags", "description", "youtube")
                     else old[k] != row[k] for k in row):
                out["updated clips"] += 1
                changed = [k for k in row if (old[k] or "") != (row[k] or "")]
                note("updated", f"{row['title']}: {', '.join(changed)} changed")
            else:
                out["same clips"] += 1
    return out, samples


ORDER = ["matches", "new matches", "known matches", "new clips", "updated clips", "same clips", "duplicate matches",
         "duplicate clips", "same moment twice", "clips without an id", "missing links", "empty clip lists"]


def report(out, samples):
    lines = ["Nothing was written. An import would do this:", ""]
    lines += [f"  {k:<20} {out.get(k, 0):>7,}" for k in ORDER]
    for kind, items in samples.items():
        if items:
            lines += ["", f"{kind}, for example:"] + [f"  {t}" for t in items]
    return "\n".join(lines)


LOG = """
    create table if not exists imports (id integer primary key, file text, at real, counts text, undone real);
    create table if not exists import_log (import integer, tbl text, id text, before text);
    create table if not exists review (import integer, clip text, old text, new text);
"""
EX_COLS = ("id", "kind", "title", "who", "tags", "description", "youtube", "start", "end", "url", "match", "video")
M_COLS = ("id", "title", "player1", "player2", "event", "date", "sport", "gi", "result", "video_url", "youtube", "url")


def ex_row(m, c):
    match = m.get("footageType") == "Competition"
    r = clip_row(m, c)
    return {"id": c["id"], "kind": "sequence" if match else "resource", "title": r["title"],
            "who": r["title"] if match else (m.get("instructor") or ""), "tags": r["tags"],
            "description": r["description"], "youtube": r["youtube"], "start": r["start"], "end": r["end"],
            "url": c.get("url") or m.get("url"), "match": (m.get("id") or m.get("title")) if match else None,
            "video": m.get("videoURL") or ""}


def match_row(m, old=None):
    tags = {t for c in m.get("clips") or [] for t in c.get("hashtags") or []}
    yt = m.get("videoId") or "" if "youtu" in (m.get("videoURL") or "") else ""
    return {"id": m.get("id") or m["title"], "title": m["title"], "player1": m.get("player1") or "",
            "player2": m.get("player2") or "", "event": event_of(tags, m.get("videoURL")),
            "date": (m.get("date") or "")[:10], "sport": m.get("sport") or "", "gi": GI.get(m.get("sport"), ""),
            "result": (old or {}).get("result") or "",  # never in an export, so keep whatever we had
            "video_url": m.get("videoURL") or "", "youtube": yt, "url": m.get("url") or ""}


def fts(db, rowid, row, delete=False):
    tags = (row["tags"] or "").split()
    vals = (rowid, row["title"], row["who"], " ".join(tags), tag_words(tags), row["description"])
    if delete:
        db.execute("insert into ex_fts (ex_fts, rowid, title, who, tags, words, description) values ('delete',?,?,?,?,?,?)", vals)
    else:
        db.execute("insert into ex_fts (rowid, title, who, tags, words, description) values (?,?,?,?,?,?)", vals)


def get(db, tbl, cols, key):
    r = db.execute(f"select rowid, * from {tbl} where id = ?", (key,)).fetchone()
    return (r[0], dict(zip(cols, r[1:]))) if r else (None, None)


def put(db, tbl, cols, row, rowid=None):
    """Write a whole row, keeping its rowid so the search index lines up."""
    if rowid is None:
        db.execute(f"insert into {tbl} ({','.join(cols)}) values ({','.join('?' * len(cols))})", [row[c] for c in cols])
        return db.execute("select last_insert_rowid()").fetchone()[0]
    db.execute(f"update {tbl} set {','.join(c + '=?' for c in cols)} where rowid = ?", [row[c] for c in cols] + [rowid])
    return rowid


def run(matches, db, file=""):
    """Import for real. Returns the import number and the same counts preview gives."""
    out, samples = preview(matches, db)
    db.executescript(LOG)
    imp = db.execute("insert into imports (file, at, counts) values (?,?,?)",
                     (str(file), time.time(), json.dumps(out))).lastrowid
    seen = set()
    for m in matches:
        if m.get("footageType") == "Competition":
            rid, old = get(db, "matches", M_COLS, m.get("id") or m.get("title"))
            new = match_row(m, old)
            if old != new and new["id"] not in seen:
                db.execute("insert into import_log values (?,?,?,?)", (imp, "matches", new["id"], json.dumps(old) if old else None))
                put(db, "matches", M_COLS, new, rid)
            seen.add(new["id"])
        for c in m.get("clips") or []:
            if not c.get("id") or c["id"] in seen:
                continue
            seen.add(c["id"])
            rid, old = get(db, "ex", EX_COLS, c["id"])
            new = ex_row(m, c)
            if old == new:
                continue
            db.execute("insert into import_log values (?,?,?,?)", (imp, "ex", c["id"], json.dumps(old) if old else None))
            if old:
                fts(db, rid, old, delete=True)
                if (old["description"] or "") != (new["description"] or ""):
                    db.execute("insert into review values (?,?,?,?)", (imp, c["id"], old["description"], new["description"]))
            fts(db, put(db, "ex", EX_COLS, new, rid), new)
    db.commit()
    return imp, out, samples


def undo(db, imp=None):
    """Take back one import: delete what it added and put back what it changed."""
    db.executescript(LOG)
    if imp is None:
        last = db.execute("select max(id) from imports where undone is null").fetchone()[0]
        if last is None:
            return None, 0
        imp = last
    row = db.execute("select undone from imports where id = ?", (imp,)).fetchone()
    if not row or row[0]:
        return imp, 0
    n = 0
    for tbl, key, before in db.execute("select tbl, id, before from import_log where import = ? order by rowid desc", (imp,)).fetchall():
        cols = EX_COLS if tbl == "ex" else M_COLS
        rid, now = get(db, tbl, cols, key)
        if tbl == "ex" and now:
            fts(db, rid, now, delete=True)
        if before is None:
            db.execute(f"delete from {tbl} where id = ?", (key,))
        else:
            old = json.loads(before)
            rid = put(db, tbl, cols, old, rid)
            if tbl == "ex":
                fts(db, rid, old)
        n += 1
    db.execute("delete from review where import = ?", (imp,))
    db.execute("update imports set undone = ? where id = ?", (time.time(), imp))
    db.commit()
    return imp, n


def history(db):
    db.executescript(LOG)
    return [(i, f, at, json.loads(c), u) for i, f, at, c, u in db.execute("select id, file, at, counts, undone from imports order by id")]


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")  # notes have ellipses and names have accents
    if not argv or argv[0] not in ("preview", "run", "list", "review", "undo") or (argv[0] in ("preview", "run") and len(argv) != 2):
        print(__doc__)
        return 2
    path = DATA / "examples.sqlite"
    if argv[0] == "preview":
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True) if path.exists() else None
        print(report(*preview(read(argv[1]), db)))
        return 0
    if not path.exists():
        print(f"no database at {path}, run build_examples.py first")
        return 1
    db = sqlite3.connect(path)
    if argv[0] == "run":
        imp, out, samples = run(read(argv[1]), db, argv[1])
        print(report(out, samples).replace("Nothing was written. An import would do this:", f"Import {imp} done:"))
        print(f"\nundo it with: python scripts/import_examples.py undo {imp}")
    elif argv[0] == "undo":
        imp, n = undo(db, int(argv[1]) if len(argv) > 1 else None)
        print("nothing to undo" if imp is None else f"import {imp}: put back {n} rows")
    elif argv[0] == "list":
        for i, f, at, c, u in history(db):
            print(f"{i:>3}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(at))}  {c.get('new clips', 0)} new, "
                  f"{c.get('updated clips', 0)} updated  {Path(f).name}{'  (undone)' if u else ''}")
    else:
        db.executescript(LOG)
        rows = db.execute("select r.import, r.clip, e.title, r.old, r.new from review r left join ex e on e.id = r.clip").fetchall()
        for imp, clip, title, old, new in rows:
            print(f"import {imp}, {title} ({clip})\n  was: {old}\n  now: {new}\n")
        print(f"{len(rows)} changed notes to look at")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
