"""The jobs table. status: new (to review), applied, skipped, removed (by a rule) or closed (ad gone or too old). "low" isn't saved: it's the jobs to review with a low match, see is_low()."""
import json
import time
from datetime import date

import cv
import rules
from pipeline import db
from rules import blocked, facts, norm

DAY = 86400
FOLLOW_UP = (7, 21)  # days after applying when one follow-up makes sense
NO_REPLY = 30         # days without a word: treat it as a no
# Jobs to review under this percentage are listed apart, as Low match. A judgement, not a measured line: TalentWorks found that applicants who met 50 to 60% of an ad's requirements got
# two to three times the interviews of those who met 40 to 50% (reports differ), and no more above that. But it counted requirements, and this score isn't that. Estimates go by the same line: the owner didn't want to see anything under 50%
LOW = 50
COLUMNS = ("key", "fp", "source", "title", "company", "place", "kind", "posted", "pay", "url", "text", "points", "why", "warnings", "status", "reason")


def init():
    db.init()
    db.run("""CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, key TEXT UNIQUE, fp TEXT, source TEXT, title TEXT, company TEXT, place TEXT, kind TEXT, posted TEXT, pay TEXT,
        url TEXT, text TEXT, points INTEGER, why TEXT, warnings TEXT, status TEXT, reason TEXT, found_at REAL, decided_at REAL,
        tries INTEGER DEFAULT 0, answer TEXT, label TEXT, fit REAL, verdict TEXT, message TEXT, model TEXT, prompt_version INTEGER, full_text TEXT, rank INTEGER, pack TEXT,
        outcome TEXT, interview_at REAL, followed_at REAL, prep TEXT, cv TEXT, keep INTEGER, answer_cv TEXT, message_cv TEXT)""")
    have = {c["name"] for c in db.run("PRAGMA table_info(jobs)")}
    for name, kind in (("full_text", "TEXT"), ("rank", "INTEGER"), ("pack", "TEXT"),  # the whole ad, from the owner or another site. The order in the list. Form answers; the letter is in message
                       ("outcome", "TEXT"), ("interview_at", "REAL"), ("followed_at", "REAL"), ("prep", "TEXT"), ("cv", "TEXT"), ("keep", "INTEGER"), ("answer_cv", "TEXT"), ("message_cv", "TEXT")):  # what came of an application (see mark). Interview practice. The resume's changes for this job. 1 = the owner moved it to To review, so it stays there. The resume the match and the letter were made with (judge.resume_key), empty if it isn't known
        if name not in have:
            db.run(f"ALTER TABLE jobs ADD COLUMN {name} {kind}")
    if "answer_cv" not in have:
        _made_before()
    db.run("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, job_id INTEGER, text TEXT, time REAL)")  # the owner's feedback for the AI


def _made_before():
    """Once, when those columns are new: matches and letters weren't saved with a time, but the log has one. If the last was before the resume was saved, they all used an older one. Otherwise it isn't known, so nothing is marked."""
    import judge  # here, as it imports this file
    last = db.run("SELECT MAX(time) AS t FROM logs WHERE msg LIKE 'Matched %' OR msg LIKE 'The cover letter for % is ready'")[0]["t"]
    if last and judge.RESUME.exists() and last < judge.RESUME.stat().st_mtime:
        db.run("UPDATE jobs SET answer_cv = 'before' WHERE answer IS NOT NULL")
        db.run("UPDATE jobs SET message_cv = 'before' WHERE message != ''")


def resumes():
    """(the resume's text, its file) as keys, to compare with what a job was made with. Read once for a whole list."""
    import judge  # here, as it imports this file
    return judge.resume_key(), cv.key(cv.FILE.read_bytes()) if cv.FILE.exists() else ""


def old(job, now):
    """What was made with an older resume than now (resumes()) -> {"match", "letter", "cv"}. Nothing is redone by itself, as that uses the owner's plan.
    An answer with verdict open doesn't count: the page shows an estimate instead, which always uses the current resume. Nor does one from part of an ad, as those aren't matched any more."""
    import judge  # here, as it imports this file
    text, file = now
    is_old = lambda made: bool(text) and made is not None and made != text
    return {"match": bool(job["answer"]) and job["verdict"] != "open" and not judge.extract(job) and is_old(job["answer_cv"]), "letter": bool(job["message"]) and is_old(job["message_cv"]),
            "cv": bool(job["cv"] and file) and job["cv"].get("file") != file}


