"""Job sources: Adzuna, Himalayas, Jobicy and company job boards. Each adds ads to a list as it goes, so a stop keeps what it got.
Rate limits come first: one request at a time, a pause after each, and a source is left alone once it says to slow down."""
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

import rules
from rules import DROP, TECH, norm

MAX_ADZUNA_CALLS = 70
ADZUNA_IN = "AT AU BE BR CA CH DE ES FR GB IN IT MX NL NZ PL SG US ZA".split()  # the countries it covers
SITE_DAYS = 60  # how old a tech job on an employer's own site may be. They take filled jobs down, so it's most likely still open
AUD = dict(AUD=1, USD=1.5, EUR=1.7, GBP=2, SGD=1.15, CAD=1.1, NZD=.9, PHP=.026, INR=.017)  # rough, only for clear fails
PER_YEAR = dict(hourly=1900, daily=230, weekly=50, monthly=12, annual=1, yearly=1)
BOARDS = dict(
    greenhouse="akunacapital:Akuna Capital,anaplan:Anaplan,anthropic:Anthropic,appian:Appian,block:Block,bugcrowd:Bugcrowd,buildkite:Buildkite,cloudflare:Cloudflare,cultureamp:Culture Amp,databricks:Databricks,datadog:Datadog,dragos:Dragos,ebury:Ebury,firmus:Firmus,flexport:Flexport,gitlab:GitLab,imc:IMC,intercom:Intercom,jamf:Jamf,mongodb:MongoDB,nearmap:Nearmap,nintex:Nintex,octopusdeploy:Octopus Deploy,okta:Okta,prospa:Prospa,quantium:Quantium,stripe:Stripe,vercel:Vercel,zipcolimited:Zip,eucalyptus:Eucalyptus,elastic:Elastic,twilio:Twilio,braze:Braze,hubspotjobs:HubSpot,easygo:Easygo,vivcourt:Vivcourt",
    lever="deputy:Deputy,kogan:Kogan,mable:Mable,megaport:Megaport,objective:Objective,recordpoint:RecordPoint,palantir:Palantir",
    ashby="lorikeet:Lorikeet,relevanceai:Relevance AI,sitemate:Sitemate,airwallex:Airwallex,supabase:Supabase,linear:Linear,elevenlabs:ElevenLabs,harvey:Harvey,notion:Notion,vanta:Vanta,airtasker:Airtasker,openai:OpenAI,xero:Xero,cuttable:Cuttable,halter:Halter",
    smartrecruiters="Canva:Canva,Experian:Experian,Versent:Versent,BoschGroup:Bosch")  # its feed is asked for Australian jobs only


class SlowDown(Exception):
    """The site told us to stop or slow down: leave it alone until tomorrow."""


class Failed(Exception):
    """One request didn't work. The rest may."""


class Net:
    """Makes the requests. wait(seconds) is the runner's, so Stop works during a pause."""

    def __init__(self, wait):
        self.wait, self.calls = wait, 0
        self.progress = lambda part: None  # told how far the current source is, 0 to 1

    def get(self, url, pause):
        for last in (False, True):
            self.calls += 1
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "job-search/1.0", "Accept": "application/json"})
                with urllib.request.urlopen(request, timeout=30) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:  # never show the address: Adzuna's holds the key
                why = f"error {e.code}"
                if e.code in (401, 403) or (e.code == 429 and last):
                    raise SlowDown({401: "refused the key", 403: "blocked us"}.get(e.code, "said to slow down")) from None
                if e.code in (400, 404):
                    raise Failed(why) from None
                retry = 62 if e.code == 429 else 8
            except (OSError, ValueError):
                why, retry = "no usable answer", 8
            finally:
                self.wait(pause)
            if not last:
                self.wait(retry)
        raise Failed(why)


def plain(text):
    """HTML -> text."""
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", text or ""))
    return re.sub(r"\s*\n\s*", "\n", html.unescape(text)).strip()


def day(unix):
    return str(datetime.fromtimestamp(unix, timezone.utc).date())


