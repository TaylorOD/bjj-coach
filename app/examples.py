"""Moments from real matches and short breakdowns, from OutlierDB's public pages.

The instructionals explain a move. These show it happening, so an answer about the kimura trap
can come with a few times someone actually hit it in competition.
"""
import difflib
import json
import re
from collections import Counter
import sqlite3
import unicodedata
from pathlib import Path

from .outside import outside
from .terms import norm, terms

STOP = {"the", "and", "for", "from", "with", "how", "what", "when", "you", "your", "into", "that", "this", "they",
        "their", "them", "does", "should", "can", "are", "about", "there", "then", "would", "do", "i", "my", "if",
        "to", "a", "an", "of", "on", "in", "is", "it", "get", "finish", "hit", "set", "up"}

# tags that say when, what weight or what belt. theyre filters, not what happened
YEAR = re.compile(r"^(19|20)\d\d$")
WEIGHT = re.compile(r"^(\d+kg|\w*weight)$")
BELT = re.compile(r"^(white|blue|purple|brown|black)belt$")
FILTERS = ("athlete", "event", "year", "gi", "weight", "belt")


def fold(name):
    """A name without accents, case or dots, so Joao and João, or B.J. and BJ, are the same person."""
    name = unicodedata.normalize("NFKD", (name or "").replace("'", "").replace("\u2019", "")).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", name.lower().replace(".", "")))


def sides(m):
    """Both athletes in a match, from its fields or else from the "A vs B" title."""
    p1, p2 = m.get("player1") or "", m.get("player2") or ""
    if not (p1 and p2):
        parts = re.split(r"\s+vs\.?\s+", m.get("title") or "", flags=re.I)
        if len(parts) == 2:
            p1, p2 = p1 or parts[0], p2 or parts[1]
    return " ".join(p1.split()), " ".join(p2.split())


def doer(note, p1, p2):
    """Who does the move in a clip note. The player the note starts with, or the only one it names.
    Empty when it isnt clear, like a note that names neither or names both up front."""
    text = fold(note)
    if not text:
        return ""

    def names(p):
        f = fold(p).split()
        return [n for n in {" ".join(f), f[0] if f else "", f[-1] if f else ""} if len(n) > 1 and n != "unknown"]
    first = {p: min((text.find(n) for n in names(p) if f" {n} " in f" {text} "), default=-1) for p in (p1, p2) if p}
    found = {p: i for p, i in first.items() if i >= 0}
    if len(found) == 1:
        return next(iter(found))
    if len(found) == 2:
        # the one named first is usually doing it, unless the note pairs them, like "Kade and PJ scramble"
        a, b = sorted(found, key=found.get)
        if not re.search(r"\b(and|&|with)\s*$", text[:found[b]].strip()):
            return a
    return ""


