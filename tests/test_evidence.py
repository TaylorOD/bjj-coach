from scripts.build_examples import SCHEMA, add
from scripts.build_lessons import build
from app.evidence import Evidence
from app.examples import Examples
import sqlite3

QUESTION = "Show me how Gordon teaches the body lock pass, then show me five examples of him actually doing it in competition."


def library(tmp_path, index):
    root = tmp_path / "transcripts"
    path = root / (index.videos[2][0] + ".txt")
    path.parent.mkdir(parents=True)
    path.write_text("[00:00:12 to 00:00:55] Get a body lock before passing.\n", encoding="utf8")
    with sqlite3.connect(tmp_path / "lessons.sqlite") as db:
        build(db, root, path, lambda _: [dict(first=1, last=1, title="Front body lock",
                                              description="Generated summary", tags=["body lock pass"])])
    folder = tmp_path / "outlierdb"
    folder.mkdir()
    with sqlite3.connect(folder / "examples.sqlite") as db:
        db.executescript(SCHEMA)
        for i, (start, note) in enumerate([
            (52, "Gordon is working to pass with a body lock."),
            (64, "Gordon uses a body lock pass to reach side control."),
            (210, "Craig uses a body lock pass on Gordon."),
            (310, "Gordon tries to defend the body lock pass."),
            (405, "The top player uses a body lock pass."),
            (522, "Gordon tries a body lock pass. Craig recovers guard."),
            (641, "Gordon uses a body lock pass."),
        ]):
            add(db, (str(i), "resource" if i == 6 else "sequence", "Gordon Ryan vs Craig Jones",
                     "", "bodylockpass", note, "abcdefghijk", start, start + 18, ""), ["bodylockpass"])
    return Evidence(tmp_path, index, Examples(tmp_path))


def test_gordon_question(tmp_path, index):
    ev = library(tmp_path, index)
    lesson, = ev.lessons(QUESTION)
    assert lesson["video_id"] == 2 and lesson["start"] == 12
    assert lesson["text"] == "Get a body lock before passing."
    hits = ev.matches(QUESTION, "Gordon Ryan")
    assert len(hits) == 2
    assert sorted(h["start"] for h in hits)[0] in (52, 64)
    assert max(h["start"] for h in hits) == 522
    assert [h["start"] for h in ev.matches(QUESTION, "Craig")] == [210]


def test_limits(tmp_path, index):
    ev = library(tmp_path, index)
    assert ev.lessons(QUESTION, source="youtube") == []
    assert ev.lessons(QUESTION, only="Craig") == []
    assert ev.matches(QUESTION, source="mine") == []
    assert ev.matches(QUESTION, "Nicky Ryan") == []
    assert ev.matches("foot sweep") == []
    assert ev.matches("?!") == []
    assert ev.matches("body lock pass", limit=1)[0]["kind"] == "match"


def test_optional_data(tmp_path, index):
    ev = Evidence(tmp_path, index, Examples(tmp_path))
    assert ev.matches("body lock pass") == ev.lessons("body lock pass") == []
