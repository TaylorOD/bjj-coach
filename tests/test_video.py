import shutil

import pytest

from app import config


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VIDEO_ROOT", tmp_path)
    d = tmp_path / "Gordon Ryan" / "Systematically Attacking the Turtle Position"
    d.mkdir(parents=True)
    (d / "Vol 2.mp4").write_bytes(bytes(range(256)) * 40)
    return tmp_path


def test_plays_mp4_with_ranges(client, library):
    r = client.get("/api/video/2", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206
    assert r.content == bytes(range(10, 20))
    assert r.headers["content-type"] == "video/mp4"


def test_video_token_in_the_url(anon, client, library):
    token = client.headers["Authorization"][7:]
    del client.headers["Authorization"]
    assert client.get("/api/video/2").status_code == 401
    assert client.get("/api/video/2", params={"t": token}).status_code == 200


def test_unknown_or_missing_video(client, library):
    assert client.get("/api/video/99").status_code == 404
    assert client.get("/api/video/1").status_code == 404  # in the index but not on disk


def test_mkv_needs_ffmpeg(client, library, monkeypatch, index):
    index.videos[5] = ("Craig Jones/Leg Locks/Vol 1.mkv", "", "00:30:00", "")
    (library / "Craig Jones" / "Leg Locks").mkdir(parents=True)
    (library / "Craig Jones" / "Leg Locks" / "Vol 1.mkv").write_bytes(b"x")
    monkeypatch.setattr(shutil, "which", lambda _: None)
    assert client.get("/api/video/5").status_code == 415
