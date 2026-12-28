"""Shared storage: one SQLite file, with tables any pipeline app needs (logs, schedule, events), and daily backups."""
import os
import sqlite3
import time
from pathlib import Path

PATH = Path(os.environ.get("DB_PATH") or "data/app.db")
KEEP_LOGS = 2000     # lines
KEEP_BACKUPS = 7     # daily copies


def run(sql, params=()):
    """Run one query, return rows as dicts."""
    con = sqlite3.connect(PATH, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute(sql, params)]
        con.commit()
        return rows
    finally:
        con.close()


def init():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    run("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, job INTEGER, time REAL, level TEXT, msg TEXT)")
    # One row. days: Monday = 0. time: 24h, in timezone. last_run: last scheduled start, or last change to the schedule.
    run("""CREATE TABLE IF NOT EXISTS schedule (enabled INTEGER DEFAULT 0, days TEXT DEFAULT '0123456', time TEXT DEFAULT '05:00',
           timezone TEXT DEFAULT 'Australia/Melbourne', last_run REAL DEFAULT 0)""")
    if not run("SELECT 1 FROM schedule"):
        run("INSERT INTO schedule DEFAULT VALUES")
    # When things last happened, e.g. run_ok, run_failed, backup. note: the reason, if any.
    run("CREATE TABLE IF NOT EXISTS events (name TEXT PRIMARY KEY, time REAL, note TEXT)")


def event(name):
    """{name, time, note}, or None if it never happened."""
    return next(iter(run("SELECT * FROM events WHERE name = ?", (name,))), None)


def set_event(name, note=""):
    run("INSERT OR REPLACE INTO events VALUES (?,?,?)", (name, time.time(), note))


def clear_event(name):
    run("DELETE FROM events WHERE name = ?", (name,))


def hours_since(name):
    e = event(name)
    return (time.time() - e["time"]) / 3600 if e else float("inf")


def schedule():
    return run("SELECT * FROM schedule")[0]


def update_schedule(**fields):
    for k in ("enabled", "days", "time", "timezone", "last_run"):
        if k in fields:
            run(f"UPDATE schedule SET {k} = ?", (fields[k],))


def add_log(job, level, msg):
    run("INSERT INTO logs (job, time, level, msg) VALUES (?,?,?,?)", (job, time.time(), level, msg))


def logs(limit=300):
    """The newest lines, oldest first."""
    run("DELETE FROM logs WHERE id <= (SELECT MAX(id) FROM logs) - ?", (KEEP_LOGS,))
    return run("SELECT * FROM (SELECT * FROM logs ORDER BY id DESC LIMIT ?) ORDER BY id", (limit,))


def next_job():
    return (run("SELECT MAX(job) AS j FROM logs")[0]["j"] or 0) + 1


def backup():
    """Full copy in backups/ next to the database, one per day, the newest few kept."""
    folder = PATH.with_name("backups")
    folder.mkdir(exist_ok=True)
    target = folder / time.strftime(f"{PATH.stem}-%Y-%m-%d.db")
    part = target.with_suffix(".part")  # finished first, so a crash can't leave half a backup
    part.unlink(missing_ok=True)
    a, b = sqlite3.connect(PATH), sqlite3.connect(part)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()
    os.replace(part, target)
    for old in sorted(folder.glob(f"{PATH.stem}-*.db"))[:-KEEP_BACKUPS]:
        old.unlink()
