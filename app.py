"""API server for the dashboard (web/), and the daily schedule. The dashboard only shows jobs and saves decisions.
The rest is for the owner's AI assistant, which calls it when asked (see AGENTS.md)."""
import asyncio
import json
import math
import os
import re
import threading
import time
import urllib.parse
from datetime import time as clock
from pathlib import Path
from typing import Literal
from zoneinfo import available_timezones

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

import alerts
import chat
import cv
import daily
import judge
import onboarding
import rules
import sources
import store
from pipeline import db, llm, runner

DEMO = db.PATH.stem == "demo"  # made-up ads: never contacts job sites or an AI

result = {"text": "", "job": None}  # what the last small job has to say, and the job to open
app = FastAPI()
onboarding.load_keys()
store.init()
daily.rescore()


@app.middleware("http")
async def same_site_only(request: Request, call_next):
    """Refuse requests sent by other websites open in the same browser."""
    origin = request.headers.get("origin")
    if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Blocked: sent by another website", 403)
    return await call_next(request)


@app.middleware("http")
async def who_asked(request: Request, call_next):
    """Note what sent this request, for the log: the page names its button in X-From (api() in web/state/app.svelte.js). Errors nothing else caught are logged here."""
    button, program = (re.sub(r"[^\w ./()-]", "", request.headers.get(h, ""))[:60] for h in ("x-from", "user-agent"))
    db.source.set(f"page: {button}" if button else f"another program ({program or 'unnamed'})")
    try:
        return await call_next(request)
    except Exception as e:
        db.add_log(0, "crash", f"{request.method} {request.url.path} broke: {type(e).__name__}", e)
        raise


def shared():
    """Whether other devices can open the app: BIND in .env, see compose.dev.yml."""
    env = Path(__file__).with_name(".env")
    found = re.search(r"^BIND=[\"']?([\w.:]+)", env.read_text(), re.M) if env.exists() else None
    return bool(found) and not re.match(r"127\.|localhost|::1", found[1])


@app.get("/api/status")
def status():
    """The current run, counts, any problem, the next scheduled run, when new jobs were last fetched (0 = never), and when they can be again (0 = now)."""
    return runner.job | {"counts": store.counts(), "problem": runner.problem(), "problem_at": runner.problem_at(), "reports": daily.reports, "demo": DEMO, "matching": daily.matching, "queued": [*daily.pending, *daily.queue], "match_failed": daily.failed, "copy_site": {"words": rules.COPIED.pattern, "text": rules.COPY_SITE}, "shared": shared(), "waiting": store.waiting(), "batch": daily.MAX_JUDGED, "fetch_at": daily.fetch_at(), "fetched_at": got["time"] if (got := db.event("collect")) else 0, "emails": {"at": (at := daily.emails_at()), "text": last["note"] if at and (last := db.event("checked emails")) and db.hours_since("checked emails") < daily.EMAIL_HOURS else ""},
                         "last": db.logs(1)[-1]["msg"] if runner.job["running"] else "", "next": f"{due:%a %d %b, %H:%M}" if (due := runner.next_run()) else "", "next_at": due.timestamp() if due else 0, "tally": store.tally(), "failed": runner.errors[0] if runner.errors else "", "result": result, "ai": llm.about(), "ais": llm.each(), "alerts": 0 if DEMO else sum(daily.connectors().values()), "model": llm.model(), "models": llm.models(), "setup": first_time(), "adzuna": onboarding.adzuna(), "tests": {} if DEMO else tests(), "gemini": bool(llm.GEMINI.key) and not DEMO, "google": (signed["label"] if (signed := llm.GEMINI.google()) and not DEMO else ""), "mailbox": bool(onboarding.mailbox()) and not db.event("mail refused"), "claude_mail": daily.with_claude() and not DEMO, "indeed": {"on": bool(db.event("indeed on")), "can": llm.provider() is llm.CLAUDE and alerts.connected() and not DEMO}, "mail_address": mail[0] if (mail := onboarding.mailbox()) and not DEMO else "", "google_account": (llm.GEMINI.google() or {}).get("account", "") if not DEMO else "", "cv": cv.FILE.stat().st_mtime if cv.FILE.exists() and not DEMO else None}


