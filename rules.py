"""Rules, no AI: remove clear fails, and score the rest so the best are judged first. No web or database code."""
import json
import re
from datetime import date
from pathlib import Path
from statistics import median

I = re.I
MIN_PAYS = 5  # similar jobs that must state their pay before their median is used
MAX_TITLES = 8  # each is an Adzuna search for every city, and one for remote
MAX_CITIES = 4
MAX_COUNTRIES = 3  # each is up to 13 requests to Himalayas
# the filler of a site that copies ads from others, cut off, and adds made-up pay and requirements
COPIED = re.compile(r"EDAJOBS|job vacancy is located in the city|opens the latest job openings in this month", I)
COPY_SITE = "Parts of this ad look copied by EDAJOBS, so the score may be off. Paste the original if you can find it."  # when sources.ADDED didn't get all of it
GRADUATE_IT = 80000  # A$ a year: the median for new Australian IT graduates in full time work. From the survey named below
WEEKLY = {"software programmers": 2537, "ICT support technicians": 1687, "general clerks": 1438}  # A$ a week: the median for full time work, all levels of experience, May 2025. From the ABS, named below
# Official Australian figures, saved so the AI doesn't have to look them up or guess. Nothing updates them by itself: see "Update the official figures" in AGENTS.md
OFFICIAL = f"""Official Australian pay and hiring figures, saved by the app. Use them only if the question is about pay or the job market, and say which year they are from. For anything newer or not here, say you don't have it.
- New IT graduates, 2025: median full time pay A${GRADUATE_IT:,} a year, and 65.3% of those who wanted full time work had it. Business graduates: A$74,000 and 79.2%. (QILT Graduate Outcomes Survey)
- Median full time pay a week before tax, May 2025, all levels of experience: {', '.join(f'{name} A${pay:,}' for name, pay in WEEKLY.items())}, all jobs A$1,852. (ABS, from Jobs and Skills Australia)
- Employers hiring, 2025-26: 32% in the IT industry, 49% on average elsewhere. 34% of IT employers who were hiring got 20 or more applications a vacancy, 19% across all industries. Under 100 IT employers were asked. (Jobs and Skills Australia)
- Online ads for ICT professionals, October 2026: 5,743, the lowest on record. (Jobs and Skills Australia)
- Job vacancies, August 2026, and a year before: professional, scientific and technical services 29,500 (34,300), information media and telecommunications 3,000 (3,500), administrative and support services 26,100 (27,400), health care and social assistance 54,300 (55,300). All industries: 325,000, down 1.3% in a year. (ABS)"""
REMOTE_SITES = ("Himalayas", "Jobicy")  # only have remote jobs, from employers anywhere
SETTINGS = Path(__file__).with_name("settings.local.json")  # private: see settings.example.json

