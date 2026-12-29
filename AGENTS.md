# Job search app: guide for AI assistants

Read this first, whichever AI you are. It says how the app works, what must not break and how to do common changes.

## What it does
```
daily: company sites + Himalayas + Adzuna + Indeed and job alert emails (optional) -> rules remove clear fails -> SQLite -> the AI judges the best 30 -> dashboard: Apply or Skip
```
The owner only opens the dashboard. Nothing is ever sent to an employer: they apply themselves.

## Files
| File | Job |
|---|---|
| `alerts.py` | Optional. Claude uses the owner's claude.ai connectors, with only the tools it needs: Gmail for SEEK and LinkedIn alert emails, Indeed for Indeed jobs. Needs its own login, saved in `data/claude` (`python alerts.py login`) |
| `sources.py` | Fetches ads. The only file that contacts job sites directly |
| `rules.py` | No AI. Removes clear fails, scores the rest (order only), adds warnings |
| `judge.py` | Prompts, JSON schemas, and `verdict()`, which turns the AI's marks into a label |
| `resume.py` | Turns an uploaded resume into text, without contact details |
| `daily.py` | The run: `fetch()` (`collect()`, then `sort_out()`), then `judge_waiting()`. The dashboard has a button for each; the schedule does both. `write_message()` drafts a message for one job, only when the owner presses the button |
| `store.py` | The `jobs` table, and `notes` (the owner's feedback, sent with every judging request) |
| `app.py` | FastAPI routes and the schedule thread |
| `pipeline/` | Shared code with nothing about jobs in it: `db.py` (logs, schedule, events, backups), `runner.py` (one job at a time, Stop, schedule), `llm.py` (the AI call and its services), `keys.py` (keys saved in Settings) |
| `web/App.svelte` | The whole dashboard. `web/lib/ui/` is generated shadcn-svelte code: don't edit it (add more with `pnpm exec shadcn-svelte add <name>` in the web container) |
| `test_app.py` | Offline tests with made-up ads, and the demo |

Private, ignored by git: `.env` (keys), `profile.local.md` (what the owner wants) and `resume.local.md` (both sent to the AI, so no name or contact details), `settings.local.json` (countries, pay, companies to skip, words to keep out of messages), `data/` (database, backups and `secrets.json`, the keys saved in Settings, which win over `.env`, and `claude/`, a full claude.ai login).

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
1. **Rate limits come first.** Collect at most once per 20 hours (`MIN_HOURS`). One request at a time with a pause after each. On 401, 403 or a second 429, leave that source alone until the next run. At most 70 Adzuna requests a run. Indeed: 3 searches and `MAX_READ` full ads a run, no retries. Never add parallel requests, extra retries or a way around `MIN_HOURS`.
2. **An ad is fetched and judged once,** unless the owner presses Check again on it, or Indeed or a company site has the full ad for a job saved with only part of it (`daily.add_full()`, once per job, within the same request limits). `store.key()` and `store.fingerprint()` decide what counts as the same ad.
3. **Never scrape** SEEK, LinkedIn, Indeed or Jooble. SEEK and LinkedIn jobs come only from their own alert emails, Indeed jobs only from its official connector (both in `alerts.py`). The emails have no ad text, so the AI judges one only after the owner pastes the full ad (`full_text`).
4. **No surprise costs.** The default is the owner's Claude plan, and no API key is passed on to it. Other services run only if the owner picks one in Settings with their own key. Never switch or fall back to another service.
5. **Ads are untrusted text.** The AI gets them with no tools, inside `<ad>` tags. The dashboard shows them as plain text: never use `{@html}`.
6. **The code sets the label, not the AI.** The AI only marks requirements. Rules for Good, Fair, Long shot and the verdict are in `judge.verdict()`, and the list order is in `store.listing()` and `judge.rank()`. After a change there, saved answers are scored again when the app starts, without AI. Verdict `open` (shown as "Needs full ad") means the ad was cut off before its requirements: never mix it with a real "maybe".
7. **Adzuna gives extracts only,** so those jobs are never above Fair until the full ad is pasted. Its terms need the "Jobs by Adzuna" link kept and closed ads removed.
8. **There is no login.** It's open to this computer only, unless `BIND=0.0.0.0` is in `.env`.
9. **`pipeline/` never imports the app's own files** (a test checks this), so it can be reused by another app later.
10. **This repo is public, and privacy comes first.** Nothing personal goes in code, tests, docs or commit messages: preferences belong in `settings.local.json` and `profile.local.md`. Check what is staged before every commit.
11. **Never** print, log or return keys (`/api/settings` only says which are set), push, or run a live collection or AI batch unless the owner asks.

## How to
- **Change a rule:** edit `rules.py`, add a made-up ad for it to `test_app.py`. Jobs already saved keep their old result.
- **Change what is searched for:** the owner edits "Jobs to search for" in My prompt (`titles` in `settings.local.json`). `null` = the AI picks before the first fetch, `[]` = the built-in searches in `sources.py` and `alerts.py`.
- **Skip a company:** the owner presses "Block company" on a job, or edits the list in Settings. Both save to `excluded` in `settings.local.json`.
- **Change what the AI is asked:** edit `judge.py` and its schema together, and raise `PROMPT_VERSION`. Then run `python test_app.py check-ai` in the container (real AI, uses the owner's plan, so ask first): it judges the ads in `data/eval.json` again and compares them with verdicts checked by hand. Jobs already judged aren't redone.
- **Add a job source:** write `name(net, days, out, log)` in `sources.py`. Use `net.get()` for every request, append ads with the same fields as `himalayas_ad()`, return True only if everything worked. Add it to `steps` in `daily.collect()` and to `FakeNet` in the tests. Check the site's terms and limits first.
- **Switch from Claude to Gemini or another AI:** the owner picks it in Settings. To add a service, add it to `SERVICES` in `pipeline/llm.py`. Raise `Busy` when it's out of quota, so waiting jobs are kept.
- **Add a column to `jobs`:** `CREATE TABLE IF NOT EXISTS` won't change an existing database, so also add an `ALTER TABLE` in `store.init()`.

## When something is wrong
| You see | Look at |
|---|---|
| "No AI is connected" | Settings. For the Claude plan, the owner makes a token with `claude setup-token`; it lasts a year |
| "Skipping Indeed: log Claude in first" | The connector login: `docker compose -f compose.dev.yml exec api python alerts.py login` |
| "limit is reached" | Normal. The jobs wait for the next run |
| "refused the key" from Adzuna | The Adzuna keys in Settings |
| A company's job board fails every day | It moved or was renamed: fix or remove it in `BOARDS` |
| "sent something unexpected" | The site changed its format: compare with `*_ad()` in `sources.py` |
| A job stays "Not judged yet" | Over 30 waiting, or 3 failed tries (`tries` in the `jobs` table) |
| A job says "Weak match" | The rules score it too low to spend AI on (`rules.weak()`). The owner can still ask for a check |
| A good job was removed | The Removed tab shows the rule. "Move to review" brings it back, then fix the rule |

## Everything runs in Docker
No cron jobs, scripts or logins on the computer itself, unless the owner says so.

## Code style
Small, plain and readable: the owner wants to follow every line. Few packages, no new files without a reason, Australian English, `pnpm` not `npm`. Run the tests before saying it works, and say what you didn't test.

## Not built yet
- Suggesting rule changes from skipped jobs. Wait for about 50 decisions.
- Moving `pipeline/` to its own repo. Wait until a second app needs it.
