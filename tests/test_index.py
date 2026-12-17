from app.index import read_transcript, stamp


def test_read_transcript(tmp_path):
    f = tmp_path / "v.mp4.txt"
    f.write_text("# source: M:\\bjj\\v.mp4\n# length: 01:02:03\n\n"
                 "[00:00:09 to 00:00:25] hey guys\n[01:00:00 to 01:00:12] last bit\n", encoding="utf-8")
    head, lines = read_transcript(f)
    assert head["length"] == "01:02:03"
    assert lines == [(9, 25, "hey guys"), (3600, 3612, "last bit")]


def test_stamp():
    assert stamp(65) == "1:05"
    assert stamp(3725) == "1:02:05"


def test_names_from_folders(index):
    names, short = index.people
    assert {"Craig Jones", "Gordon Ryan", "Damien Anderson", "Jacob Couch"} <= names
    assert short["gordon"] == "Gordon Ryan"


def test_who(index):
    assert index.who("what does craig say about standing up") == {"Craig Jones"}
    assert index.who("Gordon Ryan turtle") == {"Gordon Ryan"}
    # a plain word that happens to be a last name doesnt count
    assert index.who("sitting on the couch") == set()


def test_describe(index):
    d = index.describe(7, 2, 60, 120, "text")
    assert d["course"] == "Gordon Ryan / Systematically Attacking the Turtle Position"
    assert d["video"] == "Vol 2"
    assert d["damaged"] is True


def test_courses(index):
    assert index.courses("craig") == {"Craig Jones / Just Stand Up": 1}