# --- patterns, tested in daily use ---
DROP = re.compile(r"\b(senior|snr|sr|staff|lead|chief|c[teof]o|account executive|(pre-?)?sales (specialist|executive|consultant|engineer\w*|representative)|principal|manager|head|architect|director|interns?|internship|vice president|nurses?|gps?|general practitioners?|doctor|paramedic|clinic\w*|pathologist|pharmacist|physio\w*|pilot|midwi\w+|psych\w*|therapist|interpreter|translator|solicitor|lawyer|accountant|auditor|hospitality|recruiter|teacher|tutor|coach|fifo|drivers?|couriers?|warehous\w*|store ?person|labourer|cleaner|picker|packer|forklift|chef|cook|barista|waiter|waitress|kitchen|retail (assistant|sales|associate)|child ?care|installer|mechanic|electrician|plumber|carer|disability (support|worker)|security guard|receptionist|call cent\w+|door[- ]to[- ]door|field (technician|service|engineer)|(sales|business) develop\w+|remote (area|communit\w+|site)|ai train(er|ing)|annotat\w+|transcri\w+|western au\w*|bilingual|(arabic|cantonese|chinese|french|german|hindi|italian|japanese|korean|mandarin|portuguese|spanish|thai|vietnamese)[- ]speak\w+|commission[- ]only|unpaid|volunteer|expression of interest|eoi|talent pool)\b",I)
JUNIOR = re.compile(r"\b(junior|jnr|graduate|grad|entry[- ]level|associate|trainee|cadet)\b",I)
TECH = re.compile(r"engineer|develop|software|programm|devops|\b(data|cloud|web|qa|it|ict|ai|cyber|systems?|platform|technology)\b|\btest(er|ing)?\b.{0,12}\banalyst|\btester\b|application support",I)
DEV = re.compile(r"\b(developers?|programmers?|software|coders?|full[- ]?stack|front[- ]?end|back[- ]?end|ai engineers?|vibe[- ]coding|(web|app|application) development)\b(?!.*\b(test\w*|support|sales)\b)",I)
OTHER = re.compile(r"\.net|c#|salesforce|\bsap\b|angular|\bphp\b|laravel|\bruby|servicenow|dynamics|sharepoint|\bios\b|android|\bnetwork\b|telecom|electrical|mechanical|civil",I)
SKILL = {"Python":r"\bpython\b","React":r"\breact\b","TypeScript":r"\btypescript\b","Java":r"\bjava\b","Vue":r"\bvue","Node":r"\bnode\.?js\b","Go":r"\bgolang\b","SQL":r"\b(sql|postgres\w*)\b","Docker":r"\bdocker\b","Linux":r"\blinux\b","DevOps":r"\b(devops|ci/cd)\b","LLM":r"\b(llms?|rag|genai|generative ai|ai engineer\w*|claude)\b","full stack":r"\bfull[- ]?stack (software |web )?(dev|eng)"}
# more skills and tools to look for in ads, only for the Ask panel's "skills I lack". SKILL above also decides scores, so these aren't in it
TOOLS = {"AWS":r"\b(aws|amazon web services)\b","Azure":r"\bazure\b","Google Cloud":r"\b(gcp|google cloud)\b","Kubernetes":r"\b(kubernetes|k8s)\b","Terraform":r"\bterraform\b","C# or .NET":r"c#|\.net\b","PHP":r"\bphp\b","Angular":r"\bangular\b","Git":r"\bgit(hub|lab)?\b","Power BI":r"\bpower ?bi\b","Power Platform":r"\bpower (apps|automate|platform)\b","Excel":r"\bexcel\b(?! (in|at|as)\b)","SharePoint":r"\bsharepoint\b","Microsoft 365":r"\b(microsoft|office|m) ?365\b","Active Directory":r"\bactive directory\b|\bentra\b","Salesforce":r"\bsalesforce\b","SAP":r"\bSAP\b","ServiceNow":r"\bservicenow\b","Dynamics 365":r"\bdynamics\b.{0,5}365|\bd365\b","Jira":r"\bjira\b","Xero or MYOB":r"\b(xero|myob)\b","Figma":r"\bfigma\b","ITIL":r"\bitil\b","Security clearance":r"\b(security clearance|nv1|agsva)\b","Driver licence":r"\bdriver'?s?'? licen[cs]e\b"}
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


def yearly(pay):
    """The middle of the pay an Australian ad states, as a year of full time work, or 0. Not Adzuna's own estimates, and not day or hour rates: those are mostly contracts, which pay more."""
    found = re.fullmatch(r"A\$([\d,]+)(?:-([\d,]+))?( a year| a week)?", pay or "")
    if not found:
        return 0
    low, high = (int(n.replace(",", "")) * (52 if found[3] == " a week" else 1) for n in (found[1], found[2] or found[1]))
    return (low + high) / 2 if LIKELY_PAY["year"][0] <= low <= high <= LIKELY_PAY["year"][1] else 0


def usual_pay(job, others, mine):
    """(median, how many, where): the median pay that similar saved jobs state, or None if under MIN_PAYS do. Similar: the same kind of work, and junior or not. The same city if enough there state it, or else all of Australia."""
    city = town(job["place"], mine)
    if city and where(city, mine)["country"] != "AU":
        return None
    sort = lambda j: (field(j, mine), bool(DESK.search(j["title"])) if field(j, mine) == 2 else True, bool(JUNIOR.search(j["title"])))
    if not sort(job)[1]:  # neither IT nor a desk job: too many different kinds to compare
        return None
    alike = [(j, pay) for j in others if (pay := yearly(j["pay"])) and j["id"] != job["id"] and sort(j) == sort(job)
             and not DROP.search(j["title"]) and min(years_asked(j["full_text"] or j["text"]) or [0]) < 4]
    for place, pays in ((city, [pay for j, pay in alike if city and town(j["place"], mine) == city]), ("Australia", [pay for _, pay in alike])):
        if len(pays) >= MIN_PAYS:
            return round(median(pays), -3), len(pays), place
    return None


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
    titles: job titles to search for. [] = the built-in searches, for junior developer jobs.
    first: the order they want jobs in, see wants(). places: {city: {state, country code}}. elsewhere: False if they want no other cities than those, or else their cities only come first. in_text: True once these are written in the owner's text too, see chat.wants_text(). excluded: companies. seen: [company, title]. applied: {month: companies}, where "=Name" matches only that exact name. never_mention: words kept out of messages."""
    defaults = {"can_work_in": {"AU": "Australia"}, "titles": [], "first": {}, "places": {}, "elsewhere": True, "in_text": False, "never_mention": [], "pay": {}, "excluded": [], "seen": [], "applied": {}}
    return defaults | (json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {})


