"""Where a clip happens, what kind of moment it is, a title and how worth watching it is, from the chapter it falls in.

Every chapter of my instructionals has topic tags in lesson-topics.sqlite (2 to 6, direct ones first). This turns
those into the same (position, kind, title, score) the home shelves, Today's clip, Similar and the weekly review use,
so nothing has to run a model over every clip after an index rebuild.
"""
import re
import sqlite3
import threading
from pathlib import Path

POSITIONS = ["standing", "closed guard", "open guard", "half guard", "leg entanglement", "guard passing",
             "side control", "mount", "back", "turtle", "north south", "other"]
KINDS = ["submission", "sweep", "pass", "escape", "takedown", "control", "transition", "defense", "concept"]

WHERE = {
    "standing": "standing takedown singleleg doubleleg singlelegtakedown doublelegtakedown anklepick snapdown "
                "collartie handfight levelchange osotogari ouchigari kosotohook seoinage haraigoshi taiotoshi "
                "taniotoshi deashibarai footsweep sasae judo throw throwby sprawl guardpull wrestleup kneepick "
                "kneetap highcrotch armdrag",
    "closed guard": "closedguard highguard clamp shouldercrunch rubberguard overwrap",
    "open guard": "openguard delariva reversedelariva spiderguard lasso butterflyguard butterflyhook xguard "
                  "reversexguard ushiroxguard kguard kguardentry collarsleeve sideguard octopusguard scissorguard "
                  "berimbolo wormguard seatedguard doubleseated",
    "half guard": "halfguard deephalfguard zguard halfbutterfly butterflyhalfguard lowkneeshield highkneeshield "
                  "kneeshield lockdown dogfight",
    "leg entanglement": "legentanglement singlelegx crossashi outsideashi insideashi irimiashi saddle honeyhole "
                        "insidesankaku outsidesankaku backside5050 double50 heelhook insideheelhook outsideheelhook "
                        "straightanklelock toehold kneebar calfslicer leglock reap falsereap heelexposure "
                        "crisscrossashi heelhookdefense heelslip achillesgrip anklesankaku",
    "guard passing": "guardpass bodylockpass kneecut kneeslide legdrag torreandopass stackpass smashpass longstep "
                     "halfguardpass headquarters tightpassing elbowpass passover backstep stepover bodylock",
    "side control": "sidecontrol katagatame kesagatame crossface kneeonbelly sidebodylock sidecrucifix "
                    "seatedheadandarm seatedkatagatame",
    "mount": "mount highmount smount shinmount mountescape",
    "back": "backtake backcontrol rearnakedchoke bodytriangle seatbelt crucifix rearbodylock chesttoback "
            "crabride gobehind ushirosankaku reartriangle",
    "turtle": "turtle frontheadlock darce anaconda sitout granbyroll breakdown chinstrap",
    "north south": "northsouth northsouthchoke invertednorthsouth",
}
WHERE["standing"] += " takedowndefense gripfight doublekouchi"
WHERE["closed guard"] += " flowersweep scissorsweep pendulumsweep"
WHERE["open guard"] += " butterflysweep tripod shinonshin"
WHERE["side control"] += " sidecontrolescape kneeonbellyentry"
WHERE["mount"] += " technicalmount modifiedmount"
WHERE["back"] += " back wedgebacktake backmaintenance"
WHERE["turtle"] += " turtleescape crossbodyride"
WHERE["guard passing"] += " seatedopenguardpass hightripodpass loosepassing"
WHERE = {tag: pos for pos, tags in WHERE.items() for tag in tags.split()}
# a title that says where it happens beats the tags, like "Mounted Position to Triangle Setup"
TITLE_WHERE = [(re.compile(p, re.I), pos) for p, pos in [
    (r"north.?south", "north south"),
    (r"guard pass|passing|\bpass(es)?\b", "guard passing"),  # before the guards, so passing the half guard is passing
    (r"foot ?sweep|\bde ashi|okuri ashi|\bsasae|tsurikomi|\b[hb]arai\b", "standing"),  # foot sweeps say ashi but happen standing
    (r"closed guard|full guard", "closed guard"),
    (r"half guard|deep half|z guard|knee shield|lockdown", "half guard"),
    (r"single leg x|\bslx\b|(?<!de )(?<!okuri )\bashi\b(?! ?[hb]arai| ?guruma)|50.?50|saddle|honey ?hole|leg entangle|inside sankaku|heel hook|leg ?lock", "leg entanglement"),
    (r"open guard|de la riva|\bdlr\b|butterfly guard|x guard|spider guard|lasso|collar sleeve|k guard|seated guard", "open guard"),
    (r"side control|side mount|knee on belly|kesa", "side control"),
    (r"\bs.?mount|\bmount(ed)?\b|technical mount", "mount"),
    (r"back take|taking the back|back control|from the back|rear naked|seat ?belt|body triangle|back attack", "back"),
    (r"turtle|front headlock|\bdarce|anaconda", "turtle"),
    (r"takedown|\bstanding\b|single leg(?! x)|double leg|wrestl|throw|judo|snap ?down|ankle pick", "standing"),

]]

