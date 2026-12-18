from types import SimpleNamespace

from app import main

WEBM = b"\x1aE\xdf\xa3" + b"0" * 2000  # looks enough like a recording for the store


class FakeAudio:
    def __init__(self):
        self.sent = []
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self.create))

    def create(self, model, file):
        self.sent.append((model, file[0], len(file[1]), file[2]))
        return SimpleNamespace(text="  hips out before the underhook  ")


def test_a_voice_note_stays_put_until_i_say_yes(client):
    client.post("/api/saved", json={"clip_id": 7, "note": "typed still works"})
    r = client.post("/api/voice/c7", content=WEBM, headers={"Content-Type": "audio/webm;codecs=opus"})
    assert r.status_code == 200
    assert client.get("/api/voice").json() == {"items": ["c7"], "to": "api.openai.com"}
    assert client.get("/api/saved").json()[0]["voice"] is True
    got = client.get("/api/voice/c7")
    assert got.content == WEBM and got.headers["content-type"].startswith("audio/webm")
    assert client.get("/api/saved").json()[0]["note"] == "typed still works"

    fake = FakeAudio()
    main.state["coach"].client = fake
    assert client.post("/api/voice/c7/text", json={}).status_code == 400
    assert client.post("/api/voice/c7/text", json={"send": False}).status_code == 400
    assert fake.sent == []  # nothing left without a yes
    assert client.post("/api/voice/c7/text", json={"send": True}).json() == {"text": "hips out before the underhook"}
    assert len(fake.sent) == 1 and fake.sent[0][3] == "audio/webm"


def test_a_new_recording_replaces_the_old_and_deleting_cleans_up(client):
    client.post("/api/saved", json={"clip_id": 7})
    client.post("/api/voice/c7", content=WEBM, headers={"Content-Type": "audio/webm"})
    client.post("/api/voice/c7", content=WEBM + b"1", headers={"Content-Type": "audio/ogg"})
    files = list(main.state["voice"].dir.iterdir())
    assert len(files) == 1 and files[0].suffix == ".ogg"
    client.post("/api/saved/7/delete")
    assert client.get("/api/voice").json()["items"] == [] and list(main.state["voice"].dir.iterdir()) == []


def test_bad_recordings_are_refused(client):
    assert client.post("/api/voice/c7", content=WEBM, headers={"Content-Type": "text/html"}).status_code == 400
    assert client.post("/api/voice/c7", content=b"", headers={"Content-Type": "audio/webm"}).status_code == 400
    assert client.post("/api/voice/..%2Fx", content=WEBM, headers={"Content-Type": "audio/webm"}).status_code in (404, 405)
    assert client.post("/api/voice/cabc", content=WEBM, headers={"Content-Type": "audio/webm"}).status_code == 404
    assert client.get("/api/voice/c99").status_code == 404
    assert client.post("/api/voice/c99/text", json={"send": True}).status_code == 404


def test_voice_needs_login(anon):
    assert anon.get("/api/voice").status_code == 401
    assert anon.post("/api/voice/c7", content=WEBM, headers={"Content-Type": "audio/webm"}).status_code == 401
