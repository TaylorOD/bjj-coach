"""Chapters of my instructionals that teach a tag.

Two files next to lessons.sqlite say what a chapter teaches. lesson-topics.sqlite gives every chapter 2 to 6 tags,
the first direct_count of them taught directly and the rest only touched on. lesson-tags.sqlite links chapters to
tags the instructor says out loud, with a score and the phrase. Topics decide the order and spoken links break ties
and give the quote, so a chapter in either one shows up.

The files can be swapped while the app runs, so this opens them on each call instead of caching.
"""
import re
import sqlite3
from pathlib import Path

from .terms import terms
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


def ro(path):
    return sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)


class Taught:
    def __init__(self, data):
        self.lessons = Path(data) / "lessons.sqlite"
        self.topics = self.lessons.with_name("lesson-topics.sqlite")
        self.tags = self.lessons.with_name("lesson-tags.sqlite")

    def topic_hits(self, tags):
        """{chapter id: (direct, place)} where place is how early the tag comes in that chapter's list."""
        if not self.topics.is_file():
            return {}
        want, hits = set(tags), {}
        db = ro(self.topics)
        try:
            # like narrows the scan, the split below makes it exact so kimura doesnt match rollingkimura
            where = " or ".join("tags like ?" for _ in tags)
            for key, line, direct in db.execute(f"select id,tags,direct_count from topics where {where}",
                                                [f"%{t}%" for t in tags]):
                for place, tag in enumerate(t.strip() for t in line.split(",")):
                    if tag in want:
                        hits[key] = (place < (direct or 0), place)
                        break
        finally:
            db.close()
        return hits

    def spoken_hits(self, tags):
        """{chapter id: (score, phrase)} from the spoken tag scan, best score per chapter."""
        if not self.tags.is_file():
            return {}
        best = {}
        db = ro(self.tags)
        try:
            marks = ",".join("?" * len(tags))
            for key, score, phrase in db.execute(f"select id,score,phrase from links where tag in ({marks})", tags):
                if key not in best or score > best[key][0]:
                    best[key] = (score, phrase)
        finally:
            db.close()
        return best

    def chapters(self, move, n=8):
        """The best chapters for a move, as (count of chapters, [{id, rel, start, end, title, phrase, score}])."""
        if not self.lessons.is_file():
            return 0, []
        tags = tags_for(move)
        topics, spoken = self.topic_hits(tags), self.spoken_hits(tags)
        ids = set(topics) | set(spoken)
        if not ids:
            return 0, []
        db = ro(self.lessons)
        try:
            rows = []
            ids = sorted(ids)
            for i in range(0, len(ids), 900):
                part = ids[i:i + 900]
                rows += db.execute(f"select id,video,start,end,title from lessons where id in ({','.join('?' * len(part))})",
                                   part).fetchall()
        finally:
            db.close()
        names = [re.sub(r"\s+", "", t) for t in tags]

        def rank(row):
            key, title = row[0], re.sub(r"[^a-z]", "", (row[4] or "").lower())
            direct, place = topics.get(key, (False, 9))
            return (not direct, not any(t in title for t in names), place, -spoken.get(key, (0, ""))[0], key)

        out, seen = [], set()
        for key, rel, start, end, title in sorted(rows, key=rank):
            if rel.startswith("YouTube/"):
                continue  # this list is my instructionals, YouTube chapters only feed the shelves
            # one chapter per video, so the list isnt five parts of the same volume
            if rel in seen:
                continue
            seen.add(rel)
            score, phrase = spoken.get(key, (0, ""))
            out.append({"id": key, "rel": rel, "start": start, "end": end, "title": title,
                        "phrase": phrase, "score": score, "direct": topics.get(key, (False,))[0]})
            if len(out) == n:
                break
        return len(rows), out
