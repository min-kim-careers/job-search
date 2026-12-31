# Job Search Copilot

Reading job ads takes hours, and most of them don't suit me. This app collects new ads, removes clear mismatches with plain rules, and has an AI compare the rest with my resume. I look at a short, sorted list and decide what to apply for. It never contacts an employer.

I use it for my own job search, on a small PC at home. Its first live run took under 7 minutes and found 264 different jobs. Plain rules removed 154 of them before the AI read anything.

<table>
  <tr>
    <td width="75%"><img src="screenshots/dashboard.png" alt="Dashboard in dark mode: a list of jobs with a match percentage, and one open job with each requirement marked"></td>
    <td width="25%"><img src="screenshots/phone.png" alt="The same job list on a phone"></td>
  </tr>
</table>

*Made-up ads.*

**Stack:** Python, FastAPI, SQLite, Svelte 5, Tailwind, Docker Compose, Claude or Gemini

## What it does

- **Collects** jobs from 62 company job boards, Adzuna, Himalayas, Jobicy, Indeed, and SEEK and LinkedIn alert emails.
- **Matches** each job to my resume, shows a percentage, and says what helps and what hurts.
- **Writes**, only when I ask, a cover letter, a copy of my resume reworded for the job, and interview practice.
- **Follows up:** it tracks what I applied for and when to send a message.
- **Takes plain words:** I type things like "block this company" in a box, and it does them.

```
job sites and alert emails
  > rules remove clear mismatches
  > AI marks each requirement: met, partly met or missing
  > code turns the marks into a match %
  > dashboard: apply or skip, then track it
```

## The interesting parts

**Code makes the decision, not the AI.** The AI only marks each requirement in a fixed format. Python works out the match and the order, so the result can be explained.

**AI is used as little as possible.** Rules run first, no ad is read twice without a reason, and there is a limit on each run. A job with only part of its ad gets an estimate without any AI, shown with a question mark.

**It checks what the AI writes.** A reworded resume line is dropped if it has a skill, number or name that my own line doesn't. I see each change beside the original. My name and contact details are never sent to the AI.

**Job ads are written by strangers.** An ad could hide instructions for the AI. The AI that reads ads has no tools, and a request that can change something never includes an ad's text.

**It is polite to job sites.** Requests go one at a time with a pause between them, and new jobs are fetched at most once every 20 hours. It doesn't scrape SEEK, LinkedIn or Indeed: those jobs come from alert emails, Indeed's official connector, or a page I paste in.

**Failures are shown, not hidden.** In one test the AI read no emails and still answered "no jobs". The code now checks that every email it found was read, and that each job really appears in one.

## How it was built

I made the design decisions, and the code was written with Claude. [`AGENTS.md`](AGENTS.md) has the rules an AI assistant must follow when it works on this project, such as rate limits, privacy and costs.

## Limits

- There is no login. It is built for one person on their own computer.
- The AI can be wrong, so read the full ad before applying.
- Most of the company boards are for Australian jobs, and Adzuna doesn't cover every country.
- Adzuna and alert emails only give part of an ad. For a real match, paste in the full one.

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

The offline tests run with `docker compose -f compose.dev.yml exec api python test_app.py`.

<details>
<summary><b>Use it for real</b></summary>

1. Run `docker compose -f compose.dev.yml up -d` and open http://localhost:5174. The first time, it asks for a token for your own Claude plan, or a Google sign-in for Gemini, your resume, your job preferences, and an optional free [Adzuna key](https://developer.adzuna.com/) and [Gemini key](https://aistudio.google.com/apikey), which reads the ads so matching uses less of your plan. The AI then writes a profile for you to check. It all stays in files that git ignores. The gear icon opens Settings, to change any of it later.
2. Optional: for pay limits, or words to keep out of your letters, copy those lines from `settings.example.json` to `settings.local.json`.
3. Optional, for job alert emails from SEEK, LinkedIn and Indeed with any AI: add a Gmail address and app password in Settings, Job alert emails. Use a mailbox made only for job alerts.
4. Optional, for Indeed's search, or alert emails without an app password (Claude only, about 45k tokens a search, so it's off until you turn it on in Settings, Indeed): connect Indeed and Gmail in claude.ai, then log Claude in once inside the container: `docker compose -f compose.dev.yml exec api python alerts.py login`. Check that you are happy with [Indeed's terms](https://www.indeed.com/legal) on automated use first. The login is saved in `data/claude`, so keep that folder private.

By default only your own computer can open the dashboard. `BIND=0.0.0.0` in `.env` opens it to your whole network, and everyone on it can then change your jobs and replace your keys (but not see them). Check each job site's terms before using it for anything but your own job search.

</details>
