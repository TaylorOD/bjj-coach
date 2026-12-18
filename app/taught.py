"""Chapters of my instructionals that teach a tag, from the lesson tag scan (lesson-tags.sqlite next to lessons.sqlite).

The scan keeps adding chapters while the chapter batch runs, so this opens the files on each call instead of caching.
"""
import sqlite3
from pathlib import Path

from .terms import norm, terms
from .together import squash


def tags_for(move):
    """The tags a Together move could be under: #kimuratrap as is, or heel hook and its other names run together."""
    if move.startswith("#"):
        return [move[1:]]
    out = [squash(move)]
    for name in terms().moves.get(move, ()):
        if squash(name) not in out:
            out.append(squash(name))
    return out


class Taught:
    def __init__(self, data):
        self.lessons = Path(data) / "lessons.sqlite"
        self.tags = self.lessons.with_name("lesson-tags.sqlite")

    def chapters(self, move, n=8):
        """The best chapters for a move, as (count of chapters, [{id, rel, start, end, title, phrase, score}])."""
        if not (self.lessons.is_file() and self.tags.is_file()):
            return 0, []
        db = sqlite3.connect(f"file:{self.tags.resolve().as_posix()}?mode=ro", uri=True)
        try:
            tags = tags_for(move)
            marks = ",".join("?" * len(tags))
            best = {}
            for key, score, phrase in db.execute(f"select id,score,phrase from links where tag in ({marks})", tags):
                if key not in best or score > best[key][0]:
                    best[key] = (score, phrase)
        finally:
            db.close()
        if not best:
            return 0, []
        top = sorted(best, key=lambda k: (-best[k][0], k))[:n * 3]
        db = sqlite3.connect(f"file:{self.lessons.resolve().as_posix()}?mode=ro", uri=True)
        try:
            marks = ",".join("?" * len(top))
            rows = db.execute(f"select id,video,start,end,title from lessons where id in ({marks})", top).fetchall()
        finally:
            db.close()
        out, seen = [], set()
        for key, rel, start, end, title in sorted(rows, key=lambda r: (-best[r[0]][0], r[0])):
            # one chapter per video, so the list isnt five parts of the same volume
            if rel in seen:
                continue
            seen.add(rel)
            out.append({"id": key, "rel": rel, "start": start, "end": end, "title": title,
                        "phrase": best[key][1], "score": best[key][0]})
            if len(out) == n:
                break
        return len(best), out
