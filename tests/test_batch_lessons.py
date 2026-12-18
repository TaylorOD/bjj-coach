from scripts.batch_lessons import inventory, process, run, running
from scripts.build_lessons import build, chapters
import sqlite3

import pytest


def piece(a, b):
    return dict(first=a, last=b, title="Foot sweep", description="Take the foot.", tags=["sweep"])


def test_retry_renumbers_each_half_and_restores_the_offset():
    def predict(batch):
        if len(batch.splitlines()) == 4:
            return [piece(1, 3), piece(3, 4)]
        assert batch.startswith("1. ")
        return [piece(1, 2)]
    lines = [(i, i+1, f"line {i}") for i in range(4)]
    assert [c[:2] for c in chapters(lines, predict, 2)] == [(0, 2), (2, 4)]


def test_persistent_bad_ranges_stop():
    with pytest.raises(ValueError):
        list(chapters([(0, 1, "a"), (1, 2, "b")], lambda _: [piece(0, 5)], 2))


def test_resume_with_public_videos_last(tmp_path):
    db = sqlite3.connect(":memory:")
    root = tmp_path / "transcripts"
    (root / "YouTube").mkdir(parents=True)
    (root / "YouTube" / "public.txt").touch()
    lesson = root / "one.txt"
    lesson.write_text("[00:00:01 to 00:00:05] foot sweep\n")
    empty = root / "empty.txt"
    empty.touch()
    public = root / "YouTube" / "public.txt"
    assert inventory(root, db) == ([empty, lesson, public], 0)
    build(db, root, lesson, lambda _: [piece(1, 1)])
    assert inventory(root, db) == ([empty, public], 1)
    assert process(db, root, empty, print) == ("empty", 0)


def test_local_model_outage(tmp_path, monkeypatch):
    path = tmp_path / "lesson.txt"
    path.write_text("# damaged: yes\n[00:00:01 to 00:00:05] foot sweep\n")
    waits = []
    monkeypatch.setattr("scripts.batch_lessons.time.sleep", waits.append)

    def flaky(*args, **kwargs):
        if len(waits) < 2:
            raise ConnectionRefusedError()
        return 1

    assert process(None, tmp_path, path, lambda *a, **kw: None, flaky) == ("partial", 1)
    assert waits == [15, 30]


def test_lock_and_pause(tmp_path):
    (tmp_path / "transcripts").mkdir()
    (tmp_path / "transcripts" / "a.txt").touch()
    with running(tmp_path):
        with pytest.raises(sqlite3.OperationalError):
            run(tmp_path)
    (tmp_path / "pause-lessons").touch()
    run(tmp_path)
    assert '"paused"' in (tmp_path / "lesson-progress.jsonl").read_text()


def test_intros_with_nothing_to_teach_dont_stop_the_batch(tmp_path, monkeypatch):
    import scripts.batch_lessons as batch
    (tmp_path / "transcripts").mkdir()
    for i in range(7):
        (tmp_path / "transcripts" / f"intro {i}.txt").write_text("[00:00:01 to 00:00:05] welcome\n")

    def nothing(*args, **kwargs):
        raise ValueError("No teaching moments found. Keeping any previous draft.")
    monkeypatch.setattr(batch, "process", nothing)
    run(tmp_path)
    assert '"finished"' in (tmp_path / "lesson-progress.jsonl").read_text()
