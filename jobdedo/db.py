"""SQLite log so nobody gets contacted twice and daily caps are respected."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS outreach (
    id INTEGER PRIMARY KEY,
    recruiter_key TEXT NOT NULL,
    name TEXT, company TEXT,
    channel TEXT NOT NULL,          -- linkedin_invite | linkedin_message | email
    target TEXT,                    -- profile url or email address
    status TEXT NOT NULL,           -- sent | failed
    detail TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_key ON outreach(recruiter_key, channel);
"""


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript(SCHEMA)

    def already(self, key: str, channel_prefix: str) -> bool:
        cur = self.conn.execute(
            "SELECT 1 FROM outreach WHERE recruiter_key=? AND channel LIKE ? AND status='sent' LIMIT 1",
            (key, channel_prefix + "%"))
        return cur.fetchone() is not None

    def count_today(self, channel_prefix: str) -> int:
        cur = self.conn.execute(
            "SELECT COUNT(*) FROM outreach WHERE channel LIKE ? AND status='sent' AND created_at >= ?",
            (channel_prefix + "%", date.today().isoformat()))
        return cur.fetchone()[0]

    def log(self, key, name, company, channel, target, status, detail=""):
        self.conn.execute(
            "INSERT INTO outreach(recruiter_key,name,company,channel,target,status,detail,created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (key, name, company, channel, target, status, detail[:500],
             datetime.now().isoformat(timespec="seconds")))
        self.conn.commit()

    def rows(self, company: str | None = None):
        q = "SELECT created_at,company,name,channel,target,status,detail FROM outreach"
        args = ()
        if company:
            q += " WHERE lower(company)=lower(?)"
            args = (company,)
        return self.conn.execute(q + " ORDER BY id DESC LIMIT 200", args).fetchall()
