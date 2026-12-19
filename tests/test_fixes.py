import sqlite3

from app import config, main
from app.moments import Moments


def test_relink_moves_moments_or_merges():
    m = Moments(sqlite3.connect(":memory:", check_same_thread=False))
    a = m.add_source("youtube", "AAAAAAAAAAA", "old upload")
    b = m.add_source("youtube", "BBBBBBBBBBB", "reupload")
    m.set_match(a["id"], event="ADCC")
    one = m.add(a["id"], 10, 20, "my note")["id"]
    m.set_status(a["id"], "gone")
    moved = m.relink(a["id"], "youtube", "CCCCCCCCCCC", "new one")
    assert (moved["id"], moved["key"], moved["status"], moved["event"]) == (a["id"], "CCCCCCCCCCC", "", "ADCC")
    assert m.moment(one)["note"] == "my note"
    merged = m.relink(a["id"], "youtube", "BBBBBBBBBBB")
    assert merged["id"] == b["id"] and merged["event"] == "ADCC"
    assert m.moment(one)["source"] == b["id"]
    assert [s["id"] for s in m.sources()] == [b["id"]]


def test_fix_list_finds_gone_links_and_lost_saved_clips(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "youtube_title", lambda vid: "")
    monkeypatch.setattr(config, "VIDEO_ROOT", tmp_path / "not mounted")
    src = client.post("/api/sources", json={"url": "https://youtu.be/AAAAAAAAAAA"}).json()
    main.state["moments"].add(src["id"], 5, 9, "knee cut")
    monkeypatch.setattr(main, "youtube_check", lambda vid: "gone")
    got = client.post("/api/fixes/check").json()
    assert [(s["id"], s["moments"]) for s in got["gone"]] == [(src["id"], 1)] and got["unchecked"] == 0

    fixed = client.post(f"/api/sources/{src['id']}/relink", json={"url": "https://www.youtube.com/watch?v=BBBBBBBBBBB"}).json()
    assert fixed["key"] == "BBBBBBBBBBB"
    assert client.get("/api/fixes").json()["gone"] == []
    assert main.state["moments"].in_source(src["id"])[0]["note"] == "knee cut"
    assert client.post("/api/sources/999/relink", json={"url": "https://youtu.be/BBBBBBBBBBB"}).status_code == 404
    assert client.post(f"/api/sources/{src['id']}/relink", json={"url": "not a link"}).status_code == 400

    client.post("/api/saved", json={"clip_id": 7, "note": "for tuesday"})
    assert client.get("/api/fixes").json()["lost"] == []
    monkeypatch.setattr(main, "refind", lambda clip, rel, start: None)
    lost = client.get("/api/fixes").json()["lost"]
    assert [(x["clip"], x["note"]) for x in lost] == [(7, "for tuesday")]
    assert "Vol 2" in lost[0]["video"]


def test_fix_list_finds_videos_the_coach_cant_open(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VIDEO_ROOT", tmp_path)
    for rel in [v[0] for v in main.index().videos.values()]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert client.get("/api/fixes").json()["unreadable"] == []
    locked = next(v[0] for v in main.index().videos.values())
    monkeypatch.setattr(main, "readable", lambda path: path != tmp_path / locked)
    got = client.get("/api/fixes").json()["unreadable"]
    assert got == [{"course": locked.split("/")[0], "videos": 1, "examples": [locked.rsplit("/", 1)[1].rsplit(".", 1)[0]]}]


def test_unmounted_library_isnt_unreadable(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VIDEO_ROOT", tmp_path / "not mounted")
    monkeypatch.setattr(main, "readable", lambda path: False)
    assert client.get("/api/fixes").json()["unreadable"] == []
