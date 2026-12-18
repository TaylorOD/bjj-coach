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
            # the video and time too, so a saved clip can be found again after the index is rebuilt
            cols = {r[1] for r in self.db.execute("pragma table_info(saved)")}
            if "rel" not in cols:
                self.db.execute("alter table saved add column rel text")
                self.db.execute("alter table saved add column start real")
            self.db.execute("create table if not exists plans (id integer primary key autoincrement, "
                            "title text not null, topic text not null, steps text not null, made_at real not null)")
            have = {r[1] for r in self.db.execute("pragma table_info(plans)")}
            if "drill" not in have:
                self.db.execute("alter table plans add column drill text not null default ''")
            if "spares" not in have:
                self.db.execute("alter table plans add column spares text not null default '{}'")

    def saved(self):
        """Saved clips, newest first, as (clip id, note, saved at, video path, start)."""
        with self.lock:
            return self.db.execute("select clip, note, saved_at, rel, start from saved order by saved_at desc").fetchall()

    def save(self, clip, note="", rel=None, start=None):
        """Saves a clip, or changes its note if it's saved already."""
        with self.lock, self.db:
            self.db.execute("insert into saved (clip, note, saved_at, rel, start) values (?, ?, ?, ?, ?) "
                            "on conflict(clip) do update set note=excluded.note, "
                            "rel=coalesce(excluded.rel, rel), start=coalesce(excluded.start, start)",
                            (clip, note, time.time(), rel, start))

    def moved(self, old, new, rel, start):
        """A saved clip has a new window id after a rebuild."""
        with self.lock, self.db:
            if old != new and not self.db.execute("select 1 from saved where clip=?", (new,)).fetchone():
                self.db.execute("update saved set clip=? where clip=?", (new, old))
            self.db.execute("update saved set rel=?, start=? where clip=?", (rel, start, new))

    def unsave(self, clip):
        with self.lock, self.db:
            self.db.execute("delete from saved where clip=?", (clip,))

    def add_plan(self, plan):
        with self.lock, self.db:
            cur = self.db.execute("insert into plans (title, topic, steps, made_at, drill, spares) values (?, ?, ?, ?, ?, ?)",
                                  (plan["title"], plan["topic"], json.dumps(plan["steps"]), time.time(),
                                   plan.get("drill", ""), json.dumps(plan.get("spares") or {})))
            return cur.lastrowid

    def plans(self):
        """Every plan, newest first, without its steps."""
        with self.lock:
            rows = self.db.execute("select id, title, topic, steps, made_at from plans order by id desc").fetchall()
        return [{"id": i, "title": t, "topic": tp, "count": len(json.loads(s)), "made_at": m} for i, t, tp, s, m in rows]

    def plan(self, plan_id):
        with self.lock:
            row = self.db.execute("select id, title, topic, steps, made_at, drill, spares from plans where id=?",
                                  (plan_id,)).fetchone()
        if not row:
            raise KeyError(plan_id)
        return {"id": row[0], "title": row[1], "topic": row[2], "steps": json.loads(row[3]), "made_at": row[4],
                "drill": row[5], "spares": json.loads(row[6] or "{}")}

    def update_plan(self, plan_id, steps, spares):
        with self.lock, self.db:
            self.db.execute("update plans set steps=?, spares=? where id=?", (json.dumps(steps), json.dumps(spares), plan_id))

    def delete_plan(self, plan_id):
        with self.lock, self.db:
            self.db.execute("delete from plans where id=?", (plan_id,))
