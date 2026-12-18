"""Search over the transcript windows, by meaning and by keyword at the same time."""
import json
import re
import sqlite3
import threading
from pathlib import Path

import numpy as np

from .terms import norm, terms

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
LINE = re.compile(r"^\[(\d+):(\d\d):(\d\d) to (\d+):(\d\d):(\d\d)\] (.*)$")
WORD = re.compile(r"[A-Za-z0-9']+")
# words too common to say anything about whether the library covers a move
COMMON = {"what", "when", "where", "which", "with", "from", "that", "this", "them", "they", "their", "have", "does",
          "into", "your", "about", "show", "find", "best", "good", "teach", "teaches", "explain", "versus"}
VIDEO_EXT = re.compile(r"\.(mp4|mkv|avi|mov|m4v|wmv|webm|ts|mpg|mpeg|flv)$", re.I)
# public videos keep their YouTube link as the source and play on YouTube
YOUTUBE = re.compile(r"^https://www\.youtube\.com/watch\?v=([\w-]{11})$")
YT_ID = re.compile(r"\s*\[[\w-]{11}\]$")
VS = re.compile(r"\s(vs\.?|v\.?)\s", re.I)
# the source filter: where a video lives, what it shows, or both like "youtube+match"
SOURCE = "^(|mine|youtube|lesson|match|mine\\+lesson|mine\\+match|youtube\\+lesson|youtube\\+match)$"


def split_source(source):
    where = what = ""
    for part in (source or "").split("+"):
        if part in ("mine", "youtube"):
            where = part
        elif part in ("lesson", "match"):
            what = part
    return where, what
# common words that happen to be an instructor's name
NOT_NAMES = {"couch", "elder"}


def read_transcript(path):
    """The header lines and the (start, end, text) lines of one transcript."""
    head, lines = {}, []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        if raw.startswith("# "):
            k, _, v = raw[2:].partition(": ")
            head[k] = v
            continue
        m = LINE.match(raw)
        if m:
            h1, m1, s1, h2, m2, s2, text = m.groups()
            lines.append((int(h1) * 3600 + int(m1) * 60 + int(s1),
                          int(h2) * 3600 + int(m2) * 60 + int(s2), terms().fix(text.strip())))
    return head, lines


def stamp(t):
    h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


