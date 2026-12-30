"""The jobs table. status: new (to review), applied, skipped, removed (by a rule) or closed (ad gone or too old)."""
import json
import time
from datetime import date

import rules
from pipeline import db
from rules import blocked, facts, norm

DAY = 86400
FOLLOW_UP = (7, 21)  # days after applying when one follow-up makes sense
NO_REPLY = 30         # days without a word: treat it as a no
GOAL = 5              # applications to aim for in 7 days
COLUMNS = ("key", "fp", "source", "title", "company", "place", "kind", "posted", "pay", "url", "text", "points", "why", "warnings", "status", "reason")


def init():
    db.init()
    db.run("""CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, key TEXT UNIQUE, fp TEXT, source TEXT, title TEXT, company TEXT, place TEXT, kind TEXT, posted TEXT, pay TEXT,
        url TEXT, text TEXT, points INTEGER, why TEXT, warnings TEXT, status TEXT, reason TEXT, found_at REAL, decided_at REAL,
        tries INTEGER DEFAULT 0, answer TEXT, label TEXT, fit REAL, verdict TEXT, message TEXT, model TEXT, prompt_version INTEGER, full_text TEXT, rank INTEGER, pack TEXT,
        outcome TEXT, interview_at REAL, followed_at REAL, contact TEXT, prep TEXT)""")
    have = {c["name"] for c in db.run("PRAGMA table_info(jobs)")}
    for name, kind in (("full_text", "TEXT"), ("rank", "INTEGER"), ("pack", "TEXT"),  # the whole ad, from the owner or another site. The order in the list. Resume points and form answers; the letter is in message
                       ("outcome", "TEXT"), ("interview_at", "REAL"), ("followed_at", "REAL"), ("contact", "TEXT"), ("prep", "TEXT")):  # what came of an application (see mark). A drafted message to a person. Interview practice
        if name not in have:
            db.run(f"ALTER TABLE jobs ADD COLUMN {name} {kind}")
    db.run("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, job_id INTEGER, text TEXT, time REAL)")  # the owner's feedback for the AI


def key(ad):
    """The same company and title is the same job. Unnamed employers also need the same opening words."""
    k = f"{norm(ad['company'])}|{norm(ad['title'])}"
    return k + "|" + norm(ad["text"])[:80] if "not named" in ad["company"] else k


def fingerprint(ad):
    """Catches one ad posted under several company names."""
    return f"{norm(ad['title'])}|{norm(ad['text'])[:150] or norm(ad['company'])}"


def known():
    """(keys, fingerprints) already handled. A job that closed over 90 days ago may come back as new."""
    rows = db.run("SELECT key, fp FROM jobs WHERE status IN ('applied', 'skipped') OR found_at > ?", (time.time() - 90 * 86400,))
    return {r["key"] for r in rows}, {r["fp"] for r in rows}


def cut_off():
    """{key: job} to review with only a title or an extract, so a full ad from another site can be added to it."""
    return {j["key"]: j for j in db.run("SELECT * FROM jobs WHERE status = 'new' AND full_text IS NULL AND (source = 'Adzuna' OR source LIKE '% email')")}


def repeat_of(ad):
    """The company of a job to review that is the same ad under another name: the same title and mostly the same words. Or ""."""
    def runs(text):
        words = norm(text).split()
        return {tuple(words[i:i + 4]) for i in range(len(words) - 3)}
    mine = runs(ad["text"])
    for j in db.run("SELECT title, company, text FROM jobs WHERE status = 'new'") if len(mine) >= 20 else []:
        if norm(j["title"]) == norm(ad["title"]) and len(theirs := runs(j["text"])) >= 20 and len(mine & theirs) >= .6 * min(len(mine), len(theirs)):
            return j["company"]
    return ""


def add(ad, status="new", reason=""):
    row = ad | {"key": key(ad), "status": status, "reason": reason, "why": json.dumps(ad.get("why", [])), "warnings": json.dumps(ad.get("warnings", []))}
    db.run(f"INSERT OR REPLACE INTO jobs ({','.join(COLUMNS)}, found_at) VALUES ({','.join('?' * len(COLUMNS))}, ?)",
           [row.get(c, "") for c in COLUMNS] + [time.time()])


