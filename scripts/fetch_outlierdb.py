"""Save what OutlierDB shows a signed out visitor for every page in its sitemap.

Each page carries its title, description and YouTube link in the page head, so
this reads those and nothing else. It goes one page at a time with a pause
between them, and skips pages it already has, so it can be stopped and started.

    python scripts/fetch_outlierdb.py --delay 1
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

SITE = "https://outlierdb.com"
DATA = Path(os.environ.get("BJJ_DATA", Path(__file__).resolve().parents[2] / "bjj-transcripts")) / "outlierdb"
AGENT = "Mozilla/5.0 (personal bjj study tool, one page a second)"
# resources teach, matches link sequences to their video, sequences are the moments
ORDER = ["resources", "matches", "sequences"]


def get(url, tries=6):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # back off on rate limits and hiccups
            wait = 30 * 2 ** n
            print(f"  {e} on {url}, waiting {wait}s", flush=True)
            time.sleep(wait)
    return None


def urls(kinds=ORDER, limit=0):
    index = get(f"{SITE}/sitemap.xml") or ""
    maps = re.findall(r"<loc>([^<]+)</loc>", index)
    found = {k: [] for k in ORDER}
    for m in maps:
        kind = next((k for k in ORDER if f"/{k}-" in m), None)
        if kind:
            found[kind] += [html.unescape(u) for u in re.findall(r"<loc>([^<]+)</loc>", get(m) or "")]
            time.sleep(1)
    return [u for k in kinds for u in (found[k][:limit] if limit else found[k])]


def meta(page, attr, name):
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', page)
    return html.unescape(m.group(1)) if m else ""


def parse(url, page):
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S)
    yt = re.search(r"(?:embed/|vi/)([\w-]{11})", meta(page, "property", "og:video") + meta(page, "property", "og:image"))
    start = re.search(r"start=(\d+)", meta(page, "property", "og:video"))
    return {
        "url": url,
        "kind": "match" if "/matches/" in url else ("resource" if "type=resource" in url else "sequence"),
        "id": re.search(r"/(?:sequences|matches)/(\w+)", url).group(1),
        "title": html.unescape(title.group(1)).removesuffix(" | OutlierDB").strip() if title else "",
        "description": meta(page, "name", "description"),
        "youtube": yt.group(1) if yt else "",
        "start": int(start.group(1)) if start else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--limit", type=int, default=0, help="stop after this many of each kind")
    ap.add_argument("--kinds", default=",".join(ORDER), help="which sitemaps, like matches,sequences")
    a = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    out = DATA / "pages.jsonl"
    have = set()
    if out.exists():
        have = {json.loads(l)["url"] for l in out.open(encoding="utf-8") if l.strip()}
    todo = [u for u in urls(a.kinds.split(","), a.limit) if u not in have]
    print(f"{len(have)} saved, {len(todo)} to go", flush=True)
    with out.open("a", encoding="utf-8") as f:
        for i, u in enumerate(todo, 1):
            page = get(u)
            if page:
                f.write(json.dumps(parse(u, page), ensure_ascii=False) + "\n")
                f.flush()
            if i % 200 == 0:
                print(f"  {i}/{len(todo)}, about {round((len(todo) - i) * (a.delay + 0.3) / 3600, 1)} h left", flush=True)
            time.sleep(a.delay)
    print("done.", flush=True)


if __name__ == "__main__":
    sys.exit(main())