@app.get("/api/jobs")
def jobs(status: Literal["new", "low", "applied", "skipped", "removed", "closed"] = "new"):
    return store.listing(status)


@app.get("/api/skills")
def skills():
    """Skills the undecided jobs ask for that the owner's resume and profile don't mention -> [{skill, jobs: their numbers}], most asked for first. For the Ask panel. No AI."""
    try:
        mine = judge._profile()
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from None
    asked = {name: pattern for name, pattern in (rules.SKILL | rules.TOOLS).items() if not re.search(pattern, mine, re.I)}
    ads = [(j["id"], f"{j['title']}\n{j['full_text'] or j['text']}") for j in db.run("SELECT id, title, text, full_text FROM jobs WHERE status = 'new'")]
    found = [{"skill": name, "jobs": [i for i, ad in ads if re.search(pattern, ad, re.I)]} for name, pattern in asked.items()]
    return sorted((f for f in found if f["jobs"]), key=lambda f: -len(f["jobs"]))


@app.get("/api/jobs/{job_id}/pay")
def similar_pay(job_id: int):
    """What similar saved jobs pay, in a sentence. If too few say, the official figure for the occupation, or null. For the Ask panel. No AI."""
    found, mine = store.get(job_id) or not_found(), rules.settings()
    if usual := rules.usual_pay(found, store.with_pay(), mine):
        return f"Usually about A${usual[0]:,.0f} a year. That's the middle of {usual[1]} similar saved jobs in {usual[2]}."
    official = rules.official_pay(found, mine)
    return official and f"{official} That's for the occupation, not this ad."


@app.get("/api/jobs/{job_id}")
def job(job_id: int):
    found, mine = store.get(job_id) or not_found(), rules.settings()
    try:
        score = judge.score(found["answer"], found) if found["answer"] and found["verdict"] != "open" else None
        down = judge.marked_down(found["answer"], found) if found["answer"] and found["verdict"] == "skip" else ""
    except KeyError:  # an answer from an older version, on a job already decided
        score, down = None, ""
    if score and score["start"] + sum(p["points"] for p in score["parts"]) != found["rank"]:  # what they want has changed since it was decided, so its score is from then
        score = None
    return found | {"score": score or found["rough"], "down": down, "copied": bool(rules.COPIED.search(found["full_text"] or "")), "style": rules.style(found), "last_choice": rules.last_choice(found, mine), "city": rules.city_of(found["place"], mine), "country": mine["can_work_in"].get(rules.where(rules.town(found["place"], mine), mine)["country"], rules.home(mine)[1])}


def not_found():
    raise HTTPException(404, "Not found")


class Decision(BaseModel):
    status: Literal["new", "applied", "skipped"]
    at: float | None = Field(None, gt=0)  # Undo gives the old time back
    keep: bool | None = None  # stay in To review, even with a low match


@app.post("/api/jobs/{job_id}")
def decide(job_id: int, d: Decision):
    if not store.get(job_id):
        not_found()
    store.update(job_id, status=d.status, reason="", decided_at=None if d.status == "new" else min(d.at or time.time(), time.time()), **({} if d.keep is None else {"keep": int(d.keep)}))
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
            result["text"] += " The AI isn't available, so it isn't matched to your resume yet."
    return start("Add a job", work, main=False)


class Model(BaseModel):
    name: str


@app.patch("/api/model")
def set_model(req: Model):
    """Which AI model checks the jobs, writes and answers from now on. It also picks the provider."""
    # llm.models() leaves out Gemini unless it's in use, so the menu in the Ask panel can't pick it without the privacy note in Settings. Settings sends it here itself
    if req.name not in llm.models() and not any(req.name in p.models and p.ready() for p in llm.PROVIDERS):
        raise HTTPException(400, "Unknown model")
    llm.choose(req.name)
    return {"ok": True}


