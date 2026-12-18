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


def test_the_weekly_review_sums_up_the_week(client, monkeypatch):
    import datetime
    from tests.test_browse import tag
    tag([(7, "turtle", "control", "hooks", 5), (8, "closed guard", "submission", "kimura", 5)])
    store = main.state["store"]
    now = time.time()
    store.log("c7", "watched", at=now - 3600)
    store.log("c7", "tried", "lost the hooks", at=now - 1800)
    store.log("c8", "tried", "", at=now - 86400)
    store.log("c8", "watched", at=now - 10 * 86400)  # last week
    client.post("/api/saved", json={"clip_id": 8})
    r = client.get("/api/review").json()
    assert r["counts"] == {"watched": 1, "tried": 2, "revisit": 0} and r["saved"] == 1
    assert r["days"] == len({datetime.date.fromtimestamp(t) for t in (now - 3600, now - 1800, now - 86400)})
    assert r["positions"] == [["turtle", 2], ["closed guard", 1]]
    assert [e["clip"]["item"] for e in r["still"]] == ["c7"] and r["still"][0]["failed"] == "lost the hooks"
    assert [e["clip"]["item"] for e in r["went_well"]] == ["c8"]
    assert r["any_before"] is True

    last = client.get("/api/review?week=1").json()
    assert last["counts"]["watched"] == 1 and last["still"] == [] and last["any_before"] is False
