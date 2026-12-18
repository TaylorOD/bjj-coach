import sqlite3
from contextlib import closing

from app.evidence import Evidence
from app.examples import Examples
from scripts.lesson_tags import Vocabulary, scan
from scripts.build_lessons import build


def test_whole_words_aliases_and_evidence():
    v = Vocabulary(["heelhook", "hook", "armbar", "kneecut", "bodylock", "bodylockpass", "singleleg", "singlelegx"])
    assert {r[1] for r in v.assign("Knee slice", "", "knee cut", "Try a knee slide.")} == {"kneecut"}
    assert {r[1] for r in v.assign("Heel hook", "", "heel hook", "Use a heel hook.")} == {"heelhook"}
    assert not v.assign("Armbar", "", "armbar", "An armbarometer.")
    assert not v.assign("Body lock", "", "body lock", "A tight waist instead of a body lock.")
    assert not v.assign("Armbar", "", "armbar", "Keep the hands together.")
    assert {r[1] for r in v.assign("Single leg X", "", "single leg x", "Enter single leg X.")} == {"singlelegx"}


def test_scan_search_rebuild_and_remove(tmp_path, index):
    folder = tmp_path / "outlierdb"
    folder.mkdir()
    (folder / "tags.txt").write_text("# Example\nkneecut\t21\nheelhook\t12\n")
    path = tmp_path / index.videos[2][0]
    path = path.with_name(path.name + ".txt")
    path.parent.mkdir(parents=True)
    path.write_text("[00:00:00 to 00:02:00] " + "Details. " * 210 + "Try a knee slice.\n")

    def predict(_):
        return [dict(first=1, last=1, title="Knee cut", description="Cut the knee", tags=["knee cut"])]
    with closing(sqlite3.connect(tmp_path / "lessons.sqlite")) as db:
        build(db, tmp_path, path, predict)
        ev = Evidence(tmp_path, index, Examples(tmp_path))
        assert ev.lessons("kneecut")[0]["shared_tags"] == []
        assert scan(tmp_path)["tagged"] == 1
        assert scan(tmp_path)["updated"] == 0
        hit, = ev.lessons("kneecut")
        assert hit["shared_tags"] == ["kneecut"] and "knee slice" in hit["text"]
        assert ev.lessons("kneecut", only="Craig") == []
        assert ev.lessons("knee cut from half guard") == []
        assert db.execute("select tags from lessons").fetchone()[0] == "knee cut"
        path.write_text("[00:00:00 to 00:02:00] Try a different move.\n")
        build(db, tmp_path, path, predict)
        assert ev.lessons("kneecut") == []
        assert scan(tmp_path)["unclassified"] == 1
        with db:
            db.execute("delete from lessons")
        assert scan(tmp_path)["scanned"] == 0


def test_compact_tags_work_for_named_athletes(tmp_path, index):
    from test_evidence import library
    ev = library(tmp_path, index)
    assert len(ev.matches("bodylockpass", "Gordon Ryan")) == 2
    assert not ev.matches("body lock pass from half guard", "Gordon Ryan")
