"""More like this: other clips of the same technique, in the same position if possible, from somebody else.

The same exchange often shows up in two or three windows next to each other. Those count once.
"""
import re

from .chapters import POSITIONS
from .terms import norm, terms

WINDOW = 90  # windows of one video closer than this are the same exchange


def moves(text):
    """The techniques a text names. Positions like half guard dont count, they're ranked on their own."""
    where = {norm(p) for p in POSITIONS}
    return {m for m in terms().find(terms().fix(text or "")) if norm(m) not in where}


def person(course):
    """Who a clip is from: the instructor folder, or the channel for YouTube."""
    parts = course.split(" / ")
    return parts[1] if parts[0] == "YouTube" and len(parts) > 1 else parts[0]


def like_clip(index, tags, cid, source="", n=8):
    """Clips like one window of a video. Same move first, then same position, then whoever else teaches it."""
    me = index.clip(cid)
    mine = tags.get([cid]).get(cid)
    want = moves((mine[2] if mine else "") + " " + me["text"]) if mine else moves(me["text"])
    if mine and mine[2]:
        query = mine[2] + (" " + mine[0] if mine[0] and mine[0] != "other" else "")
    else:
        query = " ".join(sorted(want)) or " ".join(me["text"].split()[:40])
    hits = [h for h in index.search(query, n=60, source=source) if h["id"] != cid]
    their = tags.get([h["id"] for h in hits])
    scored = []
    for i, h in enumerate(hits):
        t = their.get(h["id"])
        got = moves((t[2] if t else "") + " " + h["text"])
        # a kimura trap is still a kimura
        same_move = any(a in b or b in a for a in want for b in got)
        same_spot = bool(mine and t and t[0] == mine[0])
        scored.append((2 * same_move + same_spot - i / 100, h, t, same_move, same_spot))
    scored.sort(key=lambda x: -x[0])
    out, me_who, per = [], person(me["course"]), {}
    taken = [(me["video_id"], me["start"])]
    # somebody else first, then the rest. repeats of one exchange count once
    for others in (True, False):
        for _, h, t, same_move, same_spot in scored:
            if len(out) >= n:
                break
            if (person(h["course"]) != me_who) != others:
                continue
            if any(v == h["video_id"] and abs(s - h["start"]) < WINDOW for v, s in taken):
                continue
            # two from any one person, so a few different people show up
            if others and per.get(person(h["course"]), 0) >= 2:
                continue
            per[person(h["course"])] = per.get(person(h["course"]), 0) + 1
            taken.append((h["video_id"], h["start"]))
            why = []
            if same_move:
                why.append("same move")
            if same_spot:
                why.append("same position")
            if others:
                why.append("someone else")
            out.append({**h, "title": t[2] if t else "", "position": t[0] if t else "", "why": ", ".join(why)})
    return out


def like_example(examples, xid, n=8):
    """Moments like one OutlierDB example, sharing the most tags, from other matches and athletes first."""
    db = examples.db
    if db is None:
        return []
    cur = db.execute("select * from ex where id=?", (xid,))
    cols = [d[0] for d in cur.description]
    row = cur.fetchone()
    if not row:
        raise KeyError(xid)
    me = dict(zip(cols, row))
    skip = {"technique", "concept", "sequence", "resource", "adcc", "ibjjf", "pgf", "wno", "polaris", "2024", "2025", "2026"}
    want = [t for t in me["tags"].split() if t not in skip and not t.isdigit()]
    if not want:
        return []
    cur = db.execute("select ex.* from ex_fts join ex on ex.rowid = ex_fts.rowid where ex_fts match ? and ex.id != ? "
                     "order by bm25(ex_fts) limit 300",
                     ("tags : (" + " OR ".join(f'"{t}"' for t in want) + ")", xid))
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    for r in rows:
        r["_score"] = len(set(r["tags"].split()) & set(want)) + 0.5 * (r["kind"] == me["kind"]) + 0.3 * bool(r["youtube"])
    rows.sort(key=lambda r: -r["_score"])
    out, taken, who = [], [(me["youtube"] or me["title"], me["start"] or 0)], norm(me["who"])
    for others in (True, False):
        for r in rows:
            if len(out) >= n:
                break
            if (norm(r["who"]) != who) != others or any(o["id"] == "x" + r["id"] for o in out):
                continue
            key = r["youtube"] or r["title"]
            if any(k == key and abs(s - (r["start"] or 0)) < 30 for k, s in taken):
                continue
            taken.append((key, r["start"] or 0))
            hit = examples._hit(r)
            shared = [t for t in want if t in r["tags"].split()]
            hit["why"] = ", ".join(filter(None, ["#" + " #".join(shared[:3]) if shared else "", "someone else" if others else ""]))
            out.append(hit)
    games = examples.matches([h["match"] for h in out if h.get("match")])
    for h in out:
        h["game"] = games.get(h.get("match"))
        h["more"] = []
    return out
