import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_examples import build_export  # noqa: E402
from import_examples import preview, read, report  # noqa: E402


def clip(i, t, note="n", tags=("kimura",)):
    return {"id": i, "note": note, "hashtags": list(tags), "startingTimestamp": t, "endingTimestamp": t + 5, "url": "u"}


def game(mid, clips, url="https://youtu.be/CCCCCCCCCCC"):
    return {"id": mid, "title": f"{mid} vs B", "footageType": "Competition", "videoURL": url,
            "videoId": url.rsplit("/", 1)[-1] if url else None, "url": "u", "clips": clips}


def test_preview_counts_and_writes_nothing(tmp_path):
    old = tmp_path / "old.jsonl"
    old.write_text(json.dumps(game("m1", [clip("c1", 10), clip("c2", 20)])), encoding="utf-8")
    build_export(old, tmp_path / "examples.sqlite")
    before = (tmp_path / "examples.sqlite").read_bytes()
    new = [game("m1", [clip("c1", 10), clip("c2", 20, note="changed"), clip("c3", 30), clip("c3", 30)]),
           game("m2", [clip("c4", 40), clip("c5", 40)]),
           game("m3", [], url=""),
           game("m2", [])]
    db = sqlite3.connect(f"file:{tmp_path / 'examples.sqlite'}?mode=ro", uri=True)
    out, samples = preview(new, db)
    assert (out["matches"], out["new matches"], out["known matches"]) == (3, 2, 1)
    assert (out["new clips"], out["updated clips"], out["same clips"]) == (3, 1, 1)
    assert (out["duplicate clips"], out["duplicate matches"], out["same moment twice"]) == (1, 1, 1)
    assert (out["missing links"], out["empty clip lists"]) == (1, 1)
    assert "description changed" in samples["updated"][0]
    assert "Nothing was written" in report(out, samples)
    assert (tmp_path / "examples.sqlite").read_bytes() == before


def test_reads_every_shape(tmp_path):
    rows = [game("m1", []), game("m2", [])]
    for name, text in [("a.jsonl", "\n".join(json.dumps(r) for r in rows)), ("b.json", json.dumps(rows)),
                       ("c.json", json.dumps({"matches": rows}))]:
        (tmp_path / name).write_text(text, encoding="utf-8")
        assert [m["id"] for m in read(tmp_path / name)] == ["m1", "m2"]


def test_preview_with_no_database():
    out, _ = preview([game("m1", [clip("c1", 1)])], None)
    assert out["new clips"] == 1 and out["new matches"] == 1


def dump(db):
    ex = db.execute("select * from ex order by id").fetchall()
    ms = db.execute("select * from matches order by id").fetchall()
    hits = db.execute("select rowid from ex_fts where ex_fts match 'kimura' order by rowid").fetchall()
    return ex, ms, hits


def test_run_twice_changes_nothing_and_undo_puts_it_back(tmp_path):
    from import_examples import history, run, undo
    old = tmp_path / "old.jsonl"
    old.write_text(json.dumps(game("m1", [clip("c1", 10), clip("c2", 20)])), encoding="utf-8")
    build_export(old, tmp_path / "examples.sqlite")
    db = sqlite3.connect(tmp_path / "examples.sqlite")
    db.execute("update matches set result = 'A won' where id = 'm1'")  # set by hand, never in an export
    db.commit()
    before = dump(db)
    new = [game("m1", [clip("c1", 10), clip("c2", 20, note="armbar now", tags=("armbar",)), clip("c3", 30)]),
           game("m2", [clip("c4", 40)])]
    imp, out, _ = run(new, db, "new.jsonl")
    assert (out["new clips"], out["updated clips"]) == (2, 1)
    assert db.execute("select description from ex where id = 'c2'").fetchone()[0] == "armbar now"
    assert db.execute("select result from matches where id = 'm1'").fetchone()[0] == "A won"
    hits = {r[0] for r in db.execute("select e.id from ex_fts f join ex e on e.rowid = f.rowid where ex_fts match 'armbar'")}
    assert hits == {"c2"}
    assert db.execute("select clip, old, new from review").fetchall() == [("c2", "n", "armbar now")]
    after = dump(db)

    imp2, out2, _ = run(new, db, "new.jsonl")
    assert (out2["new clips"], out2["updated clips"], out2["same clips"]) == (0, 0, 4)
    assert dump(db) == after
    assert db.execute("select count(*) from import_log where import = ?", (imp2,)).fetchone()[0] == 0

    assert undo(db, imp)[1] == 4
    assert dump(db) == before
    assert db.execute("select count(*) from review").fetchone()[0] == 0
    assert undo(db, imp)[1] == 0  # already undone
    assert [h[4] is not None for h in history(db)] == [True, False]
