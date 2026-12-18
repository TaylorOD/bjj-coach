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
            # folders in Saved. an item is c<clip id> for a saved clip, so one clip can sit in many folders
            self.db.execute("create table if not exists folders (id integer primary key autoincrement, "
                            "name text not null unique collate nocase, made_at real not null)")
            self.db.execute("create table if not exists folder_items (folder integer not null, item text not null, "
                            "pos real not null, added_at real not null, primary key (folder, item))")
            # practice log: watched, tried in training, or revisit, with what failed. clips keep their video
            # and time like saved clips do, so the log survives an index rebuild
            self.db.execute("create table if not exists practice (id integer primary key autoincrement, item text not null, "
                            "status text not null, failed text not null default '', at real not null, rel text, start real)")
            # today's clip: what was shown each day, so it stays all day and isnt shown again tomorrow
            self.db.execute("create table if not exists daily (day text primary key, item text not null, why text not null)")
            self.db.execute("create table if not exists snooze (item text primary key, until real not null)")
            have = {r[1] for r in self.db.execute("pragma table_info(folders)")}
            if "last" not in have:  # where I stopped playing it, so another device picks up there
                self.db.execute("alter table folders add column last text")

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
            if old != new:
                self.db.execute("update or ignore folder_items set item=? where item=?", (f"c{new}", f"c{old}"))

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

    # folders

    def folders(self):
        """Every folder with how many things are in it, by name."""
        with self.lock:
            rows = self.db.execute("select f.id, f.name, count(i.item) from folders f left join folder_items i "
                                   "on i.folder = f.id group by f.id order by f.name collate nocase").fetchall()
        return [{"id": i, "name": n, "count": c} for i, n, c in rows]

    def add_folder(self, name):
        name = " ".join(name.split())[:60]
        if not name:
            raise ValueError("a folder needs a name")
        with self.lock, self.db:
            self.db.execute("insert into folders (name, made_at) values (?, ?) on conflict(name) do nothing", (name, time.time()))
            fid = self.db.execute("select id from folders where name=?", (name,)).fetchone()[0]
        return fid

    def folder(self, fid):
        with self.lock:
            row = self.db.execute("select id, name, last from folders where id=?", (fid,)).fetchone()
            if not row:
                raise KeyError(fid)
            items = [r[0] for r in self.db.execute("select item from folder_items where folder=? order by pos, added_at", (fid,))]
        return {"id": row[0], "name": row[1], "items": items, "last": row[2] if row[2] in items else None}

    def move(self, fid, item, to):
        """Puts an item at a new place in the folder, counting from 0."""
        items = self.folder(fid)["items"]
        if item not in items:
            raise KeyError(item)
        items.remove(item)
        items.insert(max(0, min(to, len(items))), item)
        with self.lock, self.db:
            self.db.executemany("update folder_items set pos=? where folder=? and item=?",
                                [(i, fid, it) for i, it in enumerate(items)])

    def played(self, fid, item):
        with self.lock, self.db:
            self.db.execute("update folders set last=? where id=?", (item, fid))

    def delete_folder(self, fid):
        """Only the folder goes. Its clips stay saved with their notes."""
        with self.lock, self.db:
            self.db.execute("delete from folder_items where folder=?", (fid,))
            self.db.execute("delete from folders where id=?", (fid,))

    def file(self, fid, item):
        self.folder(fid)
        with self.lock, self.db:
            last = self.db.execute("select max(pos) from folder_items where folder=?", (fid,)).fetchone()[0] or 0
            self.db.execute("insert into folder_items (folder, item, pos, added_at) values (?, ?, ?, ?) "
                            "on conflict(folder, item) do nothing", (fid, item, last + 1, time.time()))

    def unfile(self, fid, item):
        with self.lock, self.db:
            self.db.execute("delete from folder_items where folder=? and item=?", (fid, item))

    def unfile_everywhere(self, item):
        with self.lock, self.db:
            self.db.execute("delete from folder_items where item=?", (item,))

    def folders_of(self):
        """item: [folder ids] for everything that's in a folder."""
        out = {}
        with self.lock:
            for fid, item in self.db.execute("select folder, item from folder_items"):
                out.setdefault(item, []).append(fid)
        return out

    # practice log

    def log(self, item, status, failed="", rel=None, start=None, at=None):
        with self.lock, self.db:
            cur = self.db.execute("insert into practice (item, status, failed, at, rel, start) values (?, ?, ?, ?, ?, ?)",
                                  (item, status, failed, at or time.time(), rel, start))
            return cur.lastrowid

    def logged(self, since=0):
        """Log entries newest first, as dicts."""
        with self.lock:
            rows = self.db.execute("select id, item, status, failed, at, rel, start from practice where at >= ? "
                                   "order by at desc, id desc", (since,)).fetchall()
        return [dict(zip(("id", "item", "status", "failed", "at", "rel", "start"), r)) for r in rows]

    def unlog(self, entry):
        with self.lock, self.db:
            self.db.execute("delete from practice where id=?", (entry,))

    def relog(self, old, new):
        """A logged clip has a new window id after a rebuild."""
        with self.lock, self.db:
            self.db.execute("update practice set item=? where item=?", (new, old))

    # today's clip

    def picked(self, day):
        with self.lock:
            row = self.db.execute("select item from daily where day=?", (day,)).fetchone()
        return row[0] if row else None

    def picked_why(self, day):
        with self.lock:
            row = self.db.execute("select why from daily where day=?", (day,)).fetchone()
        return row[0] if row else ""

    def pick(self, day, item, why):
        with self.lock, self.db:
            self.db.execute("insert into daily (day, item, why) values (?, ?, ?) on conflict(day) do update "
                            "set item=excluded.item, why=excluded.why", (day, item, why))

    def snooze(self, item, until):
        with self.lock, self.db:
            self.db.execute("insert into snooze (item, until) values (?, ?) on conflict(item) do update set until=excluded.until",
                            (item, until))

    def snoozed(self, now):
        with self.lock:
            return {r[0] for r in self.db.execute("select item from snooze where until > ?", (now,))}
