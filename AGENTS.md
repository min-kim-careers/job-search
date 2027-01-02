# Job Search Copilot: guide for AI assistants

Read this first, whichever AI you are. It says how the app works, what must not break and how to do common changes.

## What it does
```
daily: company sites + Himalayas + Jobicy + Adzuna + Indeed and job alert emails (optional) -> rules remove clear fails -> SQLite -> dashboard: the owner picks jobs to match (AI, at most 30 a run), then Apply or Skip
```
The dashboard shows jobs, and saves Apply or Skip and what came of each application. **Everything else the owner asks for in plain words,** in the Ask panel of the dashboard (`chat.py`) or from you, so there are few settings. **Each thing has one place, and is never repeated in another.** What is set once is in Settings (gear icon), in one of its eleven sections, one thing in each. Profile: Job preferences, Resume, Blocked companies. Sources: Adzuna (its key), Job alert emails (the mailbox). General: AI provider (connecting one), Search engine (where Search for ad looks). Help: Setup guide, Privacy (only text). The search schedule has its own icon, beside the gear. The guide only ticks what's done and opens the section to do it in, so never put a field in it. Each says what it's for and where its data goes: if you change what is sent anywhere, change `web/settings/About.svelte` and Privacy in `web/settings/Settings.svelte` too. Every alert about something that just happened is a toast (`notice()` in `web/state/app.svelte.js`, drawn by `Notice.svelte`), never a banner or a line of text. Skip, I applied and Move to review each get their own, with Undo (`offerUndo()`). A problem shows once, and a job that couldn't be matched also says why in its own details. Don't add icons to the header or sections to Settings: what the owner wants goes in Job preferences. What is used every day stays where it's used, like the model menu, the usage ring and Block company, and isn't in Settings. A link may open a section (`openSettings("cv")`). Opening Settings only reads: each part has its own save button. The first-time setup is a separate walk-through that shows only while there is no `profile.local.md`. What's about one job is typed or pasted in that job's panel (`FORMS`), not in the box. Every button needs a `title`, shown on hover: one short line that says what the label doesn't. One that uses AI also has the sparkles icon (`ai()` in `web/shared/parts.svelte`) before its label, and its `title` ends with `uses()`: that it uses AI, and how many tokens it took last time (`llm.note()` records that). No other button has the icon. Get new jobs has a refresh arrow instead, as it only uses AI if Indeed or Claude's email reading is due, and then its `title` says so. On a phone, Add job, Schedule and Settings are in a three-dot menu. While its work runs, the button itself shows it, in the same spot (`busy()`): never somewhere else. Send is an arrow without it, and the ring's window says what the icon means. The ring beside the model menu is how much of the plan was used, as the AI itself reported it: never work it out from tokens. Each thing the app can do still needs a button that people can see: it either does it, or puts a ready-made tag in the box (`PRESETS` in `web/state/chat.svelte.js`). Nothing is ever sent to an employer: they apply themselves.

## When the owner asks
Use the API at the dashboard's address: `http://localhost:5174/api`, or this computer's own address if `BIND=0.0.0.0` is in `.env`. Send JSON with `curl`. The number of a job is at the bottom of its details. Check `GET /status` first: only one run at a time.

