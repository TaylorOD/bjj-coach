import time

from app import main


def test_the_log_keeps_what_i_watched_tried_and_what_failed(client):
    src = client.post("/api/sources", json={"url": "dQw4w9WgXcQ"}).json()["id"]
    mid = client.post(f"/api/sources/{src}/moments", json={"start": 10, "end": 20, "note": "my knee cut"}).json()["id"]
    a = client.post("/api/log", json={"item": "c7", "status": "watched"}).json()["id"]
    b = client.post("/api/log", json={"item": "c7", "status": "tried", "failed": "  lost the  underhook  "}).json()["id"]
    client.post("/api/log", json={"item": mid, "status": "revisit"})
    got = client.get("/api/log").json()
    assert [(e["status"], e["clip"]["item"]) for e in got] == [("revisit", mid), ("tried", "c7"), ("watched", "c7")]
    assert got[1]["failed"] == "lost the underhook" and got[1]["clip"]["id"] == 7 and got[0]["clip"]["mine"]

    client.post(f"/api/log/{a}/delete")
    assert [e["id"] for e in client.get("/api/log").json()][1:] == [b]


def test_the_log_refuses_unknown_things(client):
    assert client.post("/api/log", json={"item": "c999", "status": "tried"}).status_code == 404
    assert client.post("/api/log", json={"item": "m0123456789", "status": "tried"}).status_code == 404
    assert client.post("/api/log", json={"item": "c7", "status": "mastered"}).status_code == 422
    assert client.post("/api/log", json={"item": "x7", "status": "tried"}).status_code == 422


def test_old_entries_fall_out_of_the_window(client):
    main.state["store"].log("c7", "tried", at=time.time() - 100 * 86400)
    client.post("/api/log", json={"item": "c8", "status": "watched"})
    assert len(client.get("/api/log").json()) == 1
    assert len(client.get("/api/log?days=365").json()) == 2


def test_log_needs_login(anon):
    assert anon.get("/api/log").status_code == 401
