"""The other side of a clip: a lesson's move in real matches, or a match moment's move taught in a lesson.

Matched on the move first and the position second. When one side has nothing, it says so instead of
handing back something close.
"""
from functools import lru_cache

from .like import WINDOW, moves
from .chapters import KINDS, POSITIONS
from .terms import norm, terms

WHERE = [p for p in POSITIONS if p != "other"]
GENERIC = set(KINDS) | {"submission", "sweep", "pass", "escape", "takedown", "guard", "grip", "grips"}


def real(ms):
    """Moves without the catch all words like submission or sweep."""
    return [m for m in ms if norm(m) not in GENERIC]


def main_moves(text):
    """The move a stretch of talk is about: the one it names most, or two if they tie."""
    hay = " " + norm(text or "") + " "
    counts = {m: sum(hay.count(f" {norm(a)} ") for a in terms().names(m) or [m]) for m in real(sorted(moves(text)))}
    if not counts:
        return []
    top = max(counts.values())
    return [m for m, c in counts.items() if c == top][:2]


@lru_cache(maxsize=1)
def squashed():
    """Hashtags run words together, like #kimuratrap. Every move and position name with its spaces taken out."""
    out = {p.replace(" ", ""): ("position", p) for p in WHERE}
    for names in terms().moves.values():
        for n in map(norm, names):
            if len(n.replace(" ", "")) >= 3:
                out.setdefault(n.replace(" ", ""), ("move", n))
    return out


@lru_cache(maxsize=4096)
def inside(tag):
    """A tag that runs a move into what you do with it, like #halfguardpass or #saddleentry. The longest
    name hiding at its start, if it leaves only a word like pass or entry behind."""
    hit = squashed().get(tag)
    if hit:
        return hit
    for end in ENDS:
        if tag.endswith(end) and len(tag) > len(end) + 2:
            return squashed().get(tag[: -len(end)], (None, None))
    return None, None


ENDS = ["retention", "submission", "maintenance", "escape", "entry", "pass", "sweep", "defense", "finish"]


def from_tags(tags):
    """The moves and the position hiding in a list of hashtags."""
    found, where = [], ""
    for t in tags:
        kind, name = inside(t)
        if kind == "position" and not where:
            where = name
        elif kind == "move":
            found += [m for m in moves(name) if m not in found]
    return found, where


def words(ms):
    return " and ".join(ms[:2]) if ms else "this"


def in_competition(index, tags, evidence, cid, n=4):
    """Real match moments of the move a lesson clip teaches. Same position first."""
    me = index.clip(cid)
    mine = tags.get([cid]).get(cid)
    title_moves = real(sorted(moves(mine[2]))) if mine and mine[2] else []
    want = title_moves or main_moves(me["text"])
    pos = mine[0] if mine and mine[0] not in ("", "other") else ""
    out = {"side": "competition", "moves": want, "position": pos, "items": []}
    if not want:
        out["missing"] = "Couldnt tell which move this clip is about."
        return out
    hits = evidence.matches(" ".join(want), limit=20) if evidence else []
    for i, h in enumerate(hits):
        h["same_spot"] = bool(pos) and (pos.replace(" ", "") in h["tags"] or f" {pos} " in f" {norm(h['text'])} ")
        h["why"] = "same move" + (", same position" if h["same_spot"] else "")
        h["_rank"] = (not h["same_spot"], i)
    out["items"] = sorted(hits, key=lambda h: h.pop("_rank"))[:n]
    if not out["items"]:
        out["missing"] = f"No competition clips of the {words(want)} yet, only lessons."
    return out


def teach_me(index, tags, evidence, examples, xid, source="", n=4):
    """Lessons that teach the move in a match moment. Chapters that name it first, then any clip of it."""
    db = examples.db
    cur = db.execute("select * from ex where id=?", (xid,)) if db else None
    row = cur.fetchone() if cur else None
    if not row:
        raise KeyError(xid)
    ex = dict(zip([d[0] for d in cur.description], row))
    want, pos = from_tags(ex["tags"].split())
    want = real(want) or main_moves(ex["description"])
    out = {"side": "lesson", "moves": want, "position": pos, "items": []}
    if not want:
        out["missing"] = "Couldnt tell which move this moment is."
        return out
    query = " ".join(want[:2]) + (" " + pos if pos else "")
    hits = (evidence.lessons(" ".join(want[:2]), source=source, limit=n) if evidence else [])
    hits += index.search(query, n=40, source="lesson" if not source else source)
    lesson_ids = [h["id"] for h in hits if isinstance(h["id"], int)]
    tagged = tags.get(lesson_ids) if lesson_ids else {}
    seen, scored = [], []
    for i, h in enumerate(hits):
        t = tagged.get(h["id"])
        got = moves((t[2] if t else "") + " " + (h.get("chapter") or "") + " " + h["text"])
        if not any(a in b or b in a for a in want for b in got):
            continue
        if any(v == h["video_id"] and abs(s - h["start"]) < WINDOW for v, s in seen):
            continue
        seen.append((h["video_id"], h["start"]))
        same_spot = bool(pos) and bool(t) and t[0] == pos
        h["why"] = ", ".join(filter(None, ["chapter on it" if h.get("lesson") else "", "same move",
                                           "same position" if same_spot else ""]))
        if t and t[2] and not h.get("chapter"):
            h["title"] = t[2]
        scored.append(((not h.get("lesson"), not same_spot, i), h))
    out["items"] = [h for _, h in sorted(scored, key=lambda x: x[0])][:n]
    if not out["items"]:
        out["missing"] = f"Nothing in your library teaches the {words(want)} yet, only match footage."
    return out
