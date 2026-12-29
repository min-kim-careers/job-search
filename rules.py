"""Rules, no AI: remove clear fails, and score the rest so the best are judged first. No web or database code."""
import json
import re
from datetime import date
from pathlib import Path

I = re.I
MAX_TITLES = 8  # each is 3 Adzuna searches
SETTINGS = Path(__file__).with_name("settings.local.json")  # private: see settings.example.json

# --- patterns, tested in daily use ---
DROP = re.compile(r"\b(senior|snr|sr|staff|lead|chief|c[teof]o|account executive|(pre-?)?sales (specialist|executive|consultant|engineer\w*|representative)|principal|manager|head|architect|director|interns?|internship|vice president|nurses?|gps?|general practitioners?|doctor|paramedic|clinic\w*|pathologist|pharmacist|physio\w*|pilot|midwi\w+|psych\w*|therapist|interpreter|translator|solicitor|lawyer|accountant|auditor|hospitality|recruiter|teacher|tutor|coach|fifo|drivers?|couriers?|warehous\w*|store ?person|labourer|cleaner|picker|packer|forklift|chef|cook|barista|waiter|waitress|kitchen|retail (assistant|sales|associate)|child ?care|installer|mechanic|electrician|plumber|carer|disability (support|worker)|security guard|receptionist|call cent\w+|door[- ]to[- ]door|field (technician|service|engineer)|(sales|business) develop\w+|remote (area|communit\w+|site)|ai train(er|ing)|annotat\w+|transcri\w+|western au\w*|bilingual|(arabic|cantonese|chinese|french|german|hindi|italian|japanese|korean|mandarin|portuguese|spanish|thai|vietnamese)[- ]speak\w+|commission[- ]only|unpaid|volunteer|expression of interest|eoi|talent pool)\b",I)
JUNIOR = re.compile(r"\b(junior|jnr|graduate|grad|entry[- ]level|associate|trainee|cadet)\b",I)
TECH = re.compile(r"engineer|develop|software|programm|devops|\b(data|cloud|web|qa|it|ict|ai|cyber|systems?|platform|technology)\b|\btest(er|ing)?\b.{0,12}\banalyst|\btester\b|application support",I)
DEV = re.compile(r"\b(developers?|programmers?|software|coders?|full[- ]?stack|front[- ]?end|back[- ]?end|ai engineers?|vibe[- ]coding|(web|app|application) development)\b(?!.*\b(test\w*|support|sales)\b)",I)
OTHER = re.compile(r"\.net|c#|salesforce|\bsap\b|angular|\bphp\b|laravel|\bruby|servicenow|dynamics|sharepoint|\bios\b|android|\bnetwork\b|telecom|electrical|mechanical|civil",I)
SKILL = {"Python":r"\bpython\b","React":r"\breact\b","TypeScript":r"\btypescript\b","Java":r"\bjava\b","Vue":r"\bvue","Node":r"\bnode\.?js\b","Go":r"\bgolang\b","SQL":r"\b(sql|postgres\w*)\b","Docker":r"\bdocker\b","Linux":r"\blinux\b","DevOps":r"\b(devops|ci/cd)\b","LLM":r"\b(llms?|rag|genai|generative ai|ai engineer\w*|claude)\b","full stack":r"\bfull[- ]?stack (software |web )?(dev|eng)"}
DESK = re.compile(r"\b(administrat\w+|admin|data entry|office|records?|document control\w*|business support|operations|coordinator|clerk|scheduler|analyst|assistant|officer)\b",I)
HARD = re.compile(r"heavy lifting|manual handling|physically (fit|demanding)|forklift|on your feet|(own|reliable) (car|vehicle)|(car|vehicle) (is )?(essential|required)|night shifts?|fly[- ]in|travel (of )?(up to )?([3-9]\d|100) ?%|extensive travel",I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?years?\b[^.]{0,40}\bexperience",I)
WANTS = re.compile(r"(seeking|looking for|need|hiring)\b[^.]{0,30}\b(experienced|senior|seasoned|mid[- ]level)\b|^(job description:?\s*)?senior\b|\b(a few|several) years\b[^.]{0,40}(experience|building|working)",I)
STUDENT = re.compile(r"currently (pursuing|enrolled|studying|completing)|penultimate|must be (a student|enrolled)|internship program",I)
ABROAD = re.compile(r"top secret|\bts/sci\b|\bu\.?s\.? citizen",I)
RIGHTS = re.compile(r"[^.\n]*\b(?:(?:authori[sz]ed|eligible|eligibility|right|rights|permit|permission|authori[sz]ation|legally able)\b[^.\n]{0,30}\bwork (?:in|within)|(?:must|need to|have to|required to|only)(?: (?:currently|be|candidates|applicants|people|open to|those|who|are)){0,5} (?:reside|residing|based|located|live|living) in|work (?:rights|authori[sz]ation) (?:in|for))\s+(?:the )?(?:US|USA|U\.S\.?A?|United States|UK|U\.K|United Kingdom|EU|European Union|Europe|Canada|India|Philippines|Singapore|Japan)\b[^.\n]*",I)
FIRM = re.compile(r"(?:(?:minimum|at least|min\.?)\s*(?:of\s*)?(\d{1,2})|(\d{1,2})\s*\+)\s*(?:years?|yrs?)\b(?:[^.\n]{0,60}\bexperience|\s+(?:in|as|working|building)\b)",I)
ASKED = re.compile(r"\bexperience(?: required| needed)?\s*:\s*(\d{1,2})\s*(?:years?|yrs?)\b|\b(?:engineer|developer|programmer|analyst|tester|administrator|consultant|officer|specialist|candidate|someone|person|professional|overall|total)s?(?: with| who has| having)?(?: of)?\s+(\d{1,2})\s*(?:years?|yrs?)['’]?\s+(?:of\s+)?(?:[\w&/-]+\s+){0,3}experience\b",I)
NOT_ELSEWHERE = r"apac|asia.pacific|worldwide|anywhere|prefer|not (required|necessary)|no need"
WARNINGS = {
    "starts immediately": r"immediate(ly)? (start|available)|start immediately|urgent",
    "security clearance": r"\bnv ?[12]\b|(security|baseline) clearance",
    "contractor": r"\babn\b|independent contractor|freelance",
    "travel": r"\btravel (to|between|is required|required)|multiple sites|client sites",
    "demanding": r"high[- ]pressure|long hours|on[- ]call|overtime|weekend|rotating (roster|shift)|24/7",
    "commission": r"commission[- ](only|based|structure)|(uncapped|plus) commission|\bOTE\b",
}

MONEY = r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?"
PAY = re.compile(MONEY + r"(?:\s*(?:-|–|—|to)\s*\$?\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?)?[^$.\n]{0,12}?(?:\b(?:per|an?|each)\s+(annum|year|week|day|hour)\b|\b(p\.?a\b|p\.?h\b|p\.?d\b))", I)
LIKELY_PAY = {"year": (30000, 500000), "week": (500, 6000), "day": (150, 2500), "hour": (20, 250)}  # anything else isn't a wage
FACTS = {
    "Permanent": r"\bpermanent\b",
    "Contract": r"\bcontract (role|position|basis|opportunity)|\bmonths?'? (initial )?contract|fixed[- ]term|daily rate|- contract\b",
    "Casual": r"\bcasual (role|position|basis|employment)|\bcasual\b(?=.{0,20}\$)",
    "Full time": r"\bfull[- ]time\b",
    "Part time": r"\bpart[- ]time\b",
    "Hybrid": r"\bhybrid\b|work(ing)? from home|\bwfh\b",
    "On-site": r"\bon[- ]?site\b|\bin[- ]office\b",
}


def stated_pay(text):
    """Pay written in an Australian ad, like "A$80,000-100,000 a year", or "". Only amounts that name their period count."""
    for low, k1, high, k2, period, short in PAY.findall(text):
        period = {"annum": "year"}.get(period.lower(), period.lower()) or {"a": "year", "h": "hour", "d": "day"}[short[-1].lower()]
        ends = [float(n.replace(",", "")) * (1000 if k else 1) for n, k in ((low, k1 or k2), (high or low, k2))]
        least, most = LIKELY_PAY[period]
        if least <= ends[0] <= ends[1] <= most:
            shown = list(dict.fromkeys(f"{n:,.0f}" if n >= 100 or n == int(n) else f"{n:,.2f}" for n in ends))
            return f"A${'-'.join(shown)} {'an' if period == 'hour' else 'a'} {period}"
    return ""


def facts(title, text, years=None):
    """Short facts for the list: job type, where the work is done, years asked for (years: the AI's reading, if judged)."""
    text = title + "\n" + text
    found = [name for name, pattern in FACTS.items() if re.search(pattern, text, I)]
    if years is None:  # over 10 is usually the company's own history
        years = min([int(n) for n in YEARS.findall(text) if 0 < int(n) <= 10], default=0)
    return found + ([f"{years}+ year{'s' * (years > 1)} asked"] if years else [])


def norm(text):
    """Lower case words only, without Pty Ltd and the like, to compare names."""
    return " ".join(re.findall(r"\w+", re.sub(r"\b(pty|ltd|limited|inc|group|australia|the)\b", " ", (text or "").lower())))


def settings():
    """can_work_in: {country code: name}, main one first. pay: yearly floors by kind of job, and what counts as junior or senior pay (0 = ignore).
    titles: job titles to search for. [] = the built-in searches, None = not chosen yet, so the AI picks them before the first fetch.
    excluded: companies. seen: [company, title]. applied: {month: companies}, where "=Name" matches only that exact name. never_mention: words kept out of messages."""
    defaults = {"can_work_in": {"AU": "Australia"}, "titles": None, "never_mention": [], "pay": {}, "excluded": [], "seen": [], "applied": {}}
    return defaults | (json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {})


def blocked(company, names):
    """True if a word in the company's name starts with one of these."""
    return any(re.search(rf"\b{re.escape(x)}", company, I) for x in names)


def save(**changes):
    """Change some settings. The others stay as they are."""
    saved = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    SETTINGS.write_text(json.dumps(saved | changes, indent=1, ensure_ascii=False) + "\n")


def clean_titles(titles):
    """Job titles that are safe to search for: plain words, no repeats, MAX_TITLES at most."""
    words = (" ".join(re.sub(r"[^\w+#./& -]", " ", t).split()) for t in titles)
    return list({t.lower(): t for t in words if 2 <= len(t) <= 40}.values())[:MAX_TITLES]


def searched_for(ad, mine, word=""):
    """True if the ad's title has every word of one of the owner's titles (one that has this word, if given)."""
    has = set(norm(ad["title"]).split())
    return any(norm(t) and has >= set(norm(t).split()) and word in t.lower() for t in mine["titles"] or [])


def kind(ad):
    """tech, desk or remote (any field), or "" if it's a local job that isn't a desk job."""
    tech = TECH.search(ad["title"]) and "data entry" not in ad["title"].lower()
    return "tech" if tech else "remote" if ad["remote"] else "desk" if DESK.search(ad["title"]) else ""


def field(ad, mine):
    """0, 1 or 2: the kind of work to judge and list first. Development, then other IT, then the rest. For someone who only searches for other work, their titles come first."""
    if mine["titles"] and not any(TECH.search(t) for t in mine["titles"]):
        return 0 if searched_for(ad, mine) else 1
    return 0 if searched_for(ad, mine) or DEV.search(ad["title"]) else 1 if TECH.search(ad["title"]) else 2


def reject_title(ad, mine):
    """Reason to remove an ad from its title and company alone (before fetching the full ad), or ""."""
    company, title = norm(ad["company"]), norm(ad["title"])
    if blocked(ad["company"], mine["excluded"]):
        return "excluded company"
    # "junior ... manager" is fine
    for m in DROP.finditer(re.sub(r"\bjunior\b(.*?)\b(manager|architect)\b", r"junior\1", ad["title"], flags=I)):
        if not searched_for(ad, mine, m[0].lower()):  # fine if they search for that kind of job
            return f"title says {m[0].lower()}"
    if any(norm(c) and norm(c) in company and norm(t) in title for c, t in mine["seen"]):
        return "seen before"
    return "" if kind(ad) or searched_for(ad, mine) else "not a desk job"


def years_asked(text):
    """Every number of years the ad firmly asks for. "We have 20 years of experience" isn't one."""
    return [int(a or b) for pattern in (FIRM, ASKED) for a, b in pattern.findall(text)]


def weak(job, mine):
    """True for a tech job the rules already score too low to spend AI on: other stack, wants experience, senior pay. The owner can still ask for a check."""
    return field(job, mine) < 2 and job["points"] <= -2


def reject_text(ad, mine):
    """Reason to remove an ad after reading its text: clear fails only, or ""."""
    text = ad["title"] + "\n" + ad["text"]
    years = years_asked(text)
    if years and min(years) >= 4:
        return f"{min(years)}+ years"
    if STUDENT.search(text):
        return "students only"
    if ABROAD.search(text):
        return "US or top secret clearance"
    if HARD.search(text) and not ad["remote"]:
        return "physical work, nights or lots of travel"
    allowed = "|".join([NOT_ELSEWHERE, *(re.escape(land.split()[-1]) for land in mine["can_work_in"].values())])
    for m in RIGHTS.finditer(text):
        if re.search(r"\b(must|required?|need to|only|have to)\b", m[0], I) and not re.search(allowed, m[0], I):
            return "work rights elsewhere"
    common = re.findall(r"\b(the|and|to|of|you|a|in|for|with|our|we|is|are|your)\b", ad["text"], I)
    if ad["source"] == "Himalayas" and len(ad["text"]) > 400 and len(common) < .05 * len(ad["text"].split()):
        return "not in English"
    if 1000 <= ad["top"] < .9 * mine["pay"].get("tech" if TECH.search(ad["title"]) else "other", 0):  # with 10% to spare, as pay is converted roughly
        return "low pay"
    return ""


def score(ad, mine):
    """(points, reasons): only decides the order in which ads are judged and listed."""
    title, text, points, why = ad["title"], ad["title"] + " " + ad["text"], 0, []

    def add(n, reason):
        nonlocal points
        points += n
        why.append(f"{n:+d} {reason}")

    if JUNIOR.search(title):
        add(3, "junior title")
    if searched_for(ad, mine):
        add(3, "title you search for")
    elif not TECH.search(title):
        add(-2 if ad["source"] == "Himalayas" else -3, "not tech")
    if skills := [name for name, pattern in SKILL.items() if re.search(pattern, text, I)]:
        add(min(3, len(skills)), "/".join(skills[:5]))
    if ad["remote"]:
        add(2, "remote")
    else:
        if ad["place"] in ("Sydney", "Melbourne"):
            add(2 if ad["place"] == "Sydney" else 1, ad["place"])
        if re.search(r"\bhybrid\b|work(ing)? from home|\bwfh\b", text, I):
            add(2, "hybrid")
        elif re.search(r"\bon[- ]?site\b|\bin[- ]office\b|(5|five) days", text, I):
            add(-2, "on-site")
    years = [int(n) for n in YEARS.findall(text) if int(n) <= 10]  # over 10 is usually the company's own history
    if years and min(years) >= 3:
        add(-5 if min(years) >= 4 else -2, f"{min(years)}+ years")
    if max(years_asked(ad["text"]) or [0]) >= 4 or WANTS.search(ad["text"]):
        add(-3, "wants experience")
    if OTHER.search(title):
        add(-3, "other stack")
    if TECH.search(title) and ad["top"] and (pay := mine["pay"]):
        if ad["top"] < pay["tech"]:
            add(-1, "low pay")
        elif ad["top"] <= pay["junior_up_to"]:
            add(2, "junior-level pay")
        elif pay["senior_from"] and ad["top"] >= pay["senior_from"]:
            add(-2, "senior-level pay")
    return points, why


def warnings(ad, mine):
    """Things to check yourself, including earlier applications to the same company."""
    text = ad["title"] + " " + ad["text"]
    found = [name for name, pattern in WARNINGS.items() if re.search(pattern, text, I)]
    company, title = f" {norm(ad['company'])} ", norm(ad["title"])
    months = sorted(month for month, names in mine["applied"].items() if any(norm(n) and (f" {norm(n)} " == company if n.startswith("=") else f" {norm(n)} " in company) for n in names))
    if months:
        found.insert(0, "you applied here in " + " and ".join(date.fromisoformat(m + "-01").strftime("%b %Y") for m in months))
    if "not named" in ad["company"]:
        found += ["employer not named"] + [f"maybe seen: {c}" for c, t in mine["seen"] if len(norm(t).split()) > 1 and norm(t) in title][:1]
    return found
