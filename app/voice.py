"""Voice notes. The recording stays in the state folder on the NAS. It only goes out to be written as text
when I say yes on the page, every time, and the server checks that yes too."""
import re
import secrets
import threading
import time
from pathlib import Path

TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
         "audio/x-wav": "wav", "audio/aac": "aac"}
MAX_BYTES = 8 * 1024 * 1024  # a few minutes of talking
ITEM = re.compile(r"^(c\d{1,9}|m[0-9a-f]{10})$")


class Voice:
    def __init__(self, db, state_dir, lock=None):
        self.db, self.lock = db, lock or threading.Lock()
        self.dir = Path(state_dir) / "voice"
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.lock, self.db:
            self.db.execute("create table if not exists voice (item text primary key, file text not null, "
                            "mime text not null, made_at real not null)")

    @staticmethod
    def kind(mime):
        return TYPES.get((mime or "").split(";")[0].strip().lower())

    def save(self, item, data, mime):
        """Keeps one recording per note. A new one replaces the old."""
        if not ITEM.match(item):
            raise ValueError("thats not a note")
        ext = self.kind(mime)
        if not ext:
            raise ValueError("that isnt a recording I can keep")
        if not data or len(data) > MAX_BYTES:
            raise ValueError("the recording is empty or too long")
        name = f"{item}-{secrets.token_hex(4)}.{ext}"
        (self.dir / name).write_bytes(data)
        old = self.get(item)
        with self.lock, self.db:
            self.db.execute("insert into voice (item, file, mime, made_at) values (?, ?, ?, ?) on conflict(item) "
                            "do update set file=excluded.file, mime=excluded.mime, made_at=excluded.made_at",
                            (item, name, mime.split(";")[0].strip().lower(), time.time()))
        if old:
            old[0].unlink(missing_ok=True)

    def get(self, item):
        """(path, mime) for a note's recording, or None."""
        with self.lock:
            row = self.db.execute("select file, mime from voice where item=?", (item,)).fetchone()
        if not row or not (self.dir / row[0]).exists():
            return None
        return self.dir / row[0], row[1]

    def items(self):
        with self.lock:
            return [r[0] for r in self.db.execute("select item from voice")]

    def delete(self, item):
        old = self.get(item)
        with self.lock, self.db:
            self.db.execute("delete from voice where item=?", (item,))
        if old:
            old[0].unlink(missing_ok=True)
