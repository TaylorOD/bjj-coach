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


def test_saved_clip_survives_an_index_rebuild(client, index):
    client.post("/api/saved", json={"clip_id": 8, "note": "seatbelt roll"})
    # the rebuild gives every window a new id: 8 is now 108, and 8 is a different clip
    index.CLIPS = {k + 100: v for k, v in index.CLIPS.items()} | {8: (1, 5, 50, "something else")}
    got = client.get("/api/saved").json()
    assert [(c["id"], c["note"], c["text"]) for c in got] == [(108, "seatbelt roll", "roll them over with the seatbelt")]
    # and it remembers the new id
    assert client.get("/api/saved").json()[0]["id"] == 108


def test_saved_clip_from_a_video_thats_gone_drops_out(client, index):
    client.post("/api/saved", json={"clip_id": 11})
    index.CLIPS = {k: v for k, v in index.CLIPS.items() if v[0] != 3}
    assert client.get("/api/saved").json() == []
