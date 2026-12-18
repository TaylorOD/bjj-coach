import sqlite3
import threading
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import main  # noqa: E402
from app.index import Index  # noqa: E402

VIDEOS = {
    1: ("Craig Jones/Just Stand Up/Vol 1.mp4", "M:\\bjj\\x", "00:40:00", ""),
    2: ("Gordon Ryan/Systematically Attacking the Turtle Position/Vol 2.mp4", "M:\\bjj\\y", "00:57:00", "cut off"),
    3: ("Kimura from Everywhere by Damien Anderson/Part 1.mp4", "M:\\bjj\\z", "00:30:00", ""),
    4: ("Jacob Couch/Leg Locks/Vol 1.mp4", "M:\\bjj\\w", "00:30:00", ""),
    5: ("YouTube/Knight Jiu Jitsu/10 Submissions from Williams Guard [2EXktThdERU]",
        "https://www.youtube.com/watch?v=2EXktThdERU", "00:10:29", ""),
}


class FakeIndex(Index):
    """The real name and course logic with a made up library and no model."""

    def __init__(self):
        self.videos = VIDEOS
        self.people = self._people()
        self.info = {"videos": 4, "windows": 10, "built": "2026-12-17 09:16"}
        self.lock = threading.Lock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("create virtual table fts using fts5(text, tokenize='porter unicode61')")
        self.db.executemany("insert into fts(rowid, text) values (?, ?)", [(k, v[3]) for k, v in self.CLIPS.items()])

    def search(self, q, only="", n=30, source=""):
        return [self.describe(7, 2, 60, 120, "get your hooks in from turtle")]

    CLIPS = {
        7: (2, 60, 120, "get your hooks in from turtle"),
        8: (2, 600, 660, "roll them over with the seatbelt"),
        9: (2, 900, 960, "the crab ride when they turtle up"),
        10: (1, 30, 90, "stand up and get your grips"),
        11: (3, 300, 360, "kimura from closed guard"),
        12: (5, 15, 75, "a smattering of things from shoulder clamp guard"),
    }

    def clip(self, cid):
        if cid not in self.CLIPS:
            raise KeyError(cid)
        return self.describe(cid, *self.CLIPS[cid])

    def locate(self, rel, start):
        vids = [v for v, r in VIDEOS.items() if r[0] == rel]
        rows = [(c, r) for c, r in self.CLIPS.items() if vids and r[0] == vids[0]]
        if not rows:
            raise KeyError(rel)
        c, r = min(rows, key=lambda x: abs(x[1][1] - start))
        return self.describe(c, *r)

    def clip_video(self, cid):
        return self.CLIPS[cid][0] if cid in self.CLIPS else -1

    def context(self, cid, before=90, after=150):
        self.clip(cid)
        return [{"start": 60, "text": "get your hooks in", "here": True}]


@pytest.fixture
def index():
    return FakeIndex()


PASSWORD = "correct horse battery staple"
HASH = None


@pytest.fixture
def anon(index, monkeypatch, tmp_path):
    """A client that hasnt logged in."""
    global HASH
    from app import config
    from app.agent import Coach
    from app.auth import hash_password
    HASH = HASH or hash_password(PASSWORD)
    monkeypatch.setattr(config, "PASSWORD_HASH", HASH)
    monkeypatch.setattr(config, "NO_LOGIN", False)
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    main.state["index"] = index
    main.state["coach"] = Coach(index, None, "fake-model")
    with TestClient(main.app) as c:
        yield c
    main.state.clear()


@pytest.fixture
def client(anon):
    """A client that has logged in."""
    token = anon.post("/api/login", json={"password": PASSWORD}).json()["token"]
    anon.headers["Authorization"] = f"Bearer {token}"
    return anon
