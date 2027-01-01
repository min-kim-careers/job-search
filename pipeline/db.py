"""Shared storage: one SQLite file, with tables any pipeline app needs (logs, schedule, events), and daily backups."""
import contextvars
import os
import re
import sqlite3
import subprocess
import time
import traceback
from pathlib import Path

PATH = Path(os.environ.get("DB_PATH") or "data/app.db")
LOG_DAYS = 90        # how long the log is kept
LOG_SIZE = 10_000_000  # bytes of it at most, whatever its age
HIDDEN = ("ai", "asked", "crash")  # levels only for debugging: logs() leaves them out, so read them from the table
source = contextvars.ContextVar("source", default="")  # what started this work, saved with every line: a button on the page, the schedule, Ask AI or another program
job = contextvars.ContextVar("job", default=0)  # the run this work is part of, or 0
private = lambda: []  # the app's saved keys, set by the app, so that they're taken out of the log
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
    have = {c["name"] for c in run("PRAGMA table_info(logs)")}
    for name in ("source", "detail"):  # detail: the full text of an unexpected error
        if name not in have:
            run(f"ALTER TABLE logs ADD COLUMN {name} TEXT")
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


def no_keys(text):
    """The text without any key, password or login token."""
    saved = [v for k, v in os.environ.items() if re.search("KEY|TOKEN|PASSWORD|SECRET", k)] + [*private()]
    for key in sorted((k for k in saved if len(k) >= 8), key=len, reverse=True):
        text = text.replace(key, "(key)")
    text = re.sub(r"\b(sk-|AIza|AQ\.|gh[a-z]_|github_pat_|ya29\.)[\w-]{10,}|(?<=Bearer )\S+", "(key)", text)
    return re.sub(r"(?i)\b(api_?key|app_id|app_key|key|token|password)=[^&\s'\"]+", r"\1=(key)", text)


def safe(text):
    """An error's message without keys, email addresses or any long quote, as that can be part of a resume, a letter or an ad."""
    text = re.sub(r"(?<!\w)(['\"]).{60,}\1", "(long text left out)", no_keys(text), flags=re.S)
    return re.sub(r"[^\s'\"<>]+@[\w-]+\.[\w.]+", "(email)", text)


def error_text(e, said=True):
    """Where an error happened, and its message unless said=False, for one that may hold something private.
    A program's error repeats the whole prompt, so that is always left out."""
    parts = []
    while e and len(parts) < 5:
        text = str(e) if said and not isinstance(e, subprocess.SubprocessError) else "(message left out)"
        parts.append("".join(traceback.format_tb(e.__traceback__)) + f"{type(e).__name__}: {safe(text)[:500]}")
        e = e.__cause__ or (None if e.__suppress_context__ else e.__context__)
    return "\n\nCaused by:\n".join(parts)[:8000]


def add_log(job, level, msg, error=None):
    """error: an exception, or the error_text() of one. Never log a resume, letter, email, chat message or full ad."""
    detail = error_text(error) if isinstance(error, BaseException) else error
    if isinstance(error, BaseException) and str(error):
        msg = msg.replace(str(error), safe(str(error)))  # only that part, so a title stays whole
    added = run("INSERT INTO logs (job, time, level, msg, source, detail) VALUES (?,?,?,?,?,?) RETURNING id", (job, time.time(), level, no_keys(msg), source.get(), detail and no_keys(detail)))
    if added[0]["id"] % 200 == 0:
        trim_logs()


def trim_logs():
    """Delete what is older than LOG_DAYS, and the oldest lines over LOG_SIZE."""
    run("DELETE FROM logs WHERE time < ?", (time.time() - LOG_DAYS * 86400,))
    run("""DELETE FROM logs WHERE id <= (SELECT MAX(id) FROM (SELECT id, SUM(100 + length(CAST(msg AS BLOB)) + length(CAST(COALESCE(detail, '') AS BLOB))
           + length(COALESCE(source, ''))) OVER (ORDER BY id DESC) AS size FROM logs) WHERE size > ?)""", (LOG_SIZE,))


def logs(limit=300):
    """The newest lines, oldest first, without what is only for debugging."""
    return run(f"SELECT * FROM (SELECT id, job, time, level, msg FROM logs WHERE level NOT IN {HIDDEN} ORDER BY id DESC LIMIT ?) ORDER BY id", (limit,))


def next_job():
    return (run("SELECT MAX(job) AS j FROM logs")[0]["j"] or 0) + 1


def backup():
    """Full copy in backups/ next to the database, one per day, the newest few kept. Trims the log first."""
    trim_logs()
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
