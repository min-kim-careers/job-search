# Job Search Pipeline

Reading job ads takes time, and most of them don't suit me. This app collects new ads, removes the clear mismatches with plain rules, and has an AI model compare the rest with my skills. I read what's left on a dashboard and decide what to apply for. It never contacts an employer.

It runs on a Debian mini PC. The first live run took under 7 minutes and found 264 different jobs. The rules removed 154 of them before the AI read anything.

![Dashboard in dark mode: a list of jobs with pay and match, and one job open with each requirement marked and a draft message](screenshots/dashboard.png)

*Screenshots use made-up ads.*

**Stack:** Python, FastAPI, SQLite, Claude, Svelte 5, Tailwind, Docker Compose

## How it works

```
41 company job boards, Himalayas, Adzuna, job alert emails
  > rules remove clear mismatches > SQLite
  > AI marks each requirement: met, partly met or missing
  > code turns the marks into Good, Fair or Long shot
  > dashboard: apply or skip
```

Every removed job stays visible with the rule that removed it, and one click brings it back.

<table>
  <tr>
    <td width="72%"><img src="screenshots/removed.png" alt="The log of a run, and the removed jobs with the reason for each"></td>
    <td width="28%"><img src="screenshots/phone.png" alt="The same dashboard on a phone"></td>
  </tr>
</table>

## Problems I had to solve

**The same ad should always get the same label.** The AI only fills in a JSON schema with its marks. Tested Python code decides the label from them.

**Most ads arrive cut off.** Adzuna sends the first 500 characters. In the first live run, an ad that showed only the company's introduction was marked "apply". Now a job with no visible requirements can't get that, and a cut-off ad is never rated above Fair.

**The pay data can be wrong.** Adzuna listed one job at A$6,500-11,500 when the ad itself said $80,000-100,000. The app now reads pay from the ad's text first, and hides figures that can't be a yearly wage.

**The AI can fail without saying so.** While I was adding job alert emails, one test run read none of them and still answered "no jobs". The code now checks that every email found was read, and that each job's title and link appear in an email. If not, it tries once more and then shows a problem on the dashboard.

**Job sites block clients that ask too much.** Requests go one at a time with a pause after each, and there is a cap per run. When a site says to slow down, it is left alone until the next run. No ad is fetched or judged twice.

**Ads are written by strangers.** An ad could contain instructions aimed at the AI. The model that judges ads has no tools, and the dashboard shows ads as plain text.

## How it was built

The design decisions are mine, and the code was written with Claude. [`AGENTS.md`](AGENTS.md) has the rules an AI assistant must follow when it works on this project. There are 35 offline tests, which contact no job site and no AI.

## Limits

- There is no login. It is built for one person on a private network.
- Alert emails only contain job titles, and those jobs aren't checked by the AI.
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

1. Copy `.env.example` to `.env`, `settings.example.json` to `settings.local.json` and `profile.example.md` to `profile.local.md`, then fill them in. Git ignores your copies.
2. Get free [Adzuna keys](https://developer.adzuna.com/), and a Claude token from `claude setup-token`. The token uses your own Claude plan, not the paid API.
3. Run `docker compose -f compose.dev.yml up -d`, then press **Run now** or turn on **Schedule**.
4. Optional, for SEEK, LinkedIn and Indeed job alerts: connect Gmail in claude.ai, log in to Claude Code on this computer, and have cron run `python3 alerts.py` once a day.

By default only your own computer can open the dashboard. `BIND=0.0.0.0` in `.env` opens it to your whole network, and everyone on it can then change your jobs. Check each job site's terms before using it for anything but your own job search.

</details>
