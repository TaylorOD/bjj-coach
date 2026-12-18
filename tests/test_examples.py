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


def test_matches_keep_athletes_event_and_gi(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    clip = lambda i, t: {"id": i, "note": "foot sweep", "hashtags": ["footsweep", "adcc"], "startingTimestamp": t,
                         "endingTimestamp": t + 5, "url": "u"}
    a = {"id": "m1", "title": "PJ Barch vs Kade Ruotolo", "footageType": "Competition", "sport": "No Gi BJJ",
         "player1": "PJ Barch", "player2": "Kade Ruotolo", "date": "2022-09-27T00:00:00.000Z",
         "videoURL": "https://youtu.be/CCCCCCCCCCC", "videoId": "CCCCCCCCCCC", "url": "u", "clips": [clip("c1", 379), clip("c2", 500)]}
    # a second match in the same event video, with nothing known but the title
    b = {"id": "m2", "title": "A vs B", "footageType": "Competition", "sport": "Wrestling",
         "videoURL": "https://youtu.be/CCCCCCCCCCC", "videoId": "CCCCCCCCCCC", "url": "u", "clips": []}
    (d / "export.jsonl").write_text(json.dumps(a) + "\n" + json.dumps(b), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    ex = Examples(tmp_path)
    m = ex.match("m1")
    assert (m["player1"], m["player2"], m["event"], m["date"], m["gi"], m["result"]) == \
        ("PJ Barch", "Kade Ruotolo", "ADCC", "2022-09-27", "no gi", "")
    assert ex.match("m2")["event"] == "" and ex.match("m2")["gi"] == "" and ex.match("m2")["player1"] == ""
    assert [g["id"] for g in ex.on_youtube("CCCCCCCCCCC")] == ["m2", "m1"]
    hit = ex.find("foot sweep")[0]
    assert hit["match"] == "m1" and hit["game"]["event"] == "ADCC" and len(hit["more"]) == 1


def test_old_database_without_matches_still_works(tmp_path):
    import sqlite3
    d = tmp_path / "outlierdb"
    d.mkdir()
    db = sqlite3.connect(d / "examples.sqlite")
    db.executescript("""create table ex (id text primary key, kind text, title text, who text, tags text,
        description text, youtube text, start integer, end integer, url text);
        create virtual table ex_fts using fts5(title, who, tags, words, description, content='');
        insert into ex values ('r1', 'resource', 'Kimura', '', 'kimura', 'hide the arm', 'BBBBBBBBBBB', 1, 9, 'u');
        insert into ex_fts (rowid, title, who, tags, words, description) values (1, 'Kimura', '', 'kimura', 'kimura', '');""")
    db.commit(); db.close()
    ex = Examples(tmp_path)
    hit = ex.find("kimura")[0]
    assert hit["game"] is None and hit["match"] is None
    assert ex.on_youtube("BBBBBBBBBBB") == []


def test_match_page_has_clips_in_order(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    clip = lambda i, t, tags: {"id": i, "note": f"note {i}", "hashtags": tags, "startingTimestamp": t,
                               "endingTimestamp": t + 5, "url": "u"}
    a = {"id": "m1", "title": "PJ Barch vs Kade Ruotolo", "footageType": "Competition", "sport": "No Gi BJJ",
         "videoURL": "https://youtu.be/CCCCCCCCCCC", "videoId": "CCCCCCCCCCC", "url": "u",
         "clips": [clip("c2", 500, ["guillotine", "technique"]), clip("c1", 379, ["footsweep"])]}
    b = {"id": "m2", "title": "A vs B", "footageType": "Competition", "sport": "Gi BJJ",
         "videoURL": "https://www.flograppling.com/video/1-a-vs-b", "url": "u", "clips": []}
    (d / "export.jsonl").write_text(json.dumps(a) + "\n" + json.dumps(b), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    ex = Examples(tmp_path)
    page = ex.match_page("m1")
    assert [c["start"] for c in page["clips"]] == [379, 500] and page["clips"][1]["tags"] == ["guillotine"]
    empty = ex.match_page("m2")
    assert empty["clips"] == [] and "flograppling" in empty["video_url"]
    assert ex.match_page("nope") is None


def test_who_does_the_move():
    from app.examples import doer
    assert doer("PJ has a standing underhook and hits a foot sweep on Kade", "PJ Barch", "Kade Ruotolo") == "PJ Barch"
    assert doer("Kade snaps down to the front headlock", "PJ Barch", "Kade Ruotolo") == "Kade Ruotolo"
    assert doer("Barch defends well, Ruotolo keeps attacking", "PJ Barch", "Kade Ruotolo") == "PJ Barch"
    assert doer("A nice scramble from both", "PJ Barch", "Kade Ruotolo") == ""
    assert doer("From side control, Kade goes into ground and pound forcing PJ to turn", "PJ Barch", "Kade Ruotolo") == "Kade Ruotolo"
    assert doer("After a scramble Kade and PJ end up standing", "PJ Barch", "Kade Ruotolo") == ""


def test_athlete_and_event_pages(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    clip = lambda i, note: {"id": i, "note": note, "hashtags": ["footsweep", "adcc"], "startingTimestamp": 10,
                            "endingTimestamp": 15, "url": "u"}
    games = [
        {"id": "m1", "title": "PJ Barch vs Kade Ruotolo", "player1": "PJ Barch", "player2": "Kade Ruotolo",
         "footageType": "Competition", "sport": "No Gi BJJ", "date": "2022-09-27", "url": "u",
         "clips": [clip("c1", "PJ hits a foot sweep on Kade"), clip("c2", "Kade takes the back of PJ"),
                   clip("c3", "Both go for a scramble")]},
        {"id": "m2", "title": "Myoungkyn Choi vs PJ Barch", "footageType": "Competition", "sport": "No Gi BJJ",
         "date": "2022-06-18", "url": "u", "clips": [clip("c4", "Barch passes")]},
        {"id": "m3", "title": "João Silva vs Someone Else", "footageType": "Competition", "sport": "Gi BJJ", "url": "u",
         "clips": []},
    ]
    (d / "export.jsonl").write_text("\n".join(json.dumps(g) for g in games), encoding="utf-8")
    build_export(d / "export.jsonl", d / "examples.sqlite")
    ex = Examples(tmp_path)
    a = ex.athlete("pj barch")
    assert [g["id"] for g in a["matches"]] == ["m1", "m2"] and a["matches"][1]["opponent"] == "Myoungkyn Choi"
    assert [h["id"] for h in a["doing"]] == ["xc1", "xc4"] and [h["id"] for h in a["unclear"]] == ["xc3"]
    # the other spelling of Choi finds the same person
    assert [g["id"] for g in ex.athlete("Myoungkyu Choi")["matches"]] == ["m2"]
    assert ex.athlete("Tye Ruotolo") is None
    found = ex.find_people("joao")
    assert found["athletes"][0]["name"] == "João Silva"
    assert ex.find_people("adc")["events"][0] == {"name": "ADCC", "matches": 2}
    assert [g["id"] for g in ex.event("ADCC")["matches"]] == ["m1", "m2"]
    assert ex.find_people("adcc")["events"][0]["name"] == "ADCC"
    assert ex.event("Nope") is None