TO_JUDGE = "status = 'new' AND (source NOT LIKE '% email' OR full_text IS NOT NULL) AND answer IS NULL AND tries < 3"


def to_judge(limit):
    """Jobs not judged yet: development first (see rules.field), then the best rule score. Weak ones are left out. Alert emails only have the title, so there's nothing to judge until the full ad is pasted."""
    mine = rules.settings()
    jobs = [j for j in db.run(f"SELECT * FROM jobs WHERE {TO_JUDGE} ORDER BY points DESC, posted DESC") if j["full_text"] or not rules.weak(j, mine)]
    return sorted(jobs, key=lambda j: (rules.field(j, mine), age(j) / 3 - j["points"]))[:limit]  # 3 days older costs one point


def age(job):
    """Days since the ad was posted, 0 if unknown. Early applications are read more, so newer ads come first."""
    try:
        return max(0, (date.today() - date.fromisoformat(job["posted"])).days)
    except (TypeError, ValueError):
        return 0


def judged():
    return [_parsed(r) for r in db.run("SELECT * FROM jobs WHERE status = 'new' AND answer IS NOT NULL")]


def find(job_key):
    return db.run("SELECT id FROM jobs WHERE key = ?", (job_key,))[0]["id"]


def waiting():
    return len(to_judge(None))


