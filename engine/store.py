"""SQLite storage. One page is written in one transaction, so a crash never leaves half a page."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, sha TEXT UNIQUE, pdf TEXT, pages INTEGER);
CREATE TABLE IF NOT EXISTS pages(job INTEGER, page INTEGER, source TEXT, seconds REAL, info TEXT,
  PRIMARY KEY(job, page));
CREATE TABLE IF NOT EXISTS lines(job INTEGER, page INTEGER, idx INTEGER, role TEXT, tbl INTEGER, rtl INTEGER,
  box TEXT, text TEXT, doubts TEXT, segments TEXT, PRIMARY KEY(job, page, idx));
CREATE TABLE IF NOT EXISTS corrections(id INTEGER PRIMARY KEY, job INTEGER, page INTEGER, idx INTEGER,
  text TEXT, made TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS books(job INTEGER PRIMARY KEY, name TEXT, wanted TEXT, preset TEXT);
"""


class Store:
    def __init__(self, path):
        self.path = path
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        if "batch" not in [c[1] for c in self.db.execute("PRAGMA table_info(corrections)")]:
            self.db.execute("ALTER TABLE corrections ADD COLUMN batch TEXT")

    def job(self, sha, pdf, pages):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO jobs(sha, pdf, pages) VALUES(?,?,?)", (sha, pdf, pages))
        return self.db.execute("SELECT id FROM jobs WHERE sha=?", (sha,)).fetchone()[0]

    def done(self, job):
        return {r[0] for r in self.db.execute("SELECT page FROM pages WHERE job=?", (job,))}

    def save_page(self, job, page, source, seconds, info, lines):
        with self.db:
            self.db.execute("DELETE FROM lines WHERE job=? AND page=?", (job, page))
            self.db.executemany("INSERT INTO lines VALUES(?,?,?,?,?,?,?,?,?,?)", [
                (job, page, i, l["role"], l["table"], int(l["rtl"]), json.dumps(l["box"]), l["text"],
                 json.dumps(l["doubts"]), json.dumps(l["segments"], ensure_ascii=False))
                for i, l in enumerate(lines)])
            self.db.execute("INSERT OR REPLACE INTO pages VALUES(?,?,?,?,?)",
                            (job, page, source, seconds, json.dumps(info)))

    def fixes(self, job):
        """{(page, idx): latest corrected text}"""
        return {(r["page"], r["idx"]): r["text"] for r in self.db.execute(
            "SELECT page, idx, text FROM corrections WHERE job=? ORDER BY id", (job,))}

    def fix(self, job, page, idx, text, batch=None):
        with self.db:
            self.db.execute("INSERT INTO corrections(job, page, idx, text, batch) VALUES(?,?,?,?,?)",
                            (job, page, idx, text, batch))

    def lines(self, job, page):
        return self.db.execute("SELECT * FROM lines WHERE job=? AND page=? ORDER BY idx", (job, page)).fetchall()

    def clear_reading(self, job):
        """Forget what was read and corrected in a book (the Claude panel's tables must exist)."""
        with self.db:
            for table in ("pages", "lines", "corrections", "claude_checks"):
                self.db.execute(f"DELETE FROM {table} WHERE job=?", (job,))

    def forget(self, job):
        """Remove a book entirely, and overwrite the space it took in the database file."""
        self.db.execute("PRAGMA secure_delete=ON")
        with self.db:
            self.db.execute("DELETE FROM claude_cache WHERE key IN (SELECT key FROM claude_checks WHERE job=?)", (job,))
        self.clear_reading(job)
        with self.db:
            for table in ("books", "claude_usage", "claude_limit"):
                self.db.execute(f"DELETE FROM {table} WHERE job=?", (job,))
            self.db.execute("DELETE FROM jobs WHERE id=?", (job,))
        self.db.execute("VACUUM")
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
