"""Map instructional chapters to the local competition vocabulary without editing the originals."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing

from app.config import DATA_DIR
from app.terms import norm, terms

# A word like "back" or "base" in ordinary speech is weak evidence on its own.
BROAD = set("back base guard standing sweep pass control turn pull lift trip hook grip pin frame "
            "post step push top bottom entry defense attack submission pressure transition balance "
            "inside outside roll knee elbow head hand foot mount side bridge spin break lift dump tilt drive".split())


class Vocabulary:
    def __init__(self, tags):
        self.tags = set(tags)
        self.lookup = {tag: tag for tag in self.tags}
        for move, aliases in terms().moves.items():
            canonical = norm(move).replace(" ", "")
            if canonical in self.tags:
                for alias in aliases:
                    flat = norm(alias).replace(" ", "")
                    if flat not in {"single", "double", "half", "back", "lock", "guard"}:
                        self.lookup.setdefault(flat, canonical)
        for phrase, tag in {"guardpassing": "guardpass", "bodylockpassing": "bodylockpass",
                            "bodylockguardpass": "bodylockpass", "bodylockguardpassing": "bodylockpass",
                            "halfguardpassing": "halfguardpass"}.items():
            if tag in self.tags:
                self.lookup[phrase] = tag
        self.width = max(map(len, self.lookup))

    def find(self, text):
        # Only whole words. Allow spaced and compact names, including the usual plurals.
        for clause in re.split(r"[.,;:!?\n]", text.lower()):
            words = list(re.finditer(r"[a-z0-9]+", clause))
            for i, word in enumerate(words):
                flat = ""
                best = None
                for j in range(i, min(i + 7, len(words))):
                    flat += words[j][0]
                    if len(flat) > self.width + 2:
                        break
                    tag = self.lookup.get(flat)
                    if not tag and flat.endswith("s"):
                        tag = self.lookup.get(flat[:-1])
                    if not tag and flat.endswith("passes"):
                        tag = self.lookup.get(flat[:-2])
                    if tag:
                        before = clause[:word.start()].rstrip()
                        if not re.search(r"\b(?:not|instead of|without|isn't|isnt)(?: an?| the)?$", before):
                            best = tag, clause[word.start():words[j].end()]
                if best:
                    yield best

    def assign(self, title, description, tags, speech):
        explicit = {t for t, _ in self.find(tags)}
        standalone = {norm(t).replace(" ", "") for t in tags.split(",")}
        heading = {t for t, _ in self.find(title)}
        summary = {t for t, _ in self.find(description)}
        spoken = Counter()
        examples = {}
        for tag, phrase in self.find(speech):
            spoken[tag] += 1
            examples.setdefault(tag, phrase)
        ranked = []
        for tag, count in spoken.items():
            if tag in BROAD and tag not in standalone:
                continue
            support = 4 * (tag in heading) + 3 * (tag in explicit) + (tag in summary)
            if not support and (count < 3 or len(tag) < 6):
                continue
            ranked.append((support * 10 + min(count, 9), tag, examples[tag]))
        return sorted(ranked, reverse=True)[:6]


def scan(data):
    vocab = Vocabulary(line.split()[0] for line in (data / "outlierdb/tags.txt").read_text(
        encoding="utf8").splitlines() if line.strip() and not line.startswith("#"))
    version = hashlib.sha256(json.dumps(["v2", sorted(vocab.lookup.items())]).encode()).hexdigest()
    source = (data / "lessons.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(source, uri=True, timeout=30)) as src, closing(
            sqlite3.connect(data / "lesson-tags.sqlite", timeout=30)) as db:
        db.executescript("""
            create table if not exists scanned (id text primary key, digest text);
            create table if not exists links (id text, tag text, score integer, phrase text, primary key(id,tag));
            create index if not exists by_tag on links(tag,score desc);
        """)
        previous = dict(db.execute("select id,digest from scanned"))
        changed = 0
        cursor = 0
        while True:
            rows = src.execute("select l.rowid,l.id,title,description,tags,transcript from lessons l "
                               "join speech s on l.id=s.id and l.video=s.video where l.rowid>? "
                               "order by l.rowid limit 100", (cursor,)).fetchall()
            if not rows:
                break
            with db:
                for cursor, key, *fields in rows:
                    digest = hashlib.sha256(json.dumps([version, *fields], ensure_ascii=False).encode()).hexdigest()
                    if previous.pop(key, None) == digest:
                        continue
                    links = vocab.assign(*fields)
                    db.execute("delete from links where id=?", (key,))
                    db.executemany("insert into links values(?,?,?,?)",
                                   [(key, tag, score, phrase) for score, tag, phrase in links])
                    db.execute("insert or replace into scanned values(?,?)", (key, digest))
                    changed += 1
        with db:
            for key in previous:
                db.execute("delete from links where id=?", (key,))
                db.execute("delete from scanned where id=?", (key,))
        total = db.execute("select count(*) from scanned").fetchone()[0]
        tagged, distinct, links = db.execute("select count(distinct id), count(distinct tag), count(*) from links").fetchone()
        return dict(vocabulary=len(vocab.tags), scanned=total, updated=changed, tagged=tagged,
                    unclassified=total-tagged, distinct_tags=distinct, links=links)


def worker_busy(data):
    with closing(sqlite3.connect(data / "lesson-worker.sqlite", timeout=0)) as guard:
        try:
            guard.execute("begin exclusive")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                return True
            raise
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow", action="store_true", help="Keep up with the active local chapter queue")
    args = parser.parse_args()
    while True:
        active = args.follow and worker_busy(DATA_DIR)
        print(time.strftime("%Y-%m-%d %H:%M:%S"), json.dumps(scan(DATA_DIR)), flush=True)
        if not active:
            break
        time.sleep(180)