class Examples:
    def __init__(self, data_dir):
        path = Path(data_dir) / "outlierdb" / "examples.sqlite"
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False) if path.exists() else None
        # breakdowns of paid courses I own, linked to the same moment in my copy by scripts/link_courses.py
        owned = Path(data_dir) / "outlierdb" / "owned.json"
        self.owned = json.loads(owned.read_text(encoding="utf-8")) if owned.is_file() else {}

    def count(self):
        return self.db.execute("select count(*) from ex").fetchone()[0] if self.db else 0

    def find(self, q, n=6, playable_first=True, kind="", filters=None):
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
        # kind picks matches ("sequence") or breakdowns ("resource") only
        only = " and ex.kind = '" + kind + "'" if kind in ("sequence", "resource") else ""
        # playable ones first: on YouTube, or a course I own. sorted here, since the database doesnt know what I own
        sql = ("select ex.* from ex_fts join ex on ex.rowid = ex_fts.rowid where ex_fts match ?" + only +
               " order by bm25(ex_fts, 4, 3, 3, 3, 1) limit ?") if playable_first else \
              "select ex.* from ex_fts join ex on ex.rowid = ex_fts.rowid where ex_fts match ?" + only + " order by bm25(ex_fts) limit ?"
        allowed = self.allowed(filters)
        rows, cols = [], []
        for m in (match, fallback):
            try:
                cur = self.db.execute(sql, (m, n * (16 if allowed is None else 200)))
                rows, cols = cur.fetchall(), [d[0] for d in cur.description]
            except sqlite3.OperationalError:
                rows = []
            if allowed is not None:
                rows = [r for r in rows if r[0] in allowed]
            if playable_first and rows:
                yt = cols.index("youtube")
                rows.sort(key=lambda r: not (r[yt] or r[0] in self.owned))
            if rows:
                break
        # one card per video. other good moments in the same video ride along as "more"
        out, by_video = [], {}
        for r in rows:
            h = self._hit(dict(zip(cols, r)))
            key = h["youtube"] or (self.owned.get(h["id"][1:]) or {}).get("rel") or h["video"]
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
            if h["id"][1:] in self.owned:
                h["owned"] = self.owned[h["id"][1:]]
        return out

    def one(self, xid):
        """One match clip or breakdown by its OutlierDB id, shaped like a clip. None if its not there."""
        if not self.db:
            return None
        cur = self.db.execute("select * from ex where id=?", (xid,))
        row = cur.fetchone()
        if not row:
            return None
        h = self._hit(dict(zip([d[0] for d in cur.description], row)))
        h["game"] = self.matches([h["match"]]).get(h["match"])
        if xid in self.owned:
            h["owned"] = self.owned[xid]
        return h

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
        m["outside"] = None if m["youtube"] else outside(m["video_url"])
        return m

    def _clip_facts(self):
        """For every clip: its match, year, weight class and belt. Year comes from the match date, or a year tag."""
        if not hasattr(self, "_facts"):
            games = {m["id"]: m for m in self._all_matches()}
            for g in games.values():
                g["_people"] = [fold(p) for p in sides(g) if p]
            facts = {}
            for xid, tags, match in (self.db.execute("select id, tags, match from ex") if self.db else []):
                tags = (tags or "").split()
                g = games.get(match) or {}
                year = (g.get("date") or "")[:4] or next((t for t in tags if YEAR.match(t)), "")
                facts[xid] = {"match": match or "", "year": year,
                              "weight": next((t for t in tags if WEIGHT.match(t)), ""),
                              "belt": next((t for t in tags if BELT.match(t)), "")}
            self._facts, self._games, self._allowed = facts, games, {}
        return self._facts, self._games

    def facets(self):
        """What the match filters can be set to, with how many clips each has."""
        facts, games = self._clip_facts()
        count = {k: Counter() for k in ("event", "year", "gi", "weight", "belt")}
        for f in facts.values():
            g = games.get(f["match"]) or {}
            for k in count:
                v = g.get(k) if k in ("event", "gi") else f[k]
                if v:
                    count[k][v] += 1
        ranked = lambda c, least=1: [{"name": k, "clips": v} for k, v in c.most_common() if v >= least]
        return {"event": ranked(count["event"]), "year": sorted(ranked(count["year"]), key=lambda x: x["name"], reverse=True),
                "gi": ranked(count["gi"]), "weight": ranked(count["weight"], 5), "belt": ranked(count["belt"]),
                "athlete": [{"name": v[0], "matches": v[1]} for v in sorted(self._people().values(), key=lambda v: -v[1])[:300]]}

    def allowed(self, f):
        """The clip ids that fit the match filters, or None when none are set. An athlete is either side of the match."""
        want = tuple((str((f or {}).get(k) or "")).strip() for k in FILTERS)
        if not any(want):
            return None
        facts, games = self._clip_facts()
        if want not in self._allowed:
            athlete, event, year, gi, weight, belt = want
            fa = fold(athlete)
            ok = set()
            for xid, x in facts.items():
                g = games.get(x["match"])
                if (athlete or event or gi) and not g:
                    continue
                if fa and not any(fa in p for p in g["_people"]):
                    continue
                if (event and g["event"] != event) or (gi and g["gi"] != gi) or (year and x["year"] != year) \
                        or (weight and x["weight"] != weight) or (belt and x["belt"] != belt):
                    continue
                ok.add(xid)
            if len(self._allowed) > 64:
                self._allowed.clear()
            self._allowed[want] = frozenset(ok)
        return self._allowed[want]

    def _people(self):
        """Every athlete name, folded, with the spelling used most and how many matches they're in."""
        if not hasattr(self, "_names"):
            seen = {}
            for m in self._all_matches():
                for p in sides(m):
                    if p and fold(p) not in ("", "unknown"):
                        seen.setdefault(fold(p), {}).setdefault(p, 0)
                        seen[fold(p)][p] += 1
            self._names = {k: (max(v, key=v.get), sum(v.values())) for k, v in seen.items()}
        return self._names

    def _all_matches(self):
        if not self._has_matches():
            return []
        return [dict(zip(self.MATCH_COLS, r)) for r in self.db.execute("select * from matches")]

    def same_person(self, a, b):
        """Two spellings of one athlete: the same once folded, or one letter or so apart with the same last name."""
        fa, fb = fold(a), fold(b)
        if fa == fb:
            return True
        if not fa or not fb:
            return False
        ratio = difflib.SequenceMatcher(None, fa, fb).ratio()
        return ratio >= 0.92 or (fa.split()[-1] == fb.split()[-1] and ratio >= 0.85)

    def find_people(self, q, n=12):
        """Athletes and events whose names match, close spellings too."""
        fq = fold(q)
        if not fq:
            return {"athletes": [], "events": []}
        people = self._people()
        hits = [k for k in people if fq in k]
        hits += [k for k in difflib.get_close_matches(fq, list(people), n=n, cutoff=0.8) if k not in hits]
        athletes = sorted(({"name": people[k][0], "matches": people[k][1]} for k in hits), key=lambda x: -x["matches"])[:n]
        events = []
        if self._has_matches():
            events = [{"name": e, "matches": c} for e, c in self.db.execute(
                "select event, count(*) from matches where event != '' group by event order by 2 desc")
                if fq in fold(e) or fq == "".join(w[0] for w in fold(e).split())]  # wno finds Who's Number One
        return {"athletes": athletes, "events": events}

    def athlete(self, name):
        """Every match an athlete is in, either side, and the clips where they do the move.
        Clips where it isnt clear who does it are kept apart, not guessed."""
        games = []
        for m in self._all_matches():
            p1, p2 = sides(m)
            me = p1 if p1 and self.same_person(p1, name) else p2 if p2 and self.same_person(p2, name) else ""
            if me:
                games.append({**m, "me": me, "opponent": p2 if me == p1 else p1})
        if not games:
            return None
        games.sort(key=lambda g: g["date"] or "", reverse=True)
        doing, unclear = [], []
        by_id = {g["id"]: g for g in games}
        ids = list(by_id)
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            cur = self.db.execute(f"select * from ex where match in ({','.join('?' * len(chunk))}) order by start", chunk)
            cols = [d[0] for d in cur.description]
            for r in (dict(zip(cols, x)) for x in cur.fetchall()):
                g = by_id[r["match"]]
                who = doer(r["description"], g["me"], g["opponent"])
                hit = {**self._hit(r), "game": {k: g[k] for k in self.MATCH_COLS}, "doer": who}
                if who == g["me"]:
                    doing.append(hit)
                elif not who:
                    unclear.append(hit)
        newest = {g["id"]: i for i, g in enumerate(games)}
        for lst in (doing, unclear):
            lst.sort(key=lambda h: (newest[h["match"]], h["start"]))
        spellings = sorted({g["me"] for g in games})
        return {"name": max(spellings, key=lambda s: sum(g["me"] == s for g in games)), "spellings": spellings,
                "matches": games, "doing": doing, "unclear": unclear}

    def event(self, name):
        """Every match at an event, newest first."""
        if not self._has_matches():
            return None
        rows = self.db.execute("select m.*, (select count(*) from ex where ex.match = m.id) from matches m "
                               "where event = ? order by date desc, title", (name,)).fetchall()
        if not rows:
            return None
        return {"name": name, "matches": [{**dict(zip(self.MATCH_COLS, r)), "clips": r[-1]} for r in rows]}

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
                "match": r.get("match"), "outside": None if r["youtube"] else outside(r.get("video"), r["start"])}