class Index:
    def __init__(self, data_dir, device=None):
        data = Path(data_dir)
        folder = data / "search-index"
        self.transcripts = data / "transcripts"
        self.info = json.loads((folder / "info.json").read_text())
        self.db = sqlite3.connect(folder / "chunks.sqlite", check_same_thread=False)
        self.lock = threading.Lock()
        self.videos = {r[0]: r[1:] for r in self.db.execute("select id, rel, source, length, damaged from videos")}
        self.chunk_video = np.array([r[0] for r in self.db.execute("select video from chunks order by id")])
        self.people = self._people()

        import torch
        from sentence_transformers import SentenceTransformer
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = SentenceTransformer(self.info["model"], device=self.device)
        vecs = np.load(folder / "vectors.npy")
        if self.device == "cuda":
            self.model.half()
            self.vecs = torch.from_numpy(vecs).cuda()
        else:
            self.vecs = vecs.astype(np.float32)

    # names

    def _people(self):
        """Instructor names from the folder names, like "Craig Jones" or "... by Damien Anderson"."""
        names = set()
        for rel, *_ in self.videos.values():
            parts = rel.split("/")
            if re.fullmatch(r"[A-Z][a-z'.]+( [A-Z][a-z'.]+){1,2}", parts[0]):
                names.add(parts[0])
            for p in parts[:-1]:
                m = re.search(r"\bby ([A-Z][a-z'.]+(?: [A-Z][a-z'.]+){1,2})$", p)
                if m:
                    names.add(m.group(1))
        # a first or last name alone counts when only one instructor has it
        short = {}
        for full in names:
            for w in full.lower().split():
                if len(w) > 3 and w not in NOT_NAMES:
                    short.setdefault(w, set()).add(full)
        return names, {w: next(iter(s)) for w, s in short.items() if len(s) == 1}

    def who(self, text):
        """The instructors some text names."""
        names, short = self.people
        low = text.lower()
        found = {n for n in names if n.lower() in low}
        found |= {short[w] for w in re.findall(r"[a-z']+", low) if w in short}
        return found

    @staticmethod
    def shows(rel, src):
        """What a video shows: "match" for a competition on YouTube, like "A vs B", else "lesson".
        My own instructionals are all lessons."""
        if YOUTUBE.match(src or "") and VS.search(YT_ID.sub("", rel.split("/")[-1])):
            return "match"
        return "lesson"

    def from_source(self, source):
        """Video ids by where they live and what they show, or None for everything.
        Where is "mine" (my instructionals on the NAS) or "youtube". What is "lesson" or "match".
        Both can be given, like "youtube+match"."""
        where, what = split_source(source)
        if not where and not what:
            return None
        out = set()
        for vid, (rel, src, *_) in self.videos.items():
            yt = bool(YOUTUBE.match(src or ""))
            if where and yt != (where == "youtube"):
                continue
            if what and self.shows(rel, src) != what:
                continue
            out.add(vid)
        return out

    def videos_matching(self, text):
        low = text.lower()
        return {vid for vid, (rel, *_) in self.videos.items() if low in rel.lower()}

    # search

    def _keyword(self, q, n, names=()):
        words = [w for w in WORD.findall(q) if len(w) > 1]
        # every other name of the moves asked about counts too, as a whole phrase
        words += [p for p in (" ".join(WORD.findall(norm(name))) for name in names) if p]
        if not words:
            return []
        match = " OR ".join('"' + w.replace('"', "") + '"' for w in dict.fromkeys(words))
        with self.lock:
            return [r[0] for r in self.db.execute(
                "select rowid from fts where fts match ? order by bm25(fts) limit ?", (match, n))]

    def _meaning(self, q, n):
        with self.lock:
            if self.device == "cuda":
                import torch
                v = self.model.encode([QUERY_PREFIX + q], normalize_embeddings=True, convert_to_tensor=True).half()
                scores = (self.vecs @ v[0]).float()
                return torch.topk(scores, min(n, len(scores))).indices.tolist()
            v = self.model.encode([QUERY_PREFIX + q], normalize_embeddings=True)[0].astype(np.float32)
        scores = self.vecs @ v
        top = np.argpartition(-scores, min(n, len(scores) - 1))[:n]
        return top[np.argsort(-scores[top])].tolist()

    def search(self, q, only="", n=30, source=""):
        """Best windows for a query. `only` limits it to folders with that text in the name.
        With no `only`, an instructor named in the query limits it to their videos.
        `source` is "mine" for my own instructionals, "youtube" for public videos, or empty for both."""
        allowed = None
        if only:
            allowed = self.videos_matching(only)
        elif named := self.who(q):
            allowed = {vid for vid, (rel, *_) in self.videos.items()
                       if any(name.lower() in rel.lower() for name in named)} or None
        if (from_src := self.from_source(source)) is not None:
            allowed = from_src if allowed is None else allowed & from_src
        pool = 8000 if allowed is not None else 300
        rank = {}
        q = terms().fix(q)
        names = terms().names(q)
        meant = q + (". Also called " + ", ".join(names) if names else "")
        for ids, weight in ((self._meaning(meant, pool), 1.0), (self._keyword(q, pool, names), 0.6)):
            kept = [i for i in ids if allowed is None or self.chunk_video[i] in allowed]
            for r, i in enumerate(kept[:300]):
                rank[i] = rank.get(i, 0) + weight / (60 + r)

        out, seen, texts = [], {}, set()
        with self.lock:
            for cid in sorted(rank, key=rank.get, reverse=True):
                vid, start, end, text = self.db.execute(
                    "select video, start, end, text from chunks where id=?", (cid,)).fetchone()
                # skip windows that overlap one already picked from the same video
                if any(abs(start - s) < 60 for s in seen.get(vid, [])):
                    continue
                # and copies of the same video in two folders
                if text[:200] in texts:
                    continue
                seen.setdefault(vid, []).append(start)
                texts.add(text[:200])
                out.append(self.describe(cid, vid, start, end, text))
                if len(out) >= n:
                    break
        return out

    def describe(self, cid, vid, start, end, text):
        rel, source, length, damaged = self.videos[vid]
        parts = rel.split("/")
        yt = YOUTUBE.match(source or "")
        if yt:
            return {"id": cid, "video_id": vid, "rel": rel, "shows": self.shows(rel, source), "course": " / ".join(parts[:-1]), "video": YT_ID.sub("", parts[-1]),
                    "type": "youtube", "youtube": yt.group(1), "start": start, "end": end,
                    "length": length, "text": text, "damaged": False}
        return {"id": cid, "video_id": vid, "rel": rel, "shows": "lesson", "course": " / ".join(parts[:-1]) or parts[0],
                "video": VIDEO_EXT.sub("", parts[-1]), "type": Path(parts[-1]).suffix.lower().lstrip("."),
                "start": start, "end": end,
                "length": length, "text": text, "damaged": bool(damaged)}

    def clip(self, cid):
        with self.lock:
            row = self.db.execute("select video, start, end, text from chunks where id=?", (cid,)).fetchone()
        if not row:
            raise KeyError(cid)
        return self.describe(cid, *row)

    def locate(self, rel, start):
        """The window that starts closest to `start` in the video at `rel`. Window ids change when the index is
        rebuilt, but the video's path and the time dont, so this finds a saved clip again."""
        if not hasattr(self, "_by_rel"):
            self._by_rel = {r[0]: vid for vid, r in self.videos.items()}
        vid = self._by_rel.get(rel)
        if vid is None:
            raise KeyError(rel)
        with self.lock:
            row = self.db.execute("select id, video, start, end, text from chunks where video=? "
                                  "order by abs(start - ?) limit 1", (vid, start)).fetchone()
        if not row:
            raise KeyError(rel)
        return self.describe(*row)

    def clip_video(self, cid):
        """Which video a window is from, without a trip to the database."""
        return int(self.chunk_video[cid])

    def said(self, phrase):
        """True when some transcript says this word or phrase."""
        words = " ".join(WORD.findall(norm(phrase)))
        if not words:
            return False
        with self.lock:
            return self.db.execute("select 1 from fts where fts match ? limit 1", ('"' + words + '"',)).fetchone() is not None

    def missing_words(self, q):
        """Words in the query that no transcript or title ever uses, like a move named after the library was made.
        A word is fine if it names a move the library covers under any of its other names, like keylock."""
        out = []
        for w in dict.fromkeys(x.lower() for x in WORD.findall(terms().fix(q))):
            if len(w) < 4 or w in COMMON or self.said(w) or any(w in rel.lower() for rel, *_ in self.videos.values()):
                continue
            if any(self.said(n) for move in terms().find(w) for n in terms().moves[move]):
                continue
            out.append(w)
        return out

    def context(self, cid, before=90, after=150):
        """The transcript lines around a window, each with its own time."""
        c = self.clip(cid)
        _, lines = read_transcript(self.transcripts / (self.videos[c["video_id"]][0] + ".txt"))
        return [{"start": s, "text": t, "here": c["start"] <= s < c["end"]}
                for s, e, t in lines if c["start"] - before <= s <= c["end"] + after]

    def courses(self, only=""):
        """Instructionals and how many videos each has."""
        out = {}
        for rel, _, length, _ in self.videos.values():
            if only and only.lower() not in rel.lower():
                continue
            course = " / ".join(rel.split("/")[:-1]) or rel
            out.setdefault(course, 0)
            out[course] += 1
        return out
