import pytest

from app.moments import parse_youtube, seconds

ID = "3gotA-Y0gXQ"


@pytest.mark.parametrize("url,start", [
    (f"https://www.youtube.com/watch?v={ID}", 0),
    (f"https://www.youtube.com/watch?v={ID}&t=379s", 379),
    (f"https://youtu.be/{ID}?t=90", 90),
    (f"https://youtu.be/{ID}?si=abc123&t=1m30s", 90),
    (f"https://www.youtube.com/live/{ID}?feature=share&t=3600", 3600),
    (f"https://youtube.com/shorts/{ID}", 0),
    (f"https://m.youtube.com/watch?v={ID}&feature=youtu.be", 0),
    (f"www.youtube.com/watch?v={ID}#t=1h2m3s", 3723),
    (f"https://www.youtube.com/embed/{ID}?start=42", 42),
    (f"https://www.youtube-nocookie.com/embed/{ID}", 0),
    (ID, 0),
])
def test_every_kind_of_youtube_link(url, start):
    assert parse_youtube(url) == (ID, start)


@pytest.mark.parametrize("url", ["", "https://vimeo.com/12345", "https://www.youtube.com/watch?v=short",
                                 "https://www.youtube.com/@BJJFanatics", "not a link at all"])
def test_not_youtube(url):
    assert parse_youtube(url) is None


def test_times():
    assert [seconds(t) for t in ["", "75", "75s", "2m", "1:15", "1:02:03", "junk"]] == [0, 75, 75, 120, 75, 3723, 0]


def test_pasting_the_same_video_twice_finds_one_source(client, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "youtube_title", lambda vid: "PJ Barch vs Kade Ruotolo")
    a = client.post("/api/sources", json={"url": f"https://www.youtube.com/watch?v={ID}"}).json()
    b = client.post("/api/sources", json={"url": f"https://youtu.be/{ID}?t=379"}).json()
    assert a["id"] == b["id"] and a["title"] == "PJ Barch vs Kade Ruotolo"
    assert (a["start"], b["start"]) == (0, 379)
    assert len(client.get("/api/sources").json()) == 1
    assert client.get(f"/api/sources/{a['id']}").json()["key"] == ID


def test_bad_link_says_so(client):
    r = client.post("/api/sources", json={"url": "https://vimeo.com/1"})
    assert r.status_code == 400 and "YouTube" in r.json()["detail"]


def source_id(client, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "youtube_title", lambda vid: "")
    return client.post("/api/sources", json={"url": ID}).json()["id"]


def test_two_moments_in_one_video_both_stay(client, monkeypatch):
    sid = source_id(client, monkeypatch)
    a = client.post(f"/api/sources/{sid}/moments", json={"start": 379, "end": 384, "note": "foot sweep"}).json()
    b = client.post(f"/api/sources/{sid}/moments", json={"start": 120, "end": 130}).json()
    assert a["id"] != b["id"]
    got = client.get(f"/api/sources/{sid}").json()["moments"]
    assert [m["start"] for m in got] == [120, 379]
    assert client.get("/api/sources").json()[0]["moments"] == 2


def test_backwards_range_is_refused(client, monkeypatch):
    sid = source_id(client, monkeypatch)
    r = client.post(f"/api/sources/{sid}/moments", json={"start": 50, "end": 40})
    assert r.status_code == 400 and "after the start" in r.json()["detail"]
    m = client.post(f"/api/sources/{sid}/moments", json={"start": 50, "end": 60}).json()
    assert client.post(f"/api/moments/{m['id']}", json={"end": 45}).status_code == 400


def test_edit_and_delete_a_moment(client, monkeypatch):
    sid = source_id(client, monkeypatch)
    m = client.post(f"/api/sources/{sid}/moments", json={"start": 10, "end": 20}).json()
    e = client.post(f"/api/moments/{m['id']}", json={"start": 12, "note": "watch the hips"}).json()
    assert (e["start"], e["end"], e["note"]) == (12, 20, "watch the hips")
    client.post(f"/api/moments/{m['id']}/delete")
    assert client.get(f"/api/sources/{sid}").json()["moments"] == []


def test_search_my_notes_and_tags_by_any_name(client, monkeypatch):
    sid = source_id(client, monkeypatch)
    add = lambda **b: client.post(f"/api/sources/{sid}/moments", json={"start": 1, "end": 2, **b}).json()
    a = add(note="keylock off the failed armbar", tags="side control")
    b = add(note="body lock pass", tags="passing")
    add(note="nothing to see")
    find = lambda q: [m["id"] for m in client.get("/api/moments", params={"q": q}).json()]
    assert find("americana") == [a["id"]]
    assert find("juji gatame") == [a["id"]]
    assert find("passing the guard") == [b["id"]]
    assert find("berimbolo") == []
    hit = client.get("/api/moments", params={"q": "body lock"}).json()[0]
    assert hit["key"] == ID and hit["kind"] == "youtube"


def test_match_details_on_my_video(client, monkeypatch):
    from app import main

    class Ex:
        def on_youtube(self, yt):
            return [{"player1": "PJ Barch", "player2": "Kade Ruotolo", "event": "ADCC", "date": "2022-09-27",
                     "sport": "No Gi BJJ", "gi": "no gi", "result": ""}] if yt == ID else []
    monkeypatch.setitem(main.state, "examples", Ex())
    sid = source_id(client, monkeypatch)
    got = client.get(f"/api/sources/{sid}").json()
    assert (got["player1"], got["event"], got["gi"], got["result"]) == ("PJ Barch", "ADCC", "no gi", "")
    assert len(got["matches"]) == 1
    e = client.post(f"/api/sources/{sid}/match", json={"result": "Kade by points"}).json()
    assert e["result"] == "Kade by points" and e["player1"] == "PJ Barch"
    assert client.post(f"/api/sources/{sid}/match", json={"gi": "kimono"}).status_code == 422


def test_video_list_carries_match_details(client, monkeypatch):
    sid = source_id(client, monkeypatch)
    client.post(f"/api/sources/{sid}/match", json={"player1": "PJ Barch", "gi": "no gi"})
    row = client.get("/api/sources").json()[0]
    assert (row["player1"], row["gi"], row["moments"]) == ("PJ Barch", "no gi", 0)
