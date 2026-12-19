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


@pytest.fixture
def state(anon):
    return config.STATE_DIR  # the app made it, under the test's tmp folder


def test_thumbnail_made_once_then_kept(client, library, state, monkeypatch):
    import subprocess
    calls = []

    def fake_ffmpeg(cmd, **kw):
        calls.append(cmd)
        open(cmd[-1], "wb").write(b"\xff\xd8jpg")
    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    monkeypatch.setattr(shutil, "which", lambda _: "ffmpeg")
    r = client.get("/api/thumb/2", params={"at": 67})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert calls[0][calls[0].index("-ss") + 1] == "60"  # rounded so nearby clips share it
    assert client.get("/api/thumb/2", params={"at": 63}).content == b"\xff\xd8jpg"
    assert len(calls) == 1
    assert (state / "thumbs" / "2_60.jpg").is_file()


def test_thumbnail_when_ffmpeg_gets_nothing(client, library, state, monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: None)
    monkeypatch.setattr(shutil, "which", lambda _: "ffmpeg")
    assert client.get("/api/thumb/2", params={"at": 5}).status_code == 404
    assert not list((state / "thumbs").iterdir())


def test_thumbnail_needs_login(anon, library, state):
    assert anon.get("/api/thumb/2").status_code == 401


def test_main_page_thumbnails_are_made_ahead(client, library, state, monkeypatch):
    import asyncio
    import subprocess

    from app import main
    calls = []

    def fake_ffmpeg(cmd, **kw):
        calls.append(cmd)
        open(cmd[-1], "wb").write(b"\xff\xd8jpg")

    async def stop(_):
        raise asyncio.CancelledError
    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    monkeypatch.setattr(shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(main.asyncio, "sleep", stop)
    (state / "thumbs" / "2_100.jpg").write_bytes(b"made yesterday")
    monkeypatch.setattr(main, "home_clips", lambda day: [
        {"video_id": 2, "start": 47}, {"video_id": 2, "start": 83}, {"video_id": 2, "start": 47},
        {"video_id": 9, "start": 0, "youtube": "abc"}, {"video_id": 99, "start": 0}])
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.warm_thumbs())
    # the same moment the page asks for, made once, and never for YouTube, a missing video or one thats there
    assert [c[c.index("-ss") + 1] for c in calls] == ["60"]
    assert client.get("/api/thumb/2", params={"at": 67}).content == b"\xff\xd8jpg"
    assert "thumbnail=30" not in " ".join(calls[0])
