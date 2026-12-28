"""API server for the dashboard (web/), and the daily schedule."""
import os
import re
import threading
import time
import urllib.parse
from datetime import time as clock
from typing import Literal
from zoneinfo import available_timezones

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

import daily
import store
from pipeline import db, llm, runner

DEMO = db.PATH.stem == "demo"  # made-up ads: never contacts job sites or Claude

app = FastAPI()
store.init()


@app.middleware("http")
async def same_site_only(request: Request, call_next):
    """Refuse requests sent by other websites open in the same browser."""
    origin = request.headers.get("origin")
    if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Blocked: sent by another website", 403)
    return await call_next(request)


@app.get("/api/status")
def status():
    """The current job, counts, any problem, and what still needs setting up (never the keys)."""
    missing = [name for name, ok in (("Adzuna", os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")), ("Claude", llm.ready())) if not ok]
    return runner.job | {"counts": store.counts(), "problem": runner.problem(), "missing": [] if DEMO else missing, "demo": DEMO,
                         "next": runner.next_run()}


@app.get("/api/jobs")
def jobs(status: Literal["new", "applied", "skipped", "removed", "closed"] = "new"):
    return store.listing(status)


@app.get("/api/jobs/{job_id}")
def job(job_id: int):
    return store.get(job_id) or not_found()


def not_found():
    raise HTTPException(404, "Not found")


class Decision(BaseModel):
    status: Literal["new", "applied", "skipped"]
    reason: str = ""


@app.post("/api/jobs/{job_id}")
def decide(job_id: int, d: Decision):
    if not store.get(job_id):
        not_found()
    store.update(job_id, status=d.status, reason=d.reason[:200], decided_at=None if d.status == "new" else time.time())
    return {"ok": True}


def start(title, work):
    if DEMO:
        raise HTTPException(400, "These are made-up ads, so runs are off")
    if not runner.start(title, work):
        raise HTTPException(409, "A run is already going")
    return {"ok": True}


@app.post("/api/run")
def run_now():
    return start("Run", daily.run)


@app.post("/api/stop")
def stop():
    runner.job["stop"] = runner.job["running"]
    return {"ok": True}


@app.get("/api/log")
def log():
    return db.logs()


@app.get("/api/schedule")
def get_schedule():
    return db.schedule() | {"timezones": sorted(available_timezones())}


class ScheduleUpdate(BaseModel):
    enabled: bool | None = None
    days: str | None = None
    time: str | None = None
    timezone: str | None = None


@app.patch("/api/schedule")
def set_schedule(req: ScheduleUpdate):
    new = req.model_dump(exclude_none=True)
    if not re.fullmatch("[0-6]{0,7}", new.get("days", "")) or new.get("timezone", "UTC") not in available_timezones():
        raise HTTPException(400, "Unknown day or timezone")
    try:
        clock.fromisoformat(new.get("time", "05:00"))
    except ValueError:
        raise HTTPException(400, "Write the time like 05:00") from None
    db.update_schedule(**new, last_run=time.time())  # wait for the next set time instead of running at once
    return get_schedule()


if not DEMO:
    threading.Thread(target=runner.run_schedule, args=(lambda: runner.start("Daily run", daily.run),), daemon=True).start()