def can_match(ids):
    """The jobs among these that Match can be used on when they're ticked in the list: ready(), or with a score from an older resume. In the same order."""
    now = resumes()
    return [j for i in ids if (j := get(i)) and (ready(j) or j["status"] == "new" and old(j, now)["match"])]


def current_scores():
    """How many scores in To review and Low match were made with the resume the AI gets now, so a new one would mark them Old resume."""
    now = resumes()[0]
    rows = db.run("SELECT * FROM jobs WHERE status = 'new' AND answer_cv = ?", (now,)) if now else []
    return sum(old(_parsed(r), ("another", ""))["match"] for r in rows)


def keep_matches(before):
    """After a small edit of the resume: matches made with the one before (its judge.resume_key) count as made with the new one. Those from older ones stay old, and so do letters."""
    import judge  # here, as it imports this file
    if before:
        db.run("UPDATE jobs SET answer_cv = ? WHERE answer_cv = ?", (judge.resume_key(), before))


def ready(job):
    """Is this job waiting for its first score? To review, with the whole ad and no score yet. Verdict open only counts once the full ad was added. Weak ones and ones that failed before count too, as the owner picked them."""
    import judge  # here, as it imports this file
    return job["status"] == "new" and not judge.extract(job) and (not job["verdict"] or job["verdict"] == "open" and bool(job["full_text"]))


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


TO_JUDGE = "status = 'new' AND (source != 'Adzuna' AND source NOT LIKE '% email' OR full_text IS NOT NULL) AND answer IS NULL AND tries < 3"


def to_judge(limit):
    """Jobs not judged yet: what the owner wants first (see rules.line), then the best rule score. Weak ones are left out, and so are those with only part of their ad (see judge.extract)."""
    mine = rules.settings()
    jobs = [j for j in db.run(f"SELECT * FROM jobs WHERE {TO_JUDGE} ORDER BY points DESC, posted DESC") if j["full_text"] or not rules.weak(j, mine)]
    return sorted(jobs, key=lambda j: (rules.line(j, mine), age(j) / 3 - j["points"]))[:limit]  # 3 days older costs one point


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
    return row | {k: json.loads(row[k]) if row.get(k) else None for k in ("why", "warnings", "answer", "pack", "prep", "cv") if k in row}


def _rough(job, mine):
    """A guess at the match for a job to review with only its title or part of its ad (see rules.rough), or None."""
    if job["status"] != "new" or not (job["verdict"] == "open" or not job["verdict"] and (job["source"] == "Adzuna" or job["source"].endswith(" email")) and not rules.weak(job, mine)):
        return None
    import judge  # here, as it imports this file
    # with the ad pasted but not matched yet (it's waiting, failed or was cancelled), the estimate from before stays, so its number and place in the list don't jump
    return rules.rough(job | {"full_text": None if not job["verdict"] else job["full_text"], "text": job["text"] or ""}, mine, judge.RESUME.read_text() if judge.RESUME.exists() else "")


def is_low(j):
    """Does this job to review go to Low match? Worked out each time from its score now, so matching it again can move it either way. Not one without a score, or one the owner added, moved back or wrote something for."""
    known = j["rough"] or j
    if j["keep"] or j["written"] or j["source"] == "Pasted" or not known["verdict"] or known["verdict"] == "open" or known["rank"] is None:
        return False
    return known["rank"] < LOW


