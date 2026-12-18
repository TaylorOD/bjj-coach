"""BJJ moves go by a lot of names: English, Japanese, Portuguese, Spanish, and whatever Whisper heard.

terms.json has two parts:
  moves: each move's usual name and its other names, like americana = american lock = keylock = ude garami
  fix:   words Whisper got wrong and what they should be, like sumegeshi -> sumi gaeshi

The index is built from fixed text, and searches look for every name of the moves in the question.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("terms.json")


def norm(text):
    """Lowercase words with single spaces, so "De La Riva" and "de  la riva" match."""
    return " ".join(re.findall(r"[a-z0-9'/]+", text.lower().replace("-", " ")))


class Terms:
    def __init__(self, data):
        self.moves = {m["name"]: [m["name"], *m["also"]] for m in data["moves"]}
        self.by_phrase = {}
        for name, names in self.moves.items():
            for n in names:
                self.by_phrase.setdefault(norm(n), set()).add(name)
        self.longest = max((len(p.split()) for p in self.by_phrase), default=1)
        self.fixes = {k.lower(): v for k, v in data.get("fix", {}).items()}
        self._fix_re = (re.compile(r"\b(" + "|".join(sorted(map(re.escape, self.fixes), key=len, reverse=True)) + r")\b", re.I)
                        if self.fixes else None)

    def find(self, text):
        """The moves named in some text. Longer names win, so "half butterfly" isnt read as half guard plus butterfly."""
        words, found, i = norm(text).split(), [], 0
        while i < len(words):
            for size in range(min(self.longest, len(words) - i), 0, -1):
                phrase = " ".join(words[i:i + size])
                if phrase in self.by_phrase:
                    found += [m for m in sorted(self.by_phrase[phrase]) if m not in found]
                    i += size
                    break
            else:
                i += 1
        return found

    def names(self, text):
        """Every name of every move named in the text."""
        out = []
        for move in self.find(text):
            out += [n for n in self.moves[move] if n not in out]
        return out

    def known(self, word):
        """True when a word is part of some move's name, in any language."""
        return any(word in p.split() for p in self.by_phrase)

    def fix(self, text):
        """Puts back the right spelling of terms Whisper got wrong."""
        if not self._fix_re:
            return text

        def put(m):
            right = self.fixes[m.group(0).lower()]
            return right[:1].upper() + right[1:] if m.group(0)[:1].isupper() else right
        return self._fix_re.sub(put, text)


@lru_cache(maxsize=1)
def terms():
    return Terms(json.loads(FILE.read_text(encoding="utf-8")))
