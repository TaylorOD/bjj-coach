"""Find transcript evidence and competition exchanges for the same technique."""
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from itertools import chain
from pathlib import Path

from .index import split_source
from .terms import norm, terms


@lru_cache(maxsize=1)
def compact_names():
    return {phrase.replace(" ", ""): phrase for phrase in terms().by_phrase if " " in phrase}


def query_text(query):
    # Match imported spellings like kneecut when checking who performed the move too.
    return " ".join(compact_names().get(w, w) for w in norm(terms().fix(query)).split())


def names(query):
    fixed = query_text(query)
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


def move_groups(query):
    """Each requested move must match. Alternate names of the same move count together."""
    groups = []
    for name in terms().find(query_text(query)):
        aliases = {norm(alias) for alias in terms().moves[name]}
        for group in groups:
            if group & aliases:
                group.update(aliases)
                break
        else:
            groups.append(aliases)
    return groups


def shared_lessons(db, path, query):
    """Prefer chapters whose speech supports the same tags used on competition clips."""
    if not path.is_file():
        return
    db.execute("attach database ? as shared", (path.resolve().as_uri() + "?mode=ro",))
    if not db.execute("select 1 from shared.sqlite_master where name='links'").fetchone():
        return
    fixed = terms().fix(query)
    compact = norm(fixed).replace(" ", "")
    # An exact compound such as knee shield pass is more specific than its position.
    if db.execute("select 1 from shared.links where tag=? limit 1", (compact,)).fetchone():
        groups = [{compact}]
    else:
        groups = [{alias.replace(" ", "") for alias in group} for group in move_groups(fixed)]
    if not groups:
        return
    ranked = {}
    for group in groups:
        best = {}
        for tag in group:
            for key, score, phrase in db.execute("select id,score,phrase from shared.links where tag=?", (tag,)):
                best[key] = max(best.get(key, ()), (score, tag, phrase))
        if not ranked:
            ranked = {key: [item] for key, item in best.items()}
        else:
            ranked = {key: items + [best[key]] for key, items in ranked.items() if key in best}
        if not ranked:
            return
    # Fetch chapters in one scan. Draft ids are stable across rebuilds, FTS rowids are not.
    info = {r[0]: r for r in db.execute("select id,video,start,end,title from lessons") if r[0] in ranked}
    for key in sorted(info, key=lambda k: (-sum(item[0] for item in ranked[k]), k)):
        row = db.execute("select transcript from speech where id=?", (key,)).fetchone()
        if not row:
            continue
        speech = row[0]
        offsets = [speech.lower().find(item[2]) for item in ranked[key]]
        if min(offsets) < 0:
            continue
        # Include the actual evidence even when it was late in a long chapter.
        start = max(0, min(offsets) - 350)
        excerpt = speech[start:start + 1600]
        if all(item[2] in excerpt.lower() for item in ranked[key]):
            yield (*info[key], excerpt, [item[1] for item in ranked[key]])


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
            groups = move_groups(query) or [moves]
            wanted = " AND ".join(phrases(sorted(group)) for group in groups)
            rows = db.execute("select l.id,l.video,start,end,title,transcript from lessons l "
                              "join speech s on l.id=s.id and l.video=s.video "
                              "where lessons match ? order by rank", ("{title description tags} : (" + wanted + ")",))
            shared = shared_lessons(db, self.path.with_name("lesson-tags.sqlite"), query)
            seen = set()
            for key, rel, start, end, title, speech, tags in chain(shared, ((*r, []) for r in rows)):
                if key in seen:
                    continue
                vid = self.ids.get(rel)
                if vid is None or (allowed is not None and vid not in allowed):
                    continue
                if not tags:
                    spoken = f" {norm(speech)} "
                    if not all(any(f" {move} " in spoken for move in group) for group in groups):
                        continue
                hit = self.index.describe("lesson:" + key, vid, start, end, speech[:1600])
                seen.add(key)
                hit.update(lesson=True, chapter=title, shared_tags=tags)
                out.append(hit)
                if len(out) == limit:
                    break
        return out

    def matches(self, query, athlete="", source="", limit=5):
        moves = names(query)
        db = self.examples.db
        if split_source(source)[0] == "mine" or split_source(source)[1] == "lesson" or db is None or not moves:
            return []
        groups = move_groups(query) or [moves]
        filters = []
        for group in groups:
            compact = [m.replace(" ", "") for m in sorted(group)]
            filters.append("(description : " + phrases(sorted(group)) + " OR tags : " + phrases(compact) + ")")
        expr = " AND ".join(filters)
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
