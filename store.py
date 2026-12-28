"""The jobs table. status: new (to review), applied, skipped, removed (by a rule) or closed (ad gone or too old)."""
import json
import time

from pipeline import db
from rules import facts, norm

COLUMNS = ("key", "fp", "source", "title", "company", "place", "kind", "posted", "pay", "url", "text", "points", "why", "warnings", "status", "reason")
VERDICTS = ("apply", "maybe", "skip")


def init():
    db.init()
    db.run("""CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, key TEXT UNIQUE, fp TEXT, source TEXT, title TEXT, company TEXT, place TEXT, kind TEXT, posted TEXT, pay TEXT,
        url TEXT, text TEXT, points INTEGER, why TEXT, warnings TEXT, status TEXT, reason TEXT, found_at REAL, decided_at REAL,
        tries INTEGER DEFAULT 0, answer TEXT, label TEXT, fit REAL, verdict TEXT, message TEXT, model TEXT, prompt_version INTEGER)""")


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


def add(ad, status="new", reason=""):
    row = ad | {"key": key(ad), "status": status, "reason": reason, "why": json.dumps(ad.get("why", [])), "warnings": json.dumps(ad.get("warnings", []))}
    db.run(f"INSERT OR REPLACE INTO jobs ({','.join(COLUMNS)}, found_at) VALUES ({','.join('?' * len(COLUMNS))}, ?)",
           [row.get(c, "") for c in COLUMNS] + [time.time()])


def to_judge(limit, max_tries=3):
    """Jobs not judged yet, best rule score first. Alert emails only have the title, so there's nothing to judge."""
    return db.run("SELECT * FROM jobs WHERE status = 'new' AND source NOT LIKE '% email' AND answer IS NULL AND tries < ? ORDER BY points DESC, posted DESC LIMIT ?", (max_tries, limit))


def to_write():
    """Jobs worth applying to that have no message yet. "" means one was written but broke the rules."""
    return db.run("SELECT * FROM jobs WHERE status = 'new' AND verdict = 'apply' AND message IS NULL ORDER BY fit DESC")


def update(job_id, **fields):
    db.run(f"UPDATE jobs SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), job_id))


def close_missing(listed, max_days=30):
    """Close jobs no longer on the employer's site, and undecided ones found over max_days ago. Returns how many."""
    gone = [j["id"] for j in db.run("SELECT id, company, url, source, found_at FROM jobs WHERE status = 'new'")
            if j["found_at"] < time.time() - max_days * 86400
            or (j["source"] == "Company site" and j["company"] in listed and j["url"] not in listed[j["company"]])]
    for i in gone:
        update(i, status="closed", reason="ad closed or too old", decided_at=time.time())
    return len(gone)


def _parsed(row):
    return row | {k: json.loads(row[k]) if row.get(k) else None for k in ("why", "warnings", "answer") if k in row}


def listing(status):
    """Jobs for the dashboard, without the ad text. To review: best first. Others: newest decision first."""
    order = """CASE verdict WHEN 'apply' THEN 0 WHEN 'maybe' THEN 1 WHEN 'skip' THEN 3 ELSE 2 END,
               CASE label WHEN 'Good' THEN 0 WHEN 'Fair' THEN 1 ELSE 2 END, fit DESC, points DESC, posted DESC"""
    if status != "new":
        order = "COALESCE(decided_at, found_at) DESC"
    return [_row(_parsed(r)) for r in db.run(f"""SELECT id, source, title, company, place, kind, posted, pay, points, warnings, reason, label, fit, verdict,
                                                 found_at, decided_at, text, answer FROM jobs WHERE status = ? ORDER BY {order} LIMIT 500""", (status,))]


def _row(job):
    """Swap the long fields for the short facts the list shows."""
    text, answer = job.pop("text") or "", job.pop("answer") or {}
    return job | {"facts": facts(job["title"], text, answer.get("years"))}


def get(job_id):
    rows = db.run("SELECT * FROM jobs WHERE id = ?", (job_id,))
    return _parsed(rows[0]) if rows else None


def counts():
    return {r["status"]: r["n"] for r in db.run("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}


def applied_companies():
    """{month: [companies]} applied to from the dashboard."""
    out = {}
    for r in db.run("SELECT company, decided_at FROM jobs WHERE status = 'applied'"):
        out.setdefault(time.strftime("%Y-%m", time.localtime(r["decided_at"])), []).append(r["company"])
    return out