KIND = {
    "takedown": "takedown singleleg doubleleg singlelegtakedown doublelegtakedown anklepick snapdown osotogari "
                "ouchigari seoinage haraigoshi taiotoshi taniotoshi deashibarai footsweep sasae throw kneepick "
                "kneetap kosotohook",
    "sweep": "sweep sumigaeshi yokosumigaeshi flowersweep scissorsweep pendulumsweep tripodsweep tripod "
             "hipbumpsweep hooksweep elevator overheadsweep butterflysweep doubleanklesweep dummysweep kanibasami "
             "reversal wrestleup",
    "pass": "guardpass bodylockpass kneecut kneeslide legdrag torreandopass stackpass smashpass longstep "
            "halfguardpass elbowpass passover tightpassing",
    "escape": "elbowescape hipescape mountescape pinescape kimuraescape armbarescape triangleescape kippingescape "
              "turningescape granbyroll sitout",
    "defense": "guardretention heelhookdefense defense framing",
    "transition": "backtake berimbolo guardpull inversion switch backstep stepover crabride gobehind",
}
KIND = {tag: kind for kind, tags in KIND.items() for tag in tags.split()}
SUBMISSION = re.compile(r"armbar|triangle|kimura|guillotine|heelhook|toehold|kneebar|americana|omoplata|choke|"
                        r"anklelock|slicer|darce|anaconda|ezekiel|jujigatame|katagatame|wristlock|choibar|"
                        r"submission|tegatame|crucifix|straightjacket|bicep|calfslicer|leglock")
NOT_SUBMISSION = re.compile(r"^(bodytriangle|kimuragrip|kimuratrap|triangleescape|kimuraescape|armbarescape|"
                            r"heelhookdefense|ushirosankaku)$")
CONTROL = re.compile(r"control|pin|crossface|underhook|overhook|seatbelt|tightwaist|grip|lock$|mount|kneeonbelly")
FILLER = re.compile(r"^(intro|introduction|outro|conclusion|welcome|closing|final thoughts|wrap up|thank|credits|"
                    r"course overview|overview of the course|instructional overview)", re.I)


def kind_of(tag):
    if tag in KIND:
        return KIND[tag]
    if SUBMISSION.search(tag) and not NOT_SUBMISSION.match(tag):
        return "submission"
    if "escape" in tag:
        return "escape"
    if "sweep" in tag:
        return "sweep"
    if CONTROL.search(tag):
        return "control"
    return None


def where_in(text):
    return [pos for rx, pos in TITLE_WHERE if rx.search(text)][:1]


