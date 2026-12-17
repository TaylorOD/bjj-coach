def test_save_note_and_unsave(client):
    assert client.get("/api/saved").json() == []
    assert client.post("/api/saved", json={"clip_id": 7}).json() == {"ok": True}
    [s] = client.get("/api/saved").json()
    assert s["id"] == 7 and s["note"] == "" and s["course"].startswith("Gordon Ryan")

    client.post("/api/saved", json={"clip_id": 7, "note": "  try this tuesday "})
    [s] = client.get("/api/saved").json()
    assert s["note"] == "try this tuesday"

    client.post("/api/saved/7/delete")
    assert client.get("/api/saved").json() == []


def test_cant_save_a_clip_that_isnt_there(client):
    assert client.post("/api/saved", json={"clip_id": 99}).status_code == 404


def test_saved_needs_login(anon):
    assert anon.get("/api/saved").status_code == 401
    assert anon.post("/api/saved", json={"clip_id": 7}).status_code == 401
