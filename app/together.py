"""Which techniques show up together in the match clips, counted two ways: clips that show both, and matches
that have both somewhere in them. Every count links to the clips behind it.

The library is highlights, so these are only how often things show up together. No win rates.
"""
import threading
from collections import Counter
from functools import lru_cache

from .like import moves
from .pair import from_tags, real, squashed
from .terms import norm, terms

SAME = 0.85  # share this much of their clips and two names are really one move


@lru_cache(maxsize=None)
def tag_moves(tag):
    found, _ = from_tags([tag])
    return tuple(real(found))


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
            for xid, tags, match in (db.execute("select id, tags, match from ex").fetchall() if db else []):
                ms = {m for t in (tags or "").split() for m in tag_moves(t)}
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
        found = real(sorted(moves(q), key=len, reverse=True))
        for m in found:
            if m in self.by_move:
                return m
        kind, name = squashed().get(norm(q).replace(" ", ""), (None, None))
        for m in real(moves(name or "")):
            if m in self.by_move:
                return m
        return None

    def matches_with(self, move):
        return {m for m, ms in self.match_moves.items() if move in ms}

    def summary(self, move, n=15):
        self._build()
        mine = self.by_move.get(move, set())
        clips = Counter(o for x in mine for o in self.clip_moves[x] if o != move)
        in_matches = self.matches_with(move)
        matches = Counter(o for m in in_matches for o in self.match_moves[m] if o != move)
        rows, also = [], []
        for o in set(clips) | set(matches):
            r = {"move": o, "clips": clips.get(o, 0), "matches": matches.get(o, 0)}
            # a wider or narrower name for the same thing, like heel hook and leg lock, isnt "together"
            theirs = len(self.by_move.get(o, ()))
            if r["clips"] >= SAME * len(mine) or (theirs >= 5 and r["clips"] >= SAME * theirs):
                also.append(r)
            else:
                rows.append(r)
        rows.sort(key=lambda r: (-r["matches"], -r["clips"], r["move"]))
        also.sort(key=lambda r: -r["clips"])
        return {"move": move, "clips": len(mine), "matches": len(in_matches), "with": rows[:n],
                "also": [r["move"] for r in also[:5]]}

    def top(self, n=24):
        """The moves with the most matches, to start from."""
        self._build()
        counts = Counter(m for ms in self.match_moves.values() for m in ms)
        return [{"move": m, "matches": c} for m, c in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:n]]

    def clips(self, a, b, by="clips", n=40):
        """The clips behind a count, and the count. by=clips: clips showing both. by=matches: each match that has
        both, with its first clip of each, so you can see how they connect."""
        self._build()
        if by == "clips":
            ids = sorted(self.by_move.get(a, set()) & self.by_move.get(b, set()))
            rows = self._rows(ids)
            rows.sort(key=lambda r: (r["match"] or "", r["start"] or 0))
            return [self.examples._hit(r) for r in rows[:n]], len(ids)
        # by match: in each match that has both, its first clip of each, so the list counts matches
        both = sorted(self.matches_with(a) & self.matches_with(b))
        ids = [x for x, m in self.clip_match.items() if m in set(both[:n // 2]) and self.clip_moves[x] & {a, b}]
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