def update(job_id, **fields):
    db.run(f"UPDATE jobs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), job_id))


def remove_blocked(name):
    """Remove the undecided jobs from a company just blocked. Returns how many."""
    found = [j["id"] for j in db.run("SELECT id, company FROM jobs WHERE status = 'new'") if blocked(j["company"], [name])]
    for i in found:
        update(i, status="removed", reason="excluded company", decided_at=time.time())
    return len(found)


def close_missing(listed, max_days=30):
    """Close jobs no longer on the employer's site, and undecided ones found over max_days ago. Returns how many."""
    gone = [j["id"] for j in db.run("SELECT id, company, url, source, found_at FROM jobs WHERE status = 'new'")
            if j["found_at"] < time.time() - max_days * 86400
            or (j["source"] == "Company site" and j["company"] in listed and j["url"] not in listed[j["company"]])]
    for i in gone:
        update(i, status="closed", reason="ad closed or too old", decided_at=time.time())
    return len(gone)


def _parsed(row):
    return row | {k: json.loads(row[k]) if row.get(k) else None for k in ("why", "warnings", "answer", "pack", "prep") if k in row}


def listing(status):
    """Jobs for the dashboard, without the ad text. To review: best verdict first, then development first, then the order score less the ad's age. Applied: what needs doing first. Others: newest decision first."""
    order = "rank DESC, points DESC, posted DESC" if status == "new" else "COALESCE(decided_at, found_at) DESC"
    mine = rules.settings()
    jobs = [_row(_parsed(r)) for r in db.run(f"""SELECT id, source, title, company, place, kind, posted, pay, points, warnings, reason, label, fit, verdict, rank, outcome, interview_at, followed_at,
                                                 found_at, decided_at, COALESCE(full_text, text) AS text, answer, full_text IS NOT NULL AS has_full FROM jobs WHERE status = ? ORDER BY {order} LIMIT 500""", (status,))]
    if status == "applied":
        jobs = [j | {"progress": progress(j)} for j in jobs]
        return sorted(jobs, key=lambda j: j["progress"]["order"])
    if status != "new":
        return jobs
    group = {"apply": 0, "maybe": 1, "open": 1, None: 2, "skip": 3}
    for j in jobs:
        j["weak"] = not j["verdict"] and not j["has_full"] and rules.weak(j, mine)
    return sorted(jobs, key=lambda j: (group[j["verdict"]] + j["weak"], rules.field(j, mine), age(j) - (j["rank"] or 0) if j["verdict"] else age(j) / 3 - j["points"]))


def _row(job):
    """Swap the long fields for the short facts the list shows."""
    text, answer = job.pop("text") or "", job.pop("answer") or {}
    return job | {"facts": facts(job["title"], text, answer.get("years"))}


def get(job_id):
    rows = db.run("SELECT * FROM jobs WHERE id = ?", (job_id,))
    if not rows:
        return None
    job = _parsed(rows[0]) | {"notes": notes(job_id)}
    return job | ({"progress": progress(job), "follow_up": follow_up(job)} if job["status"] == "applied" else {})


def mark(job_id, what):
    """What came of an application: interview, offer, rejected, "" (nothing yet), or that the owner followed up."""
    if what == "followed":
        return update(job_id, followed_at=time.time())
    job = get(job_id)
    interview = (job["interview_at"] or time.time()) if what == "interview" else job["interview_at"] if what else None  # an interview still counts after a no
    update(job_id, outcome=what or None, interview_at=interview)


def progress(job, now=None):
    """Where an application stands -> {"text", "due": follow up now, "order": for the list}. No AI."""
    now = now or time.time()
    days = int((now - (job["decided_at"] or now)) / DAY)
    ago = lambda n: "today" if n < 1 else "yesterday" if n == 1 else f"{n} days ago"
    if job["outcome"]:
        text = {"offer": "Offer", "interview": "Interview", "rejected": "Rejected"}[job["outcome"]]
        return {"text": text, "due": False, "order": {"offer": 0, "interview": 1, "rejected": 5}[job["outcome"]]}
    if days >= NO_REPLY:
        return {"text": f"No reply in {days} days. Treat it as a no", "due": False, "order": 4}
    if not job["followed_at"] and FOLLOW_UP[0] <= days <= FOLLOW_UP[1]:
        return {"text": f"Applied {ago(days)}. Follow up now", "due": True, "order": 2}
    return {"text": f"Followed up {ago(int((now - job['followed_at']) / DAY))}" if job["followed_at"] else f"Applied {ago(days)}", "due": False, "order": 3}


def follow_up(job):
    """A short message to send once, without AI. The owner sends it."""
    day = time.localtime(job["decided_at"] or time.time())
    at = "" if "not named" in job["company"] else f" at {job['company']}"
    return f"Hi,\n\nI applied for the {job['title']} role{at} on {day.tm_mday} {time.strftime('%B', day)}. Have you started looking at applications yet? I can send more about my projects if that helps.\n\nThanks,"


def tally(now=None):
    """The numbers above the list of applications."""
    now, jobs = now or time.time(), db.run("SELECT decided_at, outcome, interview_at, followed_at FROM jobs WHERE status = 'applied'")
    return {"applied": len(jobs), "week": sum((j["decided_at"] or 0) > now - 7 * DAY for j in jobs), "goal": GOAL, "interviews": sum(bool(j["interview_at"]) for j in jobs),
            "offers": sum(j["outcome"] == "offer" for j in jobs), "due": sum(progress(j, now)["due"] for j in jobs)}


def notes(job_id=None, limit=500):
    """The owner's feedback, newest first: on one job, or on all of them."""
    where, params = ("WHERE n.job_id = ?", (job_id,)) if job_id else ("", ())
    return db.run(f"SELECT n.*, j.title, j.company FROM notes n LEFT JOIN jobs j ON j.id = n.job_id {where} ORDER BY n.id DESC LIMIT ?", (*params, limit))


def add_note(job_id, text):
    db.run("INSERT INTO notes (job_id, text, time) VALUES (?,?,?)", (job_id, text, time.time()))


def change_note(note_id, text):
    """Empty text deletes it."""
    db.run("UPDATE notes SET text = ? WHERE id = ?", (text, note_id)) if text else db.run("DELETE FROM notes WHERE id = ?", (note_id,))


def counts():
    return {r["status"]: r["n"] for r in db.run("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}


def applied_companies():
    """{month: [companies]} applied to from the dashboard."""
    out = {}
    for r in db.run("SELECT company, decided_at FROM jobs WHERE status = 'applied'"):
        out.setdefault(time.strftime("%Y-%m", time.localtime(r["decided_at"])), []).append(r["company"])
    return out
