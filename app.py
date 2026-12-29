"""API server for the dashboard (web/), and the daily schedule."""
import json
import os
import re
import threading
import time
import urllib.parse
from datetime import time as clock
from typing import Literal
from zoneinfo import available_timezones

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

import daily
import judge
import resume
import rules
import sources
import store
from pipeline import db, keys, llm, runner

DEMO = db.PATH.stem == "demo"  # made-up ads: never contacts job sites or an AI
OPEN_TO = [a for a in (os.environ.get("BIND"), os.environ.get("TAILSCALE_IP")) if a and not a.startswith("127.")]  # addresses other devices can use

app = FastAPI()
store.init()
daily.rescore()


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
    missing = [name for name, ok in (("Adzuna", keys.get("ADZUNA_APP_ID") and keys.get("ADZUNA_APP_KEY")), ("the AI", llm.ready())) if not ok]
    return runner.job | {"counts": store.counts(), "problem": runner.problem(), "missing": [] if DEMO else missing, "demo": DEMO,
                         "next": f"{due:%a %d %b, %H:%M}" if (due := runner.next_run()) else "", "ai": llm.name(), "resume": bool(resume.get()),
                         "waiting": store.waiting(), "batch": daily.MAX_JUDGED, "fetch_at": daily.fetch_at(), "clash": daily.clash()}


class View(BaseModel):
    filters: dict[str, bool | list[str]]
    sort: str = Field(max_length=20)


@app.get("/api/view")
def view():
    """The filters and sort order last used, on any device."""
    saved = db.event("view")
    return json.loads(saved["note"]) if saved else {}


@app.put("/api/view")
def save_view(v: View):
    db.set_event("view", v.model_dump_json())
    return {"ok": True}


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


@app.post("/api/jobs/{job_id}")
def decide(job_id: int, d: Decision):
    if not store.get(job_id):
        not_found()
    store.update(job_id, status=d.status, reason="", decided_at=None if d.status == "new" else time.time())
    return {"ok": True}


class Block(BaseModel):
    name: str = Field(max_length=100)


@app.post("/api/jobs/{job_id}/block")
def block(job_id: int, req: Block):
    """Skip this job's company from now on, and remove its undecided jobs. The name can be shorter, to cover similar ones."""
    can_save()
    job, name = store.get(job_id) or not_found(), req.name.strip()
    if len(name) < 3 or "not named" in job["company"] or not rules.blocked(job["company"], [name]):
        raise HTTPException(400, f"Use at least 3 letters from the start of a word in: {job['company']}")
    names = rules.settings()["excluded"]
    if name.lower() not in [n.lower() for n in names]:
        rules.save(excluded=[*names, name])
    return {"removed": store.remove_blocked(name)}


class Note(BaseModel):
    text: str = Field(max_length=500)


@app.post("/api/jobs/{job_id}/notes")
def add_note(job_id: int, note: Note):
    if not store.get(job_id):
        not_found()
    if not note.text.strip():
        raise HTTPException(400, "Write something first")
    store.add_note(job_id, note.text.strip())
    return store.get(job_id)


@app.get("/api/notes")
def all_notes():
    return store.notes()


@app.patch("/api/notes/{note_id}")
def change_note(note_id: int, note: Note):
    store.change_note(note_id, note.text.strip())
    return store.notes()


class Check(BaseModel):
    full_text: str = Field("", max_length=30000)  # the whole ad, if the owner pasted it


@app.post("/api/jobs/{job_id}/check")
def check(job_id: int, req: Check):
    """Have the AI judge this one job again."""
    job = store.get(job_id) or not_found()
    full = req.full_text.strip()[:judge.MAX_FULL]
    if full and len(full) < 100:
        raise HTTPException(400, "That's too short to be a full ad")
    if not full:
        needs_ad(job)
    if DEMO or runner.job["running"]:
        return start("Check again", None)  # gives the reason it can't start
    if full:
        store.update(job_id, full_text=full, pay=rules.stated_pay(full) or job["pay"])
    return start("Check again", lambda: daily.check_again(job_id), main=False)


@app.post("/api/jobs/{job_id}/message")
def message(job_id: int):
    """Have the AI draft a message for this one job."""
    needs_ad(store.get(job_id) or not_found())
    return start("Write a message", lambda: daily.write_message(job_id), main=False)


def needs_ad(job):
    if not job["full_text"] and job["source"].endswith(" email"):
        raise HTTPException(400, "This job only has a title. Paste the full ad first")


def start(title, work, main=True):
    if DEMO:
        raise HTTPException(400, "These are made-up ads, so runs are off")
    if not runner.start(title, work, main):
        raise HTTPException(409, "A run is already going")
    return {"ok": True}


@app.post("/api/run")
def run_now():
    return start("Get new jobs", daily.fetch)


@app.post("/api/judge")
def judge_now():
    return start("Judge waiting jobs", daily.judge_waiting)


@app.post("/api/stop")
def stop():
    runner.job["stop"] = runner.job["running"]
    return {"ok": True}


@app.get("/api/log")
def log():
    return db.logs()


