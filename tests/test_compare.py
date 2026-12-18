def test_people_most_videos_first(client):
    names = [p["name"] for p in client.get("/api/people").json()]
    assert set(names) == {"Craig Jones", "Gordon Ryan", "Damien Anderson", "Jacob Couch"}


def test_compare_searches_each_instructor(client, index, monkeypatch):
    seen = []
    monkeypatch.setattr(type(index), "search", lambda self, q, only="", n=30, source="": seen.append((q, only, n)) or [])
    r = client.get("/api/compare", params={"topic": "turtle", "a": "Gordon Ryan", "b": "Craig Jones"}).json()
    assert r == {"Gordon Ryan": [], "Craig Jones": []}
    assert seen == [("turtle", "Gordon Ryan", 6), ("turtle", "Craig Jones", 6)]


def test_compare_needs_all_three(client):
    assert client.get("/api/compare", params={"topic": "turtle", "a": "x"}).status_code == 422


def test_compare_needs_login(anon):
    assert anon.get("/api/people").status_code == 401
