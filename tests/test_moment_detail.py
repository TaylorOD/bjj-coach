import sqlite3

import pytest

from app import main
from app.moments import Moments


def store():
    m = Moments(sqlite3.connect(":memory:", check_same_thread=False))
    return m, m.add_source("youtube", "AAAAAAAAAAA", "a match")["id"]


def test_moves_keep_what_i_typed_next_to_the_usual_name():
    m, src = store()
    got = m.add(src, 10, 20, "", "", from_pos="Half Guard", moves=["juji gatame", "keylock", "Juji Gatame", "guard pull"],
                reaction="whizzer", to_pos="mount", result="attempt")
    assert got["moves"] == [{"name": "armbar", "said": "juji gatame"}, {"name": "americana", "said": "keylock"},
                            {"name": "guard pull", "said": "guard pull"}]
    assert got["reaction"] == {"name": "overhook", "said": "whizzer"}
    assert (got["from_pos"], got["to_pos"], got["result"]) == ("half guard", "mount", "attempt")

    # an edit changes only what it names, and a plain one leaves the details alone
    got = m.update(got["id"], result="finish", moves=["armbar"])
    assert got["result"] == "finish" and got["moves"] == [{"name": "armbar", "said": "armbar"}]
    assert m.update(got["id"], note="it landed")["from_pos"] == "half guard"
    assert m.update(got["id"], reaction="")["reaction"] is None


def test_bad_details_are_refused():
    m, src = store()
    with pytest.raises(ValueError):
        m.add(src, 1, 2, from_pos="the moon")
    with pytest.raises(ValueError):
        m.add(src, 1, 2, result="maybe")


def test_search_finds_moments_by_any_name_of_their_moves():
    m, src = store()
    one = m.add(src, 10, 20, "", "", moves=["juji gatame"], result="finish")
    m.add(src, 30, 40, "nothing much")
    assert [x["id"] for x in m.search("armbar")] == [one["id"]]
    assert [x["id"] for x in m.search("juji gatame")] == [one["id"]]


def test_api_takes_details_and_lists_positions(client, monkeypatch):
    monkeypatch.setattr(main, "youtube_title", lambda vid: "")
    src = client.post("/api/sources", json={"url": "https://youtu.be/AAAAAAAAAAA"}).json()
    r = client.post(f"/api/sources/{src['id']}/moments",
                    json={"start": 5, "end": 9, "moves": ["kimura", "keylock"], "from_pos": "closed guard", "result": "finish"})
    assert r.status_code == 200 and [x["name"] for x in r.json()["moves"]] == ["kimura", "americana"]
    mid = r.json()["id"]
    assert client.post(f"/api/moments/{mid}", json={"to_pos": "mount"}).json()["to_pos"] == "mount"
    assert client.post(f"/api/moments/{mid}", json={"result": "nope"}).status_code == 422
    assert client.post(f"/api/moments/{mid}", json={"from_pos": "the moon"}).status_code == 400
    full = client.get(f"/api/sources/{src['id']}").json()
    assert "half guard" in full["positions"] and "other" not in full["positions"]
    assert full["moments"][0]["result"] == "finish"
