"""Job sources: Adzuna, Himalayas and company job boards. Each adds ads to a list as it goes, so a stop keeps what it got.
Rate limits come first: one request at a time, a pause after each, and a source is left alone once it says to slow down."""
import email
import email.policy
import html
import imaplib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from rules import DROP, TECH, norm, stated_pay

MAX_ADZUNA_CALLS = 70
SEEK_ALERTS = "jobmail@s.seek.com.au"
AUD = dict(AUD=1, USD=1.5, EUR=1.7, GBP=2, SGD=1.15, CAD=1.1, NZD=.9, PHP=.026, INR=.017)  # rough, only for clear fails
PER_YEAR = dict(hourly=1900, daily=230, weekly=50, monthly=12, annual=1)
BOARDS = dict(
    greenhouse="akunacapital:Akuna Capital,anaplan:Anaplan,anthropic:Anthropic,appian:Appian,block:Block,buildkite:Buildkite,cloudflare:Cloudflare,cultureamp:Culture Amp,databricks:Databricks,datadog:Datadog,dragos:Dragos,ebury:Ebury,firmus:Firmus,flexport:Flexport,gitlab:GitLab,imc:IMC,intercom:Intercom,mongodb:MongoDB,nearmap:Nearmap,nintex:Nintex,octopusdeploy:Octopus Deploy,okta:Okta,prospa:Prospa,quantium:Quantium,stripe:Stripe,zipcolimited:Zip",
    lever="deputy:Deputy,kogan:Kogan,mable:Mable,megaport:Megaport,objective:Objective,recordpoint:RecordPoint",
    ashby="lorikeet:Lorikeet,relevanceai:Relevance AI,sitemate:Sitemate,airwallex:Airwallex,supabase:Supabase,linear:Linear,elevenlabs:ElevenLabs,notion:Notion,vanta:Vanta")


class SlowDown(Exception):
    """The site told us to stop or slow down: leave it alone until tomorrow."""


class Failed(Exception):
    """One request didn't work. The rest may."""


class Net:
    """Makes the requests. wait(seconds) is the runner's, so Stop works during a pause."""

    def __init__(self, wait):
        self.wait, self.calls = wait, 0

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


def adzuna_searches():
    """(field, words, city, extra setting) for each search."""
    it, title = ("category", "it-jobs"), "title_only"
    q = [(title, t, "", it) for t in ("junior", "associate", "python", "devops")]
    q += [("what_phrase", "entry level", "", it), (title, "software engineer", "", ("what", "remote")),
          (title, "developer", "", ("what", "remote")), (title, "remote", "", None)]
    for city in ("Sydney", "Melbourne"):
        q += [(title, t, city, it) for t in ("software engineer", "developer", "full stack", "AI engineer")]
        q += [("what", "graduate software", city, None), (title, "software developer", city, ("contract", "1"))]
    q += [(title, t, "", it) for t in ("cloud", "integration", "automation", "analyst programmer", "test", "implementation", "application support")]
    for city in ("Sydney", "Melbourne"):
        q += [(title, "administrator", city, ("category", "admin-jobs"))]
        q += [(title, t, city, None) for t in ("data entry", "document control", "business support")]
    return q


def adzuna(net, days, out, log):
    """Extracts only, so these are never fully checked. Returns True if every search worked."""
    searches, failed, first = adzuna_searches(), 0, net.calls
    for field, words, city, extra in searches:
        for page in (1, 2):
            if net.calls - first >= MAX_ADZUNA_CALLS:
                log(f"Adzuna: stopped at {MAX_ADZUNA_CALLS} requests, the limit for one run", "warn")
                return False
            params = {"app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"], field: words,
                      "max_days_old": days, "results_per_page": 50, "sort_by": "date"}
            if extra:
                params[extra[0]] = extra[1]
            if city:
                params["where"] = city
            try:
                found = net.get(f"https://api.adzuna.com/v1/api/jobs/au/search/{page}?" + urllib.parse.urlencode(params), 2.5)
            except Failed as e:
                failed += 1
                log(f"Adzuna search '{words}' {city}: {e}", "warn")
                break
            asked_remote = words == "remote" or bool(extra and extra[1] == "remote")
            out += [ad for r in found.get("results", []) if (ad := adzuna_ad(r, city, asked_remote))]
            if found.get("count", 0) <= 50 or words == "remote":
                break
    log(f"Adzuna: {len(searches) - failed} of {len(searches)} searches worked, {net.calls - first} requests")
    return not failed