class Wants(BaseModel):
    order: list[str] | None = None
    work: list[str] | None = None
    style: list[str] | None = None
    city: list[str] | None = None
    text: str | None = Field(None, min_length=10, max_length=10000)  # everything they want, in their own words. The rest follows it
    titles: list[str] | None = Field(None, max_length=20)  # the whole list
    blocked: list[str] | None = Field(None, max_length=500)  # companies, the whole list
    block: str | None = Field(None, min_length=3, max_length=100)
    unblock: str | None = None


@app.get("/api/wants")
def get_wants():
    """What the owner wants, in their own words (text), and what the app made of it: what comes first, the titles to search for and blocked companies."""
    mine = rules.settings()
    return rules.wants(mine) | {"elsewhere": rules.home(mine)[1] if mine["elsewhere"] else "", "titles": mine["titles"], "blocked": mine["excluded"], "text": chat.wants_text()}


def change(**fields):
    """Change some settings, and what the owner's text says about them."""
    before = rules.settings()
    rules.save(**fields)
    chat.keep_in_text(before)


def save_wants(text):
    """Save what the owner wants, in their own words, and have the app follow it. The AI reads it first: if that fails, nothing changes. left_out: titles and cities over the limit."""
    if not llm.ready():
        raise HTTPException(400, f"{llm.no_login()}. Nothing was changed")
    try:
        new, left_out = chat.read_wants(text.strip())
    except llm.Busy as e:
        raise HTTPException(503, f"The AI is busy or at its limit ({e}). Nothing was changed. Try again later") from None
    except RuntimeError as e:
        raise HTTPException(502, f"{e}. Nothing was changed") from None
    old = rules.settings()
    rules.save(**new, in_text=True)
    judge.PROFILE.write_text(text.strip() + "\n")
    if (new["titles"], new["first"]["city"]) != (old["titles"], rules.wants(old)["city"]):
        look_back()
    daily.rescore()
    return get_wants() | {"left_out": left_out}


@app.patch("/api/wants")
def set_wants(req: Wants):
    """Change what they want. text: read by the AI. The others are set as they are, with no AI. Jobs already checked are sorted and labelled again at once."""
    can_save()
    new = req.model_dump(exclude_none=True)
    if text := new.pop("text", None):
        return save_wants(text)
    if (titles := new.pop("titles", None)) is not None:
        save_titles(titles)
    if (names := new.pop("blocked", None)) is not None:
        names = list({n.strip().lower(): n.strip() for n in names if n.strip()}.values())
        if wrong := [n for n in names if not 3 <= len(n) <= 100]:
            raise HTTPException(400, f"A company name needs 3 to 100 letters: {wrong[0][:100]}")
        added = set(names) - set(rules.settings()["excluded"])
        change(excluded=names)
        for name in added:
            store.remove_blocked(name)
    if name := new.pop("block", "").strip():
        block_name(name)
    if name := new.pop("unblock", ""):
        change(excluded=[n for n in rules.settings()["excluded"] if n != name])
    cities = {"city": rules.clean_cities(new.pop("city"))[:rules.MAX_CITIES]} if "city" in new else {}
    if any(sorted(names) != sorted(rules.WANTS_FIRST[key]) for key, names in new.items()):
        raise HTTPException(400, "Each one has to be in the list once")
    if new or cities:
        change(first=rules.wants(rules.settings()) | new | cities)
        if cities:
            look_back()
        daily.rescore()
    return get_wants()


class Listed(BaseModel):
    html: str = Field(max_length=3_000_000)  # a page the owner copied


@app.post("/api/jobs/page")
def add_page(req: Listed):
    """Add every job on a SEEK or LinkedIn page the owner copied. No AI, and no request to those sites."""
    return start("Add jobs from a page", lambda: result.update(text=daily.add_listed(alerts.listed(req.html))), main=False)


class Copied(BaseModel):
    text: str = Field(max_length=3_000_000)  # what was pasted
    html: str = Field("", max_length=3_000_000)  # the same as HTML, which the browser has if a page was copied
    job: int | None = None  # the job it is for, if known


