import datetime
import time

from app import main
from app.daily import daily
from tests.test_browse import tag

DAY = datetime.date(2026, 12, 17)


def test_nothing_until_tagged(client):
    assert client.get("/api/daily").json() is None


def test_same_clip_all_day(client):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 5),
         (10, "standing", "takedown", "grips", 5), (11, "closed guard", "submission", "kimura", 5)])
    picks = {daily(main.state["tags"], main.state["store"], main.index(), DAY)["id"] for _ in range(5)}
    assert len(picks) == 1
    days = {daily(main.state["tags"], main.state["store"], main.index(), DAY + datetime.timedelta(d))["id"]
            for d in range(30)}
    assert len(days) > 1  # it does change from day to day


def test_leans_toward_what_i_saved(client, monkeypatch):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 5),
         (10, "standing", "takedown", "grips", 5), (11, "closed guard", "submission", "kimura", 5)])
    store = main.state["store"]
    monkeypatch.setattr(time, "time", lambda: datetime.datetime(2026, 12, 1).timestamp())
    store.save(9)  # untagged, so the window before it (8, turtle) counts
    positions = [daily(main.state["tags"], store, main.index(), DAY + datetime.timedelta(d))["position"]
                 for d in range(60)]
    assert positions.count("turtle") > 30
    t = next(daily(main.state["tags"], store, main.index(), DAY + datetime.timedelta(d))
             for d in range(60) if positions[d] == "turtle")
    assert t["why"].startswith("you've saved 1 turtle clip,")


def test_saving_todays_clip_keeps_it(client):
    tag([(7, "turtle", "control", "hooks", 5), (10, "standing", "takedown", "grips", 5)])
    first = client.get("/api/daily").json()
    client.post("/api/saved", json={"clip_id": first["id"]})
    assert client.get("/api/daily").json()["id"] == first["id"]


def test_daily_needs_login(anon):
    assert anon.get("/api/daily").status_code == 401
