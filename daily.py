"""The daily run: collect ads, apply the rules, then have the AI judge the best ones."""
import json
import math
import os
import re
import threading
import time

import alerts
import judge
import onboarding
import rules
import sources
import store
from pipeline import db, llm
from pipeline.runner import doing, log, progress, step, wait

MIN_HOURS = 20   # between collections: Himalayas only refreshes daily, and it protects the Adzuna limit
FULL = ("Company site", "Indeed", "Jobicy")  # sources with the whole ad
SECONDS = {"Company sites": 60, "Himalayas": 10, "Jobicy": 10, "Adzuna": 200, "Alert emails": 25, "Indeed": 25}  # about how long each takes, for the progress bar
MAX_JUDGED = 30  # ads checked when the owner asks for that
# Getting new jobs also uses AI, so it's kept small, by hand or by the schedule:
PRESS = 60_000     # tokens. Nothing more that uses AI is started if it would go over this
AUTO_JUDGED = 10   # new ads checked straight after. The others wait until the owner asks
PER_JOB = 3000     # tokens to check one, until the app has recorded its own
INDEED_HOURS = 40  # so every second day: most of what it finds is there for weeks
EMAIL_HOURS = 1    # between looks at the alert emails with Check emails
EMPTY_HOURS = 64   # look for alert emails every third day if there were none last time, as looking costs about 26,000 tokens

# What the page shows on each job while it's matched. Kept in memory only: after a restart nothing is running or queued, and a pasted ad was already saved
matching = []  # ids the AI is reading now. Set before they leave the queue and cleared once saved, as the page loads a job again when it is in neither
pending = []   # ids that the current run of several still has to do
queue = {}     # {id: its status when it was queued}: matches the owner asked for one by one, while something else was running
stopper = threading.Event()  # ends the AI request that is running
reports = []   # the last few finished matches, for the page to show as they end: see report()
failed = {}    # {id: why its last match failed}


def run():
    """Get new jobs, then check the best ones: the button and the schedule both do this."""
    start, began = llm.spent(), time.time()
    db.clear_event("left")
    judge_waiting(began if fetch() else 0, start + PRESS)


def with_claude():
    """Whether Claude may search Indeed, and read alert emails if no mailbox is connected. Off until the owner turns it on in Settings, Indeed: each one costs tens of thousands
    of tokens, while the job boards, Adzuna and the mailbox are read by plain code for nothing."""
    return bool(db.event("indeed on")) and llm.provider() is llm.CLAUDE and alerts.connected()


def connectors():
    """{alert emails or Indeed: about how many tokens}, for those to read now. The one that has waited longest comes first, and the other waits if both are too much. Only Claude has them, so there are none with Gemini for everything."""
    if not with_claude() or llm.high(llm.CLAUDE):
        return {}
    past, due, direct = llm.uses(llm.CLAUDE, "haiku"), {}, onboarding.mailbox()
    waits = {"Alert emails": ("emails", EMPTY_HOURS if db.event("no alert emails") else 0), "Indeed": ("indeed", INDEED_HOURS)}
    for name in sorted(waits, key=lambda name: -min(db.hours_since(f"tried {name}"), db.hours_since(f"ok {name}"))):
        action, hours = waits[name]
        if name == "Alert emails" and direct:
            continue  # read without AI
        if db.hours_since(f"ok {name}") >= hours and (not due or sum(due.values()) + past[action] <= PRESS):
            due[name] = past[action]
    return due


def per_job():
    return llm.uses(llm.provider(), llm.model()).get("batch") or PER_JOB