@app.post("/api/clean")
def clean(req: Copied):
    """Take a site's menus and other jobs out of a whole page the owner copied. No AI, and nothing is saved. listed: how many jobs the page links to."""
    job = store.get(req.job) if req.job else None
    text = sources.clean_ad(req.text, job["title"] if job else "", req.html)
    title = set(rules.norm(job["title"]).split()) if job else set()
    return {"text": text, "listed": len(alerts.listed(req.html)), "copied": bool(rules.COPIED.search(text)), "right": len(title & set(rules.norm(text).split())) >= .6 * len(title)}  # right: the job's title is in it


@app.post("/api/jobs/{job_id}/prep")
def make_prep(job_id: int):
    """Interview practice for this one job."""
    needs_ad(store.get(job_id) or not_found())
    return start("Interview practice", lambda: daily.make_prep(job_id), main=False)


def block_name(name):
    """Skip a company from now on, and remove its undecided jobs. Returns how many. The start of the name is enough."""
    names = rules.settings()["excluded"]
    if name.lower() not in [n.lower() for n in names]:
        change(excluded=[*names, name])
    return store.remove_blocked(name)


class Check(BaseModel):
    full_text: str = Field("", max_length=30000)  # the whole ad, if the owner pasted it
    then: Literal["", "pack", "cv"] = ""  # what to write after that


@app.post("/api/jobs/{job_id}/check")
def check(job_id: int, req: Check):
    """Have the AI judge this one job again. If something else is running, it's queued, and goes with the others queued by then."""
    job = store.get(job_id) or not_found()
    full = req.full_text.strip()[:judge.MAX_FULL]
    if full and len(full) < 100:
        raise HTTPException(400, "That's too short to be a full ad")
    if not full:
        needs_ad(job)
        if judge.extract(job):
            raise HTTPException(400, "This is only the start of the ad. Paste the full ad first")
        if not DEMO:
            daily.uncopy(job)
    if DEMO or req.then and runner.job["running"]:
        return start("Match again", None)  # gives the reason it can't start
    if full:
        store.update(job_id, full_text=full, pay=rules.stated_pay(full) or job["pay"])

    daily.failed.pop(job_id, None)
    if not req.then:
        daily.queue[job_id] = job["status"]
        db.add_log(0, "asked", f"Match job {job_id}")  # the run that does it may have been started by something else
        if not runner.job["running"]:
            result.update(text="", job=None)
        start_queue()
        return {"ok": True}

    def work():
        daily.check_again(job_id)
        if req.then:
            {"pack": daily.make_pack, "cv": daily.make_cv}[req.then](job_id)
    return start("Match again", work, main=False)


def start_queue():
    """Match what is queued, unless something is running: then this is called again when that ends."""
    if daily.queue:
        if not db.source.get():  # from the timer below
            db.source.set("queue: see the asked lines before it")
        runner.start("Match again", daily.match_queue, main=False)


# a few seconds later, so the page, which asks every 3, sees how the run before it ended
runner.after = lambda: daily.queue and threading.Timer(4, start_queue).start()


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: int):
    """Take a job out of the queue, or end its match. Its old answer and a pasted ad stay."""
    daily.cancel(job_id)
    return {"ok": True}


class Pack(BaseModel):
    wish: str = Field("", max_length=1000)  # what to change or include


@app.post("/api/jobs/{job_id}/pack")
def make_pack(job_id: int, req: Pack):
    """Write the letter and form answers for this one job."""
    needs_ad(store.get(job_id) or not_found(), whole=True)
    return start("Cover letter", lambda: daily.make_pack(job_id, req.wish.strip()), main=False)


@app.post("/api/jobs/{job_id}/cv")
def make_cv(job_id: int):
    """Reword the owner's resume for this one job."""
    needs_ad(store.get(job_id) or not_found(), whole=True)
    return start("Resume", lambda: daily.make_cv(job_id), main=False)