| They say | Do |
|---|---|
| Get new jobs | `POST /run`: gets them, and never matches them. Once per 20 hours, or it gives a 429: `fetch_at` in `/status` is when it can run again |
| Check my emails for jobs | `POST /emails`: adds jobs from new alert emails, without AI or job sites. Once an hour (`emails` in `/status`), and only if the alert mailbox is set up |
| Match the waiting jobs to my resume | `POST /judge`. The best 30, on their Claude plan. `waiting` in `/status` is how many there are |
| Match these jobs | `POST /judge` with `{"jobs": [12, 15]}`, as Match does for the ones ticked in the list. Only those with `ready` (the full ad and no score yet) or `old` (a score from an older resume) true in `GET /jobs?status=new` are matched (`store.can_match()`), at most 30 a run |
| I have a new resume, redo the old matches | The same, with the ids from `GET /jobs?status=new` with `old` true, at most 30 a run. For one job's letter or resume, `old` in `GET /jobs/12` says what is out of date (`store.old()`). Never do it without being asked, or for a job they applied to. If the new resume is only a small edit, `PUT /cv?small=true` keeps the scores made with the last one. `PUT /cv` alone saves nothing and gives a 409 if scores would be marked old: tell the owner how many and ask, then send it with `small=true` or `small=false` |
| How is it going, or stop | `GET /log`, `POST /stop` |
| Here is the full ad for job 12 | `POST /jobs/12/check` with `{"full_text": "..."}` |
| Match job 12 again | `POST /jobs/12/check` with `{}`. If something is running it is queued (`queued` in `/status`), and up to 5 queued jobs go in one request (`daily.match_queue()`). `POST /jobs/12/cancel` takes it out, or ends its match (`daily.cancel()`) |
| Change what they want | `GET /wants`, change its `text`, and send all of it back: `PATCH /wants` with `{"text": "..."}`. Claude reads it once, and the titles, order, cities and countries follow it. Blocked companies are a separate list: `blocked` (the whole list). To set one without AI: `order`, `work`, `style`, `city` (each the whole list, best first), `titles` (the whole list), `block` or `unblock`. The app's lines in the text follow. The code sorts by it and marks places by it (`rules.line`), not the AI |
| Use another AI model | `PATCH /model` with `{"name": "haiku"}`, `sonnet` or `opus`. Haiku uses the least of their plan, and the rules were tuned with it |
| Write a cover letter for job 12 | `POST /jobs/12/pack` with `{"wish": "..."}` or `{}`, then show it to them (`message`, and form answers in `pack`, in `GET /jobs/12`). It needs the full ad |
| Fit their resume to job 12 | `POST /jobs/12/cv`, then show them `cv.changes` in `GET /jobs/12`. The file is `GET /jobs/12/cv.docx` or `cv.pdf` (and `letter.docx` or `letter.pdf` for the cover letter). It needs the full ad, and their resume: `PUT /cv` with a Word file or its text as the body. For a PDF, `POST /cv/pdf` gives its text and saves nothing: have them check it first |
| Add this job (a whole ad from any site) | `POST /jobs` with `{"text": "..."}`. `result` in `/status` says what was done |
| Job 12: interview, offer, rejected, or I followed up | `POST /jobs/12/outcome` with `{"what": "interview"}` (`offer`, `rejected`, `followed`, or `""` to clear it) |
| Interview practice for job 12 | `POST /jobs/12/prep`, then `prep` in `GET /jobs/12` |
| Anything about notes, blocked companies or what to search for | `POST /ask` with `{"text": "..."}`: the same as typing it in the box, so it uses a little of their plan |
| I want something different, or have a new skill | The same `PATCH /wants` with the changed `text`, saved in `profile.local.md`. Show them the change |
| Here is my new resume | Put its text in `resume.local.md`, without name, email, phone or profile links |
| Update the official figures | They are typed into `OFFICIAL` and `GRADUATE_IT` in `rules.py`, with their dates. The AI only gets them for a question about pay or hiring (`chat.official()`). Look up the newest: graduate pay comes out about June (QILT Graduate Outcomes Survey, national report), job vacancies every three months (ABS), hiring and pay by occupation about once a year (Jobs and Skills Australia). The last two block automated reading, so use search results or ask the owner to open the page. Change a figure and its date together. Nobody else updates them |
| Run it every morning | `PATCH /schedule` with `{"enabled": true, "days": "01234", "time": "05:00", "timezone": "Australia/Melbourne"}` (0 = Monday). If they got jobs under 20 hours before, that run does nothing, so tell them. It never matches jobs |

