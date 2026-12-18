from scripts.link_courses import best_course, course_of, link, store_course

COURSES = ["John Danaher/Go Futher Faster - Half Guard Passing and Dynamic Pins",
           "Gordon Ryan/Systematically Attacking the Guard",
           "Gordon Ryan/Systematically Attacking The Guard Half Guard Passing",
           "Tripod Passing by Jozef Chen", "Craig Jones/Power Bottom"]


def test_the_course_leaves_out_copies_and_volumes():
    assert course_of("Craig Jones/Power Bottom/Watched/Watched/Part 2.mp4") == "Craig Jones/Power Bottom"
    assert course_of("Craig Jones/Octopus Guard 2.0/Volume 3/1.mp4") == "Craig Jones/Octopus Guard 2.0"


def test_store_links_find_the_course_i_own():
    find = lambda url: best_course(store_course(url), COURSES)
    # a typo in my folder and extra words in the store title still match
    assert find("https://bjjfanatics.com/products/half-guard-passing-and-dynamic-pins-bjj-fundamentals-go-further-faster-by-john-danaher?rfsn=1") \
        == COURSES[0]
    # the closest of two Gordon courses that start the same
    assert find("https://bjjfanatics.com/products/systematically-attacking-the-guard-half-guard-passing-by-gordon-ryan") == COURSES[2]
    assert find("https://bjjfanatics.com/products/tripod-passing-beating-inside-position-by-jozef-chen") == COURSES[3]
    # the instructor has to match, and a course i dont own finds nothing
    assert find("https://bjjfanatics.com/products/power-bottom-by-gordon-ryan") is None
    assert find("https://bjjfanatics.com/products/my-evolution-your-revolution-by-gordon-ryan") is None
    assert store_course("https://www.instagram.com/p/C2_CbnirPt7/") is None


class FakeIndex:
    videos = {1: ("Craig Jones/Power Bottom/Part 1.mp4",), 2: ("Craig Jones/Power Bottom/Part 2.mp4",)}

    def search(self, q, only="", n=12):
        return [{"rel": "Craig Jones/Power Bottom/Part 1.mp4", "start": 900},
                {"rel": "Craig Jones/Power Bottom/Part 2.mp4", "start": 130}]


class FakeDb:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql):
        return self

    def fetchall(self):
        return self.rows


def test_a_link_has_to_land_near_outlierdbs_time():
    url = "https://bjjfanatics.com/products/power-bottom-by-craig-jones"
    rows = [("r1", url, 120, "hip escape to the knee shield", "t"),  # part 2 at 130 is close
            ("r2", url, 2000, "something said nowhere near there", "t"),  # nothing close, left out
            ("r3", "https://bjjfanatics.com/products/power-top-by-craig-jones", 50, "x", "t")]  # not owned
    found, why = link(FakeIndex(), FakeDb(rows))
    assert found == {"r1": {"rel": "Craig Jones/Power Bottom/Part 2.mp4", "start": 130, "course": "Craig Jones/Power Bottom"}}
    assert why["course not owned"] == 1 and why["owned, but couldnt find the moment"] == 1
