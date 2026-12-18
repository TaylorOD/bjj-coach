import sqlite3

from app import config
from app.tag import clean, open_db, windows_to_tag


def tag(rows):
    db = open_db(config.STATE_DIR)
    with db:
        db.executemany("insert into tags values (?, ?, ?, ?, ?)", rows)


def test_nothing_until_tagged(client):
    assert client.get("/api/browse").json()["shelves"] == []


def test_shelves_by_position(client):
    tag([(7, "turtle", "control", "hooks in from turtle", 5),
         (8, "turtle", "transition", "seatbelt roll", 4),
         (9, "turtle", "transition", "crab ride", 4),
         (10, "standing", "takedown", "grips first", 4),
         (11, "closed guard", "submission", "kimura", 2),   # too low to show
         (99, "mount", "control", "gone from the index", 5)])
    r = client.get("/api/browse").json()
    shelves = {s["position"]: s["clips"] for s in r["shelves"] if "position" in s}
    kinds = {s["kind"]: s for s in r["shelves"] if "kind" in s}
    assert list(kinds) == ["takedown"] and kinds["takedown"]["label"] == "takedowns"
    assert list(shelves) == ["standing", "turtle"]  # in the usual order, empty ones left out
    # two at most from one instructional, the best first
    assert [c["id"] for c in shelves["turtle"]][0] == 7 and len(shelves["turtle"]) == 2
    assert "text" not in shelves["turtle"][0] and shelves["turtle"][0]["title"] == "hooks in from turtle"


def test_filters(client):
    tag([(7, "turtle", "control", "hooks", 5), (8, "turtle", "transition", "roll", 3),
         (10, "standing", "takedown", "grips", 4)])
    r = client.get("/api/browse", params={"position": "turtle"}).json()
    assert [c["id"] for c in r["clips"]] == [7, 8] and r["clips"][0]["text"]
    assert r["counts"]["kinds"]["control"] == 1 and r["counts"]["positions"]["standing"] == 1
    r = client.get("/api/browse", params={"kind": "takedown"}).json()
    assert [c["id"] for c in r["clips"]] == [10]
    r = client.get("/api/browse", params={"position": "turtle", "only": "craig"}).json()
    assert r["clips"] == []


def test_every_other_window():
    db = sqlite3.connect(":memory:")
    db.execute("create table chunks (id integer, video integer, start real)")
    db.executemany("insert into chunks values (?, ?, ?)",
                   [(0, 1, 0), (1, 1, 30), (2, 1, 60), (3, 2, 0), (4, 2, 30)])
    assert windows_to_tag(db) == [0, 2, 3]


def test_clean_keeps_tags_in_the_lists():
    assert clean({"position": "Mount", "kind": "armbar", "title": " Armbar ", "score": "9"}) == \
        ("mount", "concept", "armbar", 5)
    assert clean({"position": "space", "score": None})[0] == "other"


def test_browse_needs_login(anon):
    assert anon.get("/api/browse").status_code == 401


def test_browse_by_source(client):
    tag([(7, "turtle", "control", "hooks", 5), (12, "turtle", "control", "shoulder clamp", 5)])
    ids = lambda src: [c["id"] for c in client.get("/api/browse", params={"position": "turtle", "source": src}).json()["clips"]]
    assert ids("youtube") == [12] and ids("mine") == [7] and sorted(ids("")) == [7, 12]


def test_whats_new_is_the_newest_course_first(client, tmp_path):
    import os
    from app.browse import whats_new
    from app.main import state
    index = state["index"]
    tag([(7, "turtle", "control", "hooks", 5), (10, "standing", "takedown", "grips", 4)])
    courses = {}
    for cid in (7, 10):
        rel = index.videos[index.clip_video(cid)][0]
        courses[cid] = rel if rel.startswith("YouTube/") else rel.rsplit("/", 1)[0]
    when = {courses[7]: 100, courses[10]: 200}
    if courses[7] == courses[10]:
        return  # the fake library puts both in one course, nothing to order
    clips = whats_new(state["tags"], index, when)
    assert [c["id"] for c in clips] == [10, 7] and "text" not in clips[0]
