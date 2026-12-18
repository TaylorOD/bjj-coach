import json
from types import SimpleNamespace

from app import main


class FakeClient:
    """Answers the two planning questions with canned JSON."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        text = json.dumps(self.answers.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def events(r):
    return [json.loads(l) for l in r.text.splitlines() if l]


def test_plan_is_built_saved_and_listed(client):
    main.state["coach"].client = FakeClient([
        {"title": "Turtle", "searches": ["hooks in from turtle", "seatbelt from turtle"]},
        {"title": "Taking the back from turtle", "steps": [
            {"clip": 1, "title": "Hooks in", "why": "the basic entry"},
            {"clip": 1, "title": "dupe", "why": "skipped"},
            {"clip": 9, "title": "not a clip", "why": "skipped"}]},
    ])
    out = events(client.post("/api/plans", json={"topic": "back takes from turtle"}))
    assert out[0] == {"status": "planning the searches"} and out[-1] == {"done": True}
    [p] = [e["plan"] for e in out if "plan" in e]
    assert p["title"] == "Taking the back from turtle" and [s["id"] for s in p["steps"]] == [7]
    assert p["steps"][0]["why"] == "the basic entry"

    assert client.get("/api/plans").json()[0]["count"] == 1
    assert client.get(f"/api/plans/{p['id']}").json()["steps"][0]["title"] == "Hooks in"
    client.post(f"/api/plans/{p['id']}/delete")
    assert client.get("/api/plans").json() == []
    assert client.get(f"/api/plans/{p['id']}").status_code == 404


def test_plan_error_when_the_model_picks_nothing(client):
    main.state["coach"].client = FakeClient([{"searches": ["x"]}, {"steps": []}])
    out = events(client.post("/api/plans", json={"topic": "x"}))
    assert any("error" in e for e in out) and client.get("/api/plans").json() == []


def test_plans_need_login(anon):
    assert anon.post("/api/plans", json={"topic": "x"}).status_code == 401


class FakeEvidence:
    def matches(self, query, athlete="", source="", limit=5):
        return [{"id": f"x{i}", "example": True, "video": f"A{i} vs B{i}", "text": f"back take number {i}",
                 "youtube": "CCCCCCCCCCC", "type": "youtube", "start": 10 * i, "end": 10 * i + 20, "course": "In competition"}
                for i in range(limit)][:5]


def test_plan_has_live_examples_a_drill_and_swaps(client):
    main.state["coach"].client = FakeClient([
        {"title": "Turtle", "searches": ["hooks in from turtle"]},
        {"title": "Back from turtle", "steps": [{"clip": 1, "title": "Hooks in", "why": "the entry"}],
         "drill": "Partner on turtle, you get both hooks in. Five each side, light resistance."},
    ])
    main.state["coach"].evidence = FakeEvidence()
    try:
        out = events(client.post("/api/plans", json={"topic": "back takes from turtle"}))
    finally:
        main.state["coach"].evidence = None
    p = next(e["plan"] for e in out if "plan" in e)
    assert [s.get("example", False) for s in p["steps"]] == [False, True, True, True]
    assert p["drill"].startswith("Partner on turtle") and p["spares"] == {"lesson": 0, "example": 2}

    swapped = client.post(f"/api/plans/{p['id']}/steps/2/swap").json()
    assert [s["id"] for s in swapped["steps"]] == [7, "x0", "x3", "x2"] and swapped["spares"]["example"] == 1
    again = client.get(f"/api/plans/{p['id']}").json()
    assert [s["id"] for s in again["steps"]] == [7, "x0", "x3", "x2"] and again["drill"]
    assert client.post(f"/api/plans/{p['id']}/steps/0/swap").status_code == 409  # no other lessons
    assert client.post(f"/api/plans/{p['id']}/steps/9/swap").status_code == 404
    client.post(f"/api/plans/{p['id']}/steps/1/swap")
    assert client.post(f"/api/plans/{p['id']}/steps/1/swap").status_code == 409
