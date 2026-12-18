"""My own moments: a start and end time in a video, with a note and tags. They dont depend on the search
index, so rebuilding it never breaks them.

A source is one video, from a YouTube link I pasted or a file in my library. The same video pasted twice,
from a share link and a watch link say, is still one source.
"""
import re
import secrets
import threading
import time
from urllib.parse import parse_qs, urlparse

YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com",
            "www.youtube-nocookie.com"}
YT_ID = re.compile(r"^[\w-]{11}$")


def seconds(t):
    """YouTube start times: 90, 90s, 1m30s, 1h2m3s or 1:30."""
    if not t:
        return 0
    t = t.strip().lower()
    if t.isdigit():
        return int(t)
    if ":" in t:
        n = 0
        for part in t.split(":"):
            if not part.isdigit():
                return 0
            n = n * 60 + int(part)
        return n
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", t)
    if not m or not any(m.groups()):
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def parse_youtube(url):
    """(video id, start seconds) from any kind of YouTube link, or None if it isnt one.
    Watch, share (youtu.be), live, shorts and embed links all work, with or without a time."""
    url = (url or "").strip()
    if not url:
        return None
    if YT_ID.match(url):
        return url, 0
    if "://" not in url:
        url = "https://" + url
    u = urlparse(url)
    host = (u.hostname or "").lower()
    q = parse_qs(u.query)
    frag = parse_qs(u.fragment)
    vid = None
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif host in YT_HOSTS:
        parts = [p for p in u.path.split("/") if p]
        if parts[:1] == ["watch"]:
            vid = (q.get("v") or [""])[0]
        elif len(parts) >= 2 and parts[0] in ("live", "shorts", "embed", "v", "e"):
            vid = parts[1]
    if not vid or not YT_ID.match(vid):
        return None
    t = (q.get("t") or q.get("start") or frag.get("t") or [""])[0]
    return vid, seconds(t)


class Moments:
    def __init__(self, db, lock=None):
        self.db = db
        self.lock = lock or threading.Lock()
        with self.lock, self.db:
            self.db.execute("create table if not exists sources (id integer primary key autoincrement, "
                            "kind text not null, key text not null, title text not null default '', "
                            "added_at real not null, unique(kind, key))")
            self.db.execute("create table if not exists moments (id text primary key, source integer not null, "
                            "start real not null, end real not null, note text not null default '', "
                            "tags text not null default '', made_at real not null, updated_at real not null)")

    def add_source(self, kind, key, title=""):
        """The source for this video, made the first time it's added."""
        with self.lock, self.db:
            self.db.execute("insert into sources (kind, key, title, added_at) values (?, ?, ?, ?) "
                            "on conflict(kind, key) do nothing", (kind, key, title, time.time()))
            if title:
                self.db.execute("update sources set title=? where kind=? and key=? and title=''", (title, kind, key))
            row = self.db.execute("select id from sources where kind=? and key=?", (kind, key)).fetchone()
        return self.source(row[0])

    def source(self, sid):
        with self.lock:
            row = self.db.execute("select id, kind, key, title, added_at from sources where id=?", (sid,)).fetchone()
        if not row:
            raise KeyError(sid)
        return dict(zip(("id", "kind", "key", "title", "added_at"), row))

    def sources(self):
        with self.lock:
            rows = self.db.execute("select s.id, s.kind, s.key, s.title, s.added_at, count(m.id) from sources s "
                                   "left join moments m on m.source = s.id group by s.id order by s.added_at desc").fetchall()
        return [dict(zip(("id", "kind", "key", "title", "added_at", "moments"), r)) for r in rows]

    @staticmethod
    def new_id():
        return "m" + secrets.token_hex(5)

    COLS = ("id", "source", "start", "end", "note", "tags", "made_at", "updated_at")

    @staticmethod
    def check(start, end):
        if start < 0 or end <= start:
            raise ValueError("the end has to come after the start")
        if end - start > 3600:
            raise ValueError("a moment can be an hour long at most")

    def add(self, source, start, end, note="", tags=""):
        """A new moment in a video. A second one in the same video is its own moment."""
        self.source(source)
        self.check(start, end)
        mid, now = self.new_id(), time.time()
        with self.lock, self.db:
            self.db.execute("insert into moments values (?, ?, ?, ?, ?, ?, ?, ?)",
                            (mid, source, start, end, note.strip(), tags.strip(), now, now))
        return self.moment(mid)

    def moment(self, mid):
        with self.lock:
            row = self.db.execute("select * from moments where id=?", (mid,)).fetchone()
        if not row:
            raise KeyError(mid)
        return dict(zip(self.COLS, row))

    def update(self, mid, **changes):
        m = self.moment(mid)
        m.update({k: v for k, v in changes.items() if v is not None})
        self.check(m["start"], m["end"])
        with self.lock, self.db:
            self.db.execute("update moments set start=?, end=?, note=?, tags=?, updated_at=? where id=?",
                            (m["start"], m["end"], m["note"].strip(), m["tags"].strip(), time.time(), mid))
        return self.moment(mid)

    def delete(self, mid):
        with self.lock, self.db:
            self.db.execute("delete from moments where id=?", (mid,))

    def in_source(self, source):
        with self.lock:
            rows = self.db.execute("select * from moments where source=? order by start", (source,)).fetchall()
        return [dict(zip(self.COLS, r)) for r in rows]