WANTS_FIRST = {"order": ["work", "style", "city"], "work": ["Development", "Other IT", "Office and other"], "style": ["Remote", "Hybrid", "On-site"], "city": ["Sydney", "Melbourne"]}  # these cities come first until the owner names theirs. Jobs in others are found too, see elsewhere()
PLACES = {"Sydney": {"state": "NSW", "country": "AU"}, "Melbourne": {"state": "VIC", "country": "AU"}}


def wants(mine):
    """What the owner wants first, best first. order: which of the three lists matters most. Anything they haven't placed goes last. city: any cities, [] = none."""
    saved = mine.get("first") or {}
    lists = {name: [x for x in saved.get(name, []) if x in known] + [x for x in known if x not in saved.get(name, [])] for name, known in WANTS_FIRST.items()}
    return lists | {"city": saved.get("city", WANTS_FIRST["city"])}


def town(place, mine):
    """The city the owner wants that this place is in, or ""."""
    return next((city for city in wants(mine)["city"] if re.search(rf"\b{re.escape(city)}\b", place, I)), "")


# Other places in Australia, so their jobs are kept with their own city. Names that are also well known in other countries, like Newcastle, need a state or "Australia" beside them.
BIG_CITIES = re.compile(r"\b(Sydney|Melbourne|Brisbane|Perth|Adelaide|Canberra|Hobart|Darwin|Gold Coast|Sunshine Coast|Wollongong|Geelong|Townsville|Cairns)\b", I)
STATES = r"NSW|VIC|QLD|ACT|WA|SA|TAS|NT"
STATE_NAMES = r"New South Wales|Victoria|Queensland|Australian Capital Territory|Western Australia|South Australia|Tasmania|Northern Territory"


def elsewhere(place, mine):
    """The city of a place in the main country that isn't one of the owner's cities, like "Brisbane" for "Fortitude Valley, Brisbane QLD". "" if it's another country, not clear, or they want no other cities."""
    if not mine["elsewhere"] or place.startswith("Remote"):
        return ""
    code, land = home(mine)
    if code == "AU":
        if m := BIG_CITIES.search(place):
            return m[0].title()
        if not re.search(rf"\b({STATES})\b|(?i:\b({STATE_NAMES}|Australia)\b)", place):
            return ""
        parts = [re.sub(rf"\b({STATES})\b.*", "", part).strip(" -()") for part in place.split(",")]  # "Ballarat VIC 3350" -> "Ballarat"
    elif re.search(rf"\b{re.escape(land)}\b", place, I):
        parts = [part.strip() for part in place.split(",")]
    else:
        return ""
    return next((part[:40] for part in parts if part and part.lower() != land.lower()), "")


def city_of(place, mine):
    """The city to show for a saved job: one of the owner's, or another one. "" for remote jobs and ones that only name the country."""
    return town(place, mine) or ("" if place.startswith("Remote") or place in ("", home(mine)[1]) else place)


def home(mine):
    """(code, name) of the main country they can work in."""
    return next(iter(mine["can_work_in"].items()), ("AU", "Australia"))


def where(city, mine):
    """{state, country code} of a city. No city: the main country."""
    return (mine.get("places") or {}).get(city) or PLACES.get(city) or {"state": "", "country": home(mine)[0]}


def in_australia(place, mine):
    """Is $ in an ad from here Australian dollars?"""
    return where(town(place, mine), mine)["country"] == "AU"


def clean_cities(names):
    """City names that are safe to search for, no repeats."""
    found = {}
    for name in (" ".join(re.sub(r"[^\w.' -]", " ", n).split()) for n in names):
        if 2 <= len(name) <= 40:
            found.setdefault(name.lower(), name)
    return list(found.values())