## Files
| File | Job |
|---|---|
| `alerts.py` | Optional. `mail()` reads SEEK, LinkedIn and Indeed alert emails, also ones forwarded as attachments, straight from a Gmail mailbox, read-only and without AI, once its address and app password are in Settings, Job alert emails. Without that, Claude uses the owner's claude.ai connectors, with only the tools it needs: Gmail for SEEK and LinkedIn alert emails, Indeed for Indeed jobs. Needs its own login, saved in `data/claude` (`python alerts.py login`) |
| `sources.py` | Fetches ads. The only file that contacts job sites directly |
| `rules.py` | No AI. Removes clear fails, scores the rest (order only), adds warnings |
| `judge.py` | Prompts, JSON schemas, and `verdict()`, which turns the AI's marks into a label |
| `cv.py` | The owner's resume: reads the Word file (or a PDF's text, in a separate process with limits), and builds a copy with one job's changes |
| `daily.py` | The run: `fetch()` (`collect()`, then `sort_out()`), by the button or the schedule. `judge_waiting()` matches jobs, `make_pack()`, `make_cv()` and `make_prep()` write things for one job, only when the owner asks. `add_pasted()` saves an ad they pasted in |
| `store.py` | The `jobs` table, what came of each application and when to follow up (`progress()`, no AI), and `notes` (the owner's feedback, sent with every judging request) |
| `app.py` | FastAPI routes, for the dashboard and for you, and the schedule thread |
| `chat.py` | The Ask panel of the dashboard: the AI turns the owner's words into a fixed list of actions, and `act()` in `app.py` does them. To add one, change `DO`, the prompt and `act()` together. `direct()` does a tagged message without AI when it is clear |
| `onboarding.py`, `web/settings/Setup.svelte` | The first-time setup: saves the keys, and has the AI draft the profile from the resume. `python onboarding.py` gets a Claude token. A key can be replaced at any time, but is never shown or returned |
| The `logs` table | For debugging, kept 90 days (`LOG_DAYS`, `LOG_SIZE` in `pipeline/db.py`). `GET /log` leaves out the `source` column (what started it: `page: <button>`, `schedule`, `Ask AI`, `queue` or `another program`), `detail` (an unexpected error in full) and the levels in `HIDDEN`: `ai` (one line for each AI request: model, purpose, items, tokens, time, result), `asked` and `crash`. Read them with SQL. Call `llm.purpose()` before each AI request, give `api()` the button's name, and never log a key, resume, letter, email, chat text or full ad |
| `pipeline/` | Shared code with nothing about jobs in it: `db.py` (logs, schedule, events, backups), `runner.py` (one job at a time, Stop, schedule), `llm.py` (the AI call) |
| `web/page/search.js` | What **Search for ad** looks for, and the bookmarklet that copies a page the owner has open. It runs only when they click it, on that one page, and makes no requests |
| `web/settings/WantsBox.svelte` | The text box in Job preferences, also for the first-time setup, with its example and the prompt to copy for any chatbot. Both only name what the app acts on, so change them with it |
| `web/settings/Settings.svelte` | The Settings window. Job preferences, Resume and Blocked companies are drawn by `web/page/Windows.svelte` |
| `web/settings/About.svelte` | What each setting is for and where its data goes, also for the first-time setup |
| `gemini/box.py` | Runs Google's own Antigravity program for Gemini on the owner's Google AI plan, in its own container. `pipeline/llm.py` swaps files with it in a shared volume. `check()` proves it has no tools, for each new version |
| `web/settings/Provider.svelte` | Pick Claude or Gemini and connect it: in Settings and the first-time setup |
| `web/settings/Connect.svelte` | How to connect Claude, Gemini or Adzuna, or replace a key: in Settings and the first-time setup |
| `web/shared/Notice.svelte` | Every pop-up: errors, and finished matches with their score first. Laid out like Jira's |
| `web/page/diff.js` | Which words changed in a line of the resume |
| `web/App.svelte` | The page: what runs by itself (every `$effect`), and where each part goes |
| `web/page/TopBar.svelte`, `web/page/JobList.svelte`, `web/page/JobPanel.svelte`, `web/page/AskPanel.svelte`, `web/page/Windows.svelte` | One part of the page each. `web/shared/parts.svelte` has the small pieces that more than one of them draws |
| `web/state/` | What those parts share, and what their buttons do: `app` (the server's status, requests, toasts), `view` (the list, filters, ticks, Undo), `panel` (the open job), `prefs` (Settings and the schedule), `chat` (Ask AI), and `text.js` (fixed words, dates and pay). Each is one object, so a part writes `panel.job` or `view.tab`. Put new code with what it's about, not in `App.svelte` |
| `web/lib/` | `web/lib/ui/` is generated shadcn-svelte code: don't edit it, except `sidebar` and `sheet`, which are cut down and changed for the Ask panel (see `sidebar/constants.js`) (add more with `pnpm exec shadcn-svelte add <name>` in the web container) |
| `test_app.py` | Offline tests with made-up ads, and the demo |
| `web/demo/` | The public demo, with no server: `server.js` answers the page's requests in the browser, from made-up jobs in `data.json` and sample files. Its pretend runs copy the real ones, so change them together. `web/main.js` only loads it in `--mode demo`. `functions/` lets in visitors from Australia only |

Private, ignored by git: `.env` (keys), `keys.local.json` (keys typed in the setup, used before those in `.env`), `profile.local.md` (what the owner wants) and `resume.local.md` (made from the resume they added; both sent to the AI, so no name or contact details), `resume.local.docx` (the resume itself, never sent), `settings.local.json` (countries, pay, companies to skip, words to keep out of messages), `data/` (database, backups and `claude/` and `gemini/`, full logins).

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
Public demo, published by hand on Cloudflare Pages. Only when the owner asks:
```bash
docker compose -f compose.dev.yml exec web pnpm exec vite build --mode demo
cd web/demo && npx wrangler pages deploy ../dist --project-name job-search-copilot --branch main   # from here, or functions/ is left out and every country gets in
```
After changing `.env`, run `up -d` again. Saving a `.py` file restarts the server and cuts off a run in progress, so check the log first.

## Don't break these
1. **Rate limits come first.** Collect at most once per 20 hours (`MIN_HOURS`). One request at a time with a pause after each. On 401, 403 or a second 429, leave that source alone until the next run. At most 70 Adzuna requests a run. Jobicy: one request for each country and one for anywhere (it allows one pass an hour). Indeed: 3 searches and `MAX_READ` full ads a run, no retries. Never add parallel requests, extra retries or a way around `MIN_HOURS`. Testing the Adzuna key or the alert mailbox (`try_keys()` in `app.py`, on Save and Test again) is one request or login, at most every `TEST_GAP` seconds, and isn't a run. Check emails (`daily.check_emails()`) is one login, at most every `EMAIL_HOURS`: it never contacts a job site or changes that wait.
2. **An ad is fetched and judged once,** unless the owner asks for it to be checked again, or Indeed or a company site has the full ad for a job saved with only part of it (`daily.add_full()`, once per job, within the same request limits). `store.key()` and `store.fingerprint()` decide what counts as the same ad.
3. **Never scrape** SEEK, LinkedIn, Indeed or Jooble. SEEK and LinkedIn jobs come only from their own alert emails or a page the owner copied and pasted (`alerts.listed()`, which makes no request), Indeed jobs only from its own alert emails or its official connector, which is only for Claude (never connect another AI to it) (both in `alerts.py`). The emails have no ad text, so the AI judges one only after the owner gives you the full ad (`full_text`).
4. **No surprise costs.** Getting new jobs, by hand or by the schedule, never matches them: the owner asks for that. Its only AI use is Indeed's search, and alert emails read by Claude, both off until turned on in Settings. They take turns if both would pass `PRESS` tokens (`daily.connectors()`), and are skipped when a limit is over 80% used (`llm.high()`). It runs on the owner's Claude plan, and no API key is passed on to it. Never switch to or fall back on a paid service.
5. **Ads are untrusted text.** The AI gets them with no tools, inside `<ad>` tags. A request that can choose actions never has an ad's text in it (a test checks this). The dashboard shows them as plain text: never use `{@html}`.
6. **What it writes never makes things up.** `judge.cv_for()` drops a changed resume line if it has a number, skill, name or level of responsibility that the original line doesn't. The name and contact details above the resume's first heading are never sent to the AI (`cv.lines()`). Keep those checks. `judge.pack()` and `judge.prep()` have similar ones. Form answers are always filled in: what the resume and profile don't say (like expected pay) is a guess, marked `guess`, with "Check this" under it. Expected pay is the median of similar saved jobs that state their pay (`rules.usual_pay()`, no AI). If there are under `MIN_PAYS`, it is the official median for new IT graduates (`rules.GRADUATE_IT`) for a junior IT job in Australia, or else the AI's estimate. Skills and experience are never guessed. The owner sends everything themselves.
7. **The code sets the label, not the AI.** The AI only marks requirements. Rules for Good, Fair, Long shot and the verdict are in `judge.verdict()`, and the list order is in `store.listing()` and `judge.rank()`, which is also the percentage on the page (`judge.score()` and `rules.rough()` split it into what helps and what hurts, which must add up to it). The list goes by colour, then percentage, and the owner's job preferences only break ties. Jobs under `store.LOW` percent are listed apart as Low match: `is_low()` works it out each time, and their saved status stays `new`. The page shows the verdicts as green, amber and red, and calls them Good, Fair and Poor match, which isn't the saved label. `judge.marked_down()` says why a job is a poor match. What a site that copies ads adds is taken out (`sources.ADDED`). If some is left (`rules.COPIED`), the job is still matched, with a warning beside it. A job with no verdict shows no percentage. One with verdict `open`, or one with only part of its ad and no match yet, shows an estimate (a dashed outline and a question mark, see `estimate()` in `web/state/text.js`), from fixed checks in `rules.rough()`: it is never saved, and only something the ad does say makes it red. After a change there, saved answers are scored again when the app starts, without AI. Verdict `open` means the ad was cut off before its requirements: never mix it with a real "maybe".
8. **Adzuna gives extracts only,** and alert emails only titles. Those jobs are never matched with AI (`judge.extract()`): they show the free estimate until you are given the full ad. Its terms need closed ads removed, and ask for the "Jobs by Adzuna" link in the open job, and a "Jobsworth" one if Adzuna guessed the pay: keep both. Jobicy needs its credit link kept, and "Open ad" to go to its own page.
9. **There is no login.** It's open to this computer only, unless `BIND=0.0.0.0` is in `.env`. Then anyone on that network can change what the owner can, also replace a key.
10. **`pipeline/` never imports the app's own files** (a test checks this), so it can be reused by another app later.
11. **This repo is public, and privacy comes first.** Nothing personal goes in code, tests, docs or commit messages: preferences belong in `settings.local.json` and `profile.local.md`. Check what is staged before every commit.
12. **Never** print, log or return keys, push, or run a live collection or AI batch unless the owner asks.

13. **The Gemini API key only gets public job ads** (`llm.split()`, `judge._public()`), whichever AI runs the app, as on a free key Google may use what it gets and people may read it. Gemini only gets the resume, preferences and messages when the owner picks it in AI provider and signs in with Google, where the app says so first. Then nothing may need Claude, and Indeed is off. If the key fails once while matching, for any reason, the AI in use reads those ads and matches them in one request, and the next match tries the key again. If the AI in use is out of quota, the jobs wait: never use the key instead.
14. **Google's program stays locked in** (`gemini/box.py`): never give it tools, the app's files or its network, never use its login anywhere else, never use `--dangerously-skip-permissions`, and never turn on paid credits (`useG1Credits`). Google's terms allow running it from other tools, but not as a plain engine for them, so the owner takes that risk by signing in.

## How to
- **Leave notes for whoever is next:** where logic isn't obvious, add a short comment on how it works and why it is that way, and update it when the logic changes. Never repeat the code, and put nothing personal in it.
- **Change a rule:** edit `rules.py`, add a made-up ad for it to `test_app.py`. Jobs already saved keep their old result.
- **Change what the AI is asked:** edit `judge.py` and its schema together, and raise `PROMPT_VERSION`. Then run `python test_app.py check-ai` in the container (real AI, uses the owner's plan, so ask first): it judges the ads in `data/eval.json` again and compares them with verdicts checked by hand. Jobs already judged aren't redone.
- **Add a job source:** write `name(net, days, out, log)` in `sources.py`. Use `net.get()` for every request, append ads with the same fields as `himalayas_ad()`, return True only if everything worked. Add it to `steps` in `daily.collect()` and to `FakeNet` in the tests. Check the site's terms and limits first.
- **Add another AI:** write a class like `Claude` in `pipeline/llm.py` and add it to `PROVIDERS`: its models then show in the menu, and every label, amount and the usage ring follow it. Its `ask()` calls `count()`. Never show an AI's name, or its plan's, in the rest of the app: say "AI". The exceptions are Settings, an error that can't be fixed without knowing which one failed (a login or the Gemini key), the first-time setup and `web/settings/Connect.svelte`, which say how to connect each one, and `alerts.py`, which always needs Claude for its connectors. Raise `Busy` when it's out of quota, so waiting jobs are kept. Tell the owner what it costs first.
- **Add a column to `jobs`:** `CREATE TABLE IF NOT EXISTS` won't change an existing database, so also add an `ALTER TABLE` in `store.init()`.

## When something is wrong
| You see | Look at |
|---|---|
| "Claude has no login", or it refused the login | The token. The owner makes one with `docker compose -f compose.dev.yml exec api python onboarding.py` and saves it in Settings, AI provider; it lasts a year |
| Indeed can't be turned on in Settings | The connector login: `docker compose -f compose.dev.yml exec api python alerts.py login` |
| "busy or at its limit" | Normal. The jobs are saved, so match them later |
| "refused the key" from Adzuna | The Adzuna keys, in Settings, Adzuna |
| A company's job board fails every day | It moved or was renamed: fix or remove it in `BOARDS` |
| "sent something unexpected" | The site changed its format: compare with `*_ad()` in `sources.py` |
| A job stays "Not matched yet" | Nobody asked to match it, or 3 failed tries (`tries` in the `jobs` table) |
| A job says "Weak match" | The rules score it too low to spend AI on (`rules.weak()`). The owner can still ask for a check |
| A good job was removed | The Removed tab shows the rule. "Move to review" brings it back, then fix the rule |

## Everything runs in Docker
No cron jobs, scripts or logins on the computer itself, unless the owner says so.

## Code style
The app says "resume", not "CV". Code and saved data still use `cv`. Text that people see is as simple as possible: everyday words, short sentences with one idea each, and only what they need to act. **A description is one sentence of about 10 words, and only if the label doesn't already say it.** Never cut a warning about what is sent, what uses tokens or what can't be undone.

**Prefer plain code, free public data or a well-kept free library over AI, without being asked.** AI is for judging fit and writing. Small, plain and readable: the owner wants to follow every line. Few packages, no new files without a reason, Australian English, `pnpm` not `npm`. Run the tests before saying it works, and say what you didn't test.

## Not built yet
- **Indeed's alert emails have never been seen** (`MAIL_SENDERS` and `MAIL_LINKS` in `alerts.py`): their addresses and links are from memory. SEEK's and LinkedIn's were checked against real ones in December 2026. When a real Indeed one comes, check the log: it says when an email had no jobs it could find.
- **Matching with a Gemini key** (`judge._two_steps()`) hasn't been compared with `check-ai`, and has no tests. Gemini has never run the app signed in, and `Gemini.keep_limits()` guesses the shape of `agy usage --json`. Neither do the key's save, test and remove.
- Suggesting rule changes from skipped jobs. Wait for about 50 decisions.
- Moving `pipeline/` to its own repo. Wait until a second app needs it.