@app.get("/api/jobs/{job_id}/{what}.{kind}")
def get_file(job_id: int, what: Literal["cv", "letter"], kind: Literal["docx", "pdf"], view: bool = False):
    """The resume or cover letter for this job, as a file to send. view: show it in the browser instead of saving it."""
    job = store.get(job_id) or not_found()
    if not job["cv" if what == "cv" else "message"] or not cv.FILE.exists():
        not_found()
    try:
        data = cv.build(job["cv"]) if what == "cv" else cv.letter(job["message"])
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    if kind == "pdf":
        try:
            data = cv.pdf(data)
        except OSError:
            raise HTTPException(502, "Couldn't make the PDF. Download Word instead") from None
    name = f"{cv.name()} {'Resume' if what == 'cv' else 'Cover Letter'} - {re.sub(r'[^A-Za-z0-9 &-]', '', job['company'])[:40].strip()}.{kind}"
    return Response(data, media_type="application/pdf" if kind == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"{'inline' if view else 'attachment'}; filename*=UTF-8''{urllib.parse.quote(name)}"})


@app.get("/api/cv")
def saved_cv():
    """The text of the saved resume as the AI gets it, without the name and contact details, so the owner can see it's there."""
    return {"text": judge.RESUME.read_text() if judge.RESUME.exists() and not DEMO else ""}


@app.put("/api/cv")
async def save_cv(request: Request, small: bool | None = None):
    """Keep the owner's resume: a Word file, or its text. Its words, without the name and contact details, is what the AI compares jobs with. small: only a small edit, so scores made with the one it replaces still count. Without small, it saves nothing if scores would be marked old, and says how many (409)."""
    data = await request.body()
    if DEMO or len(data) > 5_000_000:
        raise HTTPException(400, "Not in the demo" if DEMO else "That file is too big")
    try:
        before = judge.resume_key()
        if small is None and cv.key(cv.read(data)[1].encode()) != before and (n := store.current_scores()):
            raise HTTPException(409, f"{n} match score{'' if n == 1 else 's'} will be marked Old resume.")
        judge.RESUME.write_text(cv.save(data))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if small:
        store.keep_matches(before)


