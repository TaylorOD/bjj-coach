"""Which techniques show up together in the match clips, counted two ways: clips that show both, and matches
that have both somewhere in them. Every count links to the clips behind it.

The library is highlights, so these are only how often things show up together. No win rates.
"""
import re
import threading
from collections import Counter
from functools import lru_cache

from .examples import BELT, WEIGHT, YEAR
from .like import moves
from .pair import GENERIC, real, squashed
from .terms import norm, terms

SAME = 0.85  # share this much of their clips and two names are really one move


# tags that say who, where, when or what kind of video, not what happened
NOT_MOVES = {"technique", "concept", "sequence", "female", "male", "kids", "points", "strategy", "coaching", "training",
             "drill", "mindset", "game", "fundamentals", "beginner", "injury", "cardio", "warmup", "absolutedivision",
             "openweight", "penalty", "advantage", "stallcall", "nearfall", "exclusivevideo", "skilldevelopment",
             "positionalsparring", "rollingreview", "scrimmagewrestling", "mma", "nogi", "gi", "wrestling", "pinning",
             "limiinstructional", "dilemma", "destabilization", "maintenance", "defensetooffense", "connection", "exposure", "framing", "riskmanagement", "pacing", "sizediscrepancy", "movement", "club", "navy",
             "ufcbjj", "cji", "cjigilestrials", "thugtrials", "combatjiujitsu", "ebi", "bjjstars", "onechampionship",
             "ncaa", "adccworlds", "adccwestcoasttrials", "adcceastcoasttrials", "adcceuropeantrials",
             "adccasiaoceaniatrials", "ibjjfworlds", "ibjjfpans", "ibjjfeuropeans", "wno", "pgf", "aiga", "a1", "a2"}


def not_move_shape(tag):
    """Years, weight classes and belts are filters. Numbers like 5050 and 411 are real positions, so they stay."""
    return bool(YEAR.match(tag) or WEIGHT.match(tag) or BELT.match(tag))


def squash(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


@lru_cache(maxsize=None)
def tag_moves(tag):
    """What a tag counts as. A tag we know another name for joins that name, like #kimuratrap and kimura trap.
    Every other technique tag counts as itself."""
    kind, name = squashed().get(tag, (None, None))
    if kind == "move":
        return tuple(real(moves(name)) or ([name] if norm(name) not in GENERIC else []))
    if kind == "position" or tag in NOT_MOVES or not_move_shape(tag) or norm(tag) in GENERIC:
        return ()
    return ("#" + tag,)


class Together:
    def __init__(self, examples):
        self.examples = examples
        self.lock = threading.Lock()
        self.ready = False

    def _build(self):
        with self.lock:
            if self.ready:
                return
            self.clip_moves, self.clip_match = {}, {}
            self.by_move, self.match_moves = {}, {}
            db = self.examples.db
            # events and athletes are tags too, but theyre who and where, not what happened
            skip = set()
            has = db and db.execute("select 1 from sqlite_master where name='matches'").fetchone()
            for row in (db.execute("select event, player1, player2 from matches").fetchall() if has else []):
                skip |= {squash(v) for v in row if v}
            for xid, tags, match in (db.execute("select id, tags, match from ex").fetchall() if db else []):
                ms = {m for t in (tags or "").split() if t not in skip for m in tag_moves(t)}
                if not ms:
                    continue
                self.clip_moves[xid] = ms
                self.clip_match[xid] = match
                for m in ms:
                    self.by_move.setdefault(m, set()).add(xid)
                    if match:
                        self.match_moves.setdefault(match, set()).add(m)
            self.ready = True

    def name(self, q):
        """The move someone typed, as the library names it. Hashtag style works too."""
        self._build()
        q = (q or "").strip().lstrip("#")
        if "#" + squash(q) in self.by_move:
            return "#" + squash(q)
        found = real(sorted(moves(q), key=len, reverse=True))
        for m in found:
            if m in self.by_move:
                return m
        kind, name = squashed().get(norm(q).replace(" ", ""), (None, None))
        for m in real(moves(name or "")):
            if m in self.by_move:
                return m
        return None

    def _view(self, allowed=None):
        """The counts, only over the clips the match filters allow. None means every clip."""
        self._build()
        if allowed is None:
            return self.by_move, self.match_moves
        if getattr(self, "_last", (None,))[0] is not allowed:
            by_move, match_moves = {}, {}
            for x in allowed:
                ms = self.clip_moves.get(x)
                if not ms:
                    continue
                for m in ms:
                    by_move.setdefault(m, set()).add(x)
                if self.clip_match[x]:
                    match_moves.setdefault(self.clip_match[x], set()).update(ms)
            self._last = (allowed, by_move, match_moves)
        return self._last[1], self._last[2]

    def matches_with(self, move, allowed=None):
        return {m for m, ms in self._view(allowed)[1].items() if move in ms}

    def summary(self, move, n=15, allowed=None):
        by_move, match_moves = self._view(allowed)
        mine = by_move.get(move, set())
        clips = Counter(o for x in mine for o in self.clip_moves[x] if o != move)
        in_matches = self.matches_with(move, allowed)
        matches = Counter(o for m in in_matches for o in match_moves[m] if o != move)
        rows, also = [], []
        for o in set(clips) | set(matches):
            r = {"move": o, "clips": clips.get(o, 0), "matches": matches.get(o, 0)}
            # a wider or narrower name for the same thing, like heel hook and leg lock, isnt "together"
            theirs = len(by_move.get(o, ()))
            if r["clips"] >= SAME * len(mine) or (theirs >= 5 and r["clips"] >= SAME * theirs):
                also.append(r)
            else:
                rows.append(r)
        rows.sort(key=lambda r: (-r["matches"], -r["clips"], r["move"]))
        also.sort(key=lambda r: -r["clips"])
        return {"move": move, "clips": len(mine), "matches": len(in_matches), "with": rows[:n],
                "also": [r["move"] for r in also[:5]]}

    def top(self, n=24, allowed=None):
        """The moves with the most matches, to start from."""
        counts = Counter(m for ms in self._view(allowed)[1].values() for m in ms)
        return [{"move": m, "matches": c} for m, c in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:n]]

    def clips(self, a, b, by="clips", n=40, allowed=None):
        """The clips behind a count, and the count. by=clips: clips showing both. by=matches: each match that has
        both, with its first clip of each, so you can see how they connect."""
        by_move = self._view(allowed)[0]
        if by == "clips":
            ids = sorted(by_move.get(a, set()) & by_move.get(b, set()))
            rows = self._rows(ids)
            rows.sort(key=lambda r: (r["match"] or "", r["start"] or 0))
            return [self.examples._hit(r) for r in rows[:n]], len(ids)
        # by match: in each match that has both, its first clip of each, so the list counts matches
        both = sorted(self.matches_with(a, allowed) & self.matches_with(b, allowed))
        pick = set(both[:n // 2])
        ids = [x for x, m in self.clip_match.items() if m in pick and self.clip_moves[x] & {a, b}
               and (allowed is None or x in allowed)]
        rows = sorted(self._rows(ids), key=lambda r: (r["match"], r["start"] or 0))
        keep, seen = [], set()
        for r in rows:
            ms = self.clip_moves[r["id"]] & {a, b}
            if all((r["match"], m) in seen for m in ms):
                continue
            seen |= {(r["match"], m) for m in ms}
            keep.append(r)
        return [self.examples._hit(r) for r in keep], len(both)

    def _rows(self, ids):
        if not ids:
            return []
        cur = self.examples.db.execute(f"select * from ex where id in ({','.join('?' * len(ids))})", ids)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
