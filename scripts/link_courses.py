"""Links OutlierDB breakdowns of paid courses to the same moment in my own copy, when I own the course.

OutlierDB names the course and a time, but not which volume. So this searches that course's transcripts for
the breakdown's description, and keeps a link only when it lands within a few minutes of OutlierDB's time.
A link it isnt sure of is left out, so the card still points at the store page.

    python -m scripts.link_courses          writes outlierdb/owned.json in BJJ_DATA, and docs/courses-to-buy.md

Run it again after adding courses or rebuilding the index. It runs on the CPU.
"""
import argparse
import difflib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from app.config import DATA_DIR

NEAR = 180  # seconds between OutlierDB's time and where the words are, to count as the same moment
NOT_COURSE = re.compile(r"^(copy \d+|watched|clips|volume \d+|vol \d+|part \d+|ftf vol \d+|disc \d+)$")
FILLER = {"the", "a", "an", "and", "to", "of", "by", "for", "in", "on", "your", "you", "with", "bjj", "fundamentals",
          "no", "gi", "new", "wave", "jiu", "jitsu"}


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def course_of(rel):
    """The course a video is in: its folders, without Copy 1, Watched, Volume 2 and the like."""
    return "/".join(p for p in rel.split("/")[:-1] if not NOT_COURSE.match(p.lower().strip()))


def store_course(url):
    """(title words, instructor words) from a store link like /products/systematically-attacking-the-back-by-gordon-ryan"""
    path = urlsplit(url or "").path
    if "/products/" not in path:
        return None
    slug = path.split("/products/")[1].strip("/")
    title, _, who = slug.rpartition("-by-")
    if not title:
        return None
    return words(title.replace("-", " ")), words(who.replace("-", " "))


def covered(mine, theirs):
    """How much of `mine` shows up in `theirs`, letting a typo like futher for further count."""
    mine = [w for w in mine if w not in FILLER]
    if not mine:
        return 0.0
    hit = sum(1 for w in mine if w in theirs or difflib.get_close_matches(w, theirs, n=1, cutoff=0.85))
    return hit / len(mine)


def best_course(store, courses):
    """The owned course a store link is for, or None. The instructor has to match, then the title words."""
    title, who = store
    best, score = None, 0.0
    for c in courses:
        cw = words(c)
        if not who or not all(w in cw for w in who):
            continue
        name = [w for w in cw if w not in who]
        a, b = covered(name, title), covered(title, name)
        if a >= 0.8 and b >= 0.25 and a + b > score:
            best, score = c, a + b
    return best


def to_buy(courses, examples_db):
    """Paid courses OutlierDB breaks down that I dont own, most broken down first, as (count, title, instructor, url)."""
    seen = {}
    for (url,) in examples_db.execute("select video from ex where kind = 'resource' and youtube = '' "
                                      "and video like '%/products/%'").fetchall():
        store = store_course(url)
        if not store or best_course(store, courses):
            continue
        key = (" ".join(store[0]), " ".join(store[1]))
        p = urlsplit(url)
        clean = f"https://{p.hostname}{p.path}"
        n, _ = seen.get(key, (0, clean))
        seen[key] = (n + 1, clean)
    return sorted(((n, t.title(), w.title(), u) for (t, w), (n, u) in seen.items()), key=lambda x: (-x[0], x[1]))


def buy_list(rows):
    out = ["# Courses to buy", "",
           "Paid courses OutlierDB breaks down that arent in my library yet, the most broken down first. "
           "Once one is added, its breakdowns play from my copy at the right moment. "
           "Made by `python -m scripts.link_courses`.", "",
           "| Breakdowns | Course | Instructor |", "| ---: | --- | --- |"]
    out += [f"| {n} | [{t}]({u}) | {w} |" for n, t, w, u in rows]
    return "\n".join(out) + "\n"


def link(index, examples_db, near=NEAR):
    courses = sorted({course_of(rel) for rel, *_ in index.videos.values() if not rel.startswith("YouTube/")} - {""})
    rows = examples_db.execute("select id, video, start, description, title from ex "
                               "where kind = 'resource' and youtube = '' and video like '%/products/%'").fetchall()
    found, why = {}, Counter()
    pick = {}
    for xid, url, start, text, title in rows:
        store = store_course(url)
        if not store:
            why["no course in the link"] += 1
            continue
        key = (tuple(store[0]), tuple(store[1]))
        if key not in pick:
            pick[key] = best_course(store, courses)
        course = pick[key]
        if not course:
            why["course not owned"] += 1
            continue
        if start is None or not text:
            why["no time or description"] += 1
            continue
        hits = [h for h in index.search(text, only=course, n=12) if course_of(h["rel"]) == course]
        near_hits = [h for h in hits if abs(h["start"] - start) <= near]
        if not near_hits:
            why["owned, but couldnt find the moment"] += 1
            continue
        h = near_hits[0]
        found[xid] = {"rel": h["rel"], "start": h["start"], "course": course}
        why["linked"] += 1
    return found, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--near", type=int, default=NEAR)
    a = ap.parse_args()
    from app.index import Index
    index = Index(DATA_DIR, device="cpu")
    db = sqlite3.connect(f"file:{DATA_DIR / 'outlierdb' / 'examples.sqlite'}?mode=ro", uri=True)
    found, why = link(index, db, a.near)
    out = DATA_DIR / "outlierdb" / "owned.json"
    out.write_text(json.dumps(found, indent=0), encoding="utf-8")
    courses = sorted({course_of(rel) for rel, *_ in index.videos.values() if not rel.startswith("YouTube/")} - {""})
    buy = Path(__file__).resolve().parent.parent / "docs" / "courses-to-buy.md"
    buy.write_text(buy_list(to_buy(courses, db)), encoding="utf-8")
    for k, v in why.most_common():
        print(f"{v:5}  {k}")
    for c, n in Counter(f["course"] for f in found.values()).most_common():
        print(f"{n:5}  {c}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
