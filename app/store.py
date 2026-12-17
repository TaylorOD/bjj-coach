"""The things I keep: saved clips with notes, and study plans. One small sqlite file in the state folder."""
import json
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
            self.db.execute("create table if not exists plans (id integer primary key autoincrement, "
                            "title text not null, topic text not null, steps text not null, made_at real not null)")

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

    def add_plan(self, plan):
        with self.lock, self.db:
            cur = self.db.execute("insert into plans (title, topic, steps, made_at) values (?, ?, ?, ?)",
                                  (plan["title"], plan["topic"], json.dumps(plan["steps"]), time.time()))
            return cur.lastrowid

    def plans(self):
        """Every plan, newest first, without its steps."""
        with self.lock:
            rows = self.db.execute("select id, title, topic, steps, made_at from plans order by id desc").fetchall()
        return [{"id": i, "title": t, "topic": tp, "count": len(json.loads(s)), "made_at": m} for i, t, tp, s, m in rows]

    def plan(self, plan_id):
        with self.lock:
            row = self.db.execute("select id, title, topic, steps, made_at from plans where id=?", (plan_id,)).fetchone()
        if not row:
            raise KeyError(plan_id)
        return {"id": row[0], "title": row[1], "topic": row[2], "steps": json.loads(row[3]), "made_at": row[4]}

    def delete_plan(self, plan_id):
        with self.lock, self.db:
            self.db.execute("delete from plans where id=?", (plan_id,))
