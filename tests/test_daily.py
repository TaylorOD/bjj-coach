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


def ts(d, hour=12):
    return datetime.datetime.combine(d, datetime.time(hour)).timestamp()


def run(d):
    return daily(main.state["tags"], main.state["store"], main.index(), d, moment=main.moment_hit)


def test_never_yesterdays_clip(client):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 5)])
    picks = [run(DAY + datetime.timedelta(d))["id"] for d in range(20)]
    assert all(a != b for a, b in zip(picks, picks[1:]))


def test_brings_back_what_i_struggled_with_until_it_goes_well(client):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 5),
         (10, "standing", "takedown", "grips", 5), (11, "closed guard", "submission", "kimura", 5)])
    store = main.state["store"]
    store.log("c10", "tried", "kept getting sprawled on", at=ts(DAY - datetime.timedelta(days=3)))
    days = [run(DAY + datetime.timedelta(d)) for d in range(20)]
    back = [d for d in days if d["item"] == "c10" and "you tried this on" in d["why"]]
    assert len(back) >= 4 and "kept getting sprawled on" in back[0]["why"]

    store.log("c10", "tried", "", at=ts(DAY + datetime.timedelta(days=20), 6))  # went fine this time
    later = [run(DAY + datetime.timedelta(d)) for d in range(21, 40)]
    assert not any("you tried this on" in d["why"] for d in later)


def test_snooze_swaps_todays_clip_and_keeps_it_away(client, monkeypatch):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 5),
         (10, "standing", "takedown", "grips", 5)])
    monkeypatch.setattr(time, "time", lambda: ts(DAY, 8))
    monkeypatch.setattr(datetime, "date", type("D", (datetime.date,), {"today": classmethod(lambda c: DAY)}))
    first = client.get("/api/daily").json()
    other = client.post("/api/daily/snooze", json={"item": first["item"]}).json()
    assert other["item"] != first["item"]
    assert client.get("/api/daily").json()["item"] == other["item"]
    assert first["item"] not in {run(DAY + datetime.timedelta(d))["item"] for d in range(1, 6)}
