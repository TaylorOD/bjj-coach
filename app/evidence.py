"""Find transcript evidence and competition exchanges for the same technique."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from .index import split_source
from .terms import norm, terms


def names(query):
    fixed = terms().fix(query)
    return sorted({norm(t) for t in (terms().names(fixed) or [fixed])} - {""})


def phrases(words):
    return "(" + " OR ".join(f'"{word}"' for word in words) + ")"


def actor_clause(title, note, athlete, moves):
    """Require a named subject performing the move. A competitor in the title alone is insufficient."""
    players = [norm(p) for p in re.split(r"\s+vs\.?\s+", title, flags=re.I)]
    wanted = norm(athlete)
    candidates = [p for p in players if f" {wanted} " in f" {p} "]
    if len(candidates) != 1:
        return False
    player = candidates[0]
    subjects = {player}
    for word in player.split():
        if sum(word in p.split() for p in players) == 1:
            subjects.add(word)
    verbs = r"(?:uses|works|is working|attempts|tries|secures|attacks|hits|applies|locks|goes|shoots|passes|sets up|finishes|takes)"
    for sentence in re.split(r"[.!?;]|\b(?:but|while|whereas)\b", note, flags=re.I):
        clause = norm(sentence)
        for subject in subjects:
            action = re.search(rf"(?:^| ){re.escape(subject)} {verbs}\b(.*)", clause)
            if not action:
                continue
            rest = action[1]
            if re.search(r"\b(defend\w*|escape\w*|avoid\w*|prevent\w*|counter\w*|against|stop\w*)\b", rest):
                continue
            if any(f" {move} " in f" {rest} " for move in moves):
                return True
    return False


class Evidence:
    def __init__(self, data, index, examples):
        self.path = Path(data) / "lessons.sqlite"
        self.index = index
        self.examples = examples
        self.ids = {v[0]: i for i, v in index.videos.items()}

    def lessons(self, query, only="", source="", limit=2):
        moves = names(query)
        if split_source(source)[0] == "youtube" or split_source(source)[1] == "match" or not moves or not self.path.is_file():
            return []
        allowed = self.index.videos_matching(only) if only else None
        if not only and (people := self.index.who(query)):
            allowed = set().union(*(self.index.videos_matching(person) for person in people))
        out = []
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if not db.execute("select 1 from sqlite_master where name='speech'").fetchone():
                return []  # older drafts have no supporting transcript
            rows = db.execute("select l.id,l.video,start,end,title,transcript from lessons l "
                              "join speech s on l.id=s.id and l.video=s.video "
                              "where lessons match ? order by rank", ("{title description tags} : " + phrases(moves),))
            for key, rel, start, end, title, speech in rows:
                vid = self.ids.get(rel)
                if vid is None or (allowed is not None and vid not in allowed):
                    continue
                if not any(f" {move} " in f" {norm(speech)} " for move in moves):
                    continue
                hit = self.index.describe("lesson:" + key, vid, start, end, speech[:1600])
                hit.update(lesson=True, chapter=title)
                out.append(hit)
                if len(out) == limit:
                    break
        return out

    def matches(self, query, athlete="", source="", limit=5):
        moves = names(query)
        db = self.examples.db
        if split_source(source)[0] == "mine" or split_source(source)[1] == "lesson" or db is None or not moves:
            return []
        compact = [m.replace(" ", "") for m in moves]
        expr = "description : " + phrases(moves) + " OR tags : " + phrases(compact)
        if athlete:
            if not norm(athlete):
                return []
            expr = f"({expr}) AND title : " + phrases([norm(athlete)])
        rows = db.execute("select ex.* from ex_fts join ex on ex.rowid=ex_fts.rowid "
                          "where ex_fts match ? and kind='sequence' and youtube!='' "
                          "order by bm25(ex_fts), start", (expr,))
        cols = [c[0] for c in rows.description]
        out = []
        for row in rows:
            hit = self.examples._hit(dict(zip(cols, row)))
            if athlete and not actor_clause(hit["video"], hit["text"], athlete, moves):
                continue
            # Body locks are also used for throws and back takes.
            if "body lock pass" in moves and "bodylockpass" not in hit["tags"] and not re.search(
                    r"\bpass(?:es|ing|ed)?\b", hit["text"], re.I):
                continue
            if any(h["youtube"] == hit["youtube"] and h["start"] <= hit["end"] + 5
                   and hit["start"] <= h["end"] + 5 for h in out):
                continue
            out.append(hit)
            if len(out) == limit:
                break
        return out
