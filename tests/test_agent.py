import json
from types import SimpleNamespace as NS

from app.agent import Coach


def chunk(content=None, calls=None):
    return NS(choices=[NS(delta=NS(content=content, tool_calls=calls))])


def call(i, name, args, id_="call"):
    return NS(index=i, id=f"{id_}{i}", function=NS(name=name, arguments=json.dumps(args)))


class FakeModel:
    """Plays back a script of rounds, and remembers what it was sent."""

    def __init__(self, rounds):
        self.rounds, self.sent = rounds, []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.sent.append({**kw, "messages": list(kw["messages"])})
        return iter(self.rounds.pop(0))


def test_searches_then_answers(index):
    model = FakeModel([
        [chunk(calls=[call(0, "search_clips", {"query": "hooks from turtle", "instructor": "Gordon"})])],
        [chunk("Get your hooks in "), chunk("early [1].")],
    ])
    events = list(Coach(index, model, "m").answer("how do I take the back from turtle"))
    assert events[0] == {"tool": "search_clips", "args": {"query": "hooks from turtle", "instructor": "Gordon"}}
    assert events[1]["clips"][0]["id"] == 7
    assert "".join(e.get("text", "") for e in events) == "Get your hooks in early [1]."
    # the tool result went back to the model with the clip numbered
    tool_msg = model.sent[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["content"].startswith("[1] Gordon Ryan")


def test_read_more_and_bad_clip(index):
    clips = []
    coach = Coach(index, None, "m")
    coach.run_tool("search_clips", {"query": "turtle"}, clips)
    assert "More of clip [1]" in coach.run_tool("read_more", {"clip": 1}, clips)
    assert "no clip 5" in coach.run_tool("read_more", {"clip": 5}, clips)


def test_same_clip_keeps_its_number(index):
    clips = []
    coach = Coach(index, None, "m")
    coach.run_tool("search_clips", {"query": "a"}, clips)
    out = coach.run_tool("search_clips", {"query": "b"}, clips)
    assert len(clips) == 1 and out.startswith("[1]")


def test_list_courses(index):
    assert "Craig Jones / Just Stand Up (1 videos)" in Coach(index, None, "m").run_tool(
        "list_courses", {"instructor": "craig"}, [])


def test_last_round_cant_use_tools(index):
    rounds = [[chunk(calls=[call(0, "list_courses", {"instructor": "x"})])] for _ in range(5)] + [[chunk("done")]]
    model = FakeModel(rounds)
    list(Coach(index, model, "m").answer("loop forever"))
    assert model.sent[0]["tool_choice"] == "required"
    assert model.sent[-1]["tool_choice"] == "none"


def test_only_box_limits_searches(index):
    model = FakeModel([[chunk(calls=[call(0, "search_clips", {"query": "x"})])], [chunk("ok")]])
    events = list(Coach(index, model, "m").answer("q", only="Danaher"))
    assert events[0]["args"]["instructor"] == "Danaher"


def test_history_is_kept(index):
    model = FakeModel([[chunk(calls=[call(0, "search_clips", {"query": "kimura from bottom"})])], [chunk("ok")]])
    list(Coach(index, model, "m").answer("and from bottom?", [
        {"role": "user", "content": "kimura"}, {"role": "assistant", "content": "use both legs"}]))
    assert [m["role"] for m in model.sent[0]["messages"]] == ["system", "user", "assistant", "user"]


def test_searches_anyway_when_the_model_skips_tools(index):
    model = FakeModel([[chunk("from memory, no tools")], [chunk("grounded [1]")]])
    events = list(Coach(index, model, "m").answer("turtle back take"))
    assert events[0] == {"tool": "search_clips", "args": {"query": "turtle back take", "top_k": 8}}
    text = "".join(e.get("text", "") for e in events)
    assert text == "grounded [1]"


def test_fallback_search_keeps_the_subject(index):
    model = FakeModel([[chunk("no tools")], [chunk("ok")]])
    events = list(Coach(index, model, "m").answer("what if they roll away", [
        {"role": "user", "content": "back take from turtle"}, {"role": "assistant", "content": "hooks"}]))
    assert events[0]["args"]["query"] == "back take from turtle what if they roll away"


def test_flags_moves_the_library_never_names(index):
    assert index.missing_words("Mussolini lock") == ["mussolini"]
    assert index.missing_words("kimura from closed guard") == []
    assert index.missing_words("what does Couch do") == []  # in a course name
    clips = []
    out = Coach(index, None, "m").run_tool("search_clips", {"query": "Mussolini lock"}, clips)
    assert "ever says 'mussolini'" in out and "[1]" in out
    assert "ever says" not in Coach(index, None, "m").run_tool("search_clips", {"query": "kimura"}, [])


def test_pairing_searches_before_answer(tmp_path, index):
    from test_evidence import library, QUESTION
    model = FakeModel([[chunk("Lesson [1]. Two exchanges [3][4].")]])
    coach = Coach(index, model, "m", evidence=library(tmp_path, index))
    events = list(coach.answer(QUESTION))
    assert [e["tool"] for e in events if "tool" in e] == ["search_clips", "search_matches"]
    hits = events[3]["clips"]
    assert len(hits) == 4 and hits[0]["lesson"] and hits[2]["example"]
    assert "Get a body lock" in model.sent[0]["messages"][3]["content"]
    assert "[3] In competition" in model.sent[0]["messages"][-1]["content"]
    assert "No more context" in coach.run_tool("read_more", {"clip": 3}, hits)
    assert "excludes" in coach.run_tool("search_matches", {"query": "body lock"}, [], "mine")


def test_match_tool_keeps_numbers(tmp_path, index):
    from test_evidence import library
    model = FakeModel([[chunk(calls=[call(0, "search_matches", {"query": "body lock pass"})])],
                       [chunk("One attempt [1].")]])
    coach = Coach(index, model, "m", evidence=library(tmp_path, index))
    events = list(coach.answer("Show me Gordon doing this"))
    assert events[0]["args"]["athlete"] == "Gordon Ryan"
    hits = events[1]["clips"]
    assert len(hits) == 2
    assert coach.run_tool("search_matches", events[0]["args"], hits).startswith("[1]")
    assert len(hits) == 2
