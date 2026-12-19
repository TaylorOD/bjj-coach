import sqlite3
import threading

from app.chapters import Tags, label


def test_labels_from_topic_tags():
    assert label(["kimura", "closedguard"], 1, "Kimura from Closed Guard") == \
        ("closed guard", "submission", "Kimura from Closed Guard", 5)
    assert label(["kneecut", "underhook"], 2, "Beating the Underhook")[:2] == ("guard passing", "pass")
    assert label(["guard", "posturecontrol"], 1, "Introduction")[3] == 1
    # bodytriangle is back control, not a triangle choke
    assert label(["bodytriangle", "backtake"], 2, "Locking it in")[:2] == ("back", "transition")
    # the title says where before the tags do, and passing the half guard is passing
    assert label(["triangle"], 1, "Mounted Position to Triangle Setup")[0] == "mount"
    assert label(["halfguard"], 1, "Passing the Half Guard")[0] == "guard passing"
    # with nothing else to go on the course name says where
    assert label(["kimura"], 1, "Wrist Control", "Gordon Ryan/Systematically Attacking From Closed Guard")[0] == "closed guard"
    assert label(["kimura"], 1, "Wrist Control")[0] == "other"
    # de ashi harai is a foot sweep from standing, not an ashi garami, and single leg x is still a leg entanglement
    assert label(["deashibarai"], 1, "Concept of De Ashi Harai")[0] == "standing"
    assert label(["heelhook"], 1, "Concept of Sasae Tsurikomi Ashi")[0] == "standing"
    assert label(["heelhook"], 1, "Inside Ashi to Heel Hook")[0] == "leg entanglement"
    assert label(["sweep"], 1, "Single Leg X Sweep")[0] == "leg entanglement"


class Index:
    def __init__(self):
        self.videos = {1: ("Gordon/Vol1.mp4", "", "", ""), 2: ("YouTube/x [abc]", "", "", "")}
        self.lock = threading.Lock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("create table chunks (id integer, video integer, start real)")
        self.db.executemany("insert into chunks values (?,?,?)",
                            [(0, 1, 0), (1, 1, 30), (2, 1, 60), (3, 1, 90), (4, 1, 120), (5, 2, 0)])


def test_clips_take_the_chapter_they_fall_in(tmp_path):
    l = sqlite3.connect(tmp_path / "lessons.sqlite")
    l.execute("create table lessons (id, video, start, end, title)")
    l.executemany("insert into lessons values (?,?,?,?,?)", [("a", "Gordon/Vol1.mp4", 0, 75, "Welcome"),
                                                           ("b", "Gordon/Vol1.mp4", 75, 200, "Kimura from Mount")])
    l.commit(); l.close()
    t = sqlite3.connect(tmp_path / "lesson-topics.sqlite")
    t.execute("create table topics(id text primary key,tags text,direct_count integer,digest text)")
    t.executemany("insert into topics values (?,?,?,'')", [("a", "guard, concept", 1), ("b", "kimura, mount", 2)])
    t.commit(); t.close()
    index = Index()
    tags = Tags(tmp_path, lambda: index)
    # window 1 runs 30 to 90, its middle is in the welcome, window 2 is the first in the kimura chapter
    assert tags.get([1, 2, 4, 5]) == {1: ("other", "concept", "Welcome", 1),
                                      2: ("mount", "submission", "Kimura from Mount", 5),
                                      4: ("mount", "submission", "Kimura from Mount", 5)}
    assert tags.rows() == [(2, "mount", "submission", "Kimura from Mount", 5)]


def test_nothing_without_the_files(tmp_path):
    assert Tags(tmp_path, Index).rows() == []