def next_run():
    """What getting new jobs would use now: tokens for the connectors, and how many new jobs would be checked."""
    tokens = sum(connectors().values())
    return {"alerts": tokens, "auto": 0 if llm.high(llm.provider()) else max(0, min(AUTO_JUDGED, (PRESS - tokens) // per_job()))}


def fetch():
    """True if it was time to."""
    if fetch_at():
        return log(f"Not collecting: last done {db.hours_since('collect'):.0f} h ago, and {MIN_HOURS} h must pass", "warn")
    step("Getting new jobs")
    db.set_event("collect")  # first, so a crash can't lead to collecting again too soon
    collect()
    return True


# The schedule can start a run at any time, but this still applies: a run that is too early only matches the jobs already saved.
# That's why the page only says "Next run" at the end of its time bar if the schedule starts one as the wait ends
def fetch_at():
    """When ads may be collected again, as a timestamp. 0 = now."""
    last = db.event("collect")
    return last["time"] + MIN_HOURS * 3600 if last and db.hours_since("collect") < MIN_HOURS else 0


# Apart from the 20-hour wait: reading a mailbox doesn't touch the job sites. An hour is only to be polite to Gmail
def emails_at():
    """When Check emails may be used again, as a timestamp. 0 = now. Getting new jobs reads them too, so that counts."""
    last = max((e["time"] for name in ("checked emails", "collect") if (e := db.event(name))), default=0) + EMAIL_HOURS * 3600
    return last if last > time.time() else 0


def check_emails():
    """Add the jobs from new alert emails, between runs. One login, no AI and no job sites, and the 20-hour wait stays as it is."""
    if emails_at() or not onboarding.mailbox():
        return log("Not checking emails: it's too soon, or there is no mailbox", "warn")
    step("Checking emails")
    db.set_event("checked emails", "Couldn't check")  # first, so a crash can't lead to checking again too soon
    found = []
    # a problem is only a warning: it's shown in the bar, and the next run reads the same emails again
    worked = alerts.mail(None, look_back("Alert emails"), found, lambda msg, level="info": log(msg, "warn" if level == "error" else level))
    new, _ = sort_out(None, {"Company sites": [], "Himalayas": [], "Adzuna": [], "Alert emails": found})
    if worked:
        db.set_event("ok Alert emails")
    if worked or found:
        db.set_event("checked emails", f"{new or 'No'} new job{'' if new == 1 else 's'}")


def look_back(name):
    """How many days of ads to ask for: back to the last time it fully worked, with a day to spare."""
    gap = db.hours_since(f"ok {name}") / 24
    return 7 if math.isinf(gap) else min(14, math.ceil(gap) + 1)


def collect(net=None):
    net = net or sources.Net(wait)
    found, listed, mine = {}, {}, rules.settings()
    lands, direct = mine["can_work_in"], onboarding.mailbox()  # direct: alert emails are read without AI
    steps = {"Company sites": lambda *a: sources.boards(*a, listed, lands, rules.wants(mine)["city"], mine), "Himalayas": lambda *a: sources.himalayas(*a, lands), "Jobicy": lambda *a: sources.jobicy(*a, lands),
             "Adzuna": lambda *a: sources.adzuna(*a, mine),
             "Alert emails": alerts.mail if direct else alerts.emails, "Indeed": alerts.indeed}
    past, whole, due, worked = 0, sum(SECONDS.values()), connectors(), []
    for name, fetch in steps.items():
        found[name] = []
        net.progress = lambda part, past=past, share=SECONDS[name]: progress((past + part * share) / whole)
        net.progress(0)
        past += SECONDS[name]
        if name == "Adzuna" and not (os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")):
            log("Skipping Adzuna: add your Adzuna keys in Settings, Adzuna", "warn")
            continue
        by_claude = name == "Indeed" or name == "Alert emails" and not direct
        if by_claude and not with_claude():
            if name == "Alert emails":
                log("Alert emails: connect Gmail in Settings, Job alert emails, to read them")
            continue
        if by_claude:
            if name not in due:
                log(f"{name}: left for a later run, to save your AI plan" + (f". Your {why}" if (why := llm.high(llm.CLAUDE)) else ""))
                continue
            db.set_event(f"tried {name}")
        gap, days = db.hours_since(f"ok {name}") / 24, look_back(name)
        if name == "Alert emails" and by_claude and gap < 14:
            days = gap + 2 / 24  # reading an email again costs tokens, so only what came since, and 2 hours for late ones
        log(f"{name}, last {math.ceil(days)} days")
        try:
            if fetch(net, days, found[name], log):
                worked.append(name)
        except sources.SlowDown as e:
            log(f"{name} {e}. Leaving it alone until the next run", "error")
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            log(f"{name} sent something unexpected ({type(e).__name__}: {e})", "error")
    if closed := store.close_missing(listed):
        log(f"Closed {closed} job(s) that are gone or over 30 days old")
    sort_out(net, found)
    for name in worked:  # only now that its jobs are saved, so if the run is stopped before that, the next one finds them again
        db.set_event(f"ok {name}")


def sort_out(net, found):
    """Apply the rules to every new ad and save it, so each ad is only ever handled once."""
    mine = rules.settings()
    for month, names in store.applied_companies().items():
        mine["applied"].setdefault(month, []).extend(names)
    keys, fps = store.known()
    site_ads = found["Company sites"]
    ads = [a for a in site_ads if not a["old"]] + [sources.on_company_site(a, site_ads) or a for a in found["Himalayas"] + found.get("Jobicy", []) + found["Adzuna"]] + found.get("Alert emails", []) + found.get("Indeed", [])
    new = removed = filled = 0
    fetch_text, cut_off = True, store.cut_off()
    for ad in ads:
        key, fp = store.key(ad), store.fingerprint(ad)
        job = cut_off.get(key) if ad["source"] in FULL else None
        if not job and (key in keys or fp in fps):
            continue
        reason = rules.reject_title(ad, mine)
        if not reason and ad.get("more"):
            if not fetch_text:
                continue  # not saved, so the next run tries it again
            try:
                sources.fill(net, ad)
            except sources.SlowDown as e:
                log(f"{ad['company']}'s job board {e}. The other new ads wait for the next run", "error")
                fetch_text = False
                continue
            except (sources.Failed, KeyError) as e:
                log(f"Couldn't get the ad for {ad['title']} ({ad['company']}), will try next run: {e}", "warn")
                continue
        reason = reason or rules.reject_text(ad, mine)
        if job:  # already saved, but with only a title or an extract
            del cut_off[key]
            if len(ad["text"]) > len(job["text"]):
                add_full(job, ad, reason)
                filled += 1
            continue
        if not reason and (other := store.repeat_of(ad)):
            reason = f"same ad as {other}"
        keys.add(key)
        fps.add(fp)
        ad |= {"fp": fp, "kind": rules.kind(ad)}
        ad["points"], ad["why"] = rules.score(ad, mine)
        ad["warnings"] = rules.warnings(ad, mine)
        if ad["source"] not in rules.REMOTE_SITES and rules.in_australia(ad["place"], mine):  # elsewhere, $ may be US dollars
            ad["pay"] = rules.stated_pay(ad["text"]) or ad["pay"]
        store.add(ad, "removed" if reason else "new", reason)
        if not reason and ad["source"] not in FULL:
            cut_off[key] = {"id": store.find(key), "text": ad["text"], "pay": ad["pay"]}  # a later source in this run may have the full ad
        new, removed = new + (not reason), removed + bool(reason)
    log(f"{len(ads)} ads found: {new} new to review, {removed} removed by the rules, {len(ads) - new - removed - filled} repeats", "ok")
    if filled:
        log(f"Found the full ad for {filled} job(s) that had only part of it. They will be matched again", "ok")
    return new, removed


def add_listed(ads):
    """Save the jobs from a page the owner copied, by the same rules as ones from alert emails. Returns what to tell them."""
    near = [ad for ad in ads if ad["place"]]
    new, removed = sort_out(None, {"Company sites": [], "Himalayas": [], "Adzuna": [], "Alert emails": near})
    rest = [f"{n} {why}" for n, why in ((len(near) - new - removed, "you already had"), (removed, "removed by the rules"), (len(ads) - len(near), "not in your cities or remote")) if n]
    return f"Added {new} of the {len(ads)} jobs on that page{' (' + ', '.join(rest) + ')' if rest else ''}." + (" Only their titles are known: paste the full ad of any you like." if new else "")


def add_full(job, ad, reason):
    """Give a saved job the full ad found on another site, and have it judged again. The rules may now remove it."""
    full = ad["text"][:judge.MAX_FULL]
    store.update(job["id"], full_text=full, pay=rules.stated_pay(full) or job["pay"], answer=None, label=None, fit=None, verdict=None, rank=None, tries=0,
                 **({"status": "removed", "reason": reason, "decided_at": time.time()} if reason else {}))


def judge_waiting(since=None, stop_at=None, again=(), ticked=()):
    """ticked: ids of the jobs the owner ticked in the list, to match only those. again: ids of jobs to match again instead, as their match is from an older resume. since and stop_at: only for getting new jobs, which checks just the best ones found since then and stops at that many tokens."""
    if not llm.ready():
        log(f"New jobs aren't matched to your resume: {llm.no_login()}", "error")
        return
    if stop_at and (why := llm.high(llm.provider())):
        return leave(f"New jobs are saved but not matched yet, as your {why}")
    before, finished = dict(llm.used), []
    try:
        judge_new(since, stop_at, again, finished, ticked)
    except llm.Busy as e:
        log(f"{llm.problem(e)}. The jobs are saved, and the rest can be matched later", "error")
    finally:
        pending.clear()
        matching.clear()
        report(finished)
        requests, read, written = (llm.used[k] - before[k] for k in ("requests", "read", "written"))
        if requests:
            log(f"The AI used {read:,} tokens reading and {written:,} writing, in {requests} request(s)")


def ask_ai(jobs):
    """judge.judge() -> (answers, model, the resume it used)."""
    made_with = judge.resume_key()  # before it starts, as the resume can be replaced meanwhile
    stopper.clear()
    if not matching:  # all cancelled just before
        raise llm.Cancelled
    llm.last.stop = stopper
    try:
        return *judge.judge(jobs), made_with
    finally:
        llm.last.stop = None


def report(ids, why=""):
    """Tell the page that these jobs were matched together, or couldn't be and why. The best one is named: by colour, then percentage, as in the list."""
    if jobs := [store.get(i) for i in ids]:
        order = {"apply": 0, "maybe": 1, "open": 2}
        best = min(jobs, key=lambda j: (order.get(j["verdict"], 3), -(j["rank"] or 0)))
        reports.append({"at": time.time(), "count": len(jobs), "why": why, **{k: best[k] for k in ("id", "title", "company", "rank", "verdict", "rough")}, "copied": bool(rules.COPIED.search(best["full_text"] or ""))})
        del reports[:-5]


def cancel(job_id):
    """Don't match this job after all. It keeps its old answer. If the AI has it with others, the request goes on for them and only this one's answer is dropped, as only jobs still in matching are saved."""
    unqueue(job_id)
    if job_id in matching:
        matching.remove(job_id)
        if not matching:
            stopper.set()


def unqueue(job_id):
    queue.pop(job_id, None)
    if job_id in pending:
        pending.remove(job_id)


def leave(why):
    """What a run left for later, for the page and the log."""
    log(why)
    db.set_event("left", why)


def uncopy(job):
    """Take what a site that copies ads added out of a saved ad, before it's matched."""
    if rules.COPIED.search(job["full_text"] or "") and len(text := sources.clean_ad(job["full_text"], job["title"])) >= 100 and text != job["full_text"]:
        job["full_text"] = text
        store.update(job["id"], full_text=text)


def judge_new(since=None, stop_at=None, again=(), finished=None, ticked=()):
    """finished: a list to add the id of each matched job to."""
    finished = [] if finished is None else finished
    found = [j for i in ticked if (j := store.get(i)) and store.ready(j)] if ticked else store.old_matches(again) if again else store.to_judge(None)
    if stop_at:
        mine = rules.settings()
        found = [j for j in found if j["found_at"] >= since and not rules.last_choice(j, mine)]
    jobs = found[:max(0, min(AUTO_JUDGED, (stop_at - llm.spent()) // per_job())) if stop_at else MAX_JUDGED]
    log(f"The AI is matching {len(jobs)} job(s) to your resume" if jobs else "No jobs are waiting to be matched")
    done, missed = 0, []
    pending[:] = [j["id"] for j in jobs]
    for i in range(0, len(jobs), judge.BATCH):
        wait(0)  # stops here if asked
        progress(i / len(jobs))
        batch = [j for j in jobs[i:i + judge.BATCH] if j["id"] in pending]  # without those the owner took out
        if not batch:
            continue
        if stop_at and i and llm.spent() + len(batch) * per_job() > stop_at:
            break
        doing(i, len(jobs))
        step(f"Matching {i + 1} to {i + len(batch)} of {len(jobs)}" if len(jobs) > 1 else "Matching 1 job")
        for j in batch:
            store.update(j["id"], tries=j["tries"] + 1)
            uncopy(j)
        matching[:] = [j["id"] for j in batch]
        for j in batch:
            unqueue(j["id"])  # also if it was asked for by itself: once is enough
        try:
            answers, model, made_with = ask_ai(batch)
        except llm.Busy:
            for j in batch:
                store.update(j["id"], tries=j["tries"])  # not the ads' fault
            raise
        except llm.Cancelled:
            matching.clear()
            answers, model, made_with = {}, "", ""
        for j in batch:
            if j["id"] not in matching:  # cancelled
                store.update(j["id"], tries=j["tries"])
            elif a := answers.get(j["id"]):
                save(j, a, model, answer_cv=made_with)
                done += 1
                finished.append(j["id"])
                failed.pop(j["id"], None)
            elif ticked:  # the owner asked for this one, so it says why it has no score
                failed[j["id"]] = f"The AI gave no answer. Try again"
                missed.append(j["id"])
        matching.clear()
        log(f"Matched {done} of {len(jobs)} to your resume", "ok")
    if missed:
        report(missed, failed[missed[0]])
    if stop_at and len(found) > done:
        leave(f"Matched the best {done} of {len(found)} new jobs, to save your AI plan. The rest are waiting" if jobs else f"{len(found)} new jobs are saved but not matched yet, as getting them used a lot of your plan")


def save(job, a, model, **more):
    store.update(job["id"], answer=json.dumps(a), model=model, prompt_version=judge.PROMPT_VERSION, **result(job, a), **more)


def result(job, a):
    label, fit, verdict = judge.verdict(a, job)
    return dict(label=label, fit=fit, verdict=verdict, rank=judge.rank(a, job))


def rescore():
    """Apply the current label rules to the answers already saved, when the app starts. No AI is used."""
    for job in store.judged():
        now = result(job, job["answer"])
        if any(job[k] != v for k, v in now.items()):
            store.update(job["id"], **now)


def check_again(job_id):
    """Judge one job again now, with any others that are queued."""
    queue[job_id] = store.get(job_id)["status"]
    match_queue()


def match_queue():
    """Match the queued jobs, with the owner's feedback and the full ad if they pasted it. Up to BATCH go in one request, which uses fewer tokens than one each, as the instructions and resume are sent once.
    Never several requests at once: Google's program does one at a time, and Stop and the limits count on a single run. The old answers stay if this fails."""
    while queue:
        wait(0)  # stops here if asked
        ids = list(queue)[:judge.BATCH]
        matching[:] = ids
        try:
            match_batch({i: queue.pop(i) for i in ids if i in queue})
        finally:
            matching.clear()


def match_batch(was):
    """One request of match_queue(). was: {id: its status when it was queued}."""
    jobs = [j for i in was if (j := store.get(i)) and j["status"] == was[i] and not judge.extract(j)]  # not one skipped or applied to since
    if not jobs:
        return
    step(f"Matching {len(jobs)} job{'' if len(jobs) == 1 else 's'}")
    try:
        if not llm.ready():
            raise llm.Busy(llm.no_login())
        answers, model, made_with = ask_ai(jobs)
    except llm.Cancelled:
        return log("Cancelled")
    except Exception as e:  # the others would most likely fail the same way, so they aren't tried
        busy = isinstance(e, llm.Busy)
        why = f"Can't match it: {llm.no_login()}" if not llm.ready() else f"{llm.problem(e)}. Try again later" if busy else f"Couldn't match it: {e}"
        failed.update(dict.fromkeys(lost := [*matching, *queue], why))
        report(lost, why)
        queue.clear()
        if not busy:
            raise
        return log(why, "warn")  # not an error: the job itself says so, and the notice at the top would stay after it worked
    finished = []
    for j in jobs:
        if j["id"] not in matching:
            log(f"Cancelled {j['title']}")
        elif a := answers.get(j["id"]):
            save(j, a, model, answer_cv=made_with)
            failed.pop(j["id"], None)
            finished.append(j["id"])
            log(f"Matched {j['title']} ({j['company']}) to your resume again", "ok")
        else:
            failed[j["id"]] = f"The AI gave no answer. Try again"
            report([j["id"]], failed[j["id"]])
            log(f"The AI gave no answer for {j['title']}. Try again", "warn")
    report(finished)


def add_pasted(text):
    """Save a job from an ad the owner pasted in, from any site -> (job id, what was done). Nothing is fetched, and the rules never remove it: the owner chose it."""
    title, company, place = judge.details(text)
    if not rules.norm(title):
        raise ValueError("couldn't find a job title in that. Start with the title, then the company")
    link = re.search(r"^\s*(https?://\S+)\s*$", text, re.M)
    remote = bool(re.search(r"\bremote\b|work from home", f"{title} {place}", re.I))
    mine = rules.settings()
    town = rules.town(place, mine) or ("Remote" if remote else rules.home(mine)[1])
    ad = dict(source="Pasted", title=title, company=company, place=town, remote=remote, posted=time.strftime("%Y-%m-%d"), pay=rules.stated_pay(text) if rules.in_australia(town, mine) else "", top=0, text=text, url=link[1] if link else "")
    if saved := db.run("SELECT id, status, full_text FROM jobs WHERE key = ?", (store.key(ad),)):
        job = saved[0]
        if job["status"] in ("applied", "skipped"):
            raise ValueError(f"job {job['id']} is the same one, and you already {job['status']} {'to' if job['status'] == 'applied' else ''} it".replace("  ", " "))
        store.update(job["id"], full_text=text, status="new", reason="", decided_at=None, pay=ad["pay"] or store.get(job["id"])["pay"])
        return job["id"], "It was already in your list, so this is now its full ad"
    for month, names in store.applied_companies().items():
        mine["applied"].setdefault(month, []).extend(names)
    ad |= {"fp": store.fingerprint(ad), "kind": rules.kind(ad), "warnings": rules.warnings(ad, mine)}
    ad["points"], ad["why"] = rules.score(ad, mine)
    store.add(ad)
    job_id = store.find(store.key(ad))
    store.update(job_id, full_text=text)
    return job_id, "Added"


def write(job_id, what, make):
    """Have the AI write something for one job, only when the owner asks. An older one stays if this fails. make(job) -> the columns to save, or None if it broke the rules."""
    if not llm.ready():
        return log(f"Can't write it: {llm.no_login()}", "error")
    job = store.get(job_id)
    try:
        if not (found := make(job)):
            return log(f"The {what} for {job['title']} had something wrong in it, so it wasn't kept. Try again", "error")
        store.update(job_id, **found)
        log(f"The {what} for {job['title']} ({job['company']}) is ready", "ok")
    except llm.Busy as e:
        log(f"{llm.problem(e)}. Try again later", "error")


def make_prep(job_id):
    write(job_id, "interview practice", lambda job: (found := judge.prep(job))["questions"] and {"prep": json.dumps(found)})


def make_pack(job_id, wish=""):
    """What the owner needs to apply for one job: the letter and form answers."""
    def make(job):
        made_with = judge.resume_key()
        found = judge.pack(job, wish, job["message"] or "")
        return found["letter"] and {"message": found.pop("letter"), "message_cv": made_with, "pack": json.dumps(found)}
    write(job_id, "cover letter", make)


def make_cv(job_id):
    """The owner's resume, reworded for one job."""
    write(job_id, "Resume", lambda job: {"cv": json.dumps(judge.cv_for(job))})
