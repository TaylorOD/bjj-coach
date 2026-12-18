import sqlite3

from app.taught import Taught, tags_for


def make(tmp_path):
    l = sqlite3.connect(tmp_path / "lessons.sqlite")
    l.execute("create virtual table lessons using fts5(id unindexed, video, start unindexed, end unindexed, title, description, tags)")
    rows = [("a", "Gordon/Vol1.mp4", 10, 90, "Kimura from half guard"), ("b", "Gordon/Vol1.mp4", 300, 400, "Kimura again"),
            ("c", "Danaher/Vol2.mp4", 50, 120, "Kimura trap"), ("d", "Craig/Vol3.mp4", 5, 60, "Heel hook")]
    l.executemany("insert into lessons values (?,?,?,?,?,'','')", rows)
    l.commit()
    t = sqlite3.connect(tmp_path / "lesson-tags.sqlite")
    t.execute("create table links (id text, tag text, score integer, phrase text, primary key(id,tag))")
    t.executemany("insert into links values (?,?,?,?)", [("a", "kimura", 90, "kimura"), ("b", "kimura", 95, "kimura"),
                                                       ("c", "kimura", 40, "kimura"), ("d", "heelhook", 80, "heel hook")])
    t.commit()


def test_best_chapter_per_video(tmp_path):
    make(tmp_path)
    total, found = Taught(tmp_path).chapters("kimura")
    assert total == 3
    # b beats a in the same video, so a is left out
    assert [c["id"] for c in found] == ["b", "c"]
    assert found[0]["rel"] == "Gordon/Vol1.mp4" and found[0]["start"] == 300


def test_names_with_spaces_and_hashtags(tmp_path):
    make(tmp_path)
    assert Taught(tmp_path).chapters("heel hook")[0] == 1
    assert Taught(tmp_path).chapters("#heelhook")[0] == 1
    assert tags_for("#kimuratrap") == ["kimuratrap"]


def test_no_scan_yet(tmp_path):
    assert Taught(tmp_path).chapters("kimura") == (0, [])
