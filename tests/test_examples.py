import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_examples import build  # noqa: E402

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
