"""The BJJ Coach API and page."""
import asyncio
import datetime
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import secrets
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .agent import Coach
from .auth import Limiter, Tokens, check_password
from .terms import terms
from .index import SOURCE, split_source, Index
from .browse import added, browse, whats_new
from .chapters import Tags
from .examples import Examples
from .evidence import Evidence
from .daily import SNOOZE_DAYS, daily
from .plans import make_plan
from .store import Store
from .moments import MATCH_FIELDS, POSITIONS, Moments, parse_youtube
from .like import like_clip, like_example
from .pair import in_competition, teach_me
from .voice import ITEM, Voice
from .together import Together

state = {}


@asynccontextmanager
async def lifespan(app):
    if not config.PASSWORD_HASH and not config.NO_LOGIN:
        raise RuntimeError("Set BJJ_PASSWORD_HASH (python -m app.auth makes one), or BJJ_NO_LOGIN=1 on your own PC")
    if "tokens" not in state:
        if not config.SECRET:
            print("BJJ_SECRET isnt set, so logins wont survive a restart")
        state["tokens"] = Tokens(config.SECRET.encode() or secrets.token_bytes(32))
    state.setdefault("limiter", Limiter())
    (config.STATE_DIR / "thumbs").mkdir(parents=True, exist_ok=True)
    state.setdefault("store", Store(config.STATE_DIR))
    state.setdefault("moments", Moments(state["store"].db, state["store"].lock))
    state.setdefault("voice", Voice(state["store"].db, config.STATE_DIR, state["store"].lock))
    state.setdefault("tags", Tags(config.DATA_DIR, index))
    warm = None
    if "index" not in state:  # tests put a fake one in first
        state["index"] = Index(config.DATA_DIR)
        if shutil.which("ffmpeg"):
            warm = asyncio.create_task(warm_thumbs())
    state.setdefault("examples", Examples(config.DATA_DIR))
    state.setdefault("together", Together(state["examples"]))
    if "coach" not in state:
        from openai import OpenAI
        client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=120)
        state["coach"] = Coach(state["index"], client, config.LLM_MODEL, config.LLM_EXTRA,
                               evidence=Evidence(config.DATA_DIR, state["index"], state["examples"]))
    yield
    if warm:
        warm.cancel()


