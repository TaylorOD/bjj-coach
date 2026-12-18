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


def add_topics(tmp_path, rows):
    t = sqlite3.connect(tmp_path / "lesson-topics.sqlite")
    t.execute("create table topics(id text primary key,tags text,direct_count integer,digest text)")
    t.executemany("insert into topics values (?,?,?,'')", rows)
    t.commit()


def test_direct_topics_come_first(tmp_path):
    make(tmp_path)
    l = sqlite3.connect(tmp_path / "lessons.sqlite")
    l.execute("insert into lessons values ('e','Lachlan/Vol4.mp4',0,50,'Rolling kimura entries','','')")
    l.commit()
    # c is direct, a is only touched on, e is rollingkimura which isnt kimura, d is heel hook
    add_topics(tmp_path, [("a", "halfguard, underhook, kimura", 2), ("c", "kimura, trap", 1),
                          ("e", "rollingkimura, back", 2), ("d", "heelhook, leglock", 1)])
    total, found = Taught(tmp_path).chapters("kimura")
    assert total == 3
    # a beats b in the Gordon video because a is in the topics and b only in the spoken scan
    assert [c["id"] for c in found] == ["c", "a"]
    assert found[0]["direct"] and not found[1]["direct"]


def test_topics_without_spoken(tmp_path):
    l = sqlite3.connect(tmp_path / "lessons.sqlite")
    l.execute("create virtual table lessons using fts5(id unindexed, video, start unindexed, end unindexed, title, description, tags)")
    l.execute("insert into lessons values ('d','Craig/Vol3.mp4',5,60,'Heel hook','','')")
    l.commit()
    l.close()
    add_topics(tmp_path, [("d", "heelhook, leglock", 1)])
    total, found = Taught(tmp_path).chapters("heel hook")
    assert total == 1 and found[0]["id"] == "d" and found[0]["phrase"] == ""
