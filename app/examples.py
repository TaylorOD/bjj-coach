"""Moments from real matches and short breakdowns, from OutlierDB's public pages.

The instructionals explain a move. These show it happening, so an answer about the kimura trap
can come with a few times someone actually hit it in competition.
"""
import re
import sqlite3
from pathlib import Path

from .terms import norm, terms

STOP = {"the", "and", "for", "from", "with", "how", "what", "when", "you", "your", "into", "that", "this", "they",
        "their", "them", "does", "should", "can", "are", "about", "there", "then", "would", "do", "i", "my", "if",
        "to", "a", "an", "of", "on", "in", "is", "it", "get", "finish", "hit", "set", "up"}


class Examples:
    def __init__(self, data_dir):
        path = Path(data_dir) / "outlierdb" / "examples.sqlite"
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False) if path.exists() else None

    def count(self):
        return self.db.execute("select count(*) from ex").fetchone()[0] if self.db else 0

    def find(self, q, n=6, playable_first=True):
        """Examples for a question. Every name of the moves in it counts, and the move names have to match,
        so a question about the kimura doesnt come back with any old moment that says "arm"."""
        if not self.db:
            return []
        q = terms().fix(q)
        names = terms().names(q)
        moves = [f'"{norm(x)}"' for x in names if norm(x)]
        words = [w for w in re.findall(r"[a-z0-9']+", q.lower()) if w not in STOP and len(w) > 2]
        if moves:  # must be about the move, the other words just rank
            match = "(" + " OR ".join(moves) + ")" + (" AND (" + " OR ".join(words) + ")" if words else "")
            fallback = " OR ".join(moves)
        else:
            match = fallback = " OR ".join(words)
        if not match:
            return []
        sql = ("select ex.* from ex_fts join ex on ex.rowid = ex_fts.rowid where ex_fts match ? "
               "order by (ex.youtube = '') , bm25(ex_fts, 4, 3, 3, 3, 1) limit ?") if playable_first else \
              "select ex.* from ex_fts join ex on ex.rowid = ex_fts.rowid where ex_fts match ? order by bm25(ex_fts) limit ?"
        rows, cols = [], []
        for m in (match, fallback):
            try:
                cur = self.db.execute(sql, (m, n * 8))
                rows, cols = cur.fetchall(), [d[0] for d in cur.description]
            except sqlite3.OperationalError:
                rows = []
            if rows:
                break
        # one card per video. other good moments in the same video ride along as "more"
        out, by_video = [], {}
        for r in rows:
            h = self._hit(dict(zip(cols, r)))
            key = h["youtube"] or h["video"]
            if key in by_video:
                first = by_video[key]
                if len(first["more"]) < 4 and all(abs(m["start"] - h["start"]) > 20 for m in first["more"] + [first]):
                    first["more"].append({"start": h["start"], "end": h["end"], "text": h["text"]})
                continue
            if len(out) < n:
                h["more"] = []
                by_video[key] = h
                out.append(h)
        games = self.matches([h["match"] for h in out if h["match"]])
        for h in out:
            h["more"].sort(key=lambda m: m["start"])
            h["game"] = games.get(h["match"])
        return out

    MATCH_COLS = ("id", "title", "player1", "player2", "event", "date", "sport", "gi", "result", "video_url",
                  "youtube", "url")

    def _has_matches(self):
        if not hasattr(self, "_matches_ok"):
            self._matches_ok = bool(self.db) and bool(self.db.execute(
                "select 1 from sqlite_master where name='matches'").fetchone())
        return self._matches_ok

    def matches(self, ids):
        """Match details by id: both athletes, event, date, sport, gi or no gi, and the result if known."""
        ids = list(dict.fromkeys(i for i in ids if i))
        if not ids or not self._has_matches():
            return {}
        rows = self.db.execute(f"select * from matches where id in ({','.join('?' * len(ids))})", ids).fetchall()
        return {r[0]: dict(zip(self.MATCH_COLS, r)) for r in rows}

    def match(self, mid):
        return self.matches([mid]).get(mid)

    def match_page(self, mid):
        """A match with every clip in it, in order, each with its note and tags."""
        m = self.match(mid)
        if not m:
            return None
        cur = self.db.execute("select * from ex where match=? order by start is null, start", (mid,))
        cols = [d[0] for d in cur.description]
        m["clips"] = [{"id": r["id"], "start": r["start"], "end": r["end"], "text": r["description"],
                       "tags": [t for t in r["tags"].split() if t not in ("technique", "concept", "sequence")],
                       "url": r["url"]} for r in (dict(zip(cols, x)) for x in cur.fetchall())]
        return m

    def on_youtube(self, yt):
        """Every match in one YouTube video. An event video can hold several."""
        if not yt or not self._has_matches():
            return []
        rows = self.db.execute("select * from matches where youtube=? order by date, title", (yt,)).fetchall()
        return [dict(zip(self.MATCH_COLS, r)) for r in rows]

    @staticmethod
    def _hit(r):
        """Shaped like a clip, so the page can show and play it the same way."""
        seq = r["kind"] == "sequence"
        return {"id": "x" + r["id"], "example": True, "kind": "match" if seq else "breakdown",
                "course": "In competition" if seq else "Breakdown", "video": r["title"],
                "who": r["who"], "tags": r["tags"].split(), "text": r["description"],
                "type": "youtube" if r["youtube"] else "", "youtube": r["youtube"],
                "start": r["start"] or 0, "end": r["end"] or (r["start"] or 0) + 60, "url": r["url"],
                "match": r.get("match")}