@app.post("/api/cv/pdf")
async def read_pdf(request: Request):
    """The text in a PDF of the owner's resume, for them to check. Saves nothing: PUT /api/cv does, with the text."""
    data = await request.body()
    if DEMO or len(data) > 5_000_000:
        raise HTTPException(400, "Not in the demo" if DEMO else "That file is too big")
    try:
        return {"text": await asyncio.to_thread(cv.from_pdf, data)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


def needs_ad(job, whole=False):
    """whole: to write for it, all of the ad is needed, and the owner's resume."""
    if whole and not cv.FILE.exists():
        raise HTTPException(400, "Add your resume in Settings first")
    if whole and judge.extract(job):
        raise HTTPException(400, "This is only the start of the ad. Paste the full ad first")
    if not job["full_text"] and job["source"].endswith(" email"):
        raise HTTPException(400, "This job only has a title. Paste the full ad first")


def can_save():
    if DEMO:
        raise HTTPException(400, "This is a demo, so settings can't be changed")


def start(title, work, main=True):
    if DEMO:
        raise HTTPException(400, "This is a demo, so it can't get or match jobs")
    if not runner.job["running"]:
        result.update(text="", job=None)
    if not runner.start(title, work, main):
        raise HTTPException(409, "The app is already working. Try again when it's done")
    return {"ok": True}


@app.post("/api/run")
def run_now():
    """Get new jobs. They aren't matched: that is /api/judge."""
    if at := daily.fetch_at():
        raise HTTPException(429, f"Too early for new jobs. Try again in {(at - time.time()) / 3600:.1f} hours")
    return start("Get new jobs", daily.fetch)


@app.post("/api/emails")
def check_emails():
    """Add the jobs from new alert emails now. No AI, and job sites aren't contacted."""
    if not onboarding.mailbox() or db.event("mail refused"):
        raise HTTPException(400, "Set up Job alert emails in Settings first")
    if at := daily.emails_at():
        raise HTTPException(429, f"Emails were just checked. Try again in {math.ceil((at - time.time()) / 60)} min")
    return start("Check emails", daily.check_emails, main=False)


class Ticked(BaseModel):
    jobs: list[int] = Field([], max_length=500)


@app.post("/api/judge")
def judge_now(req: Ticked = Ticked()):
    """Match the waiting jobs, or with jobs (ids), the ones of those that can be matched (store.can_match()). 30 at most: the best, or the first ones given."""
    if req.jobs:
        if not store.can_match(req.jobs):
            raise HTTPException(409, "None of these can be matched: they have a score from this resume or need the full ad")
        return start("Match ticked jobs", lambda: daily.judge_waiting(ticked=req.jobs))
    return start("Match waiting jobs", daily.judge_waiting)


@app.post("/api/stop")
def stop():
    if runner.job["running"]:
        db.add_log(runner.job["id"], "asked", "Stop")
    runner.job["stop"] = runner.job["running"]
    daily.queue.clear()
    return {"ok": True}


@app.get("/api/log")
def log():
    return db.logs()


def save_titles(titles):
    """What to search for from the next fetch. [] = the built-in searches."""
    titles = rules.clean_titles(titles)
    change(titles=titles)
    look_back()
    return titles


def look_back():
    """New searches look back a week, not only to the last fetch."""
    for source in ("Adzuna", "Indeed"):
        db.clear_event(f"ok {source}")


class Switch(BaseModel):
    on: bool


@app.patch("/api/indeed")
def set_indeed(req: Switch):
    """Whether each run may use Claude to search Indeed. See daily.with_claude()."""
    can_save()
    db.set_event("indeed on") if req.on else db.clear_event("indeed on")
    return {"ok": True}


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
    tag: Literal["", "titles", "profile", "schedule", "block", "feedback", "ask"] = ""  # a ready-made start, so the words after it need no AI


asking = threading.Lock()


class Keys(BaseModel):
    claude: str = ""
    adzuna_id: str = ""
    adzuna_key: str = ""
    mail_address: str = ""
    mail_password: str = ""
    gemini: str = ""


@app.put("/api/setup/keys")
def save_keys(req: Keys):
    """Save or replace a key. The app never shows one, and an empty box changes nothing."""
    if DEMO:
        raise HTTPException(403, "Not in the demo")
    try:
        new = onboarding.clean(req.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    onboarding.save_keys(claude=req.claude)
    for name, (_, had, *fields) in KEY_TESTS.items():
        pair = {f: getattr(req, f) for f in fields}
        if onboarding.NAMES[fields[0]] not in new:
            continue
        if runner.job["running"]:
            how, why = "untested", "The app is busy. Test again when it's done"
        else:
            how, why = try_keys(name, *(new[onboarding.NAMES[f]] for f in fields))
        if how == "refused":
            raise HTTPException(400, why + (". Your old ones are kept" if had() else ". Nothing was saved"))
        onboarding.save_keys(**pair)
        db.set_event(f"tested {name}", json.dumps([how, why]))
    return {"ok": True}


# name: (the test, whether it's saved, its boxes)
KEY_TESTS = {"Adzuna": (sources.try_adzuna, onboarding.adzuna, "adzuna_id", "adzuna_key"), "Gmail": (alerts.try_mailbox, onboarding.mailbox, "mail_address", "mail_password"),
             "Gemini": (llm.GEMINI.test, lambda: bool(llm.GEMINI.key), "gemini")}
TEST_GAP = 15  # seconds between two tests of the same thing, so pressing it often can't get the owner blocked
trying, tried = threading.Lock(), {}


def try_keys(name, *pair):
    """One test, with no second try. It isn't a run: nothing is collected and MIN_HOURS doesn't change. Never log or return what is in pair."""
    with trying:
        if (left := tried.get(name, 0) + TEST_GAP - time.time()) > 0:
            raise HTTPException(429, f"Wait {left:.0f} seconds, then try again")
        try:
            return KEY_TESTS[name][0](*pair)
        except Exception as e:  # a fault in the app. Only its type is logged, as its message may hold a key
            runner.log(f"The {name} test broke: {type(e).__name__}", "error", db.error_text(e, said=False))
            return "untested", "The test failed inside the app. Try again"
        finally:
            tried[name] = time.time()


class Saved(BaseModel):
    name: Literal["Adzuna", "Gmail", "Gemini"]


@app.post("/api/setup/test")
def test_saved(req: Saved):
    """Test the saved keys again. The result is in /status, tests."""
    if DEMO:
        raise HTTPException(403, "Not in the demo")
    if not KEY_TESTS[req.name][1]():
        raise HTTPException(400, "Nothing is saved yet")
    if runner.job["running"]:
        raise HTTPException(409, "The app is busy. Test again when it's done")
    how, why = try_keys(req.name, *(onboarding.mailbox() if req.name == "Gmail" else (llm.GEMINI.key,) if req.name == "Gemini" else (os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_APP_KEY"])))
    db.set_event(f"tested {req.name}", json.dumps([how, why]))
    if req.name == "Gmail" and how in ("ok", "part"):
        db.clear_event("mail refused")
    elif req.name == "Gmail" and how == "refused":
        db.set_event("mail refused")
    return {"result": how, "text": why}


def google(kind):
    """Have Google's program do something, for Gemini on a Google AI plan."""
    if DEMO:
        raise HTTPException(403, "Not in the demo")
    if runner.job["running"]:
        raise HTTPException(409, "The app is busy. Try again when it's done")
    try:
        return llm.GEMINI.ask_box(kind, 240)
    except (llm.Busy, RuntimeError) as e:
        raise HTTPException(502, str(e)) from None


@app.post("/api/setup/google")
def check_google():
    """Find the best model the signed-in account has."""
    google("connect")
    return {"ok": True}


@app.delete("/api/setup/google")
def leave_google():
    google("logout")
    db.clear_event("limits Gemini")
    return {"ok": True}


@app.delete("/api/setup/keys/{name}")
def remove_keys(name: Literal["Claude", "Gemini", "Adzuna", "Gmail"]):
    if DEMO:
        raise HTTPException(403, "Not in the demo")
    if runner.job["running"]:
        raise HTTPException(409, "The app is busy. Remove it when it's done")
    onboarding.remove(*(KEY_TESTS[name][2:] if name in KEY_TESTS else ("claude",)))
    db.clear_event(f"tested {name}")
    if name == "Gmail":
        db.clear_event("mail refused")
    return {"ok": True}


def tests():
    """{name: how the last test of its saved keys went}"""
    return {name: dict(zip(("result", "text"), json.loads(e["note"])), at=e["time"]) for name in KEY_TESTS if (e := db.event(f"tested {name}"))}


class Want(BaseModel):
    text: str = Field(min_length=10, max_length=10000)


@app.post("/api/setup/draft")
def draft_profile(req: Want):
    """The first profile, for the owner to fix. Nothing is saved: PATCH /wants does that."""
    if not first_time():
        raise HTTPException(403, "Setup is already done")
    if not llm.ready():
        raise HTTPException(400, llm.no_login())
    if not judge.RESUME.exists():
        raise HTTPException(400, "Add your resume first")
    if not asking.acquire(blocking=False):
        raise HTTPException(409, "Still writing the last one")
    try:
        return {"profile": onboarding.draft(req.text)}
    except llm.Busy as e:
        raise HTTPException(503, f"The AI is busy or at its limit ({e}). Try again later") from None
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from None
    finally:
        asking.release()


def first_time():
    return not DEMO and not judge.PROFILE.exists()


@app.post("/api/ask")
def ask(req: Message):
    """The Ask panel of the dashboard: understand the message, then do what it asks for. show: jobs to list, if asked."""
    can_save()
    db.source.set(f"Ask AI, {db.source.get()}")
    if a := chat.direct(req.tag, req.text, req.job, llm.ready()):
        try:
            return {"reply": act(a, req.text), "show": None}
        except (HTTPException, ValueError) as e:
            return {"reply": f"Not done: {getattr(e, 'detail', None) or e}", "show": None}
    if not llm.ready():
        raise HTTPException(400, f"{llm.no_login()}. Buttons and search still work")
    if not asking.acquire(blocking=False):
        raise HTTPException(409, "Still answering the last one")
    try:
        # "ask": a ready-made question about the open job. It goes straight to the ad, which saves the request that works out what a message means
        reply, actions = ("", [{"do": "ask_ad", "jobs": [req.job], "old": "", "text": ""}]) if req.tag == "ask" and req.job else chat.understand(chat.SAY.get(req.tag, "") + req.text, req.job, [h.model_dump() for h in req.history])
        lines, chosen = [reply], [a["do"] for a in actions]
        if "full_ad" in chosen and "pack" in chosen:  # one run does both: a second can't start during the first
            actions = [a | {"do": "full_ad_and_pack"} if a["do"] == "full_ad" else a for a in actions if a["do"] != "pack"]
        for a in actions:
            try:
                lines.append(act(a, req.text))
            except (HTTPException, ValueError) as e:
                lines.append(f"Not done: {getattr(e, 'detail', None) or e}")
        show = next(([i for i in dict.fromkeys(a["jobs"]) if (j := store.get(i)) and j["status"] == "new"] for a in actions if a["do"] == "show"), None)
        return {"reply": "\n".join(line for line in lines if line) or "I didn't understand that. Say it another way", "show": show or None}
    except llm.Busy as e:
        raise HTTPException(503, f"The AI is busy or at its limit ({e}). Buttons and search still work") from None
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
        add_job(Pasted(text=sources.clean_ad(message)))
        return "Adding that job, then matching it to your resume."
    if do in ("check", "full_ad", "full_ad_and_pack", "ask_ad", "pack", "cv", "applied", "skipped", "review", "note", "interview", "offer", "rejected", "followed", "prep") and not jobs:
        raise ValueError("which job? Open it, or give its number")
    first = jobs[0] if jobs else None
    names = ", ".join(f"{j['title']} ({j['company']})" for j in jobs[:5]) + (f" and {len(jobs) - 5} more" if len(jobs) > 5 else "")
    if do == "show":
        return f"Showing {len(jobs)} job{'' if len(jobs) == 1 else 's'}" if jobs else "No jobs match that"
    if do == "get_jobs":
        if at := daily.fetch_at():
            raise ValueError(f"you can get new jobs in {(at - time.time()) / 3600:.1f} hours. The {daily.MIN_HOURS}-hour wait stops job sites blocking the app")
        run_now()
        return "Getting new jobs. This takes a few minutes. Then tick the ones to match."
    if do == "check_jobs":
        if not store.waiting():
            raise ValueError("no jobs are waiting to be matched")
        judge_now()
        return f"Matching {min(store.waiting(), daily.MAX_JUDGED)} of {store.waiting()} waiting jobs to your resume. This takes a few minutes."
    if do == "stop":
        if not runner.job["running"]:
            raise ValueError("nothing is running")
        stop()
        return "Stopping."
    if do in ("check", "full_ad", "full_ad_and_pack"):
        if len(jobs) > 1:
            raise ValueError("I can only match one job at a time")
        check(first["id"], Check(full_text="" if do == "check" else sources.clean_ad(message, first["title"]), then="pack" if do == "full_ad_and_pack" else ""))
        return f"Matching {names} to your resume" + {"check": " again.", "full_ad": " with the full ad.", "full_ad_and_pack": " with the full ad, then writing your cover letter. It will show in the job."}[do]
    if do == "ask_ad":
        return chat.ask_ad(message, jobs[:3])
    if do == "pack":
        make_pack(first["id"], Pack(wish=text[:1000]))
        return f"Writing your cover letter for {first['title']} ({first['company']}). It will show in the job."
    if do == "cv":
        make_cv(first["id"])
        return f"Fitting your resume to {first['title']} ({first['company']}). It will show in the job."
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
        change(excluded=[n for n in blocked if n.lower() != text.lower()])
        return f"Unblocked {text}. Its removed jobs stay in Removed"
    if do == "titles":
        found = save_titles(text.split("\n"))
        return f"Searching for: {', '.join(found) or 'the built-in junior developer jobs'}"
    if do == "first":
        lists = {key.strip().lower(): [x.strip() for x in names.split(",") if x.strip()] for key, _, names in (row.partition(":") for row in text.splitlines()) if names}
        if not lists or set(lists) - set(rules.WANTS_FIRST):
            raise ValueError("what should come first?")
        now = set_wants(Wants(**lists))
        return "What you want first: " + "; ".join(", then ".join(now[key]) for key in now["order"] if now[key])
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
    threading.Thread(target=runner.run_schedule, args=(lambda: runner.start("Daily run", daily.fetch),), daemon=True).start()
