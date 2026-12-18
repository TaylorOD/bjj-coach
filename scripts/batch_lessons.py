"""Process owned transcripts locally. Restart the same command to resume."""
import argparse
import ctypes
import datetime
import http.client
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager

from scripts.build_lessons import DATA, build, read_transcript


@contextmanager
def running(data):
    # SQLite releases the exclusive lock even if the worker is interrupted.
    with closing(sqlite3.connect(data / "lesson-worker.sqlite", timeout=0)) as guard:
        guard.execute("begin exclusive")
        if os.name == "nt":
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        try:
            yield
        finally:
            if os.name == "nt":
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def inventory(root, db):
    done = set()
    if db.execute("select 1 from sqlite_master where name='speech'").fetchone():
        done = {r[0] for r in db.execute("select distinct video from speech")}
    # my instructionals first, then public YouTube videos
    paths = sorted((p for p in root.rglob("*.txt") if p.relative_to(root).with_suffix("").as_posix() not in done),
                   key=lambda p: (p.relative_to(root).parts[0].casefold() == "youtube", p))
    return paths, len(done)


def process(db, root, path, report, builder=build, retries=2):
    header, lines = read_transcript(path)
    if not lines:
        return "empty", 0
    for attempt in range(3):
        try:
            count = builder(db, root, path, retries=retries)
            return ("partial" if header.get("damaged") else "ok"), count
        except (OSError, http.client.HTTPException, RuntimeError) as exc:
            if attempt == 2:
                raise
            report("retry", error=str(exc)[:150])
            time.sleep(15 * (attempt + 1))


def run(data, first="", limit=None, retries=2):
    root = data / "transcripts"
    if not root.is_dir():
        raise ValueError("Missing transcripts directory")
    with running(data), closing(sqlite3.connect(data / "lessons.sqlite", timeout=30)) as db:
        paths, done = inventory(root, db)
        if first:
            paths.sort(key=lambda p: first.casefold() not in p.name.casefold())
        queue = paths[:limit]
        with (data / "lesson-progress.jsonl").open("a", encoding="utf8") as log:
            def report(status, **details):
                event = dict(time=datetime.datetime.now().isoformat(timespec="seconds"),
                             status=status, **details)
                print(json.dumps(event), file=log, flush=True)
                print(json.dumps(event), flush=True)

            report("start", queued=len(queue), existing=done)
            errors = 0
            for i, path in enumerate(queue, 1):
                if (data / "pause-lessons").exists():
                    report("paused", remaining=len(queue) - i + 1)
                    return
                video = path.relative_to(root).as_posix()
                start = time.monotonic()
                report("processing", index=i, video=video)
                try:
                    status, count = process(db, root, path, report, retries=retries)
                except (ValueError, KeyError, TypeError, OSError, RuntimeError, http.client.HTTPException) as exc:
                    report("failed", index=i, video=video, error=str(exc)[:160])
                    # an intro or a stretching talk with nothing to teach is a right answer, not an outage
                    errors += not str(exc).startswith("No teaching moments")
                    if errors >= 5:
                        raise RuntimeError("Five consecutive failures. Check Ollama and the log before resuming.") from exc
                    continue
                if count:
                    errors = 0
                report(status, index=i, video=video, chapters=count, seconds=round(time.monotonic() - start, 1))
            total, videos = db.execute("select count(*),count(distinct video) from speech").fetchone() if (
                db.execute("select 1 from sqlite_master where name='speech'").fetchone()) else (0, 0)
            report("finished", chapters=total, videos=videos)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", default="", help="Prioritize filenames containing this text")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--retries", type=int, default=2,
                        help="How many times to split a batch the model numbered wrong. Raise it to rerun videos that failed")
    args = parser.parse_args()
    run(DATA, args.first, args.limit, args.retries)
