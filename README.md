# Job Search Copilot

Reading job ads takes time, and most of them don't suit me. This app collects new ads, removes the clear mismatches with plain rules, and has an AI model compare the rest with my skills. I read what's left on a dashboard and decide what to apply for. For everything else, such as new searches or blocking a company, I type what I want in a box at the bottom. It never contacts an employer.

It runs on a Debian mini PC. The first live run took under 7 minutes and found 264 different jobs. The rules removed 154 of them before the AI read anything.

![Dashboard in dark mode: a list of jobs with pay and a verdict, one job open with each requirement marked and its apply pack, and the box for asking Claude](screenshots/dashboard.png)

*Screenshots use made-up ads.*

**Stack:** Python, FastAPI, SQLite, Claude, Svelte 5, Tailwind, Docker Compose

## How it works

```
41 company job boards, Himalayas, Adzuna, Indeed, job alert emails
  > rules remove clear mismatches > SQLite
  > AI marks each requirement: met, partly met or missing
  > code turns the marks into Good, Fair or Long shot
  > dashboard: apply or skip
  > after applying: when to follow up, and what came of it
```

I can also paste an ad from any site. For a job I choose, the app drafts a message to someone who could help, or interview practice from my resume.

Every removed job stays visible with the rule that removed it, and one click brings it back.

<table>
  <tr>
    <td width="72%"><img src="screenshots/removed.png" alt="The removed jobs, with the reason for each"></td>
    <td width="28%"><img src="screenshots/phone.png" alt="The same dashboard on a phone"></td>
  </tr>
</table>

## Problems I had to solve

**The same ad should always get the same label.** The AI only fills in a JSON schema with its marks. Tested Python code decides the label and the order from them, and a missing core skill counts more than a missing side one.

**Most ads arrive cut off.** Adzuna sends the first 500 characters. In the first live run, an ad that showed only the company's introduction was marked "apply". Now a job with no visible requirements can't get that, and a cut-off ad is never rated above Fair. Those jobs are labelled "Needs full ad" instead of "Maybe". If Indeed or the company's own site has the whole ad, the app adds it and has the job judged again. Otherwise I paste it in.

**The AI didn't learn why I skipped a job.** I type why, and it saves a note. My notes go to the AI with every check. One comment only becomes a general rule if I wrote it as one.

**The pay data can be wrong.** Adzuna listed one job at A$6,500-11,500 when the ad itself said $80,000-100,000. The app now reads pay from the ad's text first, and hides figures that can't be a yearly wage.

**The AI can fail without saying so.** While I was adding job alert emails, one test run read none of them and still answered "no jobs". The code now checks that every email found was read, and that each job's title and link appear in an email. If not, it tries once more and then shows a problem on the dashboard.

**Job sites block clients that ask too much.** Requests go one at a time with a pause after each, and there is a cap per run. When a site says to slow down, it is left alone until the next run. No ad is fetched or judged twice.

**AI cover letters invent things.** For a job I choose, the app writes a letter, resume points and form answers. Each resume point must quote the line of my resume it comes from. The code drops it if the quote isn't there, or if the point has a skill or number that the quote doesn't.

**The settings kept growing.** The dashboard had forms for the profile, searches, keys, blocked companies and a schedule. All of it was easier to ask for in plain words, so one text box replaced the forms. Typed commands are hard to discover, so each one also has a button that does it or puts a ready-made tag in the box. The AI only picks from a fixed list of actions, and the code checks and does them.

**Ads are written by strangers.** An ad could contain instructions aimed at the AI. The model that judges ads and answers the box has no tools, a request that can choose actions never includes an ad's text, and the dashboard shows ads as plain text.

## How it was built

The design decisions are mine, and the code was written with Claude. [`AGENTS.md`](AGENTS.md) has the rules an AI assistant must follow when it works on this project. There are 72 offline tests, which contact no job site and no AI.

## Limits

- There is no login. It is built for one person on a private network.
- It searches for the job titles you choose, or junior developer jobs if you choose none. Places are fixed to Sydney, Melbourne and remote.
- Alert emails only contain job titles. The AI checks those jobs once you paste the full ad.
- The AI can be wrong. Read the full ad before applying.
- It has been running on live job sites since 28 December 2026, and the rules are still being tuned.

## Try it with made-up ads

You need [Docker](https://docs.docker.com/get-started/get-docker/). No keys are needed, and no job site or AI is contacted.

```bash
git clone https://github.com/min-kim-careers/job-search
cd job-search
docker compose -f compose.dev.yml up -d
```

The first start takes a few minutes. When http://localhost:5174 opens, load the demo:

```bash
docker compose -f compose.dev.yml exec api python test_app.py demo
DB_PATH=data/demo.db docker compose -f compose.dev.yml up -d
```

To run the tests, use `docker compose -f compose.dev.yml exec api python test_app.py`.

<details>
<summary><b>Use it for real</b></summary>

1. Copy `settings.example.json` to `settings.local.json` and fill it in. Git ignores your copy.
2. Copy `.env.example` to `.env` and add free [Adzuna keys](https://developer.adzuna.com/) and a token for your own Claude plan (from `claude setup-token`). Then run `docker compose -f compose.dev.yml up -d`.
3. Copy `profile.example.md` to `profile.local.md` and describe yourself. You can also put your resume's text in `resume.local.md`, without your name or contact details. Then open the dashboard and type "get new jobs".
4. Optional, for Indeed and for SEEK and LinkedIn job alert emails: connect Indeed and Gmail in claude.ai, then log Claude in once inside the container: `docker compose -f compose.dev.yml exec api python alerts.py login`. Check that you are happy with [Indeed's terms](https://www.indeed.com/legal) on automated use first. The login is saved in `data/claude`, so keep that folder private.

By default only your own computer can open the dashboard. `BIND=0.0.0.0` in `.env` opens it to your whole network, and everyone on it can then change your jobs. Check each job site's terms before using it for anything but your own job search.

</details>
