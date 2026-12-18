"""Shelves of clips for the home page, from the tags app.tag made."""
import datetime
import random
import sqlite3
from pathlib import Path

from .tag import KINDS, POSITIONS

SHELF = 12
# kinds that make good shelves next to the positions, with the name to show
KIND_SHELVES = {"takedown": "takedowns", "submission": "submissions", "sweep": "sweeps", "pass": "passes",
                "escape": "escapes"}


class Tags:
    def __init__(self, state_dir):
        self.path = Path(state_dir) / "tags.sqlite"

    def rows(self, min_score=3):
        """(clip, position, kind, title, score) for every tagged clip worth showing. Empty until tagging has run."""
        if not self.path.is_file():
            return []
        db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            return db.execute("select clip, position, kind, title, score from tags where score >= ?",
                              (min_score,)).fetchall()
        except sqlite3.OperationalError:  # the tagger hasnt made the table yet
            return []
        finally:
            db.close()

    def get(self, clips):
        """{clip: (position, kind, title, score)} for the clips given that have tags."""
        clips = list(clips)
        if not clips or not self.path.is_file():
            return {}
        db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            rows = db.execute(f"select clip, position, kind, title, score from tags where clip in "
                              f"({','.join('?' * len(clips))})", clips).fetchall()
        except sqlite3.OperationalError:
            return {}
        finally:
            db.close()
        return {r[0]: r[1:] for r in rows}


def pick(rows, index, n, per_course, seed):
    """The best n, mixed up a little each day, with no more than per_course from one instructional."""
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    rows.sort(key=lambda r: -r[4])
    out, seen = [], {}
    for cid, position, kind, title, score in rows:
        try:
            c = index.clip(cid)
        except KeyError:  # the index was rebuilt since tagging
            continue
        if seen.get(c["course"], 0) >= per_course:
            continue
        seen[c["course"]] = seen.get(c["course"], 0) + 1
        out.append({**c, "title": title, "position": position, "kind": kind, "score": score})
        if len(out) == n:
            break
    return out


def browse(tags, index, position="", kind="", only="", today=None, source=""):
    rows = tags.rows()
    if (vids := index.from_source(source)) is not None:
        rows = [r for r in rows if index.clip_video(r[0]) in vids]
    if only:
        vids = index.videos_matching(only)
        rows = [r for r in rows if index.clip_video(r[0]) in vids]
    seed = str(today or datetime.date.today())
    counts = {"positions": {p: 0 for p in POSITIONS}, "kinds": {k: 0 for k in KINDS}}
    for _, p, k, _, _ in rows:
        if (not kind or k == kind):
            counts["positions"][p] = counts["positions"].get(p, 0) + 1
        if (not position or p == position):
            counts["kinds"][k] = counts["kinds"].get(k, 0) + 1
    if not position and not kind:
        shelves = []
        for p in POSITIONS[:-1]:  # "other" makes a poor shelf
            clips = pick([r for r in rows if r[1] == p and r[4] >= 4], index, SHELF, 2, seed + p)
            if clips:
                for c in clips:
                    c.pop("text")
                shelves.append({"position": p, "label": p, "clips": clips})
        for k, label in KIND_SHELVES.items():
            clips = pick([r for r in rows if r[2] == k and r[4] >= 4], index, SHELF, 2, seed + k)
            if clips:
                for c in clips:
                    c.pop("text")
                shelves.append({"kind": k, "label": label, "clips": clips})
        return {"tagged": len(rows), "counts": counts, "shelves": shelves}
    hits = [r for r in rows if (not position or r[1] == position) and (not kind or r[2] == kind)]
    return {"tagged": len(rows), "counts": counts, "clips": pick(hits, index, 60, 4, seed)}


def added(index, video_root, data_dir):
    """When each course or YouTube video showed up: the newest file time among its videos."""
    when = {}
    for vid, (rel, source, *_rest) in index.videos.items():
        yt = (source or "").startswith("https://www.youtube.com/")
        path = Path(data_dir) / "transcripts" / (rel + ".txt") if yt else Path(video_root) / rel
        try:
            t = path.stat().st_mtime
        except OSError:
            continue
        group = rel if yt else rel.rsplit("/", 1)[0]  # each YouTube video on its own, instructionals by course
        when[group] = max(when.get(group, 0), t)
    return when


def whats_new(tags, index, when, n=SHELF):
    """The best clip from each of the newest courses and YouTube videos."""
    best = {}
    for cid, position, kind, title, score in tags.rows(min_score=4):
        try:
            rel = index.videos[index.clip_video(cid)][0]
        except KeyError:
            continue
        group = rel if rel.startswith("YouTube/") else rel.rsplit("/", 1)[0]
        if group in when and (group not in best or score > best[group][4]):
            best[group] = (cid, position, kind, title, score)
    out, per = [], {}
    for group in sorted(best, key=lambda g: -when[g]):
        # two at most from one YouTube channel or instructor, so one big batch doesnt fill the row
        source = group.rsplit("/", 1)[0] if group.startswith("YouTube/") else group.split("/")[0]
        if per.get(source, 0) >= 2:
            continue
        per[source] = per.get(source, 0) + 1
        cid, position, kind, title, score = best[group]
        c = index.clip(cid)
        c.pop("text")
        out.append({**c, "title": title, "position": position, "kind": kind, "score": score})
        if len(out) == n:
            break
    return out