def style(job):
    """Remote, Hybrid or On-site, or "" if the ad doesn't say."""
    title, text, place = job["title"], job.get("full_text") or job.get("text") or "", job["place"]
    if place.startswith("Remote") and place != "Remote?" or re.search(r"\bremote\b", title, I) or re.search(r"\b(fully|100%|completely) remote\b|\bremote (role|position|job|opportunity)\b", text, I):
        return "Remote"
    if place == "Remote?" or re.search(FACTS["Hybrid"], title + "\n" + text, I):  # "Remote?": found by a search for remote jobs, but the extract doesn't say so
        return "Hybrid"
    return "On-site" if re.search(FACTS["On-site"], text, I) else ""


def line(job, mine):
    """Where a job stands in what the owner wants first: a place in each list, the most important list first. Smaller is better. A local ad that doesn't say hybrid counts as on-site."""
    want, how = wants(mine), job["style"] if "style" in job else style(job)
    at = {"work": want["work"].index(WANTS_FIRST["work"][field(job, mine)]), "style": want["style"].index(how or "On-site"),
          "city": 0 if how == "Remote" else want["city"].index(city) if (city := town(job["place"], mine)) else len(want["city"])}
    return tuple(at[name] for name in want["order"])


def last_choice(job, mine):
    """True if a job is last on all three lists, so it isn't worth showing as a maybe."""
    want = wants(mine)
    last = {name: len(names) - 1 if len(names) > 1 else len(names) for name, names in want.items()}  # their only city isn't a last choice
    return all(n >= last[name] for n, name in zip(line(job, mine), want["order"]))


def blocked(company, names):
    """True if a word in the company's name starts with one of these."""
    return any(re.search(rf"\b{re.escape(x)}", company, I) for x in names)


def save(**changes):
    """Change some settings. The others stay as they are."""
    saved = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    SETTINGS.write_text(json.dumps(saved | changes, indent=1, ensure_ascii=False) + "\n")


def clean_titles(titles, most=MAX_TITLES):
    """Job titles that are safe to search for: plain words, no repeats."""
    words = (" ".join(re.sub(r"[^\w+#./& -]", " ", t).split()) for t in titles)
    return list({t.lower(): t for t in words if 2 <= len(t) <= 40}.values())[:most]


def searched_for(ad, mine, word=""):
    """True if the ad's title has every word of one of the owner's titles (one that has this word, if given)."""
    has = set(norm(ad["title"]).split())
    return any(norm(t) and has >= set(norm(t).split()) and word in t.lower() for t in mine["titles"] or [])


def kind(ad):
    """tech, desk or remote (any field), or "" if it's a local job that isn't a desk job."""
    tech = TECH.search(ad["title"]) and "data entry" not in ad["title"].lower()
    return "tech" if tech else "remote" if ad["remote"] else "desk" if DESK.search(ad["title"]) else ""


def official_pay(job, mine):
    """What the official figures say about a job's occupation, in a sentence, or None if they have nothing for it. For when too few saved jobs state their pay."""
    title = job["title"]
    if not in_australia(job["place"], mine):
        return None
    if JUNIOR.search(title) and TECH.search(title):
        return f"New IT graduates in Australia earned a median of A${GRADUATE_IT:,} a year in 2025 (QILT Graduate Outcomes Survey)."
    name = ("software programmers" if DEV.search(title) else "ICT support technicians" if re.search(r"\b(it|ict|desktop|technical|application)\b.{0,20}\bsupport\b|\b(help|service) ?desk\b", title, I)
            else "general clerks" if not TECH.search(title) and re.search(r"\b(administrat(or|ion|ive)|admin|clerk|data entry|office (assistant|support))\b", title, I) else None)
    return name and f"{name[0].upper()}{name[1:]} in Australia earned a median of about A${round(WEEKLY[name] * 52, -3):,} a year in May 2025, across all levels of experience (ABS)."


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
    if ad["source"] in REMOTE_SITES and len(ad["text"]) > 400 and len(common) < .05 * len(ad["text"].split()):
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
        add(-2 if ad["source"] in REMOTE_SITES else -3, "not tech")
    if skills := [name for name, pattern in SKILL.items() if re.search(pattern, text, I)]:
        add(min(3, len(skills)), "/".join(skills[:5]))
    if ad["remote"]:
        add(2, "remote")
    else:
        if city := town(ad["place"], mine):
            add(2 if city == wants(mine)["city"][0] else 1, city)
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


