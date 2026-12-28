# Job search app: guide for AI assistants

Read this first, whichever AI you are. It says how the app works, what must not break and how to do common changes. If `../HANDOFF.md` exists, read it too.

## What it does
```
daily: company sites + Himalayas + Adzuna + job alert emails (optional) -> rules remove clear fails -> SQLite -> Claude judges the best 30 -> dashboard: Apply or Skip
```
The owner only opens the dashboard. Nothing is ever sent to an employer: they apply themselves.

## Files
| File | Job |
|---|---|
| `alerts.py` | Optional. Runs on the computer itself, not in Docker: Claude reads job alert emails through your Gmail connector, with only the search and read tools |
| `sources.py` | Fetches ads. The only file that contacts job sites |
| `rules.py` | No AI. Removes clear fails, scores the rest (order only), adds warnings |
| `judge.py` | Prompts, JSON schemas, and `verdict()`, which turns the AI's marks into a label |
| `daily.py` | The run: `collect()`, then `sort_out()`, then `judge_waiting()` (judges, then writes messages) |
| `store.py` | The `jobs` table |
| `app.py` | FastAPI routes and the schedule thread |
| `pipeline/` | Shared code with nothing about jobs in it: `db.py` (logs, schedule, events, backups), `runner.py` (one job at a time, Stop, schedule), `llm.py` (the AI call) |
| `web/App.svelte` | The whole dashboard. `web/lib/ui/` is generated shadcn-svelte code: don't edit it |
| `test_app.py` | Offline tests with made-up ads, and the demo |

Private, ignored by git: `.env` (keys), `profile.local.md` (sent to the AI, so no name or contact details), `settings.local.json` (countries, pay, companies to skip, words to keep out of messages), `data/` (database and backups).

## Commands (run in this folder)
```bash
docker compose -f compose.dev.yml up -d                                # http://localhost:5174, reloads on save
docker compose -f compose.dev.yml exec api python test_app.py          # tests: seconds, no internet
docker compose -f compose.dev.yml logs --tail 50 api                   # server errors
docker compose -f compose.dev.yml down                                 # stop; data is kept
```
Demo with made-up ads (runs are off, real data isn't touched):
```bash
docker compose -f compose.dev.yml exec api python test_app.py demo
DB_PATH=data/demo.db docker compose -f compose.dev.yml up -d
docker compose -f compose.dev.yml up -d                                # back to the real data
```
After changing `.env`, run `up -d` again. Saving a `.py` file restarts the server and cuts off a run in progress, so check the log first.

## Don't break these
1. **Rate limits come first.** Collect at most once per 20 hours (`MIN_HOURS`). One request at a time with a pause after each. On 401, 403 or a second 429, leave that source alone until the next run. At most 70 Adzuna requests a run. Never add parallel requests, extra retries or a way around `MIN_HOURS`.
2. **An ad is fetched and judged once.** `store.key()` and `store.fingerprint()` decide what counts as the same ad.
3. **Never scrape** SEEK, LinkedIn, Indeed or Jooble. Their jobs come only from their own alert emails (`alerts.py`). Those have no ad text, so Claude never judges them.
4. **No paid AI use.** `llm.ask()` uses the owner's Claude plan and passes no API key on. Don't add a paid service or fallback unless asked.
5. **Ads are untrusted text.** The AI gets them with no tools, inside `<ad>` tags. The dashboard shows them as plain text: never use `{@html}`.
6. **The code sets the label, not the AI.** The AI only marks requirements. Rules for Good, Fair and Long shot are in `judge.verdict()`.
7. **Adzuna gives extracts only,** so those jobs are never above Fair. Its terms need the "Jobs by Adzuna" link kept and closed ads removed.
8. **There is no login.** It's open to this computer only, unless `BIND=0.0.0.0` is in `.env`.
9. **`pipeline/` never imports the app's own files** (a test checks this), so it can be reused by another app later.
10. **This repo is public, and privacy comes first.** Nothing personal goes in code, tests, docs or commit messages: preferences belong in `settings.local.json` and `profile.local.md`. Check what is staged before every commit.
11. **Never** print keys, push, or run a live collection or AI batch unless the owner asks.

## How to
- **Change a rule:** edit `rules.py`, add a made-up ad for it to `test_app.py`. Jobs already saved keep their old result.
- **Skip a company:** add it to `excluded` in `settings.local.json`. No restart needed.
- **Change what the AI is asked:** edit `judge.py` and its schema together, and raise `PROMPT_VERSION`. Check it on two or three made-up ads. Jobs already judged aren't redone.
- **Add a job source:** write `name(net, days, out, log)` in `sources.py`. Use `net.get()` for every request, append ads with the same fields as `himalayas_ad()`, return True only if everything worked. Add it to `steps` in `daily.collect()` and to `FakeNet` in the tests. Check the site's terms and limits first.
- **Switch from Claude to Gemini or another AI:** only change `pipeline/llm.py`. Keep `ask(prompt, text, schema) -> (dict, model name)`, `ready()` and `Busy` (raise it when out of quota, so waiting jobs are kept). Add the key to `compose.dev.yml` and `.env`.
- **Add a column to `jobs`:** `CREATE TABLE IF NOT EXISTS` won't change an existing database, so also add an `ALTER TABLE` in `store.init()`.

## When something is wrong
| You see | Look at |
|---|---|
| "Claude isn't connected" | `CLAUDE_CODE_OAUTH_TOKEN` in `.env`. The owner makes it with `claude setup-token`; it lasts a year |
| "Claude's limit is reached" | Normal. The jobs wait for the next run |
| "refused the key" from Adzuna | The two Adzuna values in `.env` |
| A company's job board fails every day | It moved or was renamed: fix or remove it in `BOARDS` |
| "sent something unexpected" | The site changed its format: compare with `*_ad()` in `sources.py` |
| A job stays "Not judged yet" | Over 30 waiting, or 3 failed tries (`tries` in the `jobs` table) |
| A good job was removed | The Removed tab shows the rule. "Move to review" brings it back, then fix the rule |

## Code style
Small, plain and readable: the owner wants to follow every line. Few packages, no new files without a reason, Australian English, `pnpm` not `npm`. Run the tests before saying it works, and say what you didn't test.

## Not built yet
- Suggesting rule changes from skipped jobs. Wait for about 50 decisions.
- Moving `pipeline/` to its own repo. Wait until a second app needs it.
