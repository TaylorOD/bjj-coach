"""The things I keep: saved clips with notes. One small sqlite file in the state folder."""
import sqlite3
import threading
import time
from pathlib import Path


class Store:
    def __init__(self, state_dir):
        path = Path(state_dir) / "store.sqlite"
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute("create table if not exists saved "
                            "(clip integer primary key, note text not null default '', saved_at real not null)")

    def saved(self):
        """Saved clips, newest first, as (clip id, note, saved at)."""
        with self.lock:
            return self.db.execute("select clip, note, saved_at from saved order by saved_at desc").fetchall()

    def save(self, clip, note=""):
        """Saves a clip, or changes its note if it's saved already."""
        with self.lock, self.db:
            self.db.execute("insert into saved (clip, note, saved_at) values (?, ?, ?) "
                            "on conflict(clip) do update set note=excluded.note", (clip, note, time.time()))

    def unsave(self, clip):
        with self.lock, self.db:
            self.db.execute("delete from saved where clip=?", (clip,))
