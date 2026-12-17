import time

import pytest

from app import config, main
from app.auth import Limiter, Tokens, check_password, hash_password
from tests.conftest import PASSWORD


def test_hash_and_check():
    h = hash_password("hunter2 hunter2")
    assert h.startswith("scrypt$") and "hunter2" not in h
    assert check_password("hunter2 hunter2", h)
    assert not check_password("hunter3 hunter3", h)
    assert not check_password("x", "garbage")


def test_tokens():
    t = Tokens(b"k" * 32)
    good = t.make()
    assert t.valid(good)
    assert not Tokens(b"other key 32 bytes long........").valid(good)
    assert not t.valid(good[:-2] + "aa")
    assert not t.valid(t.make(days=-1))
    assert not t.valid("") and not t.valid("a.b.c")


def test_limiter(monkeypatch):
    lim = Limiter(per_address=2, overall=3)
    lim.miss("a"); lim.miss("a")
    assert lim.blocked("a") and not lim.blocked("b")
    lim.miss("b")
    assert lim.blocked("c")  # three wrong overall blocks everyone
    later = time.time() + 3601
    monkeypatch.setattr(time, "time", lambda: later)
    assert not lim.blocked("a")


def test_api_needs_login(anon):
    for path in ["/api/info", "/api/search?q=x", "/api/context/7"]:
        assert anon.get(path).status_code == 401
    assert anon.post("/api/chat", json={"q": "x"}).status_code == 401
    # the page itself loads so you can log in
    assert anon.get("/").status_code == 200


def test_login(anon):
    assert anon.post("/api/login", json={"password": "nope"}).status_code == 401
    token = anon.post("/api/login", json={"password": PASSWORD}).json()["token"]
    assert anon.get("/api/info", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert anon.get("/api/info", params={"t": token}).status_code == 200


def test_login_rate_limit(anon):
    for _ in range(5):
        anon.post("/api/login", json={"password": "nope"})
    # even the right password is refused for a while
    assert anon.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_wont_start_without_a_password(index, monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setattr(config, "PASSWORD_HASH", "")
    monkeypatch.setattr(config, "NO_LOGIN", False)
    main.state.clear()
    main.state["index"] = index
    with pytest.raises(RuntimeError):
        with TestClient(main.app):
            pass
    main.state.clear()
