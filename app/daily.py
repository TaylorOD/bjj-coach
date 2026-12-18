"""One clip a day to study. The same clip all day, a new one tomorrow.

It leans toward the positions of clips I've saved, since that's what I'm working on,
but still picks something else now and then so it doesnt get stuck.
"""
import datetime
import random


def daily(tags, store, index, today=None):
    day = today or datetime.date.today()
    today = str(day)
    rows = [r for r in tags.rows(min_score=4) if r[1] != "other"]  # "other" is too vague to study
    if not rows:
        return None
    by_clip = {r[0]: r for r in rows}
    # only what was saved before today counts, so saving today's clip doesnt swap it for another
    midnight = datetime.datetime.combine(day, datetime.time()).timestamp()
    saved = {cid for cid, _, at, *_ in store.saved() if at < midnight}

    # saved clips can be any window, and only every other one is tagged, so look at the one before too
    working_on = {}
    for cid in saved:
        tag = by_clip.get(cid) or by_clip.get(cid - 1)
        if tag:
            working_on[tag[1]] = working_on.get(tag[1], 0) + 1

    rng = random.Random(today)
    positions = sorted({r[1] for r in rows})
    weights = [1 + 3 * working_on.get(p, 0) for p in positions]
    position = rng.choices(positions, weights)[0]

    choices = sorted(r for r in rows if r[1] == position and r[0] not in saved)
    best = [r for r in choices if r[4] == 5] or choices
    if not best:
        return None
    for cid, pos, kind, title, score in rng.sample(best, len(best)):
        try:
            clip = index.clip(cid)
        except KeyError:
            continue
        n = working_on.get(pos, 0)
        why = (f"you've saved {n} {pos} clip{'s' if n > 1 else ''}, so here's more" if n
               else f"something from {pos} to mix it up")
        return {**clip, "title": title, "position": pos, "kind": kind, "score": score, "why": why, "date": today}
    return None
