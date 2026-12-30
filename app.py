"""API server for the dashboard (web/), and the daily schedule. The dashboard only shows jobs and saves decisions.
The rest is for the owner's AI assistant, which calls it when asked (see AGENTS.md)."""
import re
import threading
import time
import urllib.parse
from datetime import time as clock
from typing import Literal
from zoneinfo import available_timezones

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

import chat
import daily
import judge
import rules
import store
from pipeline import db, llm, runner

DEMO = db.PATH.stem == "demo"  # made-up ads: never contacts job sites or an AI

result = {"text": "", "job": None}  # what the last small job has to say, and the job to open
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
    """The current run, counts, any problem, the next scheduled run, and when new jobs can be fetched again (0 = now)."""
    return runner.job | {"counts": store.counts(), "problem": runner.problem(), "demo": DEMO, "waiting": store.waiting(), "batch": daily.MAX_JUDGED, "fetch_at": daily.fetch_at(),
                         "last": db.logs(1)[-1]["msg"] if runner.job["running"] else "", "next": f"{due:%a %d %b, %H:%M}" if (due := runner.next_run()) else "", "tally": store.tally(), "result": result, "claude": llm.ready()}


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
    at: float | None = Field(None, gt=0)  # Undo gives the old time back


@app.post("/api/jobs/{job_id}")
def decide(job_id: int, d: Decision):
    if not store.get(job_id):
        not_found()
    store.update(job_id, status=d.status, reason="", decided_at=None if d.status == "new" else min(d.at or time.time(), time.time()))
    return {"ok": True}


class Outcome(BaseModel):
    what: Literal["", "interview", "offer", "rejected", "followed"]


@app.post("/api/jobs/{job_id}/outcome")
def outcome(job_id: int, o: Outcome):
    """What came of an application. "" = nothing yet."""
    if (store.get(job_id) or not_found())["status"] != "applied":
        raise HTTPException(400, "Mark it as applied first")
    store.mark(job_id, o.what)
    return {"ok": True}


class Pasted(BaseModel):
    text: str = Field(min_length=100, max_length=30000)


@app.post("/api/jobs")
def add_job(req: Pasted):
    """Add a job from an ad the owner copied from any site, then judge it."""
    def work():
        try:
            job_id, done = daily.add_pasted(req.text.strip()[:judge.MAX_FULL])
        except ValueError as e:
            result.update(text=f"Not added: {e}")
            return runner.log(f"Not added: {e}", "warn")
        job = store.get(job_id)
        result.update(text=f"{done}: {job['title']} ({job['company']}).", job=job_id)
        if llm.ready():
            daily.check_again(job_id)
        else:
            result["text"] += " Claude isn't available, so it isn't checked yet."
    return start("Add a job", work, main=False)


class Contact(BaseModel):
    who: str = Field(min_length=2, max_length=500)  # the person, and how the owner knows them


@app.post("/api/jobs/{job_id}/contact")
def make_contact(job_id: int, req: Contact):
    """Draft a message to someone who could help. The owner sends it."""
    store.get(job_id) or not_found()
    return start("Message", lambda: daily.make_contact(job_id, req.who.strip()), main=False)


@app.post("/api/jobs/{job_id}/prep")
def make_prep(job_id: int):
    """Interview practice for this one job."""
    needs_ad(store.get(job_id) or not_found())
    return start("Interview practice", lambda: daily.make_prep(job_id), main=False)


def block_name(name):
    """Skip a company from now on, and remove its undecided jobs. Returns how many. The start of the name is enough."""
    names = rules.settings()["excluded"]
    if name.lower() not in [n.lower() for n in names]:
        rules.save(excluded=[*names, name])
    return store.remove_blocked(name)


class Check(BaseModel):
    full_text: str = Field("", max_length=30000)  # the whole ad, if the owner pasted it
    pack: bool = False  # then write the apply pack too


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

    def work():
        daily.check_again(job_id)
        if req.pack:
            daily.make_pack(job_id)
    return start("Check again", work, main=False)


class Pack(BaseModel):
    wish: str = Field("", max_length=1000)  # what to change or include


@app.post("/api/jobs/{job_id}/pack")
def make_pack(job_id: int, req: Pack):
    """Write the letter, resume points and form answers for this one job. Part of an ad isn't enough to do it well."""
    job = store.get(job_id) or not_found()
    needs_ad(job)
    if judge.extract(job):
        raise HTTPException(400, "This is only the start of the ad. Open the ad, copy all of it and paste it here with \"make the apply pack\"")
    return start("Apply pack", lambda: daily.make_pack(job_id, req.wish.strip()), main=False)


