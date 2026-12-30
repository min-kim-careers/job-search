"""The daily run: collect ads, apply the rules, then have the AI judge the best ones."""
import json
import math
import os
import re
import time

import alerts
import judge
import rules
import sources
import store
from pipeline import db, llm
from pipeline.runner import log, wait

MIN_HOURS = 20   # between collections: Himalayas only refreshes daily, and it protects the Adzuna limit
FULL = ("Company site", "Indeed")  # sources with the whole ad
MAX_JUDGED = 30  # ads per run, to protect your AI limit


def run():
    """The scheduled run. The owner can also ask for either half."""
    fetch()
    judge_waiting()


def fetch():
    if fetch_at():
        return log(f"Not collecting: last done {db.hours_since('collect'):.0f} h ago, and {MIN_HOURS} h must pass", "warn")
    db.set_event("collect")  # first, so a crash can't lead to collecting again too soon
    collect()


def fetch_at():
    """When ads may be collected again, as a timestamp. 0 = now."""
    last = db.event("collect")
    return last["time"] + MIN_HOURS * 3600 if last and db.hours_since("collect") < MIN_HOURS else 0


def collect(net=None):
    net = net or sources.Net(wait)
    found, listed = {}, {}
    steps = {"Company sites": lambda *a: sources.boards(*a, listed), "Himalayas": lambda *a: sources.himalayas(*a, rules.settings()["can_work_in"]), "Adzuna": lambda *a: sources.adzuna(*a, rules.settings()["titles"]),
             "Alert emails": alerts.emails, "Indeed": alerts.indeed}
    for name, fetch in steps.items():
        found[name] = []
        if name == "Adzuna" and not (os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")):
            log("Skipping Adzuna: add your Adzuna keys to .env", "warn")
            continue
        if name in ("Alert emails", "Indeed") and not alerts.connected():
            log(f"Skipping {name}: log Claude in first (see README)", "warn")
            continue
        gap = db.hours_since(f"ok {name}") / 24  # look back to the last time it fully worked, with a day to spare
        days = 7 if math.isinf(gap) else min(14, math.ceil(gap) + 1)
        log(f"Checking {name}, last {days} days")
        try:
            if fetch(net, days, found[name], log):
                db.set_event(f"ok {name}")
        except sources.SlowDown as e:
            log(f"{name} {e}. Leaving it alone until the next run", "error")
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            log(f"{name} sent something unexpected ({type(e).__name__}: {e})", "error")
    if closed := store.close_missing(listed):
        log(f"Closed {closed} job(s) that are gone or over 30 days old")
    sort_out(net, found)


def sort_out(net, found):
    """Apply the rules to every new ad and save it, so each ad is only ever handled once."""
    mine = rules.settings()
    for month, names in store.applied_companies().items():
        mine["applied"].setdefault(month, []).extend(names)
    keys, fps = store.known()
    site_ads = found["Company sites"]
    ads = [a for a in site_ads if not a["old"]] + found["Himalayas"] + [sources.on_company_site(a, site_ads) or a for a in found["Adzuna"]] + found.get("Alert emails", []) + found.get("Indeed", [])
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
                log(f"Greenhouse {e}. Its other new ads wait for the next run", "error")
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
        if ad["source"] != "Himalayas":  # there, $ may be US dollars
            ad["pay"] = rules.stated_pay(ad["text"]) or ad["pay"]
        store.add(ad, "removed" if reason else "new", reason)
        if not reason and ad["source"] not in FULL:
            cut_off[key] = {"id": store.find(key), "text": ad["text"], "pay": ad["pay"]}  # a later source in this run may have the full ad
        new, removed = new + (not reason), removed + bool(reason)
    log(f"{len(ads)} ads found: {new} new to review, {removed} removed by the rules, {len(ads) - new - removed - filled} repeats", "ok")
    if filled:
        log(f"Found the full ad for {filled} job(s) that had only part of it. They will be judged again", "ok")


def add_full(job, ad, reason):
    """Give a saved job the full ad found on another site, and have it judged again. The rules may now remove it."""
    full = ad["text"][:judge.MAX_FULL]
    store.update(job["id"], full_text=full, pay=rules.stated_pay(full) or job["pay"], answer=None, label=None, fit=None, verdict=None, rank=None, tries=0,
                 **({"status": "removed", "reason": reason, "decided_at": time.time()} if reason else {}))


def judge_waiting():
    if not llm.ready():
        log("Not judging: Claude has no login. Add CLAUDE_CODE_OAUTH_TOKEN to .env", "warn")
        return
    before = dict(llm.used)
    try:
        judge_new()
    except llm.Busy as e:
        log(f"Claude's limit is reached or it's busy ({e}). The rest wait for the next run", "warn")
    finally:
        requests, read, written = (llm.used[k] - before[k] for k in ("requests", "read", "written"))
        if requests:
            log(f"Claude used {read:,} tokens reading and {written:,} writing, in {requests} request(s)")


def judge_new():
    jobs = store.to_judge(MAX_JUDGED)
    log(f"Claude is judging {len(jobs)} job(s)" if jobs else "Nothing waiting to be judged")
    done = 0
    for i in range(0, len(jobs), judge.BATCH):
        wait(0)  # stops here if asked
        batch = jobs[i:i + judge.BATCH]
        for j in batch:
            store.update(j["id"], tries=j["tries"] + 1)
        try:
            answers, model = judge.judge(batch)
        except llm.Busy:
            for j in batch:
                store.update(j["id"], tries=j["tries"])  # not the ads' fault
            raise
        for j in batch:
            if a := answers.get(j["id"]):
                save(j, a, model)
                done += 1
        log(f"Judged {done} of {len(jobs)}", "ok")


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
    """Judge one job again, with the owner's feedback and the full ad if they pasted it. The old answer stays if this fails."""
    if not llm.ready():
        return log("Can't check it: Claude has no login. Add CLAUDE_CODE_OAUTH_TOKEN to .env", "error")
    job = store.get(job_id)
    try:
        answers, model = judge.judge([job])
        if job_id not in answers:
            return log(f"Claude gave no answer for {job['title']}. Try again", "error")
        save(job, answers[job_id], model)
        log(f"Checked {job['title']} ({job['company']}) again", "ok")
    except llm.Busy as e:
        log(f"Claude's limit is reached or it's busy ({e}). Try again later", "error")


def add_pasted(text):
    """Save a job from an ad the owner pasted in, from any site -> (job id, what was done). Nothing is fetched, and the rules never remove it: the owner chose it."""
    title, company, place = judge.details(text)
    if not rules.norm(title):
        raise ValueError("couldn't find a job title in that. Start with the title, then the company")
    link = re.search(r"^\s*(https?://\S+)\s*$", text, re.M)
    remote = bool(re.search(r"\bremote\b|work from home", f"{title} {place}", re.I))
    town = next((t for t in ("Sydney", "Melbourne") if t in place), "Remote" if remote else "Australia")
    ad = dict(source="Pasted", title=title, company=company, place=town, remote=remote, posted=time.strftime("%Y-%m-%d"), pay=rules.stated_pay(text), top=0, text=text, url=link[1] if link else "")
    if saved := db.run("SELECT id, status, full_text FROM jobs WHERE key = ?", (store.key(ad),)):
        job = saved[0]
        if job["status"] in ("applied", "skipped"):
            raise ValueError(f"job {job['id']} is the same one, and you already {job['status']} {'to' if job['status'] == 'applied' else ''} it".replace("  ", " "))
        store.update(job["id"], full_text=text, status="new", reason="", decided_at=None, pay=ad["pay"] or store.get(job["id"])["pay"])
        return job["id"], "It was already in your list, so this is now its full ad"
    mine = rules.settings()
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
        return log("Can't write it: Claude has no login. Add CLAUDE_CODE_OAUTH_TOKEN to .env", "error")
    job = store.get(job_id)
    try:
        if not (found := make(job)):
            return log(f"The {what} for {job['title']} broke the rules, so it wasn't kept. Try again", "error")
        store.update(job_id, **found)
        log(f"The {what} for {job['title']} ({job['company']}) is ready", "ok")
    except llm.Busy as e:
        log(f"Claude's limit is reached or it's busy ({e}). Try again later", "error")


def make_contact(job_id, who):
    write(job_id, "message", lambda job: (text := judge.contact(job, who)) and {"contact": text})


def make_prep(job_id):
    write(job_id, "interview practice", lambda job: (found := judge.prep(job))["questions"] and {"prep": json.dumps(found)})


def make_pack(job_id, wish=""):
    """What the owner needs to apply for one job: the letter, resume points and form answers."""
    def make(job):
        found = judge.pack(job, wish, job["message"] or "")
        return found["letter"] and {"message": found.pop("letter"), "pack": json.dumps(found)}
    write(job_id, "apply pack", make)
