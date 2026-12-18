"""One clip a day to study. The same clip all day, a new one tomorrow, never yesterday's again.

It leans toward the positions of clips I've saved, since that's what I'm working on, and toward what the
practice log says I struggled with. About every other day it brings back a clip I logged as revisit, or tried
with something that failed, until I log it tried with nothing failing. Snoozing a clip keeps it away for a week.
"""
import datetime
import random

BACK_DAYS = 30  # how far back the log counts
SNOOZE_DAYS = 7


def struggles(store, before, since):
    """item: (status, failed, at) for clips whose latest try or revisit in the log didnt go well."""
    out = {}
    for e in reversed(store.logged(since)):  # oldest first, so the latest wins
        if e["at"] >= before or e["status"] == "watched":
            continue
        if e["status"] == "revisit" or e["failed"]:
            out[e["item"]] = (e["status"], e["failed"], e["at"])
        else:
            out.pop(e["item"], None)  # tried and it went fine
    return out


def daily(tags, store, index, today=None, moment=None):
    day = today or datetime.date.today()
    today = str(day)
    midnight = datetime.datetime.combine(day, datetime.time()).timestamp()
    snoozed = store.snoozed(midnight)
    kept = store.picked(today)
    if kept and kept not in snoozed:
        got = show(kept, tags, store, index, moment, midnight, today, why=store.picked_why(today))
        if got:
            return got
    yesterday = store.picked(str(day - datetime.timedelta(days=1)))
    skip = snoozed | {yesterday}

    rng = random.Random(today)
    hard = {it: v for it, v in struggles(store, midnight, midnight - BACK_DAYS * 86400).items() if it not in skip}
    if hard and rng.random() < 0.5:
        for it in rng.sample(sorted(hard), len(hard)):
            status, failed, at = hard[it]
            d = datetime.date.fromtimestamp(at)
            when = f"{d:%b} {d.day}"
            why = (f"you logged this to revisit on {when}" if status == "revisit" else f"you tried this on {when}") + \
                  (f" and wrote: {failed}" if failed else "")
            got = show(it, tags, store, index, moment, midnight, today, why=why)
            if got:
                return got

    rows = [r for r in tags.rows(min_score=4) if r[1] != "other"]  # "other" is too vague to study
    if not rows:
        return None
    by_clip = {r[0]: r for r in rows}
    # only what was saved before today counts, so saving today's clip doesnt swap it for another
    saved = {cid for cid, _, at, *_ in store.saved() if at < midnight}

    # saved clips can be any window, and only every other one is tagged, so look at the one before too
    working_on, struggled_with = {}, {}
    for cid in saved:
        tag = by_clip.get(cid) or by_clip.get(cid - 1)
        if tag:
            working_on[tag[1]] = working_on.get(tag[1], 0) + 1
    for it in hard:
        if it.startswith("c"):
            cid = int(it[1:])
            tag = by_clip.get(cid) or by_clip.get(cid - 1)
            if tag:
                struggled_with[tag[1]] = struggled_with.get(tag[1], 0) + 1

    positions = sorted({r[1] for r in rows})
    weights = [1 + 3 * working_on.get(p, 0) + 3 * struggled_with.get(p, 0) for p in positions]
    position = rng.choices(positions, weights)[0]

    choices = sorted(r for r in rows if r[1] == position and r[0] not in saved and f"c{r[0]}" not in skip)
    best = [r for r in choices if r[4] == 5] or choices
    # if that position has nothing left, anything else that isnt skipped
    rest = sorted(r for r in rows if r[1] != position and r[0] not in saved and f"c{r[0]}" not in skip)
    for cid, pos, kind, title, score in rng.sample(best, len(best)) + rng.sample(rest, len(rest)):
        if struggled_with.get(pos):
            why = f"you've had trouble with {pos} lately, so here's another look"
        elif working_on.get(pos):
            n = working_on[pos]
            why = f"you've saved {n} {pos} clip{'s' if n > 1 else ''}, so here's more"
        else:
            why = f"something from {pos} to mix it up"
        got = show(f"c{cid}", tags, store, index, moment, midnight, today, why=why)
        if got:
            return got
    return None


def show(item, tags, store, index, moment, midnight, today, why):
    """Today's clip ready for the page, and remembered so it stays all day. None if the clip is gone."""
    if item.startswith("m"):
        clip = moment(item) if moment else None
        if not clip:
            return None
        out = {**clip, "title": clip.get("note") or clip["video"], "position": "", "kind": ""}
    else:
        try:
            clip = index.clip(int(item[1:]))
        except (KeyError, ValueError):
            return None
        tag = tags.get([clip["id"]]).get(clip["id"]) or tags.get([clip["id"] - 1]).get(clip["id"] - 1)
        out = {**clip, "title": (tag[2] if tag else "") or clip.get("video") or clip["course"],
               "position": tag[0] if tag else "", "kind": tag[1] if tag else "", "score": tag[3] if tag else 0}
    store.pick(today, item, why)
    return {**out, "item": item, "why": why, "date": today}