def needs_ad(job):
    if not job["full_text"] and job["source"].endswith(" email"):
        raise HTTPException(400, "This job only has a title. Paste the full ad first")


def can_save():
    if DEMO:
        raise HTTPException(400, "These are made-up ads, so settings can't be changed")


def start(title, work, main=True):
    if DEMO:
        raise HTTPException(400, "These are made-up ads, so runs are off")
    if not runner.job["running"]:
        result.update(text="", job=None)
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


def save_titles(titles):
    """What to search for from the next fetch. [] = the built-in searches."""
    titles = rules.clean_titles(titles)
    rules.save(titles=titles)
    for source in ("Adzuna", "Indeed"):
        db.clear_event(f"ok {source}")  # new searches look back a week, not only to the last fetch
    return titles


@app.get("/api/schedule")
def get_schedule():
    return db.schedule()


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


class Said(BaseModel):
    you: str = Field(max_length=30000)
    app: str = Field(max_length=10000)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=30000)
    job: int | None = None  # the job open on the dashboard
    history: list[Said] = Field([], max_length=4)
    tag: Literal["", "titles", "profile", "schedule", "block", "feedback"] = ""  # a ready-made start, so the words after it need no AI


asking = threading.Lock()


@app.post("/api/ask")
def ask(req: Message):
    """The box at the bottom of the dashboard: understand the message, then do what it asks for. show: jobs to list, if asked."""
    can_save()
    if a := chat.direct(req.tag, req.text, req.job, llm.ready()):
        try:
            return {"reply": act(a, req.text), "show": None}
        except (HTTPException, ValueError) as e:
            return {"reply": f"Not done: {getattr(e, 'detail', None) or e}", "show": None}
    if not llm.ready():
        raise HTTPException(400, "Claude has no login, so the box can't answer. The buttons and Search still work. To fix it, add CLAUDE_CODE_OAUTH_TOKEN to .env")
    if not asking.acquire(blocking=False):
        raise HTTPException(409, "Still answering the last one")
    try:
        reply, actions = chat.understand(chat.SAY.get(req.tag, "") + req.text, req.job, [h.model_dump() for h in req.history])
        lines, chosen = [reply], [a["do"] for a in actions]
        if "get_jobs" in chosen and "check_jobs" in chosen and not daily.fetch_at():  # one run does both: a second can't start during the first
            actions = [a | {"do": "get_and_check"} if a["do"] == "get_jobs" else a for a in actions if a["do"] != "check_jobs"]
        if "full_ad" in chosen and "pack" in chosen:  # the same
            actions = [a | {"do": "full_ad_and_pack"} if a["do"] == "full_ad" else a for a in actions if a["do"] != "pack"]
        for a in actions:
            try:
                lines.append(act(a, req.text))
            except (HTTPException, ValueError) as e:
                lines.append(f"Not done: {getattr(e, 'detail', None) or e}")
        show = next(([i for i in dict.fromkeys(a["jobs"]) if (j := store.get(i)) and j["status"] == "new"] for a in actions if a["do"] == "show"), None)
        return {"reply": "\n".join(line for line in lines if line) or "I didn't understand that. Say it another way", "show": show or None}
    except llm.Busy as e:
        raise HTTPException(503, f"Claude's limit is reached or it's busy ({e}). The buttons and Search still work") from None
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from None
    finally:
        asking.release()