def adzuna_searches(titles=(), cities=("Sydney", "Melbourne"), everywhere=False):
    """(field, words, city, extra setting) for each search. titles, cities: the owner's. everywhere: search each title in the whole country too. Without any, these are for a junior developer."""
    it, title = ("category", "it-jobs"), "title_only"
    if titles:
        return [(title, t, city, None if city else ("what", "remote")) for t in titles for city in (*cities, "")] + [(title, t, "", None) for t in titles if everywhere]  # last, so the limit on requests cuts these first
    q = [(title, t, "", it) for t in ("junior", "associate", "python", "devops")]
    q += [("what_phrase", "entry level", "", it), (title, "software engineer", "", ("what", "remote")),
          (title, "developer", "", ("what", "remote")), (title, "remote", "", None)]
    for city in cities:
        q += [(title, t, city, it) for t in ("software engineer", "developer", "full stack", "AI engineer")]
        q += [("what", "graduate software", city, None), (title, "software developer", city, ("contract", "1"))]
    q += [(title, t, "", it) for t in ("cloud", "integration", "automation", "analyst programmer", "test", "implementation", "application support")]
    for city in cities:
        q += [(title, "administrator", city, ("category", "admin-jobs"))]
        q += [(title, t, city, None) for t in ("data entry", "document control", "business support")]
    return q


def adzuna(net, days, out, log, mine=None):
    """Extracts only, so these are never fully checked. Returns True if every search worked."""
    mine = mine or rules.settings()
    country = lambda city: rules.where(city, mine)["country"]
    cities = [c for c in rules.wants(mine)["city"] if country(c) in ADZUNA_IN]
    searches, failed, first = [s for s in adzuna_searches(mine["titles"], cities, mine["elsewhere"]) if country(s[2]) in ADZUNA_IN], 0, net.calls
    if not searches:
        log("Skipping Adzuna: it doesn't cover your country")
        return True
    pages = (1, 2) if len(searches) * 2 <= MAX_ADZUNA_CALLS else (1,)  # with many cities, one page each, so every title gets its turn
    for n, (field, words, city, extra) in enumerate(searches):
        net.progress(n / len(searches))
        for page in pages:
            if net.calls - first >= MAX_ADZUNA_CALLS:
                log(f"Adzuna: stopped at {MAX_ADZUNA_CALLS} requests, the limit for one run", "warn")
                return False
            params = {"app_id": os.environ.get("ADZUNA_APP_ID"), "app_key": os.environ.get("ADZUNA_APP_KEY"), field: words,
                      "max_days_old": days, "results_per_page": 50, "sort_by": "date"}
            if extra:
                params[extra[0]] = extra[1]
            if city:
                params["where"] = city
            try:
                found = net.get(f"https://api.adzuna.com/v1/api/jobs/{country(city).lower()}/search/{page}?" + urllib.parse.urlencode(params), 2.5)
            except Failed as e:
                failed += 1
                log(f"Adzuna search '{words}' {city}: {e}", "warn")
                break
            asked_remote = words == "remote" or bool(extra and extra[1] == "remote")
            out += [ad for r in found.get("results", []) if (ad := adzuna_ad(r, city, asked_remote, mine))]
            if found.get("count", 0) <= 50 or words == "remote":
                break
    log(f"Adzuna: {len(searches) - failed} of {len(searches)} searches worked, {net.calls - first} requests")
    return not failed


def try_adzuna(app_id, key):
    """Whether these keys work: one request, the smallest there is, with no second try. -> ("ok", "refused" or "untested", what to tell the owner)"""
    query = urllib.parse.urlencode({"app_id": app_id, "app_key": key, "results_per_page": 1})
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.adzuna.com/v1/api/jobs/au/search/1?{query}", headers={"User-Agent": "job-search/1.0", "Accept": "application/json"}), timeout=15) as r:
            return ("ok", "Working") if "count" in json.load(r) else ("untested", "Adzuna sent a strange answer. Try again later")
    except urllib.error.HTTPError as e:  # never show the address: it holds the key
        if e.code == 401:
            return "refused", "Wrong app ID or key. Copy both from your Adzuna account again"
        return "untested", "Too many requests to Adzuna. Try again tomorrow" if e.code == 429 else "Adzuna has a problem right now. Try again later"
    except (OSError, ValueError, TypeError):
        return "untested", "Can't reach Adzuna. Check your internet"


