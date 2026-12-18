from app.pair import from_tags, in_competition, main_moves


def test_hashtags_give_moves_and_a_position():
    ms, pos = from_tags(["kimuratrap", "halfguard", "submission", "adcc"])
    assert "kimura trap" in ms
    assert pos == "half guard"


def test_the_most_named_move_wins():
    text = "the kimura is great. you can also armbar them but the kimura from here with the kimura grip"
    assert main_moves(text) == ["kimura"]
    assert main_moves("nothing about any move at all") == []


class Clip:
    def clip(self, cid):
        return {"id": cid, "video_id": 1, "start": 60, "end": 120, "course": "X", "text": "the kimura, then the kimura again"}


class Tags:
    def __init__(self, row=None):
        self.row = row

    def get(self, ids):
        return {i: self.row for i in ids} if self.row else {}


class NoMatches:
    def matches(self, query, athlete="", source="", limit=5):
        return []


class SomeMatches:
    def matches(self, query, athlete="", source="", limit=5):
        return [{"id": "x1", "tags": ["kimura"], "text": "kimura from closed guard"},
                {"id": "x2", "tags": ["kimura", "halfguard"], "text": "a kimura"}]


def test_says_so_when_there_is_no_competition_side():
    got = in_competition(Clip(), Tags(), NoMatches(), 7)
    assert got["moves"] == ["kimura"] and got["items"] == []
    assert got["missing"] == "No competition clips of the kimura yet, only lessons."


def test_same_position_comes_first():
    got = in_competition(Clip(), Tags(("half guard", "submission", "kimura from half guard", 5)), SomeMatches(), 7)
    assert [h["id"] for h in got["items"]] == ["x2", "x1"]
    assert got["items"][0]["why"] == "same move, same position" and "missing" not in got


def test_tags_that_run_a_move_into_what_you_do_with_it():
    from app.pair import from_tags
    found, where = from_tags("saddleentry rncsubmission slx".split())
    assert {"inside sankaku", "rear naked choke", "single leg x"} <= set(found)
    assert from_tags(["halfguardpass"])[1] == "half guard"