def act(a, message):
    """Do one action the AI chose, and say what was done. Everything is checked here again."""
    do, text = a["do"], a["text"].strip()
    jobs = [j for i in dict.fromkeys(a["jobs"]) if (j := store.get(i))]
    if do in ("full_ad", "full_ad_and_pack") and not jobs:
        if len(message) < 300:
            raise ValueError("paste the whole ad to add a job")
        add_job(Pasted(text=message))
        return "Adding that job, then checking it."
    if do in ("check", "full_ad", "full_ad_and_pack", "ask_ad", "pack", "applied", "skipped", "review", "note", "interview", "offer", "rejected", "followed", "contact", "prep") and not jobs:
        raise ValueError("which job? Open it, or give its number")
    first = jobs[0] if jobs else None
    names = ", ".join(f"{j['title']} ({j['company']})" for j in jobs[:5]) + (f" and {len(jobs) - 5} more" if len(jobs) > 5 else "")
    if do == "show":
        return f"Showing {len(jobs)} job{'' if len(jobs) == 1 else 's'}" if jobs else "No jobs match that"
    if do == "get_jobs":
        if at := daily.fetch_at():
            raise ValueError(f"job sites are only checked once every {daily.MIN_HOURS} hours, so they don't block the app. Next in {(at - time.time()) / 3600:.1f} hours")
        run_now()
        return "Getting new jobs. This takes a few minutes."
    if do == "get_and_check":
        start("Get and check jobs", daily.run)
        return "Getting new jobs, then checking the best ones. This takes a few minutes."
    if do == "check_jobs":
        if not store.waiting():
            raise ValueError("no jobs are waiting to be checked")
        judge_now()
        return f"Checking {min(store.waiting(), daily.MAX_JUDGED)} of {store.waiting()} waiting jobs. This takes a few minutes."
    if do == "stop":
        if not runner.job["running"]:
            raise ValueError("nothing is running")
        stop()
        return "Stopping."
    if do in ("check", "full_ad", "full_ad_and_pack"):
        if len(jobs) > 1:
            raise ValueError("I can only check one job at a time")
        check(first["id"], Check(full_text="" if do == "check" else message, pack=do == "full_ad_and_pack"))
        return f"Checking {names}" + {"check": " again.", "full_ad": " with the full ad.", "full_ad_and_pack": " with the full ad, then writing the apply pack. It will show in the job."}[do]
    if do == "ask_ad":
        return chat.ask_ad(message, jobs[:3])
    if do == "pack":
        make_pack(first["id"], Pack(wish=text[:1000]))
        return f"Writing the apply pack for {first['title']} ({first['company']}). It will show in the job."
    if do in ("applied", "skipped", "review"):
        for j in jobs:
            decide(j["id"], Decision(status="new" if do == "review" else do))
        return {"applied": "Marked as applied", "skipped": "Skipped", "review": "Moved to review"}[do] + f": {names}"
    if do in ("interview", "offer", "rejected", "followed"):
        for j in jobs:
            if j["status"] != "applied":
                decide(j["id"], Decision(status="applied"))
            store.mark(j["id"], do)
        return {"interview": "Interview", "offer": "Offer", "rejected": "Rejected", "followed": "Followed up"}[do] + f": {names}"
    if do == "contact":
        make_contact(first["id"], Contact(who=text or "not named"))
        return f"Writing a message about {first['title']} ({first['company']}). It will show in the job."
    if do == "prep":
        make_prep(first["id"])
        return f"Writing interview practice for {first['title']} ({first['company']}). It will show in the job."
    if do == "note":
        if not text:
            raise ValueError("what should I note?")
        store.add_note(first["id"], text[:500])
        return f'Noted for {names}: "{text[:500]}"'
    if do == "forget":
        found = [n for n in store.notes() if n["text"].strip() == text]
        if not found:
            raise ValueError("couldn't find that note")
        store.change_note(found[0]["id"], "")
        return f'Deleted the note "{text}"'
    if do == "block":
        if not 3 <= len(text) <= 100:
            raise ValueError("a company name needs 3 to 100 letters")
        return f"Blocked {text}. Jobs removed: {block_name(text)}"
    if do == "unblock":
        blocked = rules.settings()["excluded"]
        if text.lower() not in [n.lower() for n in blocked]:
            raise ValueError(f"{text} isn't blocked")
        rules.save(excluded=[n for n in blocked if n.lower() != text.lower()])
        return f"Unblocked {text}. Its removed jobs stay in Removed"
    if do == "titles":
        found = save_titles(text.split("\n"))
        return f"Searching for: {', '.join(found) or 'the built-in junior developer jobs'}"
    if do == "profile":
        return chat.change_profile(a["old"], text)
    if do == "schedule":
        if text.lower() == "off":
            set_schedule(ScheduleUpdate(enabled=False))
            return "The schedule is off"
        days, _, at = text.partition(" ")
        if not days:
            raise ValueError("which days and what time?")
        set_schedule(ScheduleUpdate(enabled=True, days=days, time=at))
        return f"The next run is {status()['next']} ({db.schedule()['timezone']})"
    raise ValueError("unknown action")


if not DEMO:
    threading.Thread(target=runner.run_schedule, args=(lambda: runner.start("Daily run", daily.run),), daemon=True).start()
