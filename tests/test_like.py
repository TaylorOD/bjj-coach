import json
import sys
from pathlib import Path

from app.like import like_clip, like_example, person

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_examples import build_export  # noqa: E402

from app.examples import Examples  # noqa: E402


class Tags:
    def __init__(self, rows):
        self.rows = rows

    def get(self, clips):
        return {c: self.rows[c] for c in clips if c in self.rows}


def test_person():
    assert person("Craig Jones / Just Stand Up") == "Craig Jones"
    assert person("YouTube / Knight Jiu Jitsu") == "Knight Jiu Jitsu"


def test_same_move_from_someone_else_first_and_each_exchange_once(index):
    clips = {
        11: (3, 300, 360, "kimura from closed guard"),        # the one we start from, Damien Anderson
        20: (3, 330, 390, "kimura from closed guard again"),  # same exchange, next window
        21: (3, 900, 960, "kimura from closed guard later"),  # same course, later on
        22: (1, 30, 90, "kimura trap from closed guard"),     # Craig Jones
        23: (4, 10, 70, "heel hook from saddle"),             # Jacob Couch, a different move
    }
    index.CLIPS = clips
    index.search = lambda q, only="", n=30, source="": [index.describe(c, *clips[c]) for c in (11, 20, 23, 21, 22)]
    tags = Tags({11: ("closed guard", "submission", "kimura", 4), 22: ("closed guard", "submission", "kimura trap", 4),
                 23: ("leg entanglement", "submission", "heel hook", 4)})
    got = like_clip(index, tags, 11)
    assert [h["id"] for h in got] == [22, 23, 21]
    assert got[0]["why"] == "same move, same position, someone else"
    assert 20 not in [h["id"] for h in got]


def test_examples_like_share_tags_and_skip_the_same_moment(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    clip = lambda i, t, tags: {"id": i, "note": "n", "hashtags": tags, "startingTimestamp": t, "endingTimestamp": t + 5, "url": "u"}
    games = [{"id": "m1", "title": "A vs B", "footageType": "Competition", "videoURL": "https://youtu.be/CCCCCCCCCCC",
              "videoId": "CCCCCCCCCCC", "url": "u",
              "clips": [clip("c1", 100, ["kimura", "closedguard"]), clip("c2", 110, ["kimura", "closedguard"])]},
             {"id": "m2", "title": "C vs D", "footageType": "Competition", "videoURL": "https://youtu.be/DDDDDDDDDDD",
              "videoId": "DDDDDDDDDDD", "url": "u", "clips": [clip("c3", 50, ["kimura", "closedguard"]),
                                                             clip("c4", 80, ["armbar"])]}]
    (d / "export.jsonl").write_text("\n".join(json.dumps(g) for g in games), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    got = like_example(Examples(tmp_path), "c1")
    assert [h["id"] for h in got] == ["xc3"] and "#kimura" in got[0]["why"]


def test_like_route(client):
    assert client.get("/api/like/abc").status_code == 404
    assert client.get("/api/like/999").status_code == 404
