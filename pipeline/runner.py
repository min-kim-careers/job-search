"""Runs one background job at a time, keeps its log, and starts the daily run. Knows nothing about what the job does."""
import contextvars
import threading
import time
from datetime import datetime, time as clock, timedelta
from zoneinfo import ZoneInfo

from pipeline import db

job = {"running": False, "stop": False, "id": 0, "started": 0, "step": "", "progress": None, "done": 0, "total": 0}  # step: what it is doing now, for the page. progress: 0 to 1, or None if it can't be told. done and total: see doing()
errors = []  # error lines of the current job
after = None  # called when a job has ended, so what waited for it can start
lock = threading.Lock()  # so a click and the daily run can't both start a job


class Stopped(Exception):
    """The user pressed Stop."""


def log(msg, level="info", error=None):
    """level: job (heading), info, ok, warn or error. error: an unexpected one, kept in full but not shown."""
    if level == "error":
        errors.append(msg)
    db.add_log(job["id"], level, msg, error)


def progress(part):
    """How far the current job is, from 0 to 1, for the bar on the page."""
    job["progress"] = round(min(1, max(0, part)), 3)


def doing(done, total):
    """For work on a known number of things: how many are finished, so the page can show real counts."""
    job.update(done=done, total=total)


def step(name):
    """What the current job is doing now, in a few words, for the page."""
    job["step"] = name


def wait(seconds):
    """Sleep, but raise Stopped as soon as Stop is pressed."""
    end = time.time() + seconds
    while True:
        if job["stop"]:
            raise Stopped
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(left, 1))


def start(title, work, main=True):
    """Run work() in the background. Returns False if a job is already running. main=False: a small job, whose success doesn't hide a failed run."""
    with lock:
        if job["running"]:
            return False
        job.update(running=True, stop=False, id=db.next_job(), started=time.time(), step="", progress=None, done=0, total=0)
        errors.clear()
    log(title, "job")
    threading.Thread(target=contextvars.copy_context().run, args=(_run, work, main), daemon=True).start()  # with a copy, as a new thread forgets db.source
    return True


def _run(work, main):
    db.job.set(job["id"])
    try:
        work()
    except Stopped:
        log("Stopped. What was done so far is kept.", "warn")
    except Exception as e:
        log(f"The run stopped: {type(e).__name__}: {e}", "error", e)
    finally:
        seconds = round(time.time() - job["started"])
        log(f"Finished in {seconds // 60} min {seconds % 60} s" + (f", {len(errors)} problem(s)" if errors else ""), "warn" if errors else "ok")
        if errors:
            db.set_event("run_failed", errors[0][:250])
        elif main and not job["stop"]:
            db.set_event("run_ok")
            db.clear_event("run_failed")
        job["running"] = False
        if after:
            after()


def due_times(s):
    """Every scheduled time from 8 days ago to 8 days ahead, in order."""
    tz = ZoneInfo(s["timezone"])
    today = datetime.now(tz).date()
    days = [today + timedelta(days=n) for n in range(-8, 9)]
    return [datetime.combine(d, clock.fromisoformat(s["time"]), tz) for d in days if str(d.weekday()) in s["days"]]


def next_run():
    """The next scheduled time, or None if the schedule is off."""
    s = db.schedule()
    return next((d for d in due_times(s) if d.timestamp() > time.time()), None) if s["enabled"] else None


def problem():
    """What the user should know about, or ""."""
    return _problem()[0]


def problem_at():
    """When that happened, so the page shows each one once. 0 without one."""
    return _problem()[1]


def _problem():
    for name, label in (("run_failed", "Last run had a problem"), ("backup_failed", "Backup failed")):
        if e := db.event(name):
            return f"{label}: {e['note']}", e["time"]
    return "", 0


def run_schedule(daily):
    """Loop for a background thread: calls daily() at each due time (once, late, if the app was off), and backs up daily."""
    db.source.set("schedule")
    while True:
        try:
            s = db.schedule()
            due = [d for d in due_times(s) if d.timestamp() <= time.time()]
            if s["enabled"] and due and due[-1].timestamp() > s["last_run"] and not job["running"]:
                db.update_schedule(last_run=time.time())  # first, so a crash can't make it run again and again
                daily()
            if not job["running"] and db.hours_since("backup") >= 24:
                db.set_event("backup")  # first, so a failing backup is tried once a day
                try:
                    db.backup()
                    db.clear_event("backup_failed")
                except Exception as e:
                    db.set_event("backup_failed", str(e)[:200])
                    db.add_log(0, "crash", "The backup failed", e)
        except Exception as e:
            log(f"Scheduled run skipped: {e}", "warn", e)
        time.sleep(30)
