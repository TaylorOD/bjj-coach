import sqlite3

import pytest

from scripts.build_lessons import build, chapters, search


def part(first, last, title="Americana from mount"):
    return dict(first=first, last=last, title=title, description="Keep the elbow bent.", tags=["americana"])


def transcript(path):
    path.write_text("# source: test.mp4\n"
                    "[00:00:00 to 00:00:06] Welcome back.\n"
                    "[00:00:06 to 00:00:17] We start in mount.\n"
                    "[00:00:17 to 00:01:23] Here is the americana.\n"
                    "[00:01:23 to 00:01:43] Now try this variation.\n", encoding="utf8")
    return path


def test_search_alias_and_replace_one_video(tmp_path):
    db = sqlite3.connect(":memory:")
    a = transcript(tmp_path / "lesson.mp4.txt")
    b = transcript(tmp_path / "another.mp4.txt")
    for path in [a, b]:
        assert build(db, tmp_path, path, lambda _: [part(2, 3), part(4, 4)]) == 2
    before = db.execute("select id from lessons where video='lesson.mp4' and start=6").fetchone()
    build(db, tmp_path, a, lambda _: [part(2, 4)])
    found = search(db, "keylock")
    assert len(found) == 3
    assert ("lesson.mp4", 6, 103, "Americana from mount", "Keep the elbow bent.") in found
    assert db.execute("select id from lessons where video='lesson.mp4'").fetchone() == before
    assert search(db, "foot sweep") == []
    assert search(db, "?!") == []


@pytest.mark.parametrize("bad", [[], [part(0, 2)], [part(2, 5)], [part(2, 3), part(3, 4)],
                                 [part(3, 2)], [part(1, 2, "")], [part(1, 2) | {"tags": []}]])
def test_bad_draft_keeps_previous_result(tmp_path, bad):
    db = sqlite3.connect(":memory:")
    path = transcript(tmp_path / "lesson.txt")
    build(db, tmp_path, path, lambda _: [part(2, 3)])
    with pytest.raises(ValueError):
        build(db, tmp_path, path, lambda _: bad)
    assert len(search(db, "americana")) == 1


def test_topic_continues_across_batches():
    lines = [(i, i + 1, f"Line {i}") for i in range(110)]
    answers = iter([[part(1, 80), part(81, 100)], [part(1, 30)]])
    results = list(chapters(lines, lambda _: next(answers)))
    assert [r[:2] for r in results] == [(0, 80), (80, 110)]


def test_only_owned_transcripts(tmp_path):
    root = tmp_path / "transcripts"
    (root / "YouTube").mkdir(parents=True)
    for p in [root / "YouTube" / "public.txt", tmp_path / "outside.txt"]:
        with pytest.raises(ValueError):
            build(None, root, transcript(p), lambda _: pytest.fail("Unexpected model call"))


def test_skips_course_overview_and_keeps_only_the_spoken_evidence(tmp_path):
    db = sqlite3.connect(":memory:")
    path = transcript(tmp_path / "lesson.txt")
    build(db, tmp_path, path, lambda _: [part(1, 1, "Overview of body lock instruction"), part(2, 3)])
    assert db.execute("select transcript from lessons join speech using(id)").fetchall() == [
        ("We start in mount. Here is the americana.",)]
    build(db, tmp_path, path, lambda _: [part(3, 3)])
    assert db.execute("select transcript from speech").fetchall() == [("Here is the americana.",)]


def test_a_zero_length_line_is_skipped_not_fatal():
    lines = [(0, 5, "Welcome"), (5, 5, "okay"), (5, 40, "Now the americana")]
    got = list(chapters(lines, lambda _: [part(1, 1), part(2, 2), part(3, 3)]))
    assert [g[:2] for g in got] == [(0, 5), (5, 40)]
