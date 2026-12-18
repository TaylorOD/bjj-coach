"""Adds public YouTube instructionals to the library, the way OutlierDB points at public videos.

Nothing is downloaded but the captions. Each video's captions are saved as a transcript in the same
format as the rest, under transcripts/YouTube/<channel>/, with the YouTube link as its source.
The app plays them in YouTube's own player at the right second, so the videos stay on YouTube.

    python scripts/fetch_youtube.py                 every channel in channels.txt
    python scripts/fetch_youtube.py --limit 20      a few per channel, to try it

OutlierDB's breakdown videos go first, then the channels take turns, one video each, so a big channel near
the top doesnt hold up the rest. When YouTube blocks it, it waits and tries again, as long as it takes.
It saves as it goes and skips what it already has, so it can be stopped and run again.
Then rebuild the index with build_index.py.
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("BJJ_DATA", HERE.parent / "data"))

# titles that are almost never technique: talk shows, vlogs, match footage
SKIP = re.compile(r"\b(podcast|vlog|reaction|reacts?|highlights?|full match|match footage|interview|unboxing|"
                  r"giveaway|livestream|live stream|trailer|teaser|weigh[- ]?ins?|press conference|#shorts)\b", re.I)
MIN_SECS, MAX_SECS = 90, 3 * 3600


def stamp(t):
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def safe(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    return re.sub(r"\s+", " ", name).strip(" .")[:120] or "untitled"


def channels(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            name, _, url = (p.strip() for p in line.partition("|"))
            out.append((name, url.rstrip("/")))
    return out


def list_videos(url, cache):
    """Every upload on the channel as (id, seconds, title). Cached for a day."""
    if cache.is_file() and time.time() - cache.stat().st_mtime < 86400:
        return json.loads(cache.read_text(encoding="utf-8"))
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--flat-playlist", "--ignore-errors",
                        "--print", "%(id)s\t%(duration)s\t%(title)s", url + "/videos"],
                       capture_output=True, timeout=1800, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    vids = []
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and len(parts[0]) == 11:
            secs = int(float(parts[1])) if parts[1] not in ("NA", "None", "") else 0
            vids.append([parts[0], secs, parts[2]])
    if vids:
        cache.write_text(json.dumps(vids), encoding="utf-8")
    return vids


def breakdowns():
    """The YouTube videos OutlierDB's breakdowns point at, as (folder, id, seconds, title). Seconds arent known."""
    import sqlite3
    path = DATA / "outlierdb" / "examples.sqlite"
    if not path.is_file():
        return []
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute("select who, title, youtube from ex where kind = 'resource' and youtube != '' group by youtube "
                      "order by min(rowid)").fetchall()
    return [(who or "OutlierDB breakdowns", yt, 0, title) for who, title, yt in rows if len(yt) == 11]


def turns(lists):
    """One from each list in turn, so every channel gets pulled, not just the first few."""
    lists = [list(x) for x in lists if x]
    while lists:
        for x in lists:
            yield x.pop(0)
        lists = [x for x in lists if x]


def lines_from(snippets, size=12):
    """Joins caption bits into lines of about `size` seconds, like the Whisper transcripts."""
    out, cur, start, end = [], [], None, 0
    for s in snippets:
        text = re.sub(r"\[(music|applause|laughter)\]", "", s.text, flags=re.I).replace("\n", " ").strip()
        if not text:
            continue
        if start is None:
            start = s.start
        cur.append(text)
        end = s.start + s.duration
        if end - start >= size and re.search(r"[.?!]$", text) or end - start >= size * 2:
            out.append((start, end, " ".join(cur)))
            cur, start = [], None
    if cur:
        out.append((start, end, " ".join(cur)))
    return out