def listing(status):
    """Jobs for the dashboard, without the ad text. To review: best verdict first, then the match percentage, highest first. What the owner wants first (see rules.line), then the newer ad, break ties.
    A job with only part of its ad has a rough guess instead (rough), and goes below a real match with the same percentage. Jobs with neither go by what the owner wants first, then points less the ad's age.
    low: the ones is_low() keeps out of To review, in the same order.
    Applied: what needs doing first. Others: newest decision first."""
    order = "rank DESC, points DESC, posted DESC" if status in ("new", "low") else "COALESCE(decided_at, found_at) DESC"
    mine = rules.settings()
    rows = [_parsed(r) for r in db.run(f"""SELECT id, status, source, url, title, company, place, kind, posted, pay, points, why, warnings, reason, label, fit, verdict, rank, outcome, interview_at, followed_at,
                                                 found_at, decided_at, full_text, text, answer, answer_cv, full_text IS NOT NULL AS has_full, keep,
                                                 (COALESCE(message, '') != '' OR pack IS NOT NULL OR cv IS NOT NULL) AS written FROM jobs WHERE status = ? ORDER BY {order} LIMIT 500""", ("new" if status == "low" else status,))]
    now = resumes()
    jobs = [_row(j | {"old": status in ("new", "low") and old(j | {"message": "", "cv": None}, now)["match"], "ready": ready(j), "rough": _rough(j, mine), "city": rules.city_of(j["place"], mine), "text": j["full_text"] or j["text"]}) for j in rows]
    if status == "applied":
        jobs = [j | {"progress": progress(j)} for j in jobs]
        return sorted(jobs, key=lambda j: j["progress"]["order"])
    if status not in ("new", "low"):
        return jobs
    jobs = [j for j in jobs if is_low(j) == (status == "low")]
    for j in jobs:
        j["weak"] = not j["verdict"] and not j["has_full"] and rules.weak(j, mine)
    # colour before percentage: green, amber, not matched yet, weak (3), red. By percentage alone, some red jobs would be above green ones.
    # Preferences only break ties, or a 66% job in the first city would be above a 72% one
    place = {"apply": 0, "maybe": 1, None: 2, "skip": 4}

    def order(j):
        known = j["rough"] or j
        if not known["verdict"]:
            return 3 if j["weak"] else 2, 0, False, rules.line(j, mine), age(j) / 3 - j["points"]
        return place[known["verdict"]], -(known["rank"] or 0), bool(j["rough"]), rules.line(j, mine), age(j)
    return sorted(jobs, key=order)


def _row(job):
    """Swap the long fields for the short facts the list shows. No link to an ad on a site that only copies others, as in its details."""
    text, answer = job.pop("text") or "", job.pop("answer") or {}
    del job["full_text"]
    return job | {"url": "" if rules.COPIED.search(text) else job["url"], "facts": facts(job["title"], text, answer.get("years")), "style": rules.style(job | {"text": text})}


def with_pay():
    """Every saved job that shows pay, to compare with. Removed and closed ones too: what they pay is still true."""
    return db.run("SELECT id, title, place, pay, text, full_text FROM jobs WHERE pay LIKE 'A$%'")


def get(job_id):
    rows = db.run("SELECT * FROM jobs WHERE id = ?", (job_id,))
    if not rows:
        return None
    job = _parsed(rows[0])
    job |= {"notes": notes(job_id), "rough": _rough(job, rules.settings()), "old": old(job, resumes())}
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
    return {"applied": len(jobs), "interviews": sum(bool(j["interview_at"]) for j in jobs),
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


_low = {}  # {what it was counted from: how many}. The page asks every 3 seconds, and scoring every job takes a third of a second


def counts():
    """{list: how many jobs}."""
    import judge  # here, as it imports this file
    found = {r["status"]: r["n"] for r in db.run("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}
    now = (date.today(), *(f.stat().st_mtime_ns if f.exists() else 0 for f in (db.PATH, rules.SETTINGS, judge.RESUME)))
    if now not in _low:
        low = len(listing("low"))
        _low.clear()
        _low[now] = low
    return found | {"low": _low[now], "new": found.get("new", 0) - _low[now]}


def applied_companies():
    """{month: [companies]} applied to from the dashboard."""
    out = {}
    for r in db.run("SELECT company, decided_at FROM jobs WHERE status = 'applied'"):
        out.setdefault(time.strftime("%Y-%m", time.localtime(r["decided_at"])), []).append(r["company"])
    return out
