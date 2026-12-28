# Job search pipeline

Collects job ads every day, removes the unsuitable ones with plain rules, has an LLM compare the rest with my skills, and shows the results on a dashboard. I decide what to apply for: it never contacts an employer.

```
schedule → 41 company job boards + Himalayas + Adzuna + job alert emails → rules → SQLite
             → LLM marks each requirement: met, partly met or missing
             → code sets the label → dashboard: apply or skip
```

- **Rules first, LLM second:** clear mismatches are removed before the LLM is used, so it reads each remaining ad once.
- **The LLM marks, the code decides:** the model fills in a JSON schema, and tested Python turns its marks into Good, Fair or Long shot. The same marks always get the same label.
- **Rate-limit safe:** one request at a time, a pause after each, a cap per run, no ad fetched twice, and a site is left alone as soon as it says to slow down.
- **Ads are untrusted input:** the LLM gets no tools, and text in an ad can't change its instructions or run in the dashboard.
- **Fails safely:** if the LLM is out of quota, jobs wait for the next run. Failed runs show on the dashboard, and the database is backed up daily.
- **Swappable LLM:** one small file holds the LLM call. It uses Claude now.

**Status:** new. Works on live job sites since 28 December 2026; the rules and prompts are still being tuned.

Stack: Python, FastAPI, SQLite, Claude, Svelte 5, Tailwind, Docker Compose.

**How it was built:** the code was written with Claude (AI pair programming), to my design decisions. `AGENTS.md` holds the rules for AI assistants working on it.

## Try it with made-up ads

Needs Docker. No keys, and nothing is contacted.

```bash
docker compose -f compose.dev.yml up -d
docker compose -f compose.dev.yml exec api python test_app.py        # tests
docker compose -f compose.dev.yml exec api python test_app.py demo   # makes the demo data
DB_PATH=data/demo.db docker compose -f compose.dev.yml up -d
```

Open http://localhost:5174. The first start takes a few minutes.

## Use it for real

1. Copy `.env.example` to `.env`, `settings.example.json` to `settings.local.json` and `profile.example.md` to `profile.local.md`, then fill them in. Git ignores your copies.
2. Get free [Adzuna keys](https://developer.adzuna.com/), and a Claude token from `claude setup-token`. The token uses your own Claude plan, not the paid API.
3. Run `docker compose -f compose.dev.yml up -d`, then press **Run now** or turn on **Schedule**.
4. Optional, for SEEK, LinkedIn and Indeed job alerts: connect Gmail in claude.ai, log in to Claude Code on this computer, and have cron run `python3 alerts.py` once a day.

There is no login, so it's open to your own computer only. `BIND=0.0.0.0` in `.env` opens it to your network. Check each job site's terms before using it for anything but your own job search.
