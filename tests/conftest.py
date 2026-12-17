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
}


class FakeIndex(Index):
    """The real name and course logic with a made up library and no model."""

    def __init__(self):
        self.videos = VIDEOS
        self.people = self._people()
        self.info = {"videos": 4, "windows": 10, "built": "2026-12-17 09:16"}

    def search(self, q, only="", n=30):
        return [self.describe(7, 2, 60, 120, "get your hooks in from turtle")]

    def clip(self, cid):
        if cid != 7:
            raise KeyError(cid)
        return self.describe(7, 2, 60, 120, "get your hooks in from turtle")

    def context(self, cid, before=90, after=150):
        self.clip(cid)
        return [{"start": 60, "text": "get your hooks in", "here": True}]


@pytest.fixture
def index():
    return FakeIndex()


@pytest.fixture
def client(index):
    from app.agent import Coach
    main.state["index"] = index
    main.state["coach"] = Coach(index, None, "fake-model")
    with TestClient(main.app) as c:
        yield c
    main.state.clear()