app = FastAPI(title="BJJ Coach", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def fresh_page(request, call_next):
    """The page itself is checked with the server every load, so phones dont keep showing an old version
    after an update. Unchanged files just come back as a quick 304."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


def index() -> Index:
    return state["index"]


def address(request: Request) -> str:
    if config.TRUST_PROXY and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


def logged_in(request: Request):
    """Every API route but login needs a token, in the Authorization header or as ?t= for video."""
    if config.NO_LOGIN:
        return
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.query_params.get("t", "")
    if not state["tokens"].valid(token):
        raise HTTPException(401, "log in first")


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@app.post("/api/login")
def login(body: Login, request: Request):
    addr, limiter = address(request), state["limiter"]
    if limiter.blocked(addr):
        raise HTTPException(429, "too many wrong passwords, try again later")
    if config.NO_LOGIN or check_password(body.password, config.PASSWORD_HASH):
        return {"token": state["tokens"].make()}
    limiter.miss(addr)
    raise HTTPException(401, "wrong password")


@app.get("/api/info", dependencies=[Depends(logged_in)])
def info():
    i = index()
    return {"videos": i.info["videos"], "windows": i.info["windows"], "built": i.info["built"],
            "model": state["coach"].model}


@app.get("/api/search", dependencies=[Depends(logged_in)])
def search(q: str = Query(..., min_length=1, max_length=300), only: str = Query("", max_length=100),
           source: str = Query("", pattern=SOURCE),
           n: int = Query(30, ge=1, le=60)):
    return index().search(q, only, n, source)


@app.get("/api/context/{clip_id}", dependencies=[Depends(logged_in)])
def context(clip_id: int):
    try:
        return index().context(clip_id)
    except KeyError:
        raise HTTPException(404, "no clip with that id")


# browsers play these straight from the file. anything else gets repackaged as mp4 on the way out
DIRECT = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm"}


def video_path(video_id: int):
    rel = index().videos.get(video_id, [None])[0]
    if rel is None:
        raise HTTPException(404, "no video with that id")
    root = config.VIDEO_ROOT.resolve()
    path = (root / rel).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "cant find that video, is the library mounted?")
    return path


@app.get("/api/video/{video_id}", dependencies=[Depends(logged_in)])
def video(video_id: int, start: float = Query(0, ge=0, le=36000)):
    """The video file, with range requests so the player can jump around.
    Others like mkv are repackaged by ffmpeg without re-encoding, starting at `start`."""
    path = video_path(video_id)
    kind = DIRECT.get(path.suffix.lower())
    if kind:
        return FileResponse(path, media_type=kind, headers={"Cache-Control": "private, max-age=3600"})
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(415, "this video needs ffmpeg to play in a browser")
    proc = subprocess.Popen(
        [ffmpeg, "-v", "error", "-ss", str(start), "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
         "-c", "copy", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    async def chunks():
        # async so that when the player closes, the cancel lands here and ffmpeg gets stopped
        try:
            while data := await asyncio.to_thread(proc.stdout.read, 256 * 1024):
                yield data
        finally:
            proc.kill()

    return StreamingResponse(chunks(), media_type="video/mp4", headers={"X-Starts-At": str(start)})


# a few ffmpegs at once at most, so a page of thumbnails cant swamp the NAS
THUMB_SLOTS = asyncio.Semaphore(3)


def thumb_file(video_id: int, at: int):
    at -= at % 10  # nearby clips share a picture
    return at, config.STATE_DIR / "thumbs" / f"{video_id}_{at}.jpg"


def make_thumb(path, at, out):
    """One plain frame at that moment. A plain seek is a few times faster than picking the best of 30 frames,
    and a video that wont seek gives up after 10 seconds instead of holding a slot."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(415, "thumbnails need ffmpeg")
    tmp = out.with_suffix(".part.jpg")
    cmd = [ffmpeg, "-v", "error", "-y", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-an", "-sn",
           "-vf", "scale=320:-2", "-q:v", "6", str(tmp)]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except subprocess.TimeoutExpired:
        pass
    if not tmp.is_file() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(out)
    return True


@app.get("/api/thumb/{video_id}", dependencies=[Depends(logged_in)])
async def thumb(video_id: int, at: int = Query(0, ge=0, le=36000)):
    """One frame of a video as a small jpg, made by ffmpeg the first time and kept after that."""
    path = video_path(video_id)
    at, out = thumb_file(video_id, at)
    if not out.is_file():
        async with THUMB_SLOTS:
            if not out.is_file() and not await asyncio.to_thread(make_thumb, path, at, out):
                raise HTTPException(404, "couldnt get a frame from that video")
    return FileResponse(out, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=604800"})


def home_clips(day):
    """The clips the main page shows on a day: the shelves change every day, What's new doesnt."""
    shelves = browse(state["tags"], index(), today=day)["shelves"]
    clips = [c for s in shelves for c in s["clips"]]
    if "added" not in state:
        state["added"] = added(index(), config.VIDEO_ROOT, config.DATA_DIR)
    clips += whats_new(state["tags"], index(), state["added"])
    return clips


async def warm_thumbs():
    """Makes the main page thumbnails ahead of time, today's and tomorrow's, one at a time so someone
    actually using the coach always gets a slot. Each day's shelves are new clips, so without this
    the first visit of the day waited on ffmpeg for every picture."""
    done = set()
    while True:
        today = datetime.date.today()
        for day in (today, today + datetime.timedelta(days=1)):
            if day in done:
                continue
            try:
                clips = await asyncio.to_thread(home_clips, day)
            except Exception:
                break  # the index is still loading, try again next round
            for c in clips:
                if c.get("youtube"):
                    continue
                at, out = thumb_file(c["video_id"], round(c["start"] + 20))  # same moment the page asks for
                if out.is_file():
                    continue
                try:
                    path = video_path(c["video_id"])
                except HTTPException:
                    continue
                async with THUMB_SLOTS:
                    await asyncio.to_thread(make_thumb, path, at, out)
            done.add(day)
        done = {d for d in done if d >= today}
        await asyncio.sleep(600)


@app.get("/api/browse", dependencies=[Depends(logged_in)])
def browse_clips(position: str = Query("", max_length=40), kind: str = Query("", max_length=40),
                 only: str = Query("", max_length=100), source: str = Query("", pattern=SOURCE)):
    """Shelves of the best clips by position, or one list when a position or kind is picked."""
    return browse(state["tags"], index(), position, kind, only, source=source)


@app.get("/api/new", dependencies=[Depends(logged_in)])
def new_clips():
    """The best clip from each of the newest courses and YouTube videos."""
    if "added" not in state:  # file times only change when the library does, so look once
        state["added"] = added(index(), config.VIDEO_ROOT, config.DATA_DIR)
    return whats_new(state["tags"], index(), state["added"])


@app.get("/api/daily", dependencies=[Depends(logged_in)])
def daily_clip():
    """Today's clip to study, or null until the clips are tagged."""
    return daily(state["tags"], state["store"], index(), moment=moment_hit)



def match_filters(athlete: str = Query("", max_length=80), event: str = Query("", max_length=80),
                  year: str = Query("", max_length=4), gi: str = Query("", max_length=10),
                  weight: str = Query("", max_length=40), belt: str = Query("", max_length=20)):
    """Who, where, when, gi, weight and belt for the match clips. These narrow things down, theyre not tags."""
    return {"athlete": athlete, "event": event, "year": year, "gi": gi, "weight": weight, "belt": belt}


@app.get("/api/match-filters", dependencies=[Depends(logged_in)])
def match_filter_choices():
    return state["examples"].facets()


@app.get("/api/examples", dependencies=[Depends(logged_in)])
def examples(q: str = Query(..., min_length=1, max_length=300), n: int = Query(6, ge=1, le=20),
             source: str = Query("", pattern=SOURCE), f: dict = Depends(match_filters)):
    """Times the move in the question happened in a real match, plus short breakdowns of it.
    None of these are in my library, so asking for only mine gets none."""
    where, what = split_source(source)
    if where == "mine":
        return []
    hits = state["examples"].find(q, n, kind={"match": "sequence", "lesson": "resource"}.get(what, ""), filters=f)
    for h in hits:
        # a breakdown of a course I own plays from my copy, at the same moment
        if own := h.pop("owned", None):
            try:
                h["mine"] = index().locate(own["rel"], own["start"])
            except KeyError:
                pass
    return hits


@app.get("/api/matches/{match_id}", dependencies=[Depends(logged_in)])
def match_page(match_id: str):
    """One match, with its clips in order."""
    m = state["examples"].match_page(match_id)
    if not m:
        raise HTTPException(404, "no match with that id")
    return m


@app.get("/api/people/find", dependencies=[Depends(logged_in)])
def find_people(q: str = Query(..., min_length=1, max_length=100)):
    """Athletes and events by name, close spellings too."""
    return state["examples"].find_people(q)


@app.get("/api/athletes/{name}", dependencies=[Depends(logged_in)])
def athlete(name: str):
    a = state["examples"].athlete(name)
    if not a:
        raise HTTPException(404, "no matches with that athlete")
    return a


@app.get("/api/events/{name}", dependencies=[Depends(logged_in)])
def event(name: str):
    e = state["examples"].event(name)
    if not e:
        raise HTTPException(404, "no matches at that event")
    return e


@app.get("/api/like/{clip_id}", dependencies=[Depends(logged_in)])
def more_like(clip_id: str, source: str = Query("", pattern=SOURCE)):
    """More like one clip: same move and position, someone else first, each exchange once.
    An id starting with x is an OutlierDB example."""
    try:
        if clip_id.startswith("x"):
            return like_example(state["examples"], clip_id[1:])
        if not clip_id.isdigit():
            raise KeyError(clip_id)
        return like_clip(index(), state["tags"], int(clip_id), source)
    except KeyError:
        raise HTTPException(404, "no clip with that id")


@app.get("/api/pair/{clip_id}", dependencies=[Depends(logged_in)])
def pair(clip_id: str, source: str = Query("", pattern=SOURCE)):
    """The other side of a clip. A lesson gets the same move in competition, a match moment (x id) gets
    lessons that teach it. Says so when there's nothing on the other side."""
    evidence = getattr(state.get("coach"), "evidence", None)
    try:
        if clip_id.startswith("x"):
            return teach_me(index(), state["tags"], evidence, state["examples"], clip_id[1:], source)
        if not clip_id.isdigit():
            raise KeyError(clip_id)
        return in_competition(index(), state["tags"], evidence, int(clip_id))
    except KeyError:
        raise HTTPException(404, "no clip with that id")


@app.get("/api/names", dependencies=[Depends(logged_in)])
def names(q: str = Query(..., min_length=1, max_length=300)):
    """Every name of the moves in a question, so the page can highlight american lock when you typed keylock."""
    return terms().names(terms().fix(q))


@app.get("/api/people", dependencies=[Depends(logged_in)])
def people():
    """Instructors and how many videos each has, most first."""
    out = [{"name": n, "videos": len(index().videos_matching(n))} for n in index().people[0]]
    return sorted(out, key=lambda p: (-p["videos"], p["name"]))


@app.get("/api/compare", dependencies=[Depends(logged_in)])
def compare(topic: str = Query(..., min_length=1, max_length=300),
            a: str = Query(..., min_length=1, max_length=100), b: str = Query(..., min_length=1, max_length=100),
            source: str = Query("", pattern=SOURCE)):
    """The best clips on one topic from each of two instructors, to watch side by side."""
    return {name: index().search(topic, name, n=6, source=source) for name in (a, b)}


class Save(BaseModel):
    clip_id: int
    note: str = Field(default="", max_length=2000)


@app.get("/api/saved", dependencies=[Depends(logged_in)])
def saved():
    """Saved clips, newest first, each with its note."""
    out, where, voices = [], state["store"].folders_of(), set(state["voice"].items())
    for clip, note, at, rel, start in state["store"].saved():
        hit = refind(clip, rel, start)
        if not hit:
            continue
        if hit["id"] != clip or rel is None:
            state["store"].moved(clip, hit["id"], hit["rel"], hit["start"])
        tag = state["tags"].get([hit["id"]]).get(hit["id"])
        out.append({**hit, "title": tag[2] if tag else "", "position": tag[0] if tag else "", "kind": tag[1] if tag else "",
                    "note": note, "saved_at": at, "folders": where.get(f"c{hit['id']}", []),
                    "voice": f"c{hit['id']}" in voices})
    return out


def refind(clip, rel, start):
    """A clip by its window id, or by its video and time if the index was rebuilt and the ids moved."""
    try:
        hit = index().clip(clip)
        if rel is None or (hit["rel"] == rel and abs(hit["start"] - start) < 1):
            return hit
    except KeyError:
        if rel is None:
            return None
    try:
        return index().locate(rel, start)
    except KeyError:
        return None


@app.post("/api/saved", dependencies=[Depends(logged_in)])
def save(body: Save):
    try:
        hit = index().clip(body.clip_id)
    except KeyError:
        raise HTTPException(404, "no clip with that id")
    state["store"].save(body.clip_id, body.note.strip(), hit["rel"], hit["start"])
    return {"ok": True}


@app.post("/api/saved/{clip_id}/delete", dependencies=[Depends(logged_in)])
def unsave(clip_id: int):
    state["store"].unsave(clip_id)
    state["voice"].delete(f"c{clip_id}")
    return {"ok": True}


class LinkIn(BaseModel):
    url: str = Field(min_length=1, max_length=500)


def youtube_title(vid):
    """The video's title from YouTube's oEmbed, or empty if YouTube cant be reached."""
    url = "https://www.youtube.com/oembed?" + urllib.parse.urlencode(
        {"url": "https://www.youtube.com/watch?v=" + vid, "format": "json"})
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return json.loads(r.read().decode())["title"][:300]
    except Exception:
        return ""


def youtube_check(vid):
    """ok if the video still plays, gone if YouTube says it was removed or made private, blank if we cant tell."""
    url = "https://www.youtube.com/oembed?" + urllib.parse.urlencode(
        {"url": "https://www.youtube.com/watch?v=" + vid, "format": "json"})
    try:
        with urllib.request.urlopen(url, timeout=5):
            return "ok"
    except urllib.error.HTTPError as e:
        return "gone" if e.code in (400, 401, 403, 404) else ""  # 400 is an id YouTube doesnt know
    except Exception:
        return ""


def readable(path):
    try:
        with open(path, "rb"):
            return True
    except PermissionError:
        return False
    except OSError:
        return True  # gone or flaky is a different problem, lost_saved covers the files that went away


def unreadable_videos():
    """Videos the coach can see but isnt allowed to open, by course. A course copied in by another app can
    come without read access for the apps user, so it wont play and has no pictures."""
    root = config.VIDEO_ROOT
    if not (root.is_dir() and any(root.iterdir())):
        return []
    courses = {}
    for rel, *_rest in index().videos.values():
        path = root / rel
        if rel.startswith("YouTube/") or not path.is_file() or readable(path):
            continue
        course = rel.split("/", 1)[0]
        courses.setdefault(course, []).append(Path(rel).stem)
    return [{"course": c, "videos": len(v), "examples": sorted(v)[:3]} for c, v in sorted(courses.items())]


def lost_saved():
    """Saved clips we cant find anymore, with their notes, so nothing I wrote disappears quietly."""
    out = []
    root = config.VIDEO_ROOT
    mounted = root.is_dir() and any(root.iterdir())
    known = {v[0] for v in index().videos.values()}
    for clip, note, at, rel, start in state["store"].saved():
        hit = refind(clip, rel, start)
        if hit and not (mounted and not (root / hit["rel"]).is_file()):
            continue
        rel = hit["rel"] if hit else rel
        why = ("the video file is gone from the library" if hit or (rel and rel not in known)
               else "the spot moved and we cant find it")
        out.append({"clip": clip, "note": note, "saved_at": at, "video": Path(rel).stem if rel else "",
                    "start": start, "why": why})
    return out


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class ItemIn(BaseModel):
    item: str = Field(pattern=r"^(c\d{1,9}|m[0-9a-f]{10})$")


@app.get("/api/folders", dependencies=[Depends(logged_in)])
def folders():
    return state["store"].folders()


@app.post("/api/folders", dependencies=[Depends(logged_in)])
def add_folder(body: FolderIn):
    try:
        fid = state["store"].add_folder(body.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": fid}


@app.get("/api/folders/{folder_id}", dependencies=[Depends(logged_in)])
def folder(folder_id: int):
    """A folder with its clips in order, each with its note."""
    try:
        f = state["store"].folder(folder_id)
    except KeyError:
        raise HTTPException(404, "no folder with that id")
    by_id = {f"c{c['id']}": {**c, "item": f"c{c['id']}"} for c in saved()}
    items = []
    for it in f["items"]:
        if it in by_id:
            items.append(by_id[it])
        elif it.startswith("m") and (m := moment_hit(it)):
            items.append(m)
        elif it.startswith("x") and (x := match_hit(it)):
            items.append(x)
    return {"id": f["id"], "name": f["name"], "items": items, "last": f["last"]}


def match_hit(xid):
    """A match clip or breakdown in a folder. A breakdown of a course I own plays from my copy. None if its gone."""
    h = state["examples"].one(xid[1:])
    if not h:
        return None
    if (own := h.pop("owned", None)) and not h["youtube"]:
        try:
            mine = index().locate(own["rel"], own["start"])
            return {**mine, "item": xid, "title": h["video"], "example": True}
        except KeyError:
            pass
    return {**h, "item": xid}


def moment_hit(mid):
    """One of my moments shaped like a clip, so it can play, sit in a folder or the log. None if its gone."""
    try:
        m = state["moments"].moment(mid)
        src = state["moments"].source(m["source"])
    except KeyError:
        return None
    return {"item": mid, "mine": True, "youtube": src["key"], "start": m["start"], "end": m["end"],
            "course": "Your moments", "video": src["title"] or " vs ".join(
                x for x in (src.get("player1"), src.get("player2")) if x) or "YouTube link", "text": m["note"],
            "note": m["note"], "tags": m["tags"]}


LOG_STATUS = ("watched", "tried", "revisit")


class LogIn(ItemIn):
    status: str = Field(pattern="^(watched|tried|revisit)$")
    failed: str = Field(default="", max_length=1000)


@app.post("/api/log", dependencies=[Depends(logged_in)])
def add_log(body: LogIn):
    """Marks a clip or one of my moments watched, tried in training or to revisit, with what failed."""
    rel = start = None
    if body.item.startswith("c"):
        try:
            hit = index().clip(int(body.item[1:]))
        except KeyError:
            raise HTTPException(404, "no clip with that id")
        rel, start = hit["rel"], hit["start"]
    elif not moment_hit(body.item):
        raise HTTPException(404, "no moment with that id")
    entry = state["store"].log(body.item, body.status, " ".join(body.failed.split()), rel, start)
    return {"id": entry}


def log_entries(days=60):
    """The log newest first, each with the clip it's about. Entries whose clip is gone are left out."""
    out, found = [], {}
    for e in state["store"].logged(time.time() - days * 86400):
        it = e["item"]
        if it not in found:
            if it.startswith("c"):
                hit = refind(int(it[1:]), e["rel"], e["start"])
                if hit and f"c{hit['id']}" != it:
                    state["store"].relog(it, f"c{hit['id']}")
                found[it] = {**hit, "item": f"c{hit['id']}"} if hit else None
            else:
                found[it] = moment_hit(it)
        if found[it]:
            out.append({"id": e["id"], "status": e["status"], "failed": e["failed"], "at": e["at"], "clip": found[it]})
    ids = [e["clip"]["id"] for e in out if not e["clip"].get("mine")]
    tags = state["tags"].get(ids) if ids else {}
    for e in out:
        tag = None if e["clip"].get("mine") else tags.get(e["clip"]["id"])
        if tag and tag[2]:
            e["clip"]["title"] = tag[2]
    return out


@app.get("/api/log", dependencies=[Depends(logged_in)])
def get_log(days: int = Query(60, ge=1, le=3650)):
    return log_entries(days)


@app.post("/api/log/{entry}/delete", dependencies=[Depends(logged_in)])
def delete_log(entry: int):
    state["store"].unlog(entry)
    return {"ok": True}


@app.get("/api/together", dependencies=[Depends(logged_in)])
def together(move: str = Query("", max_length=100), f: dict = Depends(match_filters)):
    """What shows up with a technique in the match clips, counted by clips and by matches. No win rates."""
    t = state["together"]
    allowed = state["examples"].allowed(f)
    if not move.strip():
        return {"top": t.top(allowed=allowed)}
    name = t.name(move)
    if not name:
        return {"missing": f"{move.strip()} doesnt show up in the match clips"}
    s = t.summary(name, allowed=allowed)
    if allowed is not None and not s["clips"]:
        return {"missing": f"{cap_first(name)} doesnt show up in the match clips with those filters"}
    s["taught"], s["lessons"] = taught(name)
    return s


def taught(move):
    """Chapters of my instructionals tagged with the move, ready to play, and how many there are in all."""
    from .taught import Taught
    total, found = Taught(config.DATA_DIR).chapters(move)
    out = []
    for c in found:
        try:
            hit = index().locate(c["rel"], c["start"])
        except KeyError:
            continue  # a video thats not in the index yet
        out.append({**hit, "start": c["start"], "end": c["end"], "title": c["title"], "phrase": c["phrase"]})
    return out, total


def cap_first(s):
    return s[:1].upper() + s[1:]


@app.get("/api/together/clips", dependencies=[Depends(logged_in)])
def together_clips(a: str = Query(..., max_length=100), b: str = Query(..., max_length=100),
                   by: str = Query("clips", pattern="^(clips|matches)$"), f: dict = Depends(match_filters)):
    t = state["together"]
    x, y = t.name(a), t.name(b)
    if not x or not y:
        raise HTTPException(404, "one of those moves isnt in the match clips")
    items, total = t.clips(x, y, by, allowed=state["examples"].allowed(f))
    return {"items": items, "total": total}


@app.get("/api/review", dependencies=[Depends(logged_in)])
def review(week: int = Query(0, ge=0, le=520)):
    """A week of practice: what I studied, tried, and still need to work on. week=0 is the last 7 days."""
    import datetime
    from .daily import struggles
    today = datetime.date.today()
    end_day = today - datetime.timedelta(days=7 * week)
    start_day = end_day - datetime.timedelta(days=6)
    start = datetime.datetime.combine(start_day, datetime.time()).timestamp()
    end = datetime.datetime.combine(end_day + datetime.timedelta(days=1), datetime.time()).timestamp()
    entries = [e for e in log_entries(days=(today - start_day).days + 1) if start <= e["at"] < end]

    positions = {}
    for e in entries:
        pos = None if e["clip"].get("mine") else (state["tags"].get([e["clip"]["id"]]).get(e["clip"]["id"]) or [None])[0]
        if pos and pos != "other":
            positions[pos] = positions.get(pos, 0) + 1
    hard = struggles(state["store"], end, end - 30 * 86400)
    latest = {}
    for e in entries:  # newest first, so the first one per clip is where it stands
        latest.setdefault(e["clip"]["item"], e)
    still = [e for e in latest.values() if e["clip"]["item"] in hard or e["status"] == "revisit" or e["failed"]]
    went_well = [e for e in latest.values() if e["status"] == "tried" and not e["failed"]]
    saved_n = sum(1 for _, _, at, *_ in state["store"].saved() if start <= at < end)
    return {"from": str(start_day), "to": str(end_day), "week": week,
            "days": len({datetime.date.fromtimestamp(e["at"]) for e in entries}),
            "counts": {s: sum(1 for e in entries if e["status"] == s) for s in LOG_STATUS},
            "saved": saved_n,
            "positions": sorted(([p, n] for p, n in positions.items()), key=lambda x: -x[1]),
            "still": still, "went_well": went_well,
            "any_before": any(e["at"] < start for e in state["store"].logged(0))}


@app.post("/api/daily/snooze", dependencies=[Depends(logged_in)])
def snooze_daily(body: ItemIn):
    """Keeps a clip out of Today's clip for a week, and picks another for today."""
    state["store"].snooze(body.item, time.time() + SNOOZE_DAYS * 86400)
    return daily(state["tags"], state["store"], index(), moment=moment_hit)


class FolderItem(BaseModel):
    """Folders also hold match clips and breakdowns from OutlierDB, so a lesson and a match can sit together."""
    item: str = Field(pattern=r"^(c\d{1,9}|m[0-9a-f]{10}|x[0-9A-Za-z]{1,40})$")


class MoveIn(FolderItem):
    to: int = Field(ge=0, le=10000)


@app.post("/api/folders/{folder_id}/move", dependencies=[Depends(logged_in)])
def move_item(folder_id: int, body: MoveIn):
    try:
        state["store"].move(folder_id, body.item, body.to)
    except KeyError:
        raise HTTPException(404, "thats not in this folder")
    return {"ok": True}


@app.post("/api/folders/{folder_id}/played", dependencies=[Depends(logged_in)])
def played_item(folder_id: int, body: FolderItem):
    """Where I am in the folder, so it picks up there on the phone or the laptop."""
    state["store"].played(folder_id, body.item)
    return {"ok": True}


@app.post("/api/folders/{folder_id}/delete", dependencies=[Depends(logged_in)])
def delete_folder(folder_id: int):
    state["store"].delete_folder(folder_id)
    return {"ok": True}


@app.post("/api/folders/{folder_id}/items", dependencies=[Depends(logged_in)])
def file_item(folder_id: int, body: FolderItem):
    try:
        state["store"].file(folder_id, body.item)
    except KeyError:
        raise HTTPException(404, "no folder with that id")
    return {"ok": True}


@app.post("/api/folders/{folder_id}/items/delete", dependencies=[Depends(logged_in)])
def unfile_item(folder_id: int, body: FolderItem):
    state["store"].unfile(folder_id, body.item)
    return {"ok": True}


@app.get("/api/fixes", dependencies=[Depends(logged_in)])
def fixes():
    srcs = state["moments"].sources()
    yt = [s for s in srcs if s["kind"] == "youtube"]
    return {"gone": [s for s in yt if s["status"] == "gone"], "lost": lost_saved(), "unreadable": unreadable_videos(),
            "links": len(yt), "unchecked": sum(1 for s in yt if not s["checked_at"]),
            "checked_at": max((s["checked_at"] for s in yt), default=0)}


@app.post("/api/fixes/check", dependencies=[Depends(logged_in)])
def check_links():
    """Asks YouTube about each of my links. A video that went away keeps its moments and notes."""
    for s in state["moments"].sources():
        if s["kind"] == "youtube":
            got = youtube_check(s["key"])
            if got:
                state["moments"].set_status(s["id"], got)
    return fixes()


@app.post("/api/sources/{source_id}/relink", dependencies=[Depends(logged_in)])
def relink(source_id: int, body: LinkIn):
    """A new link for a video that went away. Every moment in it moves over, notes and all."""
    got = parse_youtube(body.url)
    if not got:
        raise HTTPException(400, "that doesnt look like a YouTube link")
    try:
        src = state["moments"].relink(source_id, "youtube", got[0], youtube_title(got[0]))
    except KeyError:
        raise HTTPException(404, "no source with that id")
    return src


@app.post("/api/sources", dependencies=[Depends(logged_in)])
def add_link(body: LinkIn):
    """A pasted YouTube link becomes a source I can mark moments in. Pasting the same video again finds it."""
    got = parse_youtube(body.url)
    if not got:
        raise HTTPException(400, "that doesnt look like a YouTube link")
    vid, start = got
    moments = state["moments"]
    known = next((s for s in moments.sources() if s["kind"] == "youtube" and s["key"] == vid), None)
    src = known or moments.add_source("youtube", vid, youtube_title(vid))
    if not known:
        # a match OutlierDB knows fills in its details. an event video with several matches stays blank
        games = state["examples"].on_youtube(vid)
        if len(games) == 1:
            src = moments.set_match(src["id"], **{k: games[0][k] for k in MATCH_FIELDS})
    return {**src, "start": start}


@app.get("/api/sources", dependencies=[Depends(logged_in)])
def sources():
    return state["moments"].sources()


@app.get("/api/sources/{source_id}", dependencies=[Depends(logged_in)])
def source(source_id: int):
    """One of my videos with its moments, in order."""
    try:
        src = state["moments"].source(source_id)
    except KeyError:
        raise HTTPException(404, "no video with that id")
    games = state["examples"].on_youtube(src["key"]) if src["kind"] == "youtube" else []
    return {**src, "moments": state["moments"].in_source(source_id), "matches": games, "positions": POSITIONS}


class MatchIn(BaseModel):
    player1: str | None = Field(default=None, max_length=200)
    player2: str | None = Field(default=None, max_length=200)
    event: str | None = Field(default=None, max_length=200)
    date: str | None = Field(default=None, max_length=20)
    sport: str | None = Field(default=None, max_length=50)
    gi: str | None = Field(default=None, pattern="^(|gi|no gi)$")
    result: str | None = Field(default=None, max_length=200)


@app.post("/api/sources/{source_id}/match", dependencies=[Depends(logged_in)])
def set_match(source_id: int, body: MatchIn):
    try:
        return state["moments"].set_match(source_id, **body.model_dump())
    except KeyError:
        raise HTTPException(404, "no video with that id")


class MomentDetail(BaseModel):
    """Where it starts and ends, the moves (more than one is fine), how they react, and attempt or finish."""
    from_pos: str | None = Field(default=None, max_length=40)
    moves: list[str] | None = Field(default=None, max_length=6)
    reaction: str | None = Field(default=None, max_length=80)
    to_pos: str | None = Field(default=None, max_length=40)
    result: str | None = Field(default=None, pattern="^(|attempt|finish)$")


class MomentIn(MomentDetail):
    start: float = Field(ge=0, le=36000)
    end: float = Field(ge=0, le=36000)
    note: str = Field(default="", max_length=2000)
    tags: str = Field(default="", max_length=500)


class MomentEdit(MomentDetail):
    start: float | None = Field(default=None, ge=0, le=36000)
    end: float | None = Field(default=None, ge=0, le=36000)
    note: str | None = Field(default=None, max_length=2000)
    tags: str | None = Field(default=None, max_length=500)


@app.post("/api/sources/{source_id}/moments", dependencies=[Depends(logged_in)])
def add_moment(source_id: int, body: MomentIn):
    try:
        detail = body.model_dump(include=set(MomentDetail.model_fields))
        return state["moments"].add(source_id, body.start, body.end, body.note, body.tags, **detail)
    except KeyError:
        raise HTTPException(404, "no video with that id")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/moments", dependencies=[Depends(logged_in)])
def find_moments(q: str = Query(..., min_length=1, max_length=300)):
    """My own moments that match a search, by their notes and tags."""
    return state["moments"].search(q)


@app.post("/api/moments/{moment_id}", dependencies=[Depends(logged_in)])
def edit_moment(moment_id: str, body: MomentEdit):
    try:
        return state["moments"].update(moment_id, **body.model_dump())
    except KeyError:
        raise HTTPException(404, "no moment with that id")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/moments/{moment_id}/delete", dependencies=[Depends(logged_in)])
def delete_moment(moment_id: str):
    state["moments"].delete(moment_id)
    state["store"].unfile_everywhere(moment_id)
    if ITEM.match(moment_id):
        state["voice"].delete(moment_id)
    return {"ok": True}


def voice_item(item):
    if not ITEM.match(item):
        raise HTTPException(404, "no note like that")
    return item


@app.get("/api/voice", dependencies=[Depends(logged_in)])
def voice_notes():
    """Which notes have a recording, and where Write it out would send one, so the page can say so before asking."""
    return {"items": state["voice"].items(), "to": urllib.parse.urlsplit(config.LLM_BASE_URL).hostname or "the model service"}


@app.post("/api/voice/{item}", dependencies=[Depends(logged_in)])
async def add_voice(item: str, request: Request):
    voice_item(item)
    data = await request.body()
    try:
        state["voice"].save(item, data, request.headers.get("content-type", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/api/voice/{item}", dependencies=[Depends(logged_in)])
def get_voice(item: str):
    got = state["voice"].get(voice_item(item))
    if not got:
        raise HTTPException(404, "no recording on that note")
    return FileResponse(got[0], media_type=got[1], headers={"Cache-Control": "private, no-store"})


@app.post("/api/voice/{item}/delete", dependencies=[Depends(logged_in)])
def delete_voice(item: str):
    state["voice"].delete(voice_item(item))
    return {"ok": True}


class SendIn(BaseModel):
    send: bool = False


@app.post("/api/voice/{item}/text", dependencies=[Depends(logged_in)])
def voice_text(item: str, body: SendIn):
    """Writes a recording out as text. Only when the page asked me first and I said yes."""
    if body.send is not True:
        raise HTTPException(400, "say yes first, the recording only leaves the NAS when you ok it")
    got = state["voice"].get(voice_item(item))
    if not got:
        raise HTTPException(404, "no recording on that note")
    path, mime = got
    try:
        r = state["coach"].client.audio.transcriptions.create(
            model=config.TRANSCRIBE_MODEL, file=(path.name, path.read_bytes(), mime))
    except Exception as e:
        why = "that service cant write out audio" if type(e).__name__ == "NotFoundError" else type(e).__name__
        raise HTTPException(502, f"couldnt write it out ({why}), type the note instead")
    return {"text": (getattr(r, "text", "") or "").strip()}


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=8000)


class Chat(BaseModel):
    q: str = Field(min_length=1, max_length=1000)
    history: list[Message] = Field(default=[], max_length=40)
    only: str = Field(default="", max_length=100)
    source: str = Field(default="", pattern=SOURCE)


@app.post("/api/chat", dependencies=[Depends(logged_in)])
def chat(body: Chat):
    """Streams one JSON object per line: each tool the coach uses, the clips, then the answer bit by bit."""
    coach = state["coach"]

    def events():
        try:
            for e in coach.answer(body.q, [m.model_dump() for m in body.history], body.only, body.source):
                yield json.dumps(e) + "\n"
        except Exception as e:
            yield json.dumps({"error": f"the coach couldnt answer ({type(e).__name__}: {str(e)[:200]})"}) + "\n"
        yield json.dumps({"done": True}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


class PlanIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    only: str = Field(default="", max_length=100)
    source: str = Field(default="", pattern=SOURCE)


@app.post("/api/plans", dependencies=[Depends(logged_in)])
def new_plan(body: PlanIn):
    """Streams what the coach is doing as it builds the plan, then the saved plan."""
    coach = state["coach"]

    def events():
        try:
            for e in make_plan(coach, body.topic.strip(), body.only.strip(), body.source):
                if "plan" in e:
                    e["plan"]["id"] = state["store"].add_plan(e["plan"])
                    e["plan"] = plan_out(dict(e["plan"]))  # the page only needs how many spares there are
                yield json.dumps(e) + "\n"
        except Exception as e:
            yield json.dumps({"error": f"the coach couldnt make a plan ({type(e).__name__}: {str(e)[:200]})"}) + "\n"
        yield json.dumps({"done": True}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


@app.get("/api/plans", dependencies=[Depends(logged_in)])
def plans():
    return state["store"].plans()


@app.get("/api/plans/{plan_id}", dependencies=[Depends(logged_in)])
def plan(plan_id: int):
    try:
        p = state["store"].plan(plan_id)
    except KeyError:
        raise HTTPException(404, "no plan with that id")
    return plan_out(p)


def plan_out(p):
    # steps carry their video and time, so they still play the right spot after a rebuild.
    # live examples come from the match library, which has its own ids
    steps = []
    for st in p["steps"]:
        if st.get("example"):
            steps.append(st)
            continue
        hit = refind(st["id"], st.get("rel"), st.get("start"))
        if hit:
            steps.append({**st, **{k: hit[k] for k in ("id", "video_id", "start", "end", "text", "type", "youtube")
                                   if k in hit}})
    spares = p.pop("spares", {}) or {}
    return {**p, "steps": steps, "spares": {k: len(v) for k, v in spares.items()}}


@app.post("/api/plans/{plan_id}/steps/{step}/swap", dependencies=[Depends(logged_in)])
def swap_step(plan_id: int, step: int):
    """Swaps one step for a spare of the same kind, a lesson for a lesson and a match for a match.
    The rest of the plan stays as it is."""
    try:
        p = state["store"].plan(plan_id)
    except KeyError:
        raise HTTPException(404, "no plan with that id")
    if not 0 <= step < len(p["steps"]):
        raise HTTPException(404, "no step with that number")
    kind = "example" if p["steps"][step].get("example") else "lesson"
    spares = p["spares"].get(kind, [])
    taken = {st["id"] for st in p["steps"]}
    while spares and spares[0]["id"] in taken:
        spares.pop(0)
    if not spares:
        raise HTTPException(409, "no more " + ("live examples" if kind == "example" else "clips") + " to swap in")
    new = spares.pop(0)
    if kind == "lesson" and not new.get("title"):
        tag = state["tags"].get([new["id"]]).get(new["id"]) if isinstance(new["id"], int) else None
        new["title"] = tag[2] if tag and tag[2] else new["course"].split(" / ")[-1]
        new["why"] = "Swapped in from the same searches."
    p["steps"][step] = new
    state["store"].update_plan(plan_id, p["steps"], p["spares"])
    return plan_out(p)


@app.post("/api/plans/{plan_id}/delete", dependencies=[Depends(logged_in)])
def delete_plan(plan_id: int):
    state["store"].delete_plan(plan_id)
    return {"ok": True}


# the page itself, last so the API routes win
app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True), name="web")