def label(tags, direct, title, course=""):
    """(position, kind, title, score) for a chapter. Where it happens comes from the title, then its direct tags,
    then the tags it only touches on, then the course name, like Systematically Attacking From Closed Guard."""
    places = (where_in(title) or [WHERE[t] for t in tags[:max(direct, 1)] if t in WHERE]
              or [WHERE[t] for t in tags if t in WHERE] or where_in(course))
    position = places[0] if places else "other"
    if position in ("open guard", "half guard", "closed guard") and any(KIND.get(t) == "pass" for t in tags):
        position = "guard passing"  # passing tags mean its from the top, about getting past that guard
    kinds = [k for k in (kind_of(t) for t in tags[:max(direct, 1)]) if k]
    # a submission, sweep, pass, escape or takedown says more than control, so it wins
    kind = next((k for k in kinds if k not in ("control", "transition", "defense")), kinds[0] if kinds else "concept")
    if position == "guard passing" and kind == "control":
        kind = "pass"
    words = re.sub(r"[^a-z]", "", title.lower())
    if FILLER.match(title.strip()):
        score = 1
    elif any(t in words for t in tags[:max(direct, 1)] if len(t) > 3) and kind != "concept":
        score = 5  # the title names a move it teaches directly
    elif position != "other" or kind != "concept":
        score = 4
    else:
        score = 3
    return position, kind, title.strip(), score


class Tags:
    """Clip tags worked out from the chapters. Built the first time theyre needed and again when the files change."""

    def __init__(self, data_dir, index):
        self.lessons = Path(data_dir) / "lessons.sqlite"
        self.topics = self.lessons.with_name("lesson-topics.sqlite")
        self.index = index  # called to get the index, so tests and a rebuild can swap it
        self.lock = threading.Lock()
        self.built = None
        self.by_clip, self.firsts = {}, []

    @classmethod
    def from_rows(cls, rows):
        """Tags given straight out, for tests: (clip, position, kind, title, score)."""
        t = cls(Path("."), None)
        t.built = "fixed"
        t.by_clip = {r[0]: tuple(r[1:]) for r in rows}
        t.firsts = [tuple(r) for r in rows]
        return t

    def _stamp(self):
        try:
            return self.lessons.stat().st_mtime, self.topics.stat().st_mtime, id(self.index())
        except OSError:
            return None

    def _build(self):
        if self.built == "fixed":
            return
        stamp = self._stamp()
        if stamp == self.built:
            return
        with self.lock:
            if stamp == self.built:
                return
            by_clip, firsts = {}, []
            if stamp:
                by_clip, firsts = self._read()
            self.by_clip, self.firsts, self.built = by_clip, firsts, stamp

    def _read(self):
        index = self.index()
        vid_of = {r[0]: vid for vid, r in index.videos.items()}
        def ro(p):
            return sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro", uri=True)
        db = ro(self.topics)
        try:
            topics = {k: ([t.strip() for t in tags.split(",") if t.strip()], d or 0)
                      for k, tags, d in db.execute("select id,tags,direct_count from topics")}
        finally:
            db.close()
        db = ro(self.lessons)
        try:
            chapters = {}
            for key, rel, start, end, title in db.execute("select id,video,start,end,title from lessons"):
                vid = vid_of.get(rel)
                if vid is None or key not in topics:
                    continue
                tags, direct = topics[key]
                chapters.setdefault(vid, []).append((float(start or 0), float(end or 0),
                                                     label(tags, direct, title or "", rel.rsplit("/", 1)[0])))
        finally:
            db.close()
        with index.lock:
            chunks = index.db.execute("select id, video, start from chunks order by video, start").fetchall()
        by_clip, firsts, done = {}, [], set()
        for cid, vid, start in chunks:
            for ch in chapters.get(vid, ()):
                # a window is a minute long, so it belongs to the chapter its middle falls in
                if ch[0] <= start + 30 < max(ch[1], ch[0] + 1):
                    by_clip[cid] = ch[2]
                    if id(ch) not in done:
                        done.add(id(ch))
                        firsts.append((cid, *ch[2]))
                    break
        return by_clip, firsts

    def rows(self, min_score=3):
        """(clip, position, kind, title, score) for the first clip of every chapter worth showing."""
        self._build()
        return [r for r in self.firsts if r[4] >= min_score]

    def get(self, clips):
        """{clip: (position, kind, title, score)} for the clips given that fall in a chapter."""
        self._build()
        return {c: self.by_clip[c] for c in clips if c in self.by_clip}
