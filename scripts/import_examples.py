"""Bring a new OutlierDB style export into examples.sqlite, carefully.

    python scripts/import_examples.py preview path/to/export.jsonl

preview reads the file and the database and prints what an import would do, without writing anything:
new and updated matches and clips, duplicates inside the file, matches with no video link, and matches
with no clips. The file can be JSON lines (one match a line), a JSON list of matches, or {"matches": [...]}.

Exports are private data, so keep them in BJJ_DATA (outlierdb/export), never in the repo.
"""
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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


def main(argv):
    if len(argv) != 2 or argv[0] != "preview":
        print(__doc__)
        return 2
    path = DATA / "examples.sqlite"
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True) if path.exists() else None
    print(report(*preview(read(argv[1]), db)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
