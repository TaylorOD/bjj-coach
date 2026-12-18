import sqlite3

from app import main
from app.examples import Examples
from app.together import Together

ROWS = [  # id, tags, match
    ("a1", "closedguard kimura armbar", "m1"),
    ("a2", "closedguard kimura", "m2"),
    ("a3", "armbar", "m2"),
    ("a4", "kimura armbar", "m3"),
    ("a5", "heelhook insideheelhook", "m4"),
    ("a6", "heelhook insideheelhook", "m4"),
    ("a7", "doubleleg", None),  # a breakdown, not a match
]


def make(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    db = sqlite3.connect(d / "examples.sqlite")
    db.execute("create table ex (id text primary key, kind text, title text, who text, tags text, description text, "
               "youtube text, start integer, end integer, url text, match text, video text)")
    db.executemany("insert into ex values (?, 'sequence', ?, '', ?, 'note', 'AAAAAAAAAAA', 10, 30, 'u', ?, '')",
                   [(i, f"match {m}", t, m) for i, t, m in ROWS])
    db.commit()
    return Together(Examples(tmp_path))


def test_counts_clips_and_matches_apart(tmp_path):
    t = make(tmp_path)
    s = t.summary("kimura")
    assert (s["clips"], s["matches"]) == (3, 3)
    armbar = next(r for r in s["with"] if r["move"] == "armbar")
    assert (armbar["clips"], armbar["matches"]) == (2, 3)  # m2 has both, in different clips
    assert "result" not in str(s) and "win" not in str(s)


def test_every_count_links_to_its_clips(tmp_path):
    t = make(tmp_path)
    items, total = t.clips("kimura", "armbar", "clips")
    assert total == 2 and sorted(i["id"] for i in items) == ["xa1", "xa4"]
    items, total = t.clips("kimura", "armbar", "matches")
    assert total == 3 and [i["id"] for i in items] == ["xa1", "xa2", "xa3", "xa4"]


def test_another_name_for_the_same_move_isnt_a_partner(tmp_path):
    t = make(tmp_path)
    s = t.summary("heel hook")
    assert s["with"] == [] and s["also"] == ["inside heel hook"]
    assert t.name("#heelhook") == "heel hook" and t.name("knee cut") is None


def test_the_routes(client, tmp_path):
    main.state["together"] = make(tmp_path)
    try:
        assert client.get("/api/together").json()["top"][:2] == [{"move": "armbar", "matches": 3}, {"move": "kimura", "matches": 3}]
        assert client.get("/api/together?move=kimura").json()["matches"] == 3
        assert "doesnt show up" in client.get("/api/together?move=rubber guard").json()["missing"]
        r = client.get("/api/together/clips?a=kimura&b=armbar&by=matches").json()
        assert r["total"] == 3
        assert client.get("/api/together/clips?a=kimura&b=nope").status_code == 404
    finally:
        main.state.pop("together")


def test_any_technique_tag_counts_not_just_names_we_know(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    db = sqlite3.connect(d / "examples.sqlite")
    db.execute("create table ex (id text primary key, kind text, title text, who text, tags text, description text, "
               "youtube text, start integer, end integer, url text, match text, video text)")
    db.execute("create table matches (id text, title text, player1 text, player2 text, event text, date text, "
               "sport text, gi text, result text, video_url text, youtube text, url text)")
    db.execute("insert into matches values ('m1', 't', 'Gordon Ryan', 'Nicky Rod', 'ADCC', '', '', '', '', '', '', '')")
    rows = [("b1", "kneeshieldpass rnc adcc gordonryan 2024 66kg blackbelt submission", "m1"),
            ("b2", "kneeshieldpass rnc female", "m1")]
    db.executemany("insert into ex values (?, 'sequence', 't', '', ?, 'note', 'AAAAAAAAAAA', 10, 30, 'u', ?, '')",
                   [(i, t, m) for i, t, m in rows])
    db.commit()
    t = Together(Examples(tmp_path))
    assert t.name("knee shield pass") == "#kneeshieldpass"
    assert t.name("rnc") == "rear naked choke"
    s = t.summary("rear naked choke")
    assert [r["move"] for r in s["with"]] + s["also"] == ["#kneeshieldpass"]


def filtered(tmp_path):
    d = tmp_path / "outlierdb"
    d.mkdir()
    db = sqlite3.connect(d / "examples.sqlite")
    db.execute("create table ex (id text primary key, kind text, title text, who text, tags text, description text, "
               "youtube text, start integer, end integer, url text, match text, video text)")
    db.execute("create table matches (id text, title text, player1 text, player2 text, event text, date text, "
               "sport text, gi text, result text, video_url text, youtube text, url text)")
    db.executemany("insert into matches values (?, 't', ?, ?, ?, ?, '', ?, '', '', '', '')", [
        ("m1", "Gordon Ryan", "Nicky Rod", "ADCC", "2022-09-17", "no gi"),
        ("m2", "João Miyao", "Gordon Ryan", "IBJJF", "2019-06-01", "gi"),
        ("m3", "Kade Ruotolo", "PJ Barch", "ADCC", "2024-08-17", "no gi")])
    rows = [("c1", "kimura armbar 66kg blackbelt", "m1"), ("c2", "kimura 5050 brownbelt", "m2"),
            ("c3", "kimura armbar seatbelt 411 2024", "m3")]
    db.executemany("insert into ex values (?, 'sequence', 'kimura', '', ?, 'note', 'AAAAAAAAAAA', 10, 30, 'u', ?, '')",
                   rows)
    db.execute("create virtual table ex_fts using fts5(title, who, tags, words, description, content='')")
    db.execute("insert into ex_fts(rowid, title, who, tags, words, description) select rowid, title, who, tags, '', description from ex")
    db.commit()
    e = Examples(tmp_path)
    return e, Together(e)


def test_filters_narrow_by_who_where_and_when(tmp_path):
    e, t = filtered(tmp_path)
    assert e.allowed({}) is None
    assert e.allowed({"athlete": "gordon"}) == {"c1", "c2"}  # either side of the match
    assert e.allowed({"athlete": "joao"}) == {"c2"}  # accents dont matter
    assert e.allowed({"event": "ADCC", "year": "2024"}) == {"c3"}
    assert e.allowed({"gi": "gi"}) == {"c2"}
    assert e.allowed({"weight": "66kg"}) == {"c1"} and e.allowed({"belt": "brownbelt"}) == {"c2"}
    s = t.summary("kimura", allowed=e.allowed({"event": "ADCC"}))
    assert (s["clips"], s["matches"]) == (2, 2)
    assert t.top(allowed=e.allowed({"gi": "gi"})) == [{"move": "50/50", "matches": 1}, {"move": "kimura", "matches": 1}] \
        or [r["move"] for r in t.top(allowed=e.allowed({"gi": "gi"}))] == ["#5050", "kimura"]
    items, total = t.clips("kimura", "armbar", "clips", allowed=e.allowed({"year": "2022"}))
    assert total == 1 and items[0]["id"] == "xc1"
    f = e.facets()
    assert [x["name"] for x in f["event"]] == ["ADCC", "IBJJF"] and f["year"][0]["name"] == "2024"
    assert {x["name"] for x in f["belt"]} == {"blackbelt", "brownbelt"}


def test_numbers_and_belts_that_are_moves_stay_tags(tmp_path):
    e, t = filtered(tmp_path)
    assert t.name("seatbelt") and t.name("411") and t.name("5050")
    assert t.name("2024") is None and t.name("66kg") is None and t.name("blackbelt") is None


def test_filter_routes(client, tmp_path):
    e, t = filtered(tmp_path)
    main.state["together"], old = t, main.state.get("examples")
    main.state["examples"] = e
    try:
        assert client.get("/api/together?move=kimura&event=ADCC").json()["clips"] == 2
        assert "with those filters" in client.get("/api/together?move=armbar&gi=gi").json()["missing"]
        assert client.get("/api/together/clips?a=kimura&b=armbar&year=2024").json()["total"] == 1
        assert [x["name"] for x in client.get("/api/match-filters").json()["gi"]] == ["no gi", "gi"]
        assert [h["id"] for h in client.get("/api/examples?q=kimura&athlete=kade").json()] == ["xc3"]
    finally:
        main.state.pop("together")
        main.state["examples"] = old