def adzuna_ad(r, city, asked_remote, mine=None):
    mine = mine or rules.settings()
    area, text = r["location"].get("area", []), plain(r["description"])  # area: country, state, city...
    remote = bool(re.search(r"\bremote\b|work from home", r["title"] + " " + text, re.I))
    town = city or rules.town(" ".join(area), mine)
    other = re.sub(r" Region$", "", area[min(2, len(area) - 1)]) if mine["elsewhere"] and len(area) > 1 else ""  # "Brisbane Region", or the state if that's all it says
    if not (town or other or remote or asked_remote or len(area) == 1):
        return None
    guess, low, high = str(r.get("salary_is_predicted")) == "1", r.get("salary_min"), r.get("salary_max")
    if 500 < (high or low or 0) < 20000 or rules.where(town, mine)["country"] != "AU":  # a monthly or misread figure, or not in A$: misleading as yearly pay
        low = high = None
    return dict(source="Adzuna", title=plain(r["title"]), company=r["company"].get("display_name") or "(not named)",
                place=town or ("Remote" if remote else "Remote?" if asked_remote else other or area[0]), remote=remote, posted=r["created"][:10],
                pay=f"A${low or high:,.0f}-{high or low:,.0f}" + (" estimate" if guess else "") if low or high else "",
                top=0 if guess or (high or 0) < 20000 else high, text=text, url=re.sub(r"[?&]utm_[^&]*", "", r["redirect_url"]))


