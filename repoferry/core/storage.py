import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, dest TEXT,
  config TEXT, status TEXT, created REAL, finished REAL);
CREATE TABLE IF NOT EXISTS items(job_id INTEGER, repo TEXT, stage TEXT, status TEXT, detail TEXT,
  updated REAL, PRIMARY KEY(job_id, repo, stage));
CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, ts REAL,
  level TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS mapping(job_id INTEGER, repo TEXT, kind TEXT, src_id TEXT, dst_id TEXT,
  PRIMARY KEY(job_id, repo, kind, src_id));
"""


class Store:
    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def _exec(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql, args=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    # settings
    def get_setting(self, key, default=None):
        rows = self._all("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key, value):
        self._exec("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))

    # jobs
    def create_job(self, source, dest, config):
        cur = self._exec("INSERT INTO jobs(source,dest,config,status,created) VALUES(?,?,?,?,?)",
                         (source, dest, json.dumps(config), "pending", time.time()))
        return cur.lastrowid

    def get_job(self, job_id):
        rows = self._all("SELECT * FROM jobs WHERE id=?", (job_id,))
        if not rows:
            return None
        rows[0]["config"] = json.loads(rows[0]["config"])
        return rows[0]

    def set_job_status(self, job_id, status):
        done = time.time() if status in ("completed", "failed", "cancelled") else None
        self._exec("UPDATE jobs SET status=?, finished=COALESCE(?, finished) WHERE id=?", (status, done, job_id))

    def list_jobs(self, limit=50):
        return self._all("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))

    # items
    def set_item(self, job_id, repo, stage, status, detail=""):
        self._exec("INSERT OR REPLACE INTO items VALUES(?,?,?,?,?,?)",
                   (job_id, repo, stage, status, detail, time.time()))

    def item_status(self, job_id, repo, stage):
        rows = self._all("SELECT status FROM items WHERE job_id=? AND repo=? AND stage=?", (job_id, repo, stage))
        return rows[0]["status"] if rows else None

    def items(self, job_id):
        return self._all("SELECT * FROM items WHERE job_id=? ORDER BY updated", (job_id,))

    # mapping
    def map_get(self, job_id, repo, kind, src_id):
        rows = self._all("SELECT dst_id FROM mapping WHERE job_id=? AND repo=? AND kind=? AND src_id=?",
                         (job_id, repo, kind, str(src_id)))
        return rows[0]["dst_id"] if rows else None

    def map_set(self, job_id, repo, kind, src_id, dst_id):
        self._exec("INSERT OR REPLACE INTO mapping VALUES(?,?,?,?,?)", (job_id, repo, kind, str(src_id), str(dst_id)))

    # logs
    def add_log(self, job_id, level, message):
        self._exec("INSERT INTO logs(job_id,ts,level,message) VALUES(?,?,?,?)", (job_id, time.time(), level, message))

    def logs(self, job_id=None, level=None, text=None):
        sql, args = "SELECT * FROM logs WHERE 1=1", []
        if job_id is not None:
            sql += " AND job_id=?"; args.append(job_id)
        if level:
            sql += " AND level=?"; args.append(level)
        if text:
            sql += " AND message LIKE ?"; args.append(f"%{text}%")
        return self._all(sql + " ORDER BY id", args)

    def stats(self):
        rows = self._all("SELECT status, COUNT(*) AS n FROM items GROUP BY status")
        return {r["status"]: r["n"] for r in rows}

    def mark_interrupted(self):
        self._exec("UPDATE jobs SET status='interrupted' WHERE status IN ('running','paused','pending')")

    def repos_migrated(self):
        return self._all("SELECT COUNT(*) AS n FROM items WHERE stage='repo' AND status='done'")[0]["n"]

    def backup(self, path):
        import sqlite3
        dst = sqlite3.connect(path)
        with self._lock:
            self._db.backup(dst)
        dst.close()
        return path

    def close(self):
        with self._lock:
            self._db.close()
