def test_folders_hold_saved_clips_and_deleting_one_keeps_them(client):
    client.post("/api/saved", json={"clip_id": 7, "note": "for tuesday"})
    a = client.post("/api/folders", json={"name": "Half guard"}).json()["id"]
    b = client.post("/api/folders", json={"name": "Competition prep"}).json()["id"]
    assert client.post("/api/folders", json={"name": "half guard"}).json()["id"] == a  # same name, same folder
    for f in (a, b):
        assert client.post(f"/api/folders/{f}/items", json={"item": "c7"}).status_code == 200
    client.post(f"/api/folders/{a}/items", json={"item": "c7"})  # twice is fine
    assert [(f["name"], f["count"]) for f in client.get("/api/folders").json()] == [("Competition prep", 1), ("Half guard", 1)]
    assert sorted(client.get("/api/saved").json()[0]["folders"]) == sorted([a, b])
    got = client.get(f"/api/folders/{a}").json()
    assert got["name"] == "Half guard" and [(c["id"], c["note"]) for c in got["items"]] == [(7, "for tuesday")]

    client.post(f"/api/folders/{a}/delete")
    assert [f["name"] for f in client.get("/api/folders").json()] == ["Competition prep"]
    assert client.get("/api/saved").json()[0]["note"] == "for tuesday"
    assert client.get(f"/api/folders/{a}").status_code == 404

    client.post(f"/api/folders/{b}/items/delete", json={"item": "c7"})
    assert client.get(f"/api/folders/{b}").json()["items"] == []
    assert client.post(f"/api/folders/{b}/items", json={"item": "nope"}).status_code == 422
    assert client.post("/api/folders/999/items", json={"item": "c7"}).status_code == 404


def test_a_folder_follows_a_clip_that_moved(tmp_path):
    from app.store import Store
    s = Store(tmp_path)
    s.save(5, "note", "a.mp4", 60)
    f = s.add_folder("x")
    s.file(f, "c5")
    s.moved(5, 9, "a.mp4", 60)
    assert s.folder(f)["items"] == ["c9"]