def himalayas(net, days, out, log, countries):
    """Remote jobs open to each country in {code: name}, the main one first."""
    worked, done = True, set()
    for code, land in countries.items():
        pages = 8 if done else 13
        oldest, empty, page = time.time() - days * 86400, 0, 0
        for page in range(1, pages + 1):
            query = {"country": code, "seniority": "Entry-level", "page": page, "sort": "recent"}
            try:
                found = net.get("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode(query), 1)
            except Failed as e:
                log(f"Himalayas {land}, page {page}: {e}", "warn")
                worked = False
                break
            recent = [r for r in found.get("jobs", []) if r["pubDate"] >= oldest and land in (r.get("locationRestrictions") or [land])]
            # an earlier country's search already has the ones open to it or to anywhere
            out += [himalayas_ad(r) for r in recent if not done or (r.get("locationRestrictions") and not done & set(r["locationRestrictions"]))]
            empty = 0 if recent else empty + 1
            if empty == 2:
                break
        done.add(land)
        log(f"Himalayas {land}: {page} page(s) read")
    return worked


def himalayas_ad(r):
    return remote_ad("Himalayas", r["title"], r["companyName"], r.get("locationRestrictions") or [], day(r["pubDate"]), r["guid"], r.get("description"),
                     r.get("minSalary"), r.get("maxSalary"), r.get("currency"), r.get("salaryPeriod") or "")


def remote_ad(source, title, company, lands, posted, url, text, low, high, currency, period):
    """An ad from a site that only has remote jobs. lands: where it's open to, [] = anywhere."""
    where = "anywhere" if not lands else f"{lands[0]} only" if len(lands) == 1 else f"{len(lands)} countries"
    return dict(source=source, title=title, company=company, place=f"Remote: {where}", remote=True, posted=posted,
                pay=f"{currency} {low or high:,}-{high or low:,} {period}".strip() if low or high else "",
                top=(high or low or 0) * AUD.get(currency, 0) * PER_YEAR.get(period.lower(), 0), text=plain(text), url=url)


def jobicy(net, days, out, log, countries):
    """Remote jobs open to each country in {code: name}, or to anywhere: one request each. Always the full ad."""
    oldest, worked, seen, first = str(datetime.fromtimestamp(time.time() - days * 86400, timezone.utc)), True, set(), len(out)
    for land in (*countries.values(), "Anywhere"):
        try:
            found = net.get("https://jobicy.com/api/jobs?" + urllib.parse.urlencode({"geo": land.lower().replace(" ", "-"), "count": 100}), 2)
        except Failed as e:
            log(f"Jobicy {land}: {e}", "warn")
            worked = False
            continue
        for r in found.get("jobs", []):
            if r["id"] not in seen and r["pubDate"][:10] >= oldest[:10] and not re.search("senior|director", r.get("jobLevel") or "", re.I):
                out.append(jobicy_ad(r))
            seen.add(r["id"])
    log(f"Jobicy: {len(seen)} jobs read, {len(out) - first} recent and not senior")
    return worked


def jobicy_ad(r):
    lands = [] if r["jobGeo"] == "Anywhere" else [land.strip() for land in r["jobGeo"].split(",")]
    pay = [int(float(r.get(k) or 0)) for k in ("salaryMin", "salaryMax")]
    return remote_ad("Jobicy", plain(r["jobTitle"]), plain(r["companyName"]), lands, r["pubDate"][:10], r["url"], r["jobDescription"], *pay, r.get("salaryCurrency"), r.get("salaryPeriod") or "")


BOARD_URL = dict(greenhouse="https://boards-api.greenhouse.io/v1/boards/{}/jobs", lever="https://api.lever.co/v0/postings/{}?mode=json",
                 ashby="https://api.ashbyhq.com/posting-api/job-board/{}",
                 smartrecruiters="https://api.smartrecruiters.com/v1/companies/{}/postings?country=au&limit=100")


def boards(net, days, out, log, listed, countries, cities=("Sydney", "Melbourne"), mine=None):
    """Employers' own job lists, always the full ad. Every open job in these cities or the main country is added, and remote ones open to {code: name}, with old=True
    if it was posted too long ago. listed: filled with company -> addresses of all its open jobs, to spot closed ones."""
    now, total, mine = time.time(), 0, mine or rules.settings()
    elsewhere = "|".join(re.escape(land.split()[-1]) for land in countries.values()) or "$^"  # none set: matches nothing
    home = next(iter(countries.values()), "Australia")
    here = "|".join(re.escape(name) for name in (*cities, home))
    if mine["elsewhere"] and home == "Australia":
        here += "|" + rules.BIG_CITIES.pattern
    for site, names in BOARDS.items():
        for name in names.split(","):
            slug, company = name.split(":")
            net.progress(total / sum(len(n.split(",")) for n in BOARDS.values()))
            total += 1
            try:
                found = net.get(BOARD_URL[site].format(slug), .5)
                ads = [board_ad(site, slug, company, r, cities, home) for r in (found if site == "lever" else found["content" if site == "smartrecruiters" else "jobs"])]
            except (Failed, KeyError, TypeError) as e:
                log(f"{company}'s job board: {e if isinstance(e, Failed) else 'unexpected answer'}", "warn")
                continue
            except SlowDown as e:
                log(f"{site.capitalize()} {e}. Skipping its other companies today", "error")
                break
            listed[company] = {ad["url"] for ad, _, _ in ads}
            for ad, where, when in ads:
                anywhere = r"|^(\W*remote)+\W*$" if site == "ashby" else ""
                near = re.search(here + r"|\banz\b|apac|asia.pacific|worldwide|global|anywhere" + anywhere, where, re.I)
                if not DROP.search(ad["title"]) and (near or ad["remote"] and re.search(elsewhere, where, re.I)):
                    if ad["place"] == home:  # none of the owner's cities, but it may name another one
                        ad["place"] = next((city for part in where.split(" / ") if re.search(here, part, re.I) and (city := rules.elsewhere(part, mine))), home)
                    tech = TECH.search(ad["title"])
                    out.append(ad | {"old": when < now - (SITE_DAYS if tech else days) * 86400 or not (ad["remote"] or tech)})
    log(f"Company sites: {len(listed)} of {total} read")
    return len(listed) == total


def board_ad(site, slug, company, r, cities, home):
    """-> (ad, where text, unix time posted)"""
    text = more = ""
    if site == "lever":
        c = r["categories"]
        title, url, when = r["text"], r["hostedUrl"], r["createdAt"] / 1000
        where = " / ".join(c.get("allLocations") or [c.get("location") or ""]) + " " + (r.get("workplaceType") or "")
        text = "\n".join([plain(r.get("descriptionPlain")), *(x["text"] + "\n" + plain(x["content"]) for x in r.get("lists", [])), plain(r.get("additionalPlain"))])
    elif site == "ashby":
        title, url, when = r["title"], r["jobUrl"], datetime.fromisoformat(r["publishedAt"]).timestamp()
        where = " / ".join([r.get("location") or "", *(x.get("location") or "" for x in r.get("secondaryLocations") or [])])
        if (r.get("workplaceType") or "Remote") == "Remote" and r.get("isRemote"):  # isRemote is true for hybrid jobs too
            where += " remote"
        if r.get("isListed") is False:
            where = ""  # hidden by the employer: never shown
        text = r.get("descriptionPlain") or plain(r.get("descriptionHtml"))
    elif site == "smartrecruiters":
        at = r["location"]
        title, url, when = r["name"], f"https://jobs.smartrecruiters.com/{slug}/{r['id']}", datetime.fromisoformat(r["releasedDate"]).timestamp()
        where = (at.get("fullLocation") or at.get("city") or "") + (" remote" if at.get("remote") and not at.get("hybrid") else "")
        more = r["ref"]  # no text in its list either
    else:
        title, url, where = r["title"], r["absolute_url"], r["location"]["name"]
        when = datetime.fromisoformat(r.get("first_published") or r["updated_at"]).timestamp()
        more = BOARD_URL[site].format(slug) + f"/{r['id']}"  # its list has no text: fetched only for new ads that pass the title rules
    remote = bool(re.search("remote|worldwide|global|anywhere", where, re.I))
    place = "Remote: " + (re.sub("remote", "", where, flags=re.I).strip(" /-,()") or "place not stated")[:40] if remote else next((c for c in cities if c.lower() in where.lower()), home)
    return dict(source="Company site", title=title.strip(), company=company, place=place, remote=remote, posted=day(when), pay="", top=0,
                text=text, url=url, more=more), where, when


def fill(net, ad):
    """Fetch the text of a Greenhouse or SmartRecruiters ad."""
    found = net.get(ad["more"], .5)
    if "jobAd" in found:
        parts = found["jobAd"]["sections"]
        ad["text"] = "\n".join(f"{p.get('title', '')}\n{plain(p['text'])}" for name in ("jobDescription", "qualifications", "additionalInformation", "companyDescription") if (p := parts.get(name) or {}).get("text"))
    else:
        ad["text"] = plain(html.unescape(found["content"]))


def on_company_site(ad, site_ads):
    """The same job on the employer's own site, or None. It has the full ad, so it's used instead (with the stated pay kept)."""
    for own in site_ads:
        if norm(own["title"]) == norm(ad["title"]) and re.search(rf"\b{re.escape(norm(own['company']))}\b", norm(ad["company"])):
            return own | {"pay": own["pay"] or ad["pay"], "top": own["top"] or ad["top"]}
    return None


# A whole job page the owner copied. Only the ad is kept, by fixed rules: no AI, and nothing is fetched.
BLOCKS = set("address article br dd div dl dt h1 h2 h3 h4 h5 h6 header hr li main ol p section table td th tr ul".split())
NOT_THE_AD = set("aside button dialog footer iframe nav noscript script select style svg template".split())
VOID = set("area base br col embed hr img input link meta source track wbr".split())
MENU = re.compile(
    r"skip to .{0,30}|menu|search|home|jobs|profile|community|career advice|explore companies|employer site|for employers|post a job|notifications|messaging|my network"
    r"|sign (in|up|out)|log ?(in|out)|register|join now|(un)?save[d]?( this)?( job)?|share( this)?( job)?|(quick |easy )?apply( now| here)?|show (more|less)|see (more|less)|read more|view all jobs"
    r"|back( to .{0,30})?|close|next|previous|print|copy link|follow|dismiss|promoted( by .{0,30})?|opens? in (a )?new (tab|window)|(accept|reject|manage)( all)?( cookies)?"
    r"|(cookie|privacy)( policy| settings| preferences)?|terms( of use| (and|&) conditions)?|.{0,40} logo|©.*", re.I)
END = re.compile(
    r"(similar|related|recommended|suggested|featured|latest|more|other) jobs( .{0,60})?|jobs (you (might|may) .{0,30}|similar to .{0,60})|you (might|may) also .{0,30}|people also .{0,30}"
    r"|report (this )?(job|ad|listing)( (ad|advert|listing))?|be careful|what can i earn as .{0,60}|company profile|(get|set|create)( an?)? (job alerts?|alerts? for similar)\b.{0,60}|get notified about .{0,60} jobs.{0,30}"
    r"|referrals increase .{0,60}|looking for talent\??|only candidates can apply for this job\.?|get your free.{0,30}resume review\.?|set alert for similar jobs", re.I)
SITE = re.compile(  # a job site's own lines, in or around an ad
    r"overview|application|(jobs )?powered by|apply (for|to) this (job|role|position)|.{0,40} home page|privacy policy.{0,60}|\d+ days?\+?|reference(:| number).{0,40}|job number.{0,20}"
    r"|a complete application in a minute|tailored resume and cover letter.{0,30}|hear back with good news|or drag and drop your file here\.?|rated .{0,20}based on [\d,]+ reviews"
    r"|(over )?[\d,]+\+? (applicants|people clicked apply)|(actively )?reviewing applicants|see how you compare.{0,80}|(re)?try premium.{0,60}|meet the hiring team|am i a good fit.{0,30}|tailor my resume.{0,30}"
    r"|profile insights|how you match|here.s how the .{0,40} align with your .{0,40}|application volume.{0,20}", re.I)
LABEL = re.compile(r"(Posted|Salary|Location|Job type|Work type|Contract type|Discipline|Category|Classification|Reference)(?=[A-Z$\d])")  # stuck to its value: "LocationSydney"
FORM = re.compile(r"first name|resume|cover letter|\* ?(indicates|required)", re.I)


class Page(HTMLParser):
    """Reads a page's visible text, without menus, buttons, side columns and hidden parts."""

    def __init__(self):
        super().__init__()
        self.out, self.data, self.h1, self.skip, self.depth, self.tag = [], [], "", "", 0, ""

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if self.skip:
            self.depth += tag == self.skip
        elif tag not in VOID and (tag in NOT_THE_AD or "hidden" in a or a.get("role") in ("navigation", "dialog") or re.search(r"display:\s*none", a.get("style", ""))):
            self.skip, self.depth = tag, 1
            if a.get("type") == "application/ld+json":
                self.data.append("")
        self.tag = tag + a.get("type", "")
        if not self.skip and tag in BLOCKS:
            self.out.append("\n")
        if not self.skip and tag == "h1" and not self.h1:
            self.h1 = " "  # filled by the text that follows

    def handle_endtag(self, tag):
        self.depth -= tag == self.skip
        if self.skip and not self.depth:
            self.skip = ""
        elif not self.skip and tag in BLOCKS:
            self.out.append("\n")
        if tag == "h1":
            self.h1 = self.h1.strip()

    def handle_data(self, text):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", text))
            if self.h1[:1] == " ":
                self.h1 += text
        elif self.tag == "scriptapplication/ld+json" and self.data:
            self.data[-1] += text


def posting(scripts):
    """The ad from the facts many job sites put in the page's code for search engines, or "". Only there if the page's source was copied, or the bookmarklet was used."""
    def jobs(x):
        return [j for y in x for j in jobs(y)] if isinstance(x, list) else [] if not isinstance(x, dict) else [x] if x.get("@type") == "JobPosting" else jobs(x.get("@graph", []))
    for script in scripts:
        try:
            for job in jobs(json.loads(script)):
                where = [p.get("address") for p in (job.get("jobLocation") if isinstance(job.get("jobLocation"), list) else [job.get("jobLocation")]) if isinstance(p, dict)]
                pay = (job.get("baseSalary") or {}).get("value") or {}
                text = plain(html.unescape(job.get("description") or "").replace("\\n", "\n"))  # some sites leave the code for a new line in it
                if len(text) >= 300:
                    return "\n".join(line for line in (plain(job.get("title")), (job.get("hiringOrganization") or {}).get("name", ""),
                        ", ".join(str(a.get(k)) for a in where if isinstance(a, dict) for k in ("addressLocality", "addressRegion") if a.get(k)),
                        f"${pay['minValue']} - ${pay['maxValue']} per {pay.get('unitText', 'year').lower()}" if isinstance(pay, dict) and pay.get("minValue") and pay.get("maxValue") else "", text) if line)
        except (ValueError, TypeError, AttributeError):
            pass
    return ""


def _only_ad(lines):
    """The ad's lines without the site's own, and without parts it shows twice."""
    if len(lines) > 1 and len(lines[1]) > 8 and re.match(re.escape(lines[1]) + r"\s*[|–—-]", lines[0], re.I):
        lines = lines[1:]  # the browser tab's title: the job's title, then the site
    out = []
    for line in lines:
        line = LABEL.sub(r"\1: ", line, count=1)
        if not SITE.fullmatch(line) and not (len(line) >= 80 and line in out):
            out.append(line)
    while len(out) > 1 and re.fullmatch(r"(full )?(job|role) (description|summary|details)", out[-1], re.I):
        out.pop()  # a heading with nothing left under it
    return out


# what EDAJOBS adds to the ads it copies: a sentence about the job before the ad, one about the company after it, and its own pay and degree at the end
ADDED = re.compile(r"^[ \t]*Job information .*job vacancy is located in the city.*\n?|^.*opens the latest job openings in this month.*\n?|^[ \t]*More Information[ \t]*\n\s*Salary\b.*/ month[ \t]*(\n\s*Degree ?:.*)?\n?", re.I | re.M)


def _prose(lines):
    """How much real writing there is: menus and lists of jobs are short lines."""
    return sum(len(line) for line in lines if len(line) >= 60)


def clean_ad(text, title="", page=""):
    """A whole job page -> only its ad, from the job's title to where the site's own parts start. title: the job's, if known. page: the same copy as HTML, if there is one.
    If it can't tell where the ad is, only the menu words are taken out."""
    if not page and re.match(r"\s*<(!doctype|html|head|body|main|div|section|article)\b", text, re.I):  # the page's source was copied
        page, text = text, ""
    tidy = lambda t: [line for raw in t.splitlines() if (line := " ".join(raw.split())) and not MENU.fullmatch(line)]
    lines, known = tidy(text), title
    if page:
        reader = Page()
        reader.feed(page)
        reader.close()
        if ad := posting(reader.data):
            if not text or set(norm(ad.split("\n")[0]).split()) <= set(norm(text).split()):
                return ad  # if its title isn't on the page, it's left over from the job that was open before
        title = title or " ".join(reader.h1.split())
        read = tidy("".join(reader.out))
        if _prose(read) >= .5 * _prose(lines):  # if not, the page is built in a way that hides the ad from us
            lines = read
    lines = [line for n, line in enumerate(lines) if not n or line != lines[n - 1]]

    def end(start):
        for n in range(start + 1, len(lines)):
            form = re.fullmatch(r"apply (for|to) this (job|role|position)", lines[n], re.I) and any(map(FORM.search, lines[n + 1:n + 8]))
            if (form or END.fullmatch(lines[n])) and _prose(lines[start:n]) >= 300:
                return n
        return len(lines)

    words = set(norm(title).split())
    alike = lambda line: len(line) <= 150 and (own := set(norm(line).split())) and len(own & words) >= .6 * len(own | words)
    starts = [n for n, line in enumerate(lines) if words and alike(line) and _prose(lines[n:end(n)]) >= 300]
    start = starts[0] if starts else 0
    for n in starts[1:]:  # the title comes up again: skip what's between if it's a list of jobs or a header, but not if it's part of the ad
        between = lines[start:n]
        if _prose(between) < 100 or sum(bool(re.search(r"\bago\b", line)) for line in between) >= 3:
            start = n
    before = lines[max(0, start - 2):start] if starts and not known else []  # some sites put the company above the title
    ad = [*lines[start:start + 1], *before, *lines[start + 1:end(start)]]
    return ADDED.sub("", "\n".join(_only_ad(ad) if _prose(ad) >= 300 else lines)).strip()
