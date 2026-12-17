def test_info(client):
    assert client.get("/api/info").json()["videos"] == 4


def test_search(client):
    hits = client.get("/api/search", params={"q": "turtle"}).json()
    assert hits[0]["id"] == 7


def test_search_needs_a_query(client):
    assert client.get("/api/search", params={"q": ""}).status_code == 422


def test_context(client):
    assert client.get("/api/context/7").json()[0]["here"] is True
    assert client.get("/api/context/99").status_code == 404


def test_page(client):
    assert "BJJ Coach" in client.get("/").text