def whole(parts, total):
    """{name: points} -> [{"name", "points"}], in whole points that add up to total, the most helpful first. Those that come to nothing are left out."""
    points = {name: int(n // 1) for name, n in parts.items()}
    for name in sorted(parts, key=lambda name: points[name] - parts[name])[:max(0, total - sum(points.values()))]:  # the ones that lost the most by rounding down
        points[name] += 1
    if points and (left := total - sum(points.values())):
        points[max(points, key=lambda name: abs(points[name]))] += left
    return [{"name": name, "points": n} for name, n in sorted(points.items(), key=lambda p: -p[1]) if n]


def rough(job, mine, resume):
    """A guess for a job with only its title or part of its ad: {"rank", "verdict", "why"}. From fixed checks, without AI. What the ad doesn't say counts for nothing, and only something it does say makes a job a skip.
    job needs "text": what is known of the ad. resume: its text, which stays here."""
    title, text = job["title"], job["title"] + "\n" + job["text"]
    want, how, city, said = wants(mine), style(job), town(job["place"], mine), " ".join(job["why"] or [])
    # parts: points for and against. The kind of work and the years asked count most. The weights are choices.
    # when added, compared with 39 jobs that also had a real match, it put a better job above a poor one about 3 times in 4: good for sorting, not for rejecting
    fits, against, parts = [], [], {}
    group = field(job, mine)
    choice = want["work"].index(WANTS_FIRST["work"][group])  # as in line()
    parts["Kind of work"] = 12 if searched_for(job, mine) else (8, -4, -16)[choice]
    if JUNIOR.search(title):
        parts["Junior level"] = 8
    if searched_for(job, mine) or JUNIOR.search(title) and group < 2:
        fits.append("title")
    elif choice == 0:
        fits.append("kind of work")
    else:
        against.append(f"The kind of work is your {('', 'second', 'last')[choice]} choice.")
    if OTHER.search(title) and not searched_for(job, mine):
        parts["Specialty"] = -12
        against.append("The title names a different specialty.")
    if how == "Remote":
        fits.append("remote work")
    elif city:
        parts["City"] = 5 if city == want["city"][0] else 2
        fits.append("city")
    if job["place"] == "Remote: anywhere":
        parts["Competition"] = -8
        against.append("People anywhere can apply.")
    if how:
        parts[how] = (4, 1, -5)[want["style"].index(how)]
    asked = [name for name, pattern in SKILL.items() if re.search(pattern, text, I)] if resume else []
    have = [name for name in asked if re.search(SKILL[name], resume, I)]
    lacks = [name for name in asked if name not in have]
    parts |= {"Skills you have": 4 * min(3, len(have)), "Skills you lack": -4 * min(3, len(lacks))}
    if lacks:
        against.append(f"Mentions {' and '.join(lacks[:2])}, not on your resume.")
    years = min(years_asked(text) or [int(y) for y in YEARS.findall(text) if 0 < int(y) <= 10] or [0])
    if years:
        parts["Years of experience"] = -15 if years >= 3 else -3
        against.insert(0, f"Asks for {years}+ year{'s' * (years > 1)}.")
    elif WANTS.search(job["text"]):
        parts["Years of experience"] = -12
        against.insert(0, "Wants someone experienced.")
    for reason, points, words in (("junior-level pay", 5, ""), ("low pay", -8, "The pay is below what you want."), ("senior-level pay", -10, "The pay looks like a senior job.")):
        if reason in said:
            parts["Pay"] = parts.get("Pay", 0) + points
            against += [words] if words else []
    last = last_choice(job | {"style": how or "?"}, mine) if how else False  # only if the ad says how the work is done
    if last:
        against.insert(0, "The work, place and city all come last in your job preferences.")
    skip = years >= 4 or last
    parts = {name: .9 * n for name, n in parts.items()}
    percent = round(48 + sum(parts.values()))  # starts in the middle, as so little is known
    # a guess never looks as sure as a real match, and a red one never looks good
    percent, before = max(15, min(percent, 40 if skip else 80)), percent
    if percent != before:
        parts["Ruled out by the ad" if skip else "Limit for a rough guess"] = percent - before
    good = (" and ".join([", ".join(fits[:-1]), fits[-1]] if len(fits) > 1 else fits) + (" fit." if len(fits) > 1 else " fits.")).capitalize() if fits else ""
    if have:
        good += f" {' and '.join(have[:2])} {'are' if len(have) > 1 else 'is'} on your resume."
    why = " ".join(filter(None, [good.strip(), *against[:2]])) or "Nothing in it clearly fits or rules it out."
    return {"rank": percent, "verdict": "skip" if skip else "apply" if percent >= 65 else "maybe", "why": why, "start": 48, "parts": whole(parts, percent - 48)}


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