@app.get("/api/settings")
def get_settings():
    """What is set up. Never the keys: only the last 4 characters, and only if no other device can open the app."""
    def info(name):
        key = keys.get(name)
        return {"set": bool(key), "saved": keys.is_saved(name), "end": key[-4:] if not OPEN_TO and len(key) > 12 else ""}
    services = [{k: s[k] for k in ("name", "get_key", "cost")} | {"id": i, "models": llm.models(i)} | info(s["key"]) for i, s in llm.SERVICES.items()]
    return {"open_to": OPEN_TO, "service": llm.service(), "services": services, "adzuna": info("ADZUNA_APP_KEY"),
            "profile": judge.PROFILE.read_text() if judge.PROFILE.exists() else "", "blocked": rules.settings()["excluded"], "titles": rules.settings()["titles"] or [], "resume": resume.get()}


def can_save(*values):
    if DEMO:
        raise HTTPException(400, "These are made-up ads, so settings can't be changed")
    if not all(re.fullmatch(r"[!-~]+", v) for v in values):  # plain characters, no spaces
        raise HTTPException(400, "That doesn't look like a key. Copy it again")


class AiSettings(BaseModel):
    service: str
    key: str = Field("", max_length=500)     # "" = keep the saved key
    models: str = Field("", max_length=200)  # comma-separated, tried in order


@app.put("/api/settings/ai")
def save_ai(req: AiSettings):
    """Choose the AI. Each model is tested first; nothing is saved if that fails."""
    if req.service not in llm.SERVICES:
        raise HTTPException(400, "Unknown service")
    name = llm.SERVICES[req.service]["key"]
    models = llm.split(req.models) or llm.split(llm.SERVICES[req.service]["models"])
    key = req.key.strip() or keys.get(name)
    can_save(key, *models)
    schema = {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"], "additionalProperties": False}
    works, busy = 0, ""
    for model in models:
        try:
            llm.ask_with(req.service, model, key, "Answer with the word ok.", "Test", schema)
            works += 1
        except llm.Busy as e:  # fine if another model works
            busy = str(e)
        except RuntimeError as e:
            raise HTTPException(400, f"Not saved. {e}") from None
    if not works:
        raise HTTPException(502, f"Not saved. Try again later: {busy}")
    keys.save(**{"AI_SERVICE": req.service, f"{req.service.upper()}_MODEL": ",".join(models)} | ({name: key} if req.key.strip() else {}))
    return get_settings()


class AdzunaKeys(BaseModel):
    app_id: str = Field(max_length=100)
    app_key: str = Field(max_length=200)


@app.put("/api/settings/adzuna")
def save_adzuna(req: AdzunaKeys):
    app_id, app_key = req.app_id.strip(), req.app_key.strip()
    can_save(app_id, app_key)
    try:
        sources.check_adzuna(app_id, app_key)
    except (sources.SlowDown, sources.Failed) as e:
        raise HTTPException(400, f"Not saved. Adzuna: {e}") from None
    keys.save(ADZUNA_APP_ID=app_id, ADZUNA_APP_KEY=app_key)
    return get_settings()


class Profile(BaseModel):
    text: str = Field(min_length=50, max_length=10000)


@app.put("/api/settings/profile")
def save_profile(req: Profile):
    can_save()
    judge.PROFILE.write_text(req.text.strip() + "\n")
    return get_settings()


@app.post("/api/settings/resume/read")
async def read_resume(request: Request):
    """The text of an uploaded resume, for the owner to check. Nothing is saved or sent to the AI yet."""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > resume.MAX_FILE:
            raise HTTPException(400, "That file is over 5 MB")
    try:
        return {"text": await run_in_threadpool(resume.read, data)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


class Resume(BaseModel):
    text: str = Field(max_length=resume.MAX_TEXT)


@app.put("/api/settings/resume")
def save_resume(req: Resume):
    can_save()
    resume.save(req.text)
    return get_settings()


class Titles(BaseModel):
    titles: list[str] = Field(max_length=50)


@app.put("/api/settings/titles")
def save_titles(req: Titles):
    """What to search for from the next fetch. [] = the built-in searches."""
    can_save()
    rules.save(titles=rules.clean_titles(req.titles))
    for source in ("Adzuna", "Indeed"):
        db.clear_event(f"ok {source}")  # new searches look back a week, not only to the last fetch
    return get_settings()


@app.post("/api/settings/titles/suggest")
def suggest_titles():
    """Titles picked by the AI, for the owner to check. Nothing is saved."""
    can_save()
    if not llm.ready():
        raise HTTPException(400, "No AI is connected. Add one in Settings")
    try:
        return {"titles": judge.titles()}
    except (llm.Busy, RuntimeError) as e:
        raise HTTPException(502, f"Couldn't choose them: {e}") from None


class Blocked(BaseModel):
    names: list[str] = Field(max_length=500)


@app.put("/api/settings/blocked")
def save_blocked(req: Blocked):
    """Only changes what happens to new ads."""
    can_save()
    names = list(dict.fromkeys(n.strip() for n in req.names if n.strip()))
    if any(len(n) < 2 or len(n) > 100 for n in names):
        raise HTTPException(400, "Each name needs 2 to 100 letters")
    rules.save(excluded=names)
    return get_settings()


@app.delete("/api/settings/{service}")
def remove_key(service: str):
    """Forget a key saved in Settings. One in .env is used again."""
    can_save()
    if service != "adzuna" and service not in llm.SERVICES:
        not_found()
    names = ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"] if service == "adzuna" else [llm.SERVICES[service]["key"]]
    keys.save(**dict.fromkeys(names, ""))
    return get_settings()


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
