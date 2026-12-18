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


def test_a_folder_plays_in_my_order_with_my_own_moments_and_remembers_where_i_was(client):
    client.post("/api/saved", json={"clip_id": 7})
    client.post("/api/saved", json={"clip_id": 8})
    src = client.post("/api/sources", json={"url": "dQw4w9WgXcQ"}).json()["id"]
    mid = client.post(f"/api/sources/{src}/moments", json={"start": 10, "end": 20, "note": "my knee cut"}).json()["id"]
    f = client.post("/api/folders", json={"name": "Passing"}).json()["id"]
    for it in ("c7", "c8", mid):
        client.post(f"/api/folders/{f}/items", json={"item": it})
    order = lambda: [i["item"] for i in client.get(f"/api/folders/{f}").json()["items"]]
    assert order() == ["c7", "c8", mid]

    client.post(f"/api/folders/{f}/move", json={"item": mid, "to": 0})
    assert order() == [mid, "c7", "c8"]
    client.post(f"/api/folders/{f}/move", json={"item": "c7", "to": 99})
    assert order() == [mid, "c8", "c7"]
    assert client.post(f"/api/folders/{f}/move", json={"item": "c1", "to": 0}).status_code == 404

    got = client.get(f"/api/folders/{f}").json()
    mine = got["items"][0]
    assert mine["mine"] and mine["youtube"] == "dQw4w9WgXcQ" and mine["note"] == "my knee cut" and got["last"] is None

    client.post(f"/api/folders/{f}/played", json={"item": "c8"})
    assert client.get(f"/api/folders/{f}").json()["last"] == "c8"

    client.post(f"/api/moments/{mid}/delete")
    assert order() == ["c8", "c7"]
    client.post(f"/api/folders/{f}/items/delete", json={"item": "c8"})
    assert client.get(f"/api/folders/{f}").json()["last"] is None  # it isnt in there any more


def test_a_match_clip_sits_in_a_folder_next_to_a_lesson(client, monkeypatch):
    from app import main

    class Ex:
        def one(self, xid):
            if xid != "abc123":
                return None
            return {"id": "xabc123", "example": True, "course": "In competition", "video": "Foot sweep",
                    "youtube": "ezsAnwP6yWY", "start": 240, "end": 244, "match": None, "game": None}
    monkeypatch.setitem(main.state, "examples", Ex())
    client.post("/api/saved", json={"clip_id": 7})
    fid = client.post("/api/folders", json={"name": "Tuesday"}).json()["id"]
    for item in ("c7", "xabc123", "xgone"):
        assert client.post(f"/api/folders/{fid}/items", json={"item": item}).status_code == 200
    items = client.get(f"/api/folders/{fid}").json()["items"]
    assert [i["item"] for i in items] == ["c7", "xabc123"]  # one thats gone from OutlierDB is left out
    assert items[1]["youtube"] == "ezsAnwP6yWY" and items[1]["start"] == 240
    assert client.post(f"/api/folders/{fid}/played", json={"item": "xabc123"}).status_code == 200
    assert client.post(f"/api/folders/{fid}/items", json={"item": "x/../etc"}).status_code == 422
