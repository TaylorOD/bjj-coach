import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_examples import build, build_export  # noqa: E402

from app.examples import Examples

PAGES = [
    {"url": "https://outlierdb.com/matches/m1", "kind": "match", "id": "m1", "title": "Kade Ruotolo vs PJ Barch",
     "description": "", "youtube": "AAAAAAAAAAA", "start": None},
    {"url": "https://outlierdb.com/sequences/s1?type=sequence", "kind": "sequence", "id": "s1",
     "title": "Kade Ruotolo vs PJ Barch #frontheadlockentry #snapdown (4:03–4:07)",
     "description": "Kade snaps down into a front headlock and goes for the guillotine…", "youtube": "", "start": None},
    {"url": "https://outlierdb.com/sequences/s2?type=sequence", "kind": "sequence", "id": "s2",
     "title": "Somebody vs Nobody #kimura (1:00–1:20)", "description": "Kimura from north south", "youtube": "", "start": None},
    {"url": "https://outlierdb.com/sequences/r1?type=resource", "kind": "resource", "id": "r1",
     "title": "Kimura System by Craig Jones #technique #kimura (2:19)", "description": "Hide the arm? Switch to the armbar.",
     "youtube": "BBBBBBBBBBB", "start": 139},
]


def make(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    (d / "pages.jsonl").write_text("\n".join(json.dumps(p) for p in PAGES), encoding="utf-8")
    build(d / "pages.jsonl", d / "examples.sqlite")
    return Examples(tmp_path)


def test_sequence_gets_its_video_and_times_from_the_match(tmp_path):
    hits = make(tmp_path).find("front headlock")
    assert hits[0]["video"] == "Kade Ruotolo vs PJ Barch"
    assert hits[0]["youtube"] == "AAAAAAAAAAA" and (hits[0]["start"], hits[0]["end"]) == (243, 247)
    assert hits[0]["course"] == "In competition"


def test_playable_ones_come_first_and_breakdowns_keep_their_start(tmp_path):
    hits = make(tmp_path).find("kimura when they hide the arm")
    assert hits[0]["id"] == "xr1" and hits[0]["start"] == 139 and hits[0]["course"] == "Breakdown"
    assert {h["id"] for h in hits} == {"xr1", "xs2"}


def test_no_database_means_no_examples(tmp_path):
    assert Examples(tmp_path).find("kimura") == []


def test_full_export_keeps_every_clip_with_its_note_and_video(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    match = {"title": "PJ Barch vs Kade Ruotolo", "footageType": "Competition", "videoURL": "https://youtu.be/CCCCCCCCCCC",
             "videoId": "CCCCCCCCCCC", "instructor": None, "url": "https://outlierdb.com/matches/m9",
             "clips": [{"id": "c1", "note": "PJ hits a nice foot sweep to enter the front headlock.",
                        "hashtags": ["standing", "footsweep"], "startingTimestamp": 379, "endingTimestamp": 384, "url": "u1"}]}
    paid = {"title": "Systematically Attacking The Back", "footageType": "Resource", "videoURL": "https://bjjfanatics.com/x",
            "videoId": "/x", "instructor": "Gordon Ryan", "url": "u",
            "clips": [{"id": "c2", "note": "Foot sweep from the back…", "hashtags": ["resource", "footsweep"],
                       "startingTimestamp": 30, "endingTimestamp": None, "url": "u2"}]}
    (d / "export.jsonl").write_text(json.dumps(match) + "\n" + json.dumps(paid), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    hits = Examples(tmp_path).find("foot sweep")
    assert hits[0]["youtube"] == "CCCCCCCCCCC" and (hits[0]["start"], hits[0]["end"]) == (379, 384)
    assert hits[0]["course"] == "In competition" and "front headlock" in hits[0]["text"]
    assert hits[1]["youtube"] == "" and hits[1]["who"] == "Gordon Ryan" and hits[1]["tags"] == ["footsweep"]


def test_one_card_per_video_with_its_other_moments(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    clips = [{"id": f"c{i}", "note": f"foot sweep detail {i}", "hashtags": ["footsweep"], "startingTimestamp": t,
              "endingTimestamp": t + 20, "url": "u"} for i, t in enumerate([98, 216, 68, 175, 26])]
    one = {"title": "How to hit a foot sweep", "footageType": "Resource", "videoURL": "https://youtu.be/DDDDDDDDDDD",
           "videoId": "DDDDDDDDDDD", "instructor": "Someone", "url": "u", "clips": clips}
    two = {"title": "A vs B", "footageType": "Competition", "videoURL": "https://youtu.be/EEEEEEEEEEE",
           "videoId": "EEEEEEEEEEE", "instructor": None, "url": "u",
           "clips": [{"id": "m1", "note": "nice foot sweep", "hashtags": ["footsweep"], "startingTimestamp": 40,
                      "endingTimestamp": 45, "url": "u"}]}
    (d / "export.jsonl").write_text(json.dumps(one) + "\n" + json.dumps(two), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    hits = Examples(tmp_path).find("foot sweep")
    assert len(hits) == 2 and len({h["youtube"] for h in hits}) == 2
    lesson = next(h for h in hits if h["youtube"] == "DDDDDDDDDDD")
    assert len(lesson["more"]) == 4
    assert [m["start"] for m in lesson["more"]] == sorted(m["start"] for m in lesson["more"])
