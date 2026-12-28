"""The daily run: collect ads, apply the rules, then have Claude judge the best ones."""
import json
import math
import os

import judge
import rules
import sources
import store
from pipeline import db, llm
from pipeline.runner import log, wait

MIN_HOURS = 20   # between collections: Himalayas only refreshes daily, and it protects the Adzuna limit
MAX_JUDGED = 30  # ads per run, to protect your Claude plan


def run():
    if db.hours_since("collect") < MIN_HOURS:
        log(f"Not collecting: last done {db.hours_since('collect'):.0f} h ago, and {MIN_HOURS} h must pass. Judging what's waiting", "warn")
    else:
        db.set_event("collect")  # first, so a crash can't lead to collecting again too soon
        collect()
    judge_waiting()


def collect(net=None):
    net = net or sources.Net(wait)
    found, listed = {}, {}
    steps = {"Company sites": lambda *a: sources.boards(*a, listed), "Himalayas": lambda *a: sources.himalayas(*a, rules.settings()["can_work_in"]), "Adzuna": sources.adzuna, "SEEK emails": sources.seek_emails}
    for name, fetch in steps.items():
        found[name] = []
        if name == "Adzuna" and not (os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")):
            log("Skipping Adzuna: add ADZUNA_APP_ID and ADZUNA_APP_KEY to .env", "warn")
            continue
        if name == "SEEK emails" and not (os.environ.get("GMAIL_ADDRESS") and os.environ.get("GMAIL_APP_PASSWORD")):
            continue  # optional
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
    ads = [a for a in site_ads if not a["old"]] + found["Himalayas"] + [sources.on_company_site(a, site_ads) or a for a in found["Adzuna"] + found["SEEK emails"]]
    new = removed = 0
    fetch_text = True
    for ad in ads:
        key, fp = store.key(ad), store.fingerprint(ad)
        if key in keys or fp in fps:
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
        keys.add(key)
        fps.add(fp)
        ad |= {"fp": fp, "kind": rules.kind(ad)}
        ad["points"], ad["why"] = rules.score(ad, mine)
        ad["warnings"] = rules.warnings(ad, mine)
        if ad["source"] != "Himalayas":  # there, $ may be US dollars
            ad["pay"] = rules.stated_pay(ad["text"]) or ad["pay"]
        store.add(ad, "removed" if reason else "new", reason)
        new, removed = new + (not reason), removed + bool(reason)
    log(f"{len(ads)} ads found: {new} new to review, {removed} removed by the rules, {len(ads) - new - removed} repeats", "ok")


def judge_waiting():
    if not llm.ready():
        log("Not judging: Claude isn't connected. Run claude setup-token and put the token in .env", "warn")
        return
    before = dict(llm.used)
    try:
        judge_new()
        write_messages()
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
                label, fit, verdict = judge.verdict(a, j)
                store.update(j["id"], answer=json.dumps(a), label=label, fit=fit, verdict=verdict, model=model, prompt_version=judge.PROMPT_VERSION)
                done += 1
        log(f"Judged {done} of {len(jobs)}", "ok")


def write_messages():
    jobs = store.to_write()
    for i in range(0, len(jobs), judge.BATCH):
        wait(0)
        batch = jobs[i:i + judge.BATCH]
        written = judge.messages(batch)
        for j in batch:
            store.update(j["id"], message=written.get(j["id"], ""))
    if jobs:
        log(f"Wrote messages for {len(jobs)} job(s) worth applying to", "ok")