def adzuna_ad(r, city, asked_remote):
    area, text = " ".join(r["location"].get("area", [])), plain(r["description"])
    remote = bool(re.search(r"\bremote\b|work from home", r["title"] + " " + text, re.I))
    town = city or next((t for t in ("Sydney", "Melbourne") if t in area), "")
    if not (town or remote or asked_remote or area.strip() == "Australia"):
        return None
    guess, low, high = str(r.get("salary_is_predicted")) == "1", r.get("salary_min"), r.get("salary_max")
    if 500 < (high or low or 0) < 20000:  # a monthly or misread figure: misleading as yearly pay
        low = high = None
    return dict(source="Adzuna", title=plain(r["title"]), company=r["company"].get("display_name") or "(not named)",
                place=town or ("Remote" if remote else "Remote?" if asked_remote else "Australia"), remote=remote, posted=r["created"][:10],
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
    lands, low, high = r.get("locationRestrictions") or [], r.get("minSalary"), r.get("maxSalary")
    period = r.get("salaryPeriod") or ""
    where = "anywhere" if not lands else f"{lands[0]} only" if len(lands) == 1 else f"{len(lands)} countries"
    return dict(source="Himalayas", title=r["title"], company=r["companyName"], place=f"Remote: {where}", remote=True, posted=day(r["pubDate"]),
                pay=f"{r.get('currency')} {low or high:,}-{high or low:,} {period}".strip() if low or high else "",
                top=(high or low or 0) * AUD.get(r.get("currency"), 0) * PER_YEAR.get(period.lower(), 0),
                text=plain(r.get("description")), url=r["guid"])


BOARD_URL = dict(greenhouse="https://boards-api.greenhouse.io/v1/boards/{}/jobs", lever="https://api.lever.co/v0/postings/{}?mode=json",
                 ashby="https://api.ashbyhq.com/posting-api/job-board/{}")


def boards(net, days, out, log, listed):
    """Employers' own job lists, always the full ad. Every open Australian or remote job is added, with old=True if posted before
    the last few days. listed: filled with company -> addresses of all its open jobs, to spot closed ones."""
    oldest, total = time.time() - days * 86400, 0
    for site, names in BOARDS.items():
        for name in names.split(","):
            slug, company = name.split(":")
            total += 1
            try:
                found = net.get(BOARD_URL[site].format(slug), .5)
                ads = [board_ad(site, slug, company, r) for r in (found if site == "lever" else found["jobs"])]
            except (Failed, KeyError, TypeError) as e:
                log(f"{company}'s job board: {e if isinstance(e, Failed) else 'unexpected answer'}", "warn")
                continue
            except SlowDown as e:
                log(f"{site.capitalize()} {e}. Skipping its other companies today", "error")
                break
            listed[company] = {ad["url"] for ad, _, _ in ads}
            for ad, where, when in ads:
                anywhere = r"|^(\W*remote)+\W*$" if site == "ashby" else ""
                if not DROP.search(ad["title"]) and re.search(r"sydney|melbourne|australia|\banz\b|apac|asia.pacific|worldwide|global|anywhere" + anywhere, where, re.I):
                    out.append(ad | {"old": when < oldest or not (ad["remote"] or TECH.search(ad["title"]))})
    log(f"Company sites: {len(listed)} of {total} read")
    return len(listed) == total


def board_ad(site, slug, company, r):
    """-> (ad, where text, unix time posted)"""
    text = more = ""
    if site == "lever":
        c = r["categories"]
        title, url, when = r["text"], r["hostedUrl"], r["createdAt"] / 1000
        where = " / ".join(c.get("allLocations") or [c.get("location") or ""]) + " " + (r.get("workplaceType") or "")
        text = "\n".join([plain(r.get("descriptionPlain")), *(x["text"] + "\n" + plain(x["content"]) for x in r.get("lists", [])), plain(r.get("additionalPlain"))])
    elif site == "ashby":
        title, url, when = r["title"], r["jobUrl"], datetime.fromisoformat(r["publishedAt"]).timestamp()
        where = " / ".join([r.get("location") or "", *(x.get("location") or "" for x in r.get("secondaryLocations") or [])]) + (" remote" if r.get("isRemote") else "")
        if r.get("isListed") is False:
            where = ""  # hidden by the employer: never shown
        text = r.get("descriptionPlain") or plain(r.get("descriptionHtml"))
    else:
        title, url, where = r["title"], r["absolute_url"], r["location"]["name"]
        when = datetime.fromisoformat(r.get("first_published") or r["updated_at"]).timestamp()
        more = BOARD_URL[site].format(slug) + f"/{r['id']}"  # its list has no text: fetched only for new ads that pass the title rules
    remote = bool(re.search("remote|worldwide|global|anywhere", where, re.I))
    place = "Remote: " + (re.sub("remote", "", where, flags=re.I).strip(" /-,()") or "place not stated")[:40] if remote else next((c for c in ("Sydney", "Melbourne") if c in where), "Australia")
    return dict(source="Company site", title=title.strip(), company=company, place=place, remote=remote, posted=day(when), pay="", top=0,
                text=text, url=url, more=more), where, when


def fill(net, ad):
    """Fetch the text of a Greenhouse ad."""
    ad["text"] = plain(html.unescape(net.get(ad["more"], .5)["content"]))


def seek_emails(net, days, out, log):
    """Jobs in SEEK's own alert emails. Opens the inbox read-only, reads only mail from SEEK's alert address, and never contacts SEEK."""
    try:
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as box:
            try:
                box.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"].replace(" ", ""))
            except imaplib.IMAP4.error:
                raise SlowDown("refused the Gmail login") from None
            box.select("INBOX", readonly=True)
            ids = box.search(None, "FROM", SEEK_ALERTS, "SINCE", time.strftime("%d-%b-%Y", time.gmtime(time.time() - days * 86400)))[1][0].split()
            for i in ids[-60:]:
                message = email.message_from_bytes(box.fetch(i, "(BODY.PEEK[])")[1][0][1], policy=email.policy.default)
                body = message.get_body(("plain",))
                if ads := seek_ads(body.get_content() if body else "", message["date"].datetime.strftime("%Y-%m-%d")):
                    out += ads
                else:
                    log(f"No jobs found in the SEEK email \"{message['subject']}\"", "warn")
            log(f"SEEK emails: {len(ids)} read")
            return True
    except (OSError, imaplib.IMAP4.error) as e:
        log(f"SEEK emails: couldn't read the inbox ({type(e).__name__})", "warn")


def seek_ads(text, sent):
    """The jobs in one alert email: title, company and place, sometimes pay or a one-line pitch."""
    ads, parts = [], re.split(r"\[https://(?:au|www)\.seek\.com(?:\.au)?/job/(\d+)[^\]]*\]", text.replace("\r", ""))
    for block, number in zip(parts[::2], parts[1::2]):
        block = re.split(r"\]\S*|right for you\.", block)[-1]  # after the last logo or the greeting
        block = re.sub(r"(?m)^(logo|jobs you may have missed|matches your preference.*|(very )?strong applicant)\s*$", "", block, flags=re.I)
        head, *rest = [p.strip().split("\n") for p in re.split(r"\n\s*\n", block) if p.strip()] or [[]]
        lines = [line.strip() for p in rest for line in p]
        if len(head) < 2 or not lines:
            continue
        posted = next((datetime.strptime(m[1], "%d %b %Y").strftime("%Y-%m-%d") for x in lines if (m := re.match(r"Posted on (\d+ \w{3} \d{4})$", x))), sent)
        lines = [x for x in lines if not x.startswith("Posted on ")]
        title, area = " ".join(head[:-1]), lines[0] if lines else ""  # a long title is wrapped over two lines
        remote = bool(re.search(r"\bremote\b|work from home", title + " " + area, re.I))
        place = next((t for t in ("Sydney", "Melbourne") if t in area), "Remote" if remote else "Australia" if area == "Australia" else "")
        if place:
            ads.append(dict(source="SEEK email", title=title, company=head[-1], place=place, remote=remote, posted=posted, pay=stated_pay("\n".join(lines)),
                            top=0, text="\n".join(lines[1:]), url=f"https://au.seek.com/job/{number}"))
    return ads


def on_company_site(ad, site_ads):
    """The same job on the employer's own site, or None. It has the full ad, so it's used instead (with the stated pay kept)."""
    for own in site_ads:
        if norm(own["title"]) == norm(ad["title"]) and re.search(rf"\b{re.escape(norm(own['company']))}\b", norm(ad["company"])):
            return own | {"pay": own["pay"] or ad["pay"], "top": own["top"] or ad["top"]}
    return None