def main():
    from youtube_transcript_api import YouTubeTranscriptApi
    from youtube_transcript_api._errors import (IpBlocked, NoTranscriptFound, RequestBlocked,
                                                TranscriptsDisabled, VideoUnavailable)

    ap = argparse.ArgumentParser()
    ap.add_argument("--channels", default=str(HERE / "channels.txt"))
    ap.add_argument("--limit", type=int, default=0, help="only this many new videos per channel")
    ap.add_argument("--delay", type=float, default=12.0, help="seconds between videos. any faster and youtube blocks it")
    a = ap.parse_args()

    out_root = DATA / "transcripts" / "YouTube"
    state = DATA / "youtube"
    state.mkdir(parents=True, exist_ok=True)
    skipped_path = state / "skipped.json"
    skipped = json.loads(skipped_path.read_text()) if skipped_path.is_file() else {}
    have = {m.group(1) for p in out_root.rglob("*.txt") if (m := re.search(r"\[([\w-]{11})\]\.txt$", p.name))}
    api = YouTubeTranscriptApi()
    total_new = 0

    queue = [[v for v in breakdowns() if v[1] not in have and v[1] not in skipped]]
    print(f"OutlierDB breakdowns: {len(queue[0])} to get", flush=True)
    for name, url in channels(Path(a.channels)):
        vids = list_videos(url, state / (safe(name) + ".json"))
        todo = [(name, *v) for v in vids if v[0] not in have and v[0] not in skipped
                and MIN_SECS <= v[1] <= MAX_SECS and not SKIP.search(v[2])]
        if a.limit:
            todo = todo[:a.limit]
        print(f"{name}: {len(vids)} videos, {len(todo)} to get", flush=True)
        queue.append(todo)
    todo = list(queue[0]) + list(turns(queue[1:]))
    print(f"{len(todo)} to get in all", flush=True)

    for name, vid, secs, title in todo:
        if vid in have or vid in skipped:
            continue
        attempt = 0
        while True:
            try:
                tlist = api.list(vid)
                try:
                    t = tlist.find_manually_created_transcript(["en", "en-US", "en-GB"])
                except NoTranscriptFound:
                    t = tlist.find_generated_transcript(["en", "en-US", "en-GB"])
                snippets = t.fetch().snippets
                break
            except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as e:
                skipped[vid] = type(e).__name__
                snippets = None
                break
            except (RequestBlocked, IpBlocked):
                # youtube lets up after a while. keep waiting, longer each time, never more than an hour
                skipped_path.write_text(json.dumps(skipped))
                attempt += 1
                wait = min(900 * attempt, 3600)
                print(f"  youtube is rate limiting, waiting {wait // 60} min", flush=True)
                time.sleep(wait)
            except Exception as e:  # a hiccup, try again shortly
                print(f"  {vid}: {type(e).__name__}: {str(e)[:120]}", flush=True)
                attempt += 1
                if attempt > 6:
                    snippets = None
                    break
                time.sleep(15)
        time.sleep(a.delay + random.random())
        if not snippets:
            continue
        lines = lines_from(snippets)
        if len(" ".join(l[2] for l in lines).split()) < 80:  # music only, or barely any talking
            skipped[vid] = "too little speech"
            continue
        secs = secs or int(lines[-1][1])
        folder = out_root / safe(name)
        folder.mkdir(parents=True, exist_ok=True)
        head = [f"# source: https://www.youtube.com/watch?v={vid}", f"# length: {stamp(secs)}",
                f"# model: youtube {'auto' if t.is_generated else 'manual'} captions", f"# title: {title}", ""]
        body = [f"[{stamp(s)} to {stamp(e)}] {text}" for s, e, text in lines]
        (folder / f"{safe(title)} [{vid}].txt").write_text("\n".join(head + body) + "\n", encoding="utf-8")
        have.add(vid)
        total_new += 1
        print(f"  got {name}: {title[:70]}", flush=True)
        if total_new % 25 == 0:
            skipped_path.write_text(json.dumps(skipped))
    skipped_path.write_text(json.dumps(skipped))
    print(f"done. {total_new} new, {len(have)} public videos in all", flush=True)


if __name__ == "__main__":
    main()
