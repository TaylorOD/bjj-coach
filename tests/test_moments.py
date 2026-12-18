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
