<script>
  import { Button } from "$lib/ui/button"
  import { Input } from "$lib/ui/input"
  import * as Item from "$lib/ui/item"
  import * as Resizable from "$lib/ui/resizable"
  import * as Sidebar from "$lib/ui/sidebar"
  import { Switch } from "$lib/ui/switch"
  import { tick, untrack } from "svelte"
  import { toast } from "svelte-sonner"
  import { Toaster } from "./lib/ui/sonner/index.js"
  import Notice from "./Notice.svelte"
  import { Dialog, DropdownMenu, Popover, ScrollArea } from "bits-ui"
  import Setup from "./Setup.svelte"
  import SettingsWindow from "./Settings.svelte"
  import { diff, moved } from "./diff.js"
  import { bookmarklet, searchFor } from "./search.js"
  import Spinner from "./Spinner.svelte"
  import WantsBox from "./WantsBox.svelte"
  import ArrowUp from "@lucide/svelte/icons/arrow-up"
  import Bookmark from "@lucide/svelte/icons/bookmark"
  import Calculator from "@lucide/svelte/icons/calculator"
  import CalendarClock from "@lucide/svelte/icons/calendar-clock"
  import Check from "@lucide/svelte/icons/check"
  import Clock from "@lucide/svelte/icons/clock"
  import ChevronDown from "@lucide/svelte/icons/chevron-down"
  import ChevronRight from "@lucide/svelte/icons/chevron-right"
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical"
  import ExternalLink from "@lucide/svelte/icons/external-link"
  import Info from "@lucide/svelte/icons/info"
  import Minus from "@lucide/svelte/icons/minus"
  import Plus from "@lucide/svelte/icons/plus"
  import RefreshCw from "@lucide/svelte/icons/refresh-cw"
  import Settings from "@lucide/svelte/icons/settings"
  import Sparkles from "@lucide/svelte/icons/sparkles"
  import TriangleAlert from "@lucide/svelte/icons/triangle-alert"
  import X from "@lucide/svelte/icons/x"
  import { MediaQuery } from "svelte/reactivity"

  const ROW = "flex h-9 cursor-pointer items-center gap-2.5 rounded-lg px-2.5 outline-none select-none data-highlighted:bg-foreground/10" // a row of the menus above the list
  const TABS = { new: "To review", low: "Low match", applied: "Applied", skipped: "Skipped", removed: "Removed", closed: "Closed" }
  const MARKS = { met: ["✓", "text-success"], partly: ["~", "text-warning"], missing: ["✗", "text-destructive"] }
  const VERDICTS = { apply: ["Good match", "bg-success/15 text-success"], maybe: ["Fair match", "bg-warning/15 text-warning"], open: ["Needs full ad", "bg-primary/15 text-link"], skip: ["Poor match", "bg-destructive/15 text-destructive"] }
  // where jobs are fetched from: the name saved with each job, and the one shown
  const SOURCES = { "Company site": "Company sites", Himalayas: "Himalayas", Jobicy: "Jobicy", Adzuna: "Adzuna", "SEEK email": "SEEK", "LinkedIn email": "LinkedIn", "Indeed email": "Indeed", Indeed: "Indeed", Pasted: "Added by you" }
  const OUTCOMES = { interview: "Interview", offer: "Offer", rejected: "Rejected" }
  const OLD = 21 // days: the job may be filled
  const muted = "text-muted-foreground"
  const wide = new MediaQuery("min-width: 768px") // the list and the job side by side, or one at a time on a phone

  let tab = $state("new")
  const toReview = $derived(tab === "new" || tab === "low") // not decided yet. Low match: see is_low() in store.py
  let jobs = $state([])
  let openId = $state(null) // job picked in the list
  let job = $state(null) // that job in full
  let shown = $state(null) // job numbers Claude was asked to show, in order. null = all
  let status = $state({ counts: {} })
  let ticked = $state.raw(new Set()) // ids of the jobs ticked in the list
  let tickMenuOpen = $state(false) // its hover text would cover the open menu
  let lastTick = null // where a Shift-click starts
  let skipping = $state(false) // the ticked jobs are being skipped
  let error = $state("")
  let said = $state([]) // what you asked and what the app answered: { you, app }
  let typed = $state("")
  let asking = $state(false)
  let askOpen = $state(false) // the Ask panel beside the jobs
  let askButton = $state(null)
  let allIdeas = $state(false) // every ready-made question is shown, not only the first few
  $effect(() => {
    if (askOpen) tick().then(() => setTimeout(() => box?.focus({ preventScroll: true })))
  })
  function closeAsk() {
    askOpen = false
    askButton?.focus()
  }
  const canSend = $derived(!!(typed.trim() || value) && !asking && !status.demo)
  // no AI's name is shown outside Settings. What is said about each button that uses AI: it also has the sparkles icon, ai(). The amount is what it used last time with this model, if known
  const amount = (n) => (n ? `, ~${n < 10000 ? Math.max(1, Math.round(n / 1000)) : Math.round(n / 10000) * 10}k tokens` : "")
  const uses = (n) => `Uses AI${amount(n)}`
  const used = $derived(status.ai?.uses ?? {}) // { what it does: tokens }. batch: for each job
  const getting = $derived(status.running && status.step === "Getting new jobs") // the step's name in daily.py
  const otherRun = $derived(status.running && !getting && !checking && !matching && !busyWith && !matchIds(status).length) // one whose progress shows nowhere else, so it's in the top bar
  const matching = $derived(status.running && status.total > 0) // several jobs to the resume
  // while a button's work runs, that button shows it, in the same spot (see busy()), and nothing else does
  const busyWith = $derived(status.running && news?.running && news.id === openId ? news.path : "") // what the open job waits for: pack, cv or prep
  // matches go by job, not by run, as several can wait: the server says which it's reading and which are queued
  const matchIds = (s) => [...(s.matching ?? []), ...(s.queued ?? [])]
  const matchingHere = $derived(!!openId && !!status.matching?.includes(openId)) // the open one
  const queuedHere = $derived(!matchingHere && !!openId && !!status.queued?.includes(openId))
  let pastedIn = $state(null) // the job whose full ad was just sent, and is still in its box
  const checking = $derived(status.running && status.step === "Checking emails") // the same
  const WAIT = "Waits 20 hours so job sites don't block you."
  // no amount here, as it varies too much from run to run
  // the model menu, from the least of the plan used to the most. Models of a second AI in it need their names, to tell them apart
  const tiers = $derived(Object.keys(status.models ?? {}).length === 3 ? ["Light", "Standard", "Strong"] : [])
  // ready-made starts for a message. Each is a tag inside the box
  const PRESETS = {
    block: { tag: "Block", hint: "company name", title: "Hide this company's jobs" },
  }
  // what can be typed or pasted in an open job. ad: it's for a full ad
  const FORMS = {
    check: { hint: "Paste the full ad for a real score (optional)", ad: true, send: "Match to my resume", title: "See how well this job suits you", ai: true },
    feedback: { help: 'What do you like or dislike? To use it for every job, write a rule, such as "No more night shifts".', hint: "Too much support work", max: 500, send: "Save feedback", title: "Later matching uses it" },
  }
  let form = $state("") // the one that is open
  let written = $state("") // what is in it
  let unsent = {} // feedback that was typed but not saved: { id: the job's, text }
  let area = $state()
  let news = $state(null) // how the last thing written for a job went: { id, title, path, running, failed: why }
  let saving = $state(false) // the Word file is being made
  let doc = $state("") // the one that is open: letter, cv or answers
  const DOCS = { letter: { name: "Cover letter", path: "pack" }, cv: { name: "Resume", path: "cv" }, answers: { name: "Form answers", path: "pack" } }
  const WRITTEN = { pack: "Cover letter", cv: "Resume", prep: "Interview practice" } // by the path that writes it
  const unsure = (a) => a.guess || a.answer.includes("Decide this yourself") // the second: from before every answer was filled in
  let cvText = $state("") // your resume, pasted
  let cvFile = $state(null) // or a Word file of it, chosen but not saved yet
  let cvSaved = $state("") // the text of the saved one, as the AI gets it
  let cvAsk = $state("") // what replacing the resume does to the match scores, while it asks
  let smallEdit = $state(false) // the new one is nearly the same, so its match scores still count
  let replacing = $state(false) // the saved one is being replaced
  let pdf = $state("") // "reading" a PDF of it, or "read": its text is in cvText for you to check
  let picker = $state() // the hidden file input for it
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
  const ZONES = [...new Set([Intl.DateTimeFormat().resolvedOptions().timeZone, ...Intl.supportedValuesOf("timeZone")])] // this device's first
  let schedule = $state(null) // when it runs by itself
  let scheduleOpen = $state(false)
  const phone = new MediaQuery("width < 40rem") // the same width as sm: in the classes
  let moreButton = $state(null) // the three-dot menu, only on a phone
  let afterMenu = null // what was picked in it. It opens once the menu has closed, or the menu would take the focus back and close it
  const openSchedule = () => ((scheduleOpen = true), loadSchedule())
  const loadSchedule = () => attempt(async () => (schedule = await api("/schedule")))
  let cut = $state(null) // what was taken out of a pasted page: { count, raw, inJob, wrong, copied, listed: jobs the page links to, html }
  let adding = $state(false) // the window to add a job is open
  let pasted = $state("") // what is in it
  let pasteBox = $state()
  let preset = $state("") // the first tag in the box
  let value = $state("") // the second one, like a company's name
  const chosen = $derived(PRESETS[preset])
  let box = $state()
  let opening = null // job to open once its tab has loaded
  const cutOff = $derived(!!job && !job.full_text && (job.source === "Adzuna" || job.source.endsWith(" email"))) // only part of the ad is known
  const shownForm = $derived(form || ((cutOff || job?.copied || ((matchingHere || queuedHere) && pastedIn === openId)) && !status.demo ? "check" : "")) // the box to show: with no full ad, the one to paste it in is always there
  const redo = $derived(toReview && job?.old ? job.old : {}) // what is old in the open job. Not once applied: what was sent stays as it is
  const isCopy = (text) => !!status.copy_site && new RegExp(status.copy_site.words, "i").test(text) // still has text that a site that copies ads added
  const copyHere = $derived(shownForm === "check" && written.trim() ? isCopy(written) : !!job?.copied) // the pasted ad, or else the saved one
  const cantWrite = $derived(status.running || status.demo || !status.cv || cutOff)
  let copied = $state("") // which part was just copied
  let uncopied = $state("") // text the browser wouldn't copy, to show instead

  // the filters above the list, as in LinkedIn's job search. The browser remembers them. Work type and City are lists, as several can be ticked: a job passes with any of them.
  // "" in those lists is "Not stated": jobs whose ad doesn't say, as putting them under another choice would be a guess
  // a list the AI picked (shown) is shown whole, and the filters stay saved for after it
  const FILTERS = {
    how: { label: "Work type", many: true, fits: (j, v) => (j.style || "") === v },
    city: { label: "City", many: true, fits: (j, v) => (j.city || "") === v },
    days: { label: "Date posted", fits: (j, v) => !v || (!!j.posted && daysSince(j.posted) <= +v) },
  }
  const WITHIN = { "": "Any time", 3: "Past 3 days", 7: "Past week", 14: "Past 2 weeks" }
  const NONE = { how: [], city: [], days: "" }
  const savedFilters = () => {
    let saved = {}
    try { saved = JSON.parse(localStorage.filters) } catch { saved = { how: localStorage.how } } // how: from before there were three
    const list = (v) => (Array.isArray(v) ? v : v ? [v] : []) // one word: from before several could be ticked
    return { how: list(saved?.how), city: list(saved?.city), days: saved?.days || "" }
  }
  let filters = $state(savedFilters())
  $effect(() => void (localStorage.filters = JSON.stringify(filters)))
  const filtered = $derived(!!shown || Object.values(filters).some((v) => v.length))
  const passes = (j, but) => Object.entries(FILTERS).every(([name, f]) => name === but || !filters[name].length || [filters[name]].flat().some((v) => f.fits(j, v)))
  // what each menu offers: [value, name, how many jobs it would leave with the other filters on]
  const choices = (name) => {
    const found = jobs.filter((j) => passes(j, name)), count = (v) => found.filter((j) => FILTERS[name].fits(j, v)).length
    const all = name === "days" ? ["", "3", "7", "14"] : name === "how" ? ["Remote", "Hybrid", "On-site", ""] : [...[...new Set([...jobs.map((j) => j.city), ...filters.city].filter(Boolean))].sort(), ""]
    return all.map((v) => [v, name === "days" ? WITHIN[v] : v || "Not stated", count(v)])
  }
  const picked = (name) => (shown ? NONE[name] : filters[name])
  const setFilter = (name, value) => ((filters[name] = value), (shown = null))
  const toggle = (name, v, on) => setFilter(name, on ? [...picked(name), v] : picked(name).filter((x) => x !== v))
  // what a pill says, as on eBay: its name and how many are ticked, like "City (1)", or the choice itself if only one can be picked: https://playbook.ebay.com/design-system/components/filter-chip
  const pill = (name) => {
    const now = picked(name), { label, many } = FILTERS[name]
    return !now.length ? label : many ? `${label} (${now.length})` : WITHIN[now]
  }
  // an ordinary mouse wheel only goes up and down, so over the filters it moves them sideways. At either end, or if they all fit, the page gets it as usual
  function wheelAcross(e) {
    if (e.ctrlKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return // zooming, or already sideways
    const el = e.currentTarget, before = el.scrollLeft
    el.scrollLeft += e.deltaMode ? e.deltaY * 20 : e.deltaY // deltaMode: counted in lines, as Firefox may do
    if (el.scrollLeft !== before) e.preventDefault()
  }
  const visible = $derived(shown ? shown.map((id) => jobs.find((j) => j.id === id)).filter(Boolean) : jobs.filter((j) => passes(j)))

  // ticking jobs, as in Gmail's inbox. Only ticked jobs that are in the shown list count, and another list or filter clears them, so nothing happens to a job you can't see
  const tickedJobs = $derived(toReview ? visible.filter((j) => ticked.has(j.id)) : [])
  const canMatch = (j) => (j.ready || j.old) && !matchIds(status).includes(j.id) // see can_match() in store.py. old: its score is from an older resume
  const matchable = $derived(tickedJobs.filter(canMatch).slice(0, status.batch ?? 0)) // as many as one run does
  const matchIn = $derived(new Set(matchable.map((j) => j.id)))
  // Match leaves this job out, ticked or not, as its full ad isn't saved. Its row says "Full ad missing"
  function needsAd(j) {
    if (canMatch(j) || matchIds(status).includes(j.id)) return false
    const part = !j.has_full && !j.full_text && (j.source === "Adzuna" || j.source.endsWith(" email")) // as extract() in judge.py
    return !j.verdict || j.verdict === "open" || part
  }
  // why Match leaves a ticked job out, or "". Its tick is green then, as Skip still works on it, so there are as many pink ticks as the button says
  function leftOut(j) {
    if (!ticked.has(j.id) || matchIn.has(j.id)) return ""
    if (canMatch(j)) return `Over the limit of ${status.batch} for one go`
    if (matchIds(status).includes(j.id)) return "Already matching"
    return needsAd(j) ? "Needs the full ad to match" : "Already matched"
  }
  const untick = () => ((ticked = new Set()), (lastTick = null))
  const tickAll = (list) => ((ticked = new Set(list.map((j) => j.id))), (lastTick = null))
  $effect(() => {
    void [tab, shown, JSON.stringify(filters)]
    untrack(untick)
  })
  // with Shift, every job from the last one ticked to this one
  function tickJob(e, id) {
    const ids = visible.map((j) => j.id), to = ids.indexOf(id), from = e.shiftKey ? ids.indexOf(lastTick) : -1
    const on = !ticked.has(id), now = new Set(ticked)
    for (const i of from < 0 ? [id] : ids.slice(Math.min(from, to), Math.max(from, to) + 1)) on ? now.add(i) : now.delete(i)
    ticked = now
    lastTick = id
  }
  // on the button: how many will run, or why none can
  const matchLabel = $derived(matchable.length ? `Match ${matchable.length}${matchable.length < tickedJobs.length ? ` of ${tickedJobs.length}` : ""}` : tickedJobs.some((j) => matchIds(status).includes(j.id)) ? "Already matching" : tickedJobs.every(hasScore) ? "Already matched" : tickedJobs.some(hasScore) ? "None to match" : "Needs full ad")
  const matchTitle = $derived(!matchable.length ? "Needs the full ad, and no score from your current resume" : `${matchable.length === tickedJobs.length ? "" : tickedJobs.filter(canMatch).length > matchable.length ? `At most ${status.batch} a run. ` : "Leaves out jobs already matched or without the full ad. "}${uses((used.batch ?? 0) * matchable.length)}`)
  const matchTicked = async () => {
    await run(`Match ${matchable.length} job${matchable.length === 1 ? "" : "s"}`, "/judge", { jobs: matchable.map((j) => j.id) })
    if (!error) untick()
  }

  async function api(path, method = "GET", body) {
    const r = await fetch("/api" + path, { method, headers: body && { "Content-Type": "application/json" }, body: body && JSON.stringify(body) }).catch(() => ({ ok: false, json: async () => ({}) }))
    const data = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The app isn't answering. Try again soon")
    return data
  }

  // run something and show its error, if any
  async function attempt(work) {
    try {
      error = ""
      return await work()
    } catch (e) {
      error = e.message
    }
  }

  // every alert is a toast that goes by itself, and several stack, as in https://sonner.emilkowal.ski. Notice.svelte draws it: kind is done, warning or error (the default).
  // An open window or the setup shows its own error, beside what caused it
  const LOST = "Can't reach the app"
  const notice = (componentProps, more = {}) => toast.custom(Notice, { ...more, componentProps })
  $effect(() => {
    const text = error
    // untrack: a toast changes the list of toasts it also reads, which would start this again without end
    untrack(() => {
      if (text !== LOST) toast.dismiss(LOST)
      if (!text || doc || settings || adding || uncopied || status.setup) return
      // without a connection nothing on the page is current, so that one stays until it's back
      notice({ title: text }, text === LOST ? { id: LOST, duration: Infinity } : {})
    })
  })
  // what went wrong in a run: once for each problem in this browser, not again after a refresh. A job that couldn't be matched says why itself
  $effect(() => {
    const { problem, problem_at: at } = status
    if (!problem || !at || localStorage.problemSeen === String(at)) return
    localStorage.problemSeen = at
    untrack(() => notice({ kind: "warning", title: problem }))
  })
  // finished matches: one toast for those that ended together, with the best one. Only what ends while the page is open
  let reported = null
  $effect(() => {
    const reports = status.reports
    if (reports) untrack(() => showReports(reports))
  })
  function showReports(reports) {
    const last = reports.at(-1)?.at ?? 0
    for (const r of reported === null ? [] : reports.filter((r) => r.at > reported)) {
      const open = openAction(r.id)
      if (r.why) {
        notice({ title: r.count > 1 ? `${r.count} jobs couldn't be matched` : `Couldn't match ${r.title}`, text: r.why, action: open })
        continue
      }
      // the same labels as in the list: an ad that can't be scored has an estimate, dashed, and says why
      const known = r.verdict === "open" ? r.rough : r
      const score = known ? { text: `${known.rank}% match${r.verdict === "open" ? "?" : ""}`, look: r.verdict === "open" ? `${DASHED} ${OUTLINE[known.verdict]}` : VERDICTS[r.verdict][1] } : { text: VERDICTS[r.verdict][0], look: VERDICTS[r.verdict][1] }
      const note = r.copied ? status.copy_site.text : r.verdict !== "open" ? "" : "Too little in the ad to score. Paste the full ad."
      notice({ title: r.title, text: r.company, note, action: open, score: { ...score, more: r.count > 1 ? `Best of ${r.count} matched` : "" } })
    }
    reported = Math.max(reported ?? 0, last)
  }
  const openAction = (id) => ({ label: "Open", title: "Show this job", run: (e, close) => (openMatched(id), close()) })
  // its new score may have put it in another list. The filters stay as they are
  const openMatched = (id) =>
    attempt(async () => {
      if (jobs.some((j) => j.id === id)) return pick(id)
      const found = await api(`/jobs/${id}`)
      const name = found.status === "new" && (await api("/jobs?status=low")).some((j) => j.id === id) ? "low" : found.status
      if (name === tab) pick(id)
      else [opening, tab] = [id, name]
    })

  // still: keep the order on the page, so jobs don't jump while they are matched. They are sorted by their new scores when it ends
  async function load(name = tab, still = false) {
    const found = await api(`/jobs?status=${name}`)
    if (still) {
      const at = new Map(jobs.map((j, i) => [j.id, i])), place = (j) => at.get(j.id) ?? jobs.length
      found.sort((a, b) => place(a) - place(b))
    }
    if (name === tab) jobs = found // the tab may have changed while loading
  }

  async function poll() {
    try {
      const now = await api("/status")
      const before = status, was = status.running, counts = JSON.stringify(status.counts) // read now, as another check may have come back first
      status = now
      if (status.running || was || JSON.stringify(status.counts) !== counts) await load(tab, matching || matchIds(status).length > 0) // the assistant may have changed something.
      // Nothing moves while jobs are matched or queued: a pasted ad takes away its estimate, and so its place, so its row would jump far down the list instead of showing Queued
      const ended = was && (!status.running || status.id !== before.id) // another may have started since
      const matched = !!openId && matchIds(before).includes(openId) && !matchIds(status).includes(openId)
      if (matched && pastedIn === openId) {
        if (status.match_failed?.[openId] || status.stop) form = "check" // keep the box open with its text, to try again
        else openForm("")
        pastedIn = null
      }
      if (ended && news?.running) {
        news = { ...news, running: false, failed: status.failed }
        // a failure is in status.problem, which has its own toast. An open document says "Done" itself
        if (!status.failed && !status.stop && !(doc && news.id === openId)) notice({ kind: "done", title: `${WRITTEN[news.path]} ready`, text: news.title, action: news.id === openId ? null : openAction(news.id) })
      } else if (ended) {
        const text = status.result?.text
        if (text && text !== before.result?.text) notice({ kind: text.startsWith("Not added") ? "warning" : "done", title: text }) // the same text: left from an earlier run
        if (said.length && (text || before.total || !matchIds(before).length)) said.push({ you: "", app: status.problem || "Finished." })
      }
      if (was && !status.running && status.result?.job) {
        if (tab === "new") pick(status.result.job)
        else [opening, tab] = [status.result.job, "new"]
      }
      if ((ended || matched) && openId) {
        const id = openId, found = await api(`/jobs/${id}`)
        if (id === openId) job = found
      }
      if (error === LOST) error = ""
    } catch {
      error = LOST
    }
  }

  $effect(() => {
    poll()
    const timer = setInterval(poll, 3000)
    return () => clearInterval(timer)
  })
  $effect(() => {
    const name = tab
    openId = opening
    opening = null
    attempt(() => load(name))
  })
  $effect(() => {
    const id = openId
    if (untrack(() => preset)) preset = value = typed = "" // it was about the other job
    form = written = doc = ""
    cut = pastedIn = null
    if (!id) return void (job = null)
    attempt(async () => {
      const found = await api(`/jobs/${id}`)
      if (id !== openId) return
      job = found
    })
  })
  function pick(id) {
    openId = id
    copied = ""
    requestAnimationFrame(() => document.getElementById(`job-${id}`)?.scrollIntoView({ block: "nearest" }))
  }

  function move(step) {
    const at = visible.findIndex((j) => j.id === openId)
    const next = visible[at < 0 ? 0 : Math.min(visible.length - 1, Math.max(0, at + step))]
    if (next) pick(next.id)
  }

  // It is saved at once, so closing the page keeps it. Undo is a second save that puts the old status, and time, back.
  // save the decision and go to the next job. chosen: one in the list, which may not be open
  const decide = (to, chosen = job?.id === openId ? job : null) =>
    attempt(async () => {
      if (!chosen) return
      const { id, decided_at, title } = chosen, open = openId === id
      const at = visible.findIndex((j) => j.id === id)
      const next = visible[at + 1] ?? visible[at - 1]
      await api(`/jobs/${id}`, "POST", to === "new" ? { status: to, keep: true } : { status: to })
      offerUndo({ ids: [id], to, was: tab, at: decided_at, open }, { applied: "Marked as applied", skipped: "Job skipped", new: "Moved to review" }[to], title)
      jobs = jobs.filter((j) => j.id !== id)
      if (openId === id) next ? pick(next.id) : (openId = null)
      status = await api("/status")
      return next
    })
  // Skip in the list. With the keyboard, go on to the next job's
  async function skipHere(e, j) {
    const next = await decide("skipped", j)
    if (e.detail === 0 && next) tick().then(() => document.querySelector(`#job-${next.id} [data-open]`)?.focus())
  }

  // Skip all ticked jobs, with one Undo for them. If one fails, the ones before it are still skipped and can be undone
  const skipTicked = () =>
    attempt(async () => {
      const list = tickedJobs, done = []
      skipping = true
      try {
        for (const { id } of list) {
          await api(`/jobs/${id}`, "POST", { status: "skipped" })
          done.push(id)
        }
      } finally {
        skipping = false
        if (done.length) {
          offerUndo({ ids: done, to: "skipped", was: tab }, done.length === 1 ? "Job skipped" : `${done.length} jobs skipped`, done.length === 1 ? list[0].title : "")
          jobs = jobs.filter((j) => !done.includes(j.id))
          untick()
          if (done.includes(openId)) openId = null
        }
      }
      await load()
      status = await api("/status")
    })

  // Each decision has its own toast, which remembers what it did, so any of them can be undone, in any order.
  // decision: { ids, to, was: the list they were in, at: when they were decided before, open: it was the open job }
  const lastOf = new Map() // job id -> its newest decision
  function offerUndo(decision, title, text) {
    const older = new Set(decision.ids.map((id) => lastOf.get(id)).filter(Boolean))
    for (const id of decision.ids) lastOf.set(id, decision)
    // an older Undo would overwrite this newer decision, so its toast goes once it has no other jobs left
    for (const old of older) if (!old.ids.some((id) => lastOf.get(id) === old)) toast.dismiss(old.toast)
    const many = decision.ids.length > 1
    decision.toast = notice({ kind: "done", title, text, action: { label: "Undo", title: many ? "Put these jobs back" : "Put this job back", run: (e, close) => takeBack(decision, e, close) } }, { duration: 10000 })
  }
  const takeBack = (decision, e, close) =>
    attempt(async () => {
      const { to, was, at, open } = decision, ids = decision.ids.filter((id) => lastOf.get(id) === decision)
      for (const id of ids) await api(`/jobs/${id}`, "POST", ["applied", "skipped"].includes(was) ? { status: was, at } : to === "new" ? { status: "new", keep: false } : { status: "new" })
      for (const id of ids) lastOf.delete(id)
      close()
      await load()
      status = await api("/status")
      const [id] = ids
      if (open && jobs.some((j) => j.id === id)) pick(id)
      if (e.detail === 0) tick().then(() => document.querySelector(`#job-${id} [data-open]`)?.focus()) // pressed with the keyboard
    })

  // a button that starts something straight away, without asking Claude what it means
  const run = (name, path, body) =>
    attempt(async () => {
      await api(path, "POST", body)
      status.running = true // so even a very quick one is reported when it ends
      said = [...said, { you: name, app: "Started. Takes a few minutes." }]
      adding = false
      await poll()
    })
  // how it went is shown inside Get new jobs
  const checkEmails = () =>
    attempt(async () => {
      await api("/emails", "POST")
      Object.assign(status, { running: true, step: "Checking emails" })
      await poll()
    })
  // the same for the open job: how it goes is shown there
  const runHere = (path, body = {}) =>
    attempt(async () => {
      const id = openId
      await api(`/jobs/${id}/${path}`, "POST", body)
      status.running = true
      news = { id, title: job.title, path, running: true }
      copied = ""
      openForm("")
      await poll()
    })
  // match the open job. It starts now, or waits in the queue if something else is running
  const match = (body = {}) =>
    attempt(async () => {
      const id = openId
      await api(`/jobs/${id}/check`, "POST", body)
      if (id === openId) {
        copied = ""
        if (body.full_text) pastedIn = id // a pasted ad stays in its box, greyed out, until it's matched
        else openForm("")
      }
      Object.assign(status, { running: true, queued: [...(status.queued ?? []), id] })
      if (status.match_failed) delete status.match_failed[id]
      await poll()
    })
  const cancelMatch = () =>
    attempt(async () => {
      const id = openId
      await api(`/jobs/${id}/cancel`, "POST")
      for (const list of ["matching", "queued"]) status[list] = (status[list] ?? []).filter((i) => i !== id)
      if (pastedIn === id) [form, pastedIn] = ["check", null] // the text stays
      const found = await api(`/jobs/${id}`)
      if (id === openId) job = found
      await poll()
    })
  function openForm(name) {
    form = name
    written = name === "feedback" && unsent.id === openId ? unsent.text : ""
    cut = null
    if (name) tick().then(() => area?.focus())
  }
  function closeFeedback() {
    unsent = { id: openId, text: written }
    openForm("")
  }
  const sendForm = () => {
    const text = written.trim()
    if (!text || (shownForm === "check" && (matchingHere || queuedHere))) return
    if (shownForm === "check") return match({ full_text: text })
    attempt(async () => {
      const id = openId, { title } = job
      const { reply } = await api("/ask", "POST", { text, tag: "feedback", job: id, history: [] })
      notice(reply.startsWith("Noted") ? { kind: "done", title: "Feedback saved", text: title } : { kind: "warning", title: reply })
      unsent = {}
      openForm("")
      const found = await api(`/jobs/${id}`)
      if (id === openId) job = found
    })
  }
  // put a pasted page in its box, then swap it for only the ad. If that fails, the whole copy still works
  async function pasteAd(e, inJob) {
    const text = e.clipboardData.getData("text/plain").replaceAll("\r\n", "\n"), copy = e.clipboardData.getData("text/html")
    const html = copy.length < 3e6 ? copy : copy.replace(/ style="[^"]*"/g, "") // mostly styling, in a big page
    e.preventDefault()
    const raw = text.slice(0, 30000), put = (t) => (inJob ? (written = t) : (pasted = t))
    put(raw)
    cut = null
    try {
      const found = await api("/clean", "POST", { text: text.slice(0, 3e6), html: html.length < 3e6 ? html : "", job: inJob ? openId : null })
      const ad = found.text.slice(0, 30000), count = text.length - ad.length
      if (!ad || (inJob ? written : pasted) !== raw) return
      const results = !inJob && found.listed >= 8 // a page of search results, not an ad
      put(results ? "" : ad)
      if (count > 50 || !found.right || found.copied || found.listed > 1) cut = { count: results ? 0 : count, raw, inJob, wrong: !found.right, copied: found.copied, listed: found.listed > 1 ? found.listed : 0, html }
    } catch {}
  }
  const setModel = (name) =>
    attempt(async () => {
      await api("/model", "PATCH", { name })
      status.model = name
    })
  const addListed = (html) => {
    cut = null
    run("Add jobs from a page", "/jobs/page", { html })
  }
  // fetched rather than linked to, so a problem is shown here instead of being saved as a file
  const download = (what) =>
    attempt(async () => {
      saving = true
      try {
        const answer = await fetch(`/api/jobs/${openId}/${what}.docx`)
        if (!answer.ok) throw new Error((await answer.json()).detail ?? "Couldn't make that file")
        const name = decodeURIComponent(answer.headers.get("content-disposition")?.split("''")[1] ?? `${what}.docx`)
        const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await answer.blob()), download: name })
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 60000)
      } finally {
        saving = false
      }
    })
  const setSchedule = (fields) =>
    attempt(async () => {
      schedule = await api("/schedule", "PATCH", fields)
      status = await api("/status")
    })
  let wants = $state(null) // what you want, and what the app made of it
  let about = $state("") // the text, while you change it
  let reading = $state(false) // Claude is reading it
  let blocked = $state("") // blocked companies, one on each line, while you change them
  const blockedNow = $derived(wants?.blocked.join("\n") ?? "") // the ones that are saved
  let settings = $state(false) // the Settings window is open
  let section = $state({ sources: "adzuna", schedule: "wants" }[localStorage.settings] ?? (localStorage.settings || "wants")) // the part of it to show. The browser remembers the last one
  $effect(() => void (localStorage.settings = section))
  // opening it only reads what's saved
  const openSettings = (name = section) =>
    attempt(async () => {
      wants = await api("/wants")
      about = wants.text
      blocked = blockedNow
      clearCv()
      section = name
      settings = true
    })
  // after the first-time setup. If something didn't fit, Job preferences opens and says so
  async function done(saved) {
    if (saved?.left_out?.length) {
      await openSettings("wants")
      wants = saved
    }
    return poll()
  }
  const saveWants = () =>
    attempt(async () => {
      reading = true
      try {
        wants = await api("/wants", "PATCH", { text: about })
        about = wants.text
        const id = openId
        await load()
        if (id && id === openId) job = await api(`/jobs/${id}`)
        status = await api("/status")
      } finally {
        reading = false
      }
    })
  const saveBlocked = () =>
    attempt(async () => {
      const typed = about === wants.text // nothing is being changed in the other section
      wants = await api("/wants", "PATCH", { blocked: blocked.split("\n") })
      blocked = blockedNow
      if (typed) about = wants.text
      await load()
      status = await api("/status")
    })
  // what came of an application. Pressing the same one again clears it
  const mark = (what) =>
    attempt(async () => {
      const id = openId
      await api(`/jobs/${id}/outcome`, "POST", { what: what === job.outcome ? "" : what })
      const found = await api(`/jobs/${id}`)
      if (id === openId) job = found
      await load()
      status = await api("/status")
    })
  // a whole ad pasted anywhere on the page goes to the right place: the open job if it's that one, or a new job
  function onpaste(e) {
    const text = e.clipboardData?.getData("text/plain") ?? ""
    if (text.length < 600 || status.demo || settings || status.setup) return
    if (e.target === area) return FORMS[shownForm]?.ad && !written ? pasteAd(e, true) : undefined
    if (adding) return e.target === pasteBox && !pasted ? pasteAd(e, false) : undefined
    if (preset || (e.target !== box && /INPUT|TEXTAREA/.test(e.target.tagName))) return
    const words = (job?.title.toLowerCase().match(/\w{3,}/g) ?? []), found = text.toLowerCase()
    const inJob = !!job && toReview && words.filter((w) => found.includes(w)).length >= words.length * 0.6
    inJob ? FORMS[shownForm]?.ad || openForm("check") : openAdd()
    pasteAd(e, inJob)
  }
  function openAdd() {
    adding = true
    pasted = ""
    cut = null
  }
  // put a tag in the box, or "" to empty it
  function use(name, given = "") {
    preset = name
    value = given
    typed = ""
    cut = null
    askOpen = true // it takes the focus as it opens
    box?.focus()
  }
  // one backspace at the start of the text removes a whole tag, the last one first
  function dropTag() {
    if (value) value = ""
    else preset = ""
    box.focus()
  }
  function boxKey(e) {
    if (e.isComposing) return
    if (e.key === "Backspace" && preset && !box.selectionStart && !box.selectionEnd) dropTag()
    else if (e.key === "Enter" && !e.shiftKey) ask()
    else return
    e.preventDefault()
  }
  // both need the whole ad, so ask for it first if only part is known
  const cvAt = $derived(status.cv)
  const cvAdded = $derived(!cvAt ? "" : Date.now() / 1000 - cvAt < 90 ? "Saved just now" : `Added ${ago(new Date(cvAt * 1000).toLocaleDateString("en-CA"))}`)
  $effect(() => {
    if (cvAt && (settings || status.setup)) api("/cv").then((r) => (cvSaved = r.text), () => (cvSaved = ""))
  })
  function clearCv() {
    cvText = pdf = ""
    cvFile = null
    replacing = smallEdit = false
  }
  // keep your resume in the app: a Word file, or its text
  // small: true keeps the match scores, false doesn't. Without it, the app asks first if any would be marked old
  const saveCv = (small = smallEdit || undefined) =>
    attempt(async () => {
      cvAsk = ""
      const answer = await fetch(`/api/cv${small === undefined ? "" : `?small=${small}`}`, { method: "PUT", body: cvFile ?? cvText })
      if (!answer.ok) {
        const why = (await answer.json()).detail ?? "Couldn't save that resume"
        if (answer.status === 409) return void (cvAsk = why)
        throw new Error(why)
      }
      const first = !status.cv
      status = await api("/status")
      clearCv()
      if (!first) notice({ kind: "done", title: "Resume replaced" })
      await showOld()
    })
  // which scores are from an older resume has changed
  async function showOld() {
    await load()
    const id = openId
    if (!id) return
    const found = await api(`/jobs/${id}`)
    if (id === openId) job = found
  }
  // a PDF's text goes in the box first, as it can come out wrong. Nothing is saved until you press Save
  const readPdf = (file) =>
    attempt(async () => {
      pdf = "reading"
      try {
        const answer = await fetch("/api/cv/pdf", { method: "POST", body: file })
        const said = await answer.json()
        if (!answer.ok) throw new Error(said.detail ?? "Couldn't read that PDF")
        cvText = said.text
        pdf = "read"
      } finally {
        if (pdf === "reading") pdf = ""
      }
    })
  const pickCv = (file) => (/\.pdf$/i.test(file.name) ? ((cvFile = null), readPdf(file)) : (cvFile = file))
  // timestamp -> "3:10 pm", with the day if it isn't today
  const when = (at) => new Date(at * 1000).toLocaleString("en-AU", { hour: "numeric", minute: "2-digit", ...(new Date(at * 1000).toDateString() === new Date().toDateString() ? {} : { weekday: "short" }) })
  // timestamp -> "Yesterday 12:00 pm"
  function dayTime(at) {
    const day = new Date(at * 1000), from = (d) => new Date(d).setHours(0, 0, 0, 0), days = Math.round((from(day) - from(Date.now())) / 864e5)
    const name = { "-1": "Yesterday", 0: "Today", 1: "Tomorrow" }[days] ?? day.toLocaleDateString("en-AU", Math.abs(days) < 7 ? { weekday: "short" } : { day: "numeric", month: "short" })
    return `${name} ${day.toLocaleTimeString("en-AU", { hour: "numeric", minute: "2-digit", hour12: true })}`
  }
  // timestamp -> "2h 9m" from now
  function timeLeft(at) {
    const mins = Math.max(1, Math.ceil((at * 1000 - Date.now()) / 60000))
    return [Math.floor(mins / 60) && `${Math.floor(mins / 60)}h`, mins % 60 && `${mins % 60}m`].filter(Boolean).join(" ")
  }

  // the Ask panel, as in Gmail: Claude works out what you want, and the app does it
  // a few words that are in a job's title or company: show those jobs, without AI. Anything else goes to the AI
  function byName(text, jobs) {
    const plain = (t) => ` ${t.toLowerCase().replace(/[^\p{L}\p{N}+#.]+/gu, " ").trim()} `
    const name = plain(text.replace(/^(find|search( for)?|show( me)?)\s+/i, "").replace(/\s+jobs?$/i, ""))
    if (name.trim().length < 2 || name.trim().split(" ").length > 5 || text.includes("?")) return []
    return jobs.filter((j) => plain(j.title).includes(name) || plain(j.company).includes(name)).map((j) => j.id)
  }
  // ready-made questions, as in Gmail's side panel. find: answered here, without AI, and only in the panel, so the list and its filters stay as they are -> { found: what to list, of which the first few show, text: a note under it }, or null for no answer. They're worked out first, and one without an answer isn't offered. The rest go to the AI
  // nothing that a button or a filter already does
  const yearlyPay = (pay) => { // the middle of a stated yearly pay, as in yearly() in rules.py, or 0
    const m = /^A\$([\d,]+)(?:-([\d,]+))?( a year| a week)?$/.exec(pay ?? "")
    if (!m) return 0
    const [low, high] = [m[1], m[2] ?? m[1]].map((n) => +n.replaceAll(",", "") * (m[3] === " a week" ? 52 : 1))
    return low >= 20000 && high <= 500000 ? (low + high) / 2 : 0
  }
  // jobs an answer names, to click in the panel, like the sources under Gemini's answers. go: what a click does, if not open the job
  const FEW = 5 // the rest are behind Show all
  const inPanel = (list, note = (j) => showPay(j.pay)) => list.map((j) => ({ id: j.id, title: j.title, note: [j.company, note(j)].filter(Boolean).join(" · ") }))
  function openFound(found) {
    if (found.ids) {
      openId = null
      shown = found.ids
    } else {
      openId = found.id // not pick(), which also scrolls the list to it
      copied = ""
    }
    if (innerWidth < 1024) askOpen = false // the panel is over the job there
  }
  const companies = (list) => [...Map.groupBy(list.filter((j) => !j.company.includes("not named")), (j) => j.company)]
  const count = (n, one = "job") => `${n} ${one}${n === 1 ? "" : "s"}`
  const SOON = 7, QUIET = 14 // days
  const DECIDE = ["new", "low"] // the lists with jobs to decide on
  const listed = (found, text = "") => (found.length ? { found, text } : null)
  let lacked = $state.raw([]) // skills the ads ask for that aren't in your resume: [{ skill, jobs }]
  let similarPay = $state.raw({}) // what jobs like the open one pay, in a sentence: { id, text }
  $effect(() => {
    if (askOpen && jobs.length + (cvAt ?? 0)) api("/skills").then((r) => (lacked = r), () => (lacked = []))
  })
  $effect(() => {
    const id = openId
    if (askOpen && id) api(`/jobs/${id}/pay`).then((text) => id === openId && (similarPay = { id, text }), () => {})
  })
  // on: only for these lists. Each looks at the whole list that is open, whatever the filters
  const LIST_IDEAS = [
    { text: "Which jobs pay the most?", find: () => {
      const paid = jobs.filter((j) => yearlyPay(j.pay)).sort((a, b) => yearlyPay(b.pay) - yearlyPay(a.pay))
      return listed(inPanel(paid), `Only ${paid.length} of ${jobs.length} jobs state yearly pay.`)
    } },
    { text: "Which good matches should I decide on soon?", on: DECIDE, find: () => listed(inPanel(jobs.filter((j) => j.verdict === "apply" && j.posted && daysSince(j.posted) >= SOON).sort((a, b) => a.posted.localeCompare(b.posted)), (j) => `posted ${ago(j.posted)}`), "Oldest first. They may be filled soon.") },
    { text: "What skills do these ads want that I don't have?", on: DECIDE, find: () => {
      const here = new Set(jobs.map((j) => j.id))
      const skills = lacked.map((s) => ({ ids: s.jobs.filter((id) => here.has(id)), title: s.skill })).filter((s) => s.ids.length).sort((a, b) => b.ids.length - a.ids.length)
      return listed(skills.map((s) => ({ ...s, note: count(s.ids.length) })), "Common skills that aren't in your resume or preferences.")
    } },
    { text: "Which applications have had no reply for two weeks?", on: ["applied"], find: () => listed(inPanel(jobs.filter((j) => !j.outcome && j.decided_at && Date.now() / 1000 - j.decided_at >= QUIET * 86400), (j) => j.progress?.text)) },
    { text: "Which jobs have a letter ready to send?", on: DECIDE, find: () => listed(inPanel(jobs.filter((j) => j.written), () => "")) },
    { text: "Which jobs ask for 2 years of experience or less?", on: DECIDE, find: () => {
      const years = (j) => (j.facts ?? []).find((f) => /^\d+\+ years? asked/.test(f)) ?? ""
      return listed(inPanel(jobs.filter((j) => years(j) && parseInt(years(j)) <= 2), years), "Many ads don't say.")
    } },
    { text: "Which companies have more than one job here?", find: () => listed(companies(jobs).filter(([, list]) => list.length > 1).sort((a, b) => b[1].length - a[1].length).map(([name, list]) => ({ ids: list.map((j) => j.id), title: name, note: count(list.length) }))) },
    { text: "Which jobs should I apply for first, and why?", on: DECIDE },
    { text: "What kinds of jobs do I match best?", on: DECIDE },
    { text: "What other job titles should I search for?" },
    { text: "How could I change my job preferences to get better matches?" },
    { text: "What do jobs like these usually pay?" },
  ]
  const JOB_IDEAS = [
    { text: "What do similar jobs pay?", find: () => (similarPay.id === openId && similarPay.text ? { text: similarPay.text } : null) },
    { text: "What skills does this ad want that I don't have?", on: DECIDE, find: () => {
      const skills = lacked.filter((s) => s.jobs.includes(openId)).map((s) => s.skill)
      return skills.length ? { text: `${skills.join(", ")}. ${skills.length === 1 ? "It isn't" : "They aren't"} in your resume or preferences.` } : null
    } },
    { text: "What other jobs does this company have here?", find: () => (job?.id === openId && !job.company.includes("not named") ? listed(inPanel(jobs.filter((j) => j.id !== openId && j.company === job.company))) : null) },
    { text: "What would I do all day?" },
    { text: "Explain this ad in simple words" },
    { text: "Are there any warning signs in this ad?" },
    { text: "How much experience do they really want?" },
    { text: "What does it say about hours and working from home?" },
    { text: "What would make me stand out for this job?" },
    { text: "What should I learn first for this job?" },
  ]
  // the AI ones need something to read: jobs in the list, or more of the ad than its title
  const readable = $derived(openId ? job?.id === openId && !(job.source.endsWith(" email") && !job.has_full && !job.full_text) : !!jobs.length)
  const ideas = $derived((openId ? JOB_IDEAS : LIST_IDEAS).filter((idea) => !idea.on || idea.on.includes(tab)).map((idea) => ({ ...idea, answer: idea.find?.() })).filter((idea) => (idea.find ? idea.answer : readable)))
  function useIdea({ text, find, answer }) {
    allIdeas = false
    if (!find) return ask(text)
    said = [...said, { you: text, found: answer.found, app: answer.text }]
  }

  async function ask(idea = "") {
    const words = idea || [value, typed.trim()].filter(Boolean).join(" ")
    if (!words || asking) return
    let named = idea || preset || value ? [] : byName(words, jobs), more = ""
    if (!idea && !preset && !value && toReview && status.counts.low) { // the other half of the jobs to review
      const other = tab === "new" ? "low" : "new", there = byName(words, (await attempt(() => api(`/jobs?status=${other}`))) ?? [])
      if (named.length) more = there.length ? ` ${there.length} more in ${TABS[other]}.` : ""
      else if (there.length) {
        tab = other
        await load(other)
        named = there
        more = ` ${there.length === 1 ? "It's" : "They're"} in ${TABS[other]}.`
      }
    }
    if (named.length) {
      use("")
      said = [...said, { you: words, found: inPanel(named.map((id) => jobs.find((j) => j.id === id)).filter(Boolean)), app: `Showing ${named.length} job${named.length === 1 ? "" : "s"} with that in the title or company.${more} The ✕ above the list brings your list back.` }]
      shown = named
      openId = null
      return
    }
    const text = words, tag = idea ? (openId ? "ask" : "") : preset
    asking = true
    if (!idea) use("") // what was being typed stays
    const history = said.filter((s) => s.you && (s.app || s.found?.length)).slice(-4).map((s) => ({ you: s.you, app: [...(s.found ?? []).slice(0, FEW).map((j) => `${j.id ?? ""} ${j.title}`), s.app].join("\n") })) // the jobs too, so "the first one" makes sense
    said = [...said, { you: PRESETS[tag] ? `${PRESETS[tag].tag}: ${text}` : text, app: "" }]
    try {
      const answer = await api("/ask", "POST", { text, tag, job: openId, history })
      said.at(-1).app = answer.reply
      if (answer.show) {
        tab = "new"
        shown = answer.show
        openId = null
      }
      const id = openId
      await poll()
      await load()
      if (answer.show) said.at(-1).found = inPanel(visible)
      if (id) {
        const found = await api(`/jobs/${id}`)
        if (id === openId) job = found
      }
    } catch (e) {
      said.at(-1).app = e.message
    }
    asking = false
  }

  const where = (j) => (j.style && !j.place.startsWith("Remote") ? `${j.place}, ${j.style.toLowerCase()}` : j.place)
  // where its link goes: a known site's name, or the address of any other
  const adSite = ({ source, url }) => (source === "Company site" ? "company site" : ["SEEK", "LinkedIn", "Indeed", "Adzuna", "Himalayas", "Jobicy"].find((name) => new URL(url).hostname.includes(name.toLowerCase())) ?? new URL(url).hostname.replace("www.", ""))
  const SCORE = "How well it matches, not your odds of getting it."
  const hasScore = (j) => j.verdict && j.verdict !== "open" && j.rank != null
  // the colour says how good it is. The word is in its title, and read out
  // a score worked out without the whole ad, and why. It gets a question mark, as Lichess gives a rating that isn't certain yet, and an outline in place of a fill
  const estimate = (j) => (j.rough && (j.has_full || j.full_text) ? "Estimate: not matched yet." : !(j.rough || hasScore(j)) || (!j.rough && (j.has_full || j.full_text || !(j.source === "Adzuna" || j.source.endsWith(" email")))) ? "" : j.source.endsWith(" email") && !j.has_full && !j.full_text ? "Estimate: only the title is saved." : "Estimate: the full ad isn't saved.")
  const DASHED = "outline-[1.5px] -outline-offset-[1.5px] outline-dashed" // an estimate, not a real match
  const OUTLINE = { apply: "text-success outline-success/50", maybe: "text-warning outline-warning/50", skip: "text-destructive outline-destructive/50" }
  let tip = $state(null) // the note on why, under the tag it's about: { text, right, top }
  const showTip = (el, text) => ((r) => (tip = { text, right: Math.max(8, innerWidth - r.right), top: r.bottom + 40 > innerHeight ? r.top - 40 : r.bottom + 4 }))(el.getBoundingClientRect())
  const result = (j) => (hasScore(j) ? `${j.rank}% match` : VERDICTS[j.verdict][0])
  const tag = "inline-flex h-6 items-center rounded-md px-2 text-xs font-medium whitespace-nowrap"
  const isLink = (url) => /^https?:\/\//.test(url)

  // where to look for the whole ad, in your own browser
  const ENGINES = {
    Google: "https://www.google.com/search?q=",
    Bing: "https://www.bing.com/search?q=",
    DuckDuckGo: "https://duckduckgo.com/?q=",
    SEEK: "https://www.seek.com.au/jobs?keywords=",
    LinkedIn: "https://www.linkedin.com/jobs/search/?keywords=",
  }
  let engine = $state(localStorage.engine in ENGINES ? localStorage.engine : "Google") // the browser remembers it

  function onkey(e) {
    if (e.target.closest?.("[data-slot=resizable-handle]")) return // it uses the keys itself
    if (settings || adding || e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
    if (e.key === "ArrowDown") move(1)
    else if (e.key === "ArrowUp") move(-1)
    else return
    e.preventDefault()
  }

  async function copy(part, text) {
    let ok = true
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      // plain http on another device: browsers only allow the old way. The box goes inside the open window, if there is one, as that takes the focus back from anything outside it
      const from = document.activeElement
      const box = Object.assign(document.createElement("textarea"), { value: text, style: "position: fixed; opacity: 0" })
      ;([...document.querySelectorAll("[role=dialog]")].at(-1) ?? document.body).append(box)
      box.select()
      ok = document.activeElement === box && document.execCommand("copy")
      box.remove()
      from?.focus()
    }
    copied = ok ? part : ""
    if (!ok) uncopied = text
  }

  // "A$80,000-80,000" reads better as "A$80,000 a year"
  function showPay(pay) {
    const short = (pay ?? "").replace(/([\d,.]+)-\1(?![\d,.])/, "$1")
    return /^A\$\d{2,3},\d{3}(-[\d,]+)?$/.test(short) ? short + " a year" : short
  }
  // "2026-12-22" -> "6 days ago", in this device's time
  const daysSince = (date) => Math.max(0, Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date + "T00:00")) / 86400000))
  function ago(date) {
    const days = daysSince(date)
    return days === 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`
  }
</script>

<svelte:window onkeydown={onkey} {onpaste} />

{#snippet score()}
  <Popover.Root>
    <Popover.Trigger class="rounded px-1 text-link underline underline-offset-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50" title="See where the points came from">Why?</Popover.Trigger>
    <Popover.Portal>
      <Popover.Content sideOffset={6} collisionPadding={12} class="z-50 w-72 space-y-2 rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        <p class="font-medium">{estimate(job) ? "Estimate" : VERDICTS[job.verdict][0]}: {(job.rough ?? job).rank}%{estimate(job) ? "?" : ""}</p>
        <!-- what helps and what hurts, as Experian shows for a credit score -->
        {#each [["What helps", job.score.parts.filter((p) => p.points > 0), "text-success"], ["What hurts", job.score.parts.filter((p) => p.points < 0).reverse(), "text-destructive"]] as [name, parts, colour]}
          {#if parts.length}<p class="text-xs {muted}">{name}</p>
            <ul class="space-y-1">{#each parts as p}<li class="flex justify-between gap-3"><span>{p.name}</span><b class="font-semibold tabular-nums {colour}">{p.points > 0 ? "+" : "−"}{Math.abs(p.points)}</b></li>{/each}</ul>{/if}
        {/each}
        <p class="text-xs {muted}">Every job starts at {job.score.start}.</p>
        <p class="text-xs {muted}">{SCORE}</p>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<!-- a thin line on the top edge of what is being worked on, over its border, so nothing moves. Material Design: a line attached to a container says the progress is about that container.
     part: 0 to 1, from real counts, or null if it can't be told -->
{#snippet edge(label, part = null)}
  <div role="progressbar" aria-label={label} aria-valuemin="0" aria-valuemax="100" aria-valuenow={part == null ? undefined : Math.round(part * 100)} class="absolute inset-x-0 top-0 z-10 h-[3px] overflow-hidden rounded-t-xl bg-accent">
    <div class="h-full bg-linear-to-r from-primary to-primary-end transition-[width] duration-700 motion-reduce:transition-none {part ? "" : "animate-pulse"}" style:width="{(part || 1) * 100}%"></div>
  </div>
{/snippet}
<!-- inside a button while its work runs: a spinner for its icon, as in GitHub's loading button -->
{#snippet busy(text)}<Spinner plain /><span role="status">{text}</span>{/snippet}
{#snippet matchState()}{#if matchingHere}{@render busy("Matching…")}{:else}<Clock aria-hidden="true" class="size-3.5" /><span role="status">Queued</span>{/if}{/snippet}
<!-- beside "Matching…" and "Queued", as Cancel workflow is for a run in GitHub Actions -->
{#snippet cancel(size)}<Button variant="outline" {size} title="Stops this match and keeps the old score" onclick={cancelMatch}>Cancel</Button>{/snippet}

<!-- title="" keeps the browser's own tooltip away -->
{#snippet guess(j, tag)}
  {@const { rank, verdict } = j.rough ?? j}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <span class="{tag} {DASHED} {OUTLINE[verdict]}" title="" data-estimate onpointerenter={(e) => e.pointerType === "mouse" && showTip(e.currentTarget, estimate(j))} onpointerleave={() => (tip = null)}>{rank}% match?<span class="sr-only">, {VERDICTS[verdict][0].toLowerCase()}. {estimate(j)}</span></span>
{/snippet}

{#snippet badge(j)}
  <!-- in the score's place and as tall, like the status on each run in GitHub Actions -->
  {#if status.matching?.includes(j.id)}<span class="{tag} gap-1.5 bg-accent"><Spinner />Matching…</span>
  {:else if status.queued?.includes(j.id)}<span class="{tag} gap-1 bg-muted {muted}"><Clock class="size-3" aria-hidden="true" />Queued</span>
  {:else if estimate(j)}{@render guess(j, tag)}
  {:else if j.verdict}
    <span class="{tag} {VERDICTS[j.verdict][1]}" title={hasScore(j) ? `${VERDICTS[j.verdict][0]}. ${SCORE}` : undefined}>{result(j)}{#if hasScore(j)}<span class="sr-only">, {VERDICTS[j.verdict][0].toLowerCase()}</span>{/if}</span>
  {:else if toReview}
    <span class="{tag} bg-muted {muted}">{j.source.endsWith(" email") && !j.has_full ? "Title only" : j.weak ? "Weak match" : "Not matched yet"}</span>
  {/if}
{/snippet}

{#snippet ai()}<Sparkles class="size-3.5" aria-hidden="true" />{/snippet}

<!-- how much of the AI plan was used when the app last used it: the fullest of its limits, and all of them when you point at it -->
{#snippet ring()}
  {@const limits = status.ai.limits}
  {@const now = (limits?.each ?? []).map((l) => ({ ...l, over: l.resets && l.resets * 1000 < Date.now() }))}
  {@const share = Math.max(0, ...now.filter((l) => !l.over).map((l) => l.used))}
  {@const colour = (used) => (used >= 0.95 ? "text-destructive" : used >= 0.8 ? "text-warning" : "text-link")}
  <Popover.Root>
    <Popover.Trigger openOnHover openDelay={150} class="flex size-7 items-center justify-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50" aria-label="How much of your AI plan is used">
      <svg viewBox="0 0 20 20" class="size-4 -rotate-90 {colour(share)}" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true">
        <circle cx="10" cy="10" r="8" class="opacity-25" />
        {#if share}<circle cx="10" cy="10" r="8" pathLength="100" stroke-dasharray="{Math.min(100, share * 100)} 100" />{/if}
      </svg>
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content side="top" sideOffset={6} collisionPadding={12} class="z-50 w-72 space-y-3 rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        <div><p class="font-medium">Your AI plan</p><p class="flex items-center gap-1 text-xs {muted}">{@render ai()} and Send use it.</p></div>
        {#each now as l (l.name)}
          <div class="space-y-1">
            <p class="flex justify-between gap-2"><span>{l.name}</span>{#if !l.over}<span>{Math.round(l.used * 100)}% used</span>{/if}</p>
            <div class="h-1.5 overflow-hidden rounded-full bg-foreground/15 {colour(l.used)}" aria-hidden="true"><div class="h-full rounded-full bg-current" style="width: {l.over ? 0 : Math.min(100, l.used * 100)}%"></div></div>
            {#if l.over || l.resets}<p class="text-xs {muted}">{l.over ? "Has reset since" : `Resets ${when(l.resets)}`}</p>{/if}
          </div>
        {/each}
        <p class="text-xs {muted}">{!status.ai.has_limits ? "The limits aren't known yet." : now.length ? `As of ${when(limits.at)}. Other use shows up later.` : `Shows up after you next use AI.`}</p>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<!-- in the top bar, as it isn't about the jobs ticked in the list (Cloudscape puts such buttons in the page's header). Getting new jobs is only here: the wait until it's allowed, the button, then how it's going -->
<!-- the name is shorter on a phone under 390 pixels wide, so the bar stays on one row -->
{#snippet jobsLabel()}<span class="max-[390px]:hidden">Get new jobs</span><span class="min-[390px]:hidden">New jobs</span>{/snippet}
{#snippet newJobs()}
  {#if getting}
    <span role="status" class="whitespace-nowrap"><Spinner class="mr-1.5" /><span class="max-sm:sr-only">Getting new jobs… </span>{#if status.progress != null}{Math.round(status.progress * 100)}%{/if}</span>{@render stop()}
  {:else if !status.fetch_at}
    <Button size="sm" class="max-sm:px-2" variant={matchable.length ? "outline" : "default"} title="{status.fetched_at ? `Last run ${dayTime(status.fetched_at)}. ` : ""}Adds jobs without matching them{status.alerts ? `. ${uses(status.alerts)}` : ""}" disabled={status.demo || status.running} onclick={() => run("Get new jobs", "/run")}><RefreshCw class="size-4" aria-hidden="true" />{@render jobsLabel()}</Button>
  {:else}{@render jobsMenu()}{/if}
{/snippet}

{#snippet stop(size = "sm")}<Button variant="destructive" {size} title="What's done so far is kept" disabled={status.stop} onclick={() => attempt(() => api("/stop", "POST"))}>{status.stop ? "Stopping…" : "Stop"}</Button>{/snippet}

<!-- the menus above the list, with rows as in shadcn's Tasks table: a tick box (or a tick, if only one can be picked), the name, then how many jobs -->
{#snippet floating(rows)}
  <DropdownMenu.Portal>
    <DropdownMenu.Content align="start" sideOffset={6} collisionPadding={12} preventScroll={false} class="z-50 max-h-(--bits-floating-available-height) w-56 max-w-[calc(100vw-1.5rem)] overflow-auto rounded-xl border bg-popover p-1.5 text-sm shadow-lg outline-none">{@render rows()}</DropdownMenu.Content>
  </DropdownMenu.Portal>
{/snippet}
{#snippet row(on, label, count, box = false)}
  <span class="flex size-4 shrink-0 items-center justify-center {box ? `rounded border ${on ? "border-primary bg-primary text-primary-foreground" : "border-muted-foreground"}` : ""}" aria-hidden="true">{#if on}<Check class={box ? "size-3" : "size-4"} />{/if}</span>
  <span class="min-w-0 truncate">{label}</span><span class="ml-auto pl-3 tabular-nums {muted}">{count}</span>
{/snippet}

{#snippet tickBox(on, some = false, green = false)}
  <span class="flex size-4 items-center justify-center rounded border {green ? "border-success bg-success text-card" : on || some ? "border-primary bg-primary text-primary-foreground" : "border-muted-foreground bg-card"}" aria-hidden="true">{#if on}<Check class="size-3" />{:else if some}<Minus class="size-3" />{/if}</span>
{/snippet}
<!-- the box above the list and its menu, as in Gmail's inbox and PatternFly's bulk selection: https://www.patternfly.org/patterns/bulk-selection/ -->
{#snippet tickMenu()}
  {@const all = tickedJobs.length > 0 && tickedJobs.length === visible.length}
  {@const ready = visible.filter((j) => j.ready && canMatch(j))}
  {@const old = visible.filter((j) => j.old && canMatch(j))}
  <!-- its box is exactly above those in the list: both have their middle 21 pixels from the edge. Its arrow's background starts 6 pixels after the box, and the number of jobs 8 after that, so what you see of all three is about evenly spaced -->
  <div class="ml-2.25 flex shrink-0 items-center">
    <button type="button" role="checkbox" aria-checked={all ? "true" : tickedJobs.length ? "mixed" : "false"} class="grid h-8 w-6 place-items-center rounded-md outline-none hover:bg-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50" title={tickedJobs.length ? "Untick all" : "Tick all in this list"} aria-label="Tick all jobs" disabled={!visible.length} onclick={() => (tickedJobs.length ? untick() : tickAll(visible))}>{@render tickBox(all, tickedJobs.length > 0)}</button>
    <DropdownMenu.Root bind:open={tickMenuOpen}>
      <DropdownMenu.Trigger class="ml-0.5 grid h-8 w-6 place-items-center rounded-md outline-none hover:bg-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50" title={tickMenuOpen ? undefined : "Choose which to tick"} aria-label="Choose which to tick" disabled={!visible.length}><ChevronDown class="size-4" aria-hidden="true" /></DropdownMenu.Trigger>
      {#snippet which()}
        {#each [["All", visible], ["None", []], ["Ready to match", ready], ...(old.length ? [["Old resume", old]] : [])] as [label, list]}
          <DropdownMenu.Item class={ROW} disabled={label === "Ready to match" && !list.length} onSelect={() => tickAll(list)}><span>{label}</span>{#if label !== "None"}<span class="ml-auto pl-3 tabular-nums {muted}">{list.length}</span>{/if}</DropdownMenu.Item>
        {/each}
      {/snippet}
      {@render floating(which)}
    </DropdownMenu.Root>
  </div>
{/snippet}

<!-- one thin line. Its arrow shows or hides the rest, and while that's hidden the whole line can be pressed -->
<!-- like Sync fork on GitHub, with an icon and verb as in Shopify's design guide: what it does is on the button, and why it has to wait is inside. A narrow list leaves the time off the button -->
{#snippet jobsMenu()}
  <Popover.Root>
    <Popover.Trigger class="flex h-7 items-center gap-1.5 rounded-lg border border-input bg-card px-2 text-sm whitespace-nowrap outline-none hover:bg-muted focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="When you can get new jobs">
      <RefreshCw class="size-4" aria-hidden="true" />{@render jobsLabel()}<span class="text-xs {muted} @max-[48rem]:hidden">in {timeLeft(status.fetch_at)}</span><ChevronDown class="size-4 max-sm:hidden" aria-hidden="true" />
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content side="bottom" align="end" sideOffset={6} collisionPadding={12} class="z-50 max-h-(--bits-popover-content-available-height) w-80 max-w-[calc(100vw-1.5rem)] space-y-3 overflow-auto rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        {@const done = Math.min(100, Math.max(0, ((Date.now() / 1000 - status.fetched_at) / (status.fetch_at - status.fetched_at)) * 100))}
        {@const alone = status.next_at >= status.fetch_at && status.next_at - status.fetch_at < 300}
        <!-- like the progress bar of a flight on Flightradar24. It ends when you can get new jobs, which is only the next run if the schedule starts one then -->
        <div class="space-y-2">
          <p class="text-base font-semibold">{timeLeft(status.fetch_at)} to go</p>
          <div class="h-1.5 overflow-hidden rounded-full bg-foreground/15" role="progressbar" aria-label="Time until you can get new jobs" aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(done)} aria-valuetext="{timeLeft(status.fetch_at)} to go"><div class="h-full rounded-full bg-linear-to-r from-primary to-primary-end" style:width="{done}%"></div></div>
          <div class="flex justify-between gap-3 text-xs">
            <p><span class={muted}>Last run</span><br />{dayTime(status.fetched_at)}</p>
            <p class="text-right"><span class={muted}>{alone ? "Next run" : "Ready"}</span><br />{dayTime(status.fetch_at)}</p>
          </div>
          <p class="text-xs {muted}">{WAIT}</p>
        </div>
        <!-- how the last check went takes the button's place until it can be pressed again -->
        {#if checking}<p role="status" class={muted}><Spinner class="mr-1.5" />Checking emails…</p>
        {:else if status.emails?.text}<p role="status" class={muted}>Alert emails: {status.emails.text}. Check again {when(status.emails.at)}.</p>
        {:else if status.mailbox && !status.emails?.at && !status.demo}<Button variant="outline" class="w-full" title="Adds jobs from alert emails. No AI" disabled={status.running} onclick={checkEmails}>Check emails</Button>{/if}
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<!-- shadcn-svelte's Alert, in the app's warning colour: https://www.shadcn-svelte.com/docs/components/alert -->
{#snippet copyAlert()}
  <div role="alert" class="grid w-full grid-cols-[1rem_1fr] items-start gap-x-3 rounded-lg border border-warning/50 bg-card px-4 py-3 text-sm text-warning"><TriangleAlert class="size-4 translate-y-0.5" aria-hidden="true" /><p>{status.copy_site?.text}</p></div>
{/snippet}

{#snippet addBody()}
  <p>On the job's page, press Ctrl+A, Ctrl+C, then paste here.</p>
  <p class={muted}>SEEK and LinkedIn search results work too.</p>
  {#if isCopy(pasted)}{@render copyAlert()}{/if}
  {@render takenOut(false)}
  <textarea maxlength="30000" aria-label="The job's page" placeholder="Paste the whole page" bind:value={pasted} bind:this={pasteBox} {@attach (box) => void setTimeout(() => box.focus(), 50)}
    class="h-72 w-full resize-none rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
  <div class="flex justify-end"><Button title="Matches it too. {uses(used.check && used.check + (used.details ?? 0))}" disabled={!pasted.trim() || status.running} onclick={() => run("Add a job", "/jobs", { text: pasted.trim() })}>{@render ai()}Add job</Button></div>
{/snippet}

{#snippet uncopiedBody()}
  <p>Your browser blocked copying. Copy this yourself.</p>
  <textarea readonly aria-label="Text to copy" value={uncopied} {@attach (box) => void setTimeout(() => (box.focus(), box.select()), 50)}
    class="h-72 w-full resize-none rounded-lg border border-input bg-background px-3 py-2 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"></textarea>
{/snippet}

{#snippet info(text)}
  <Popover.Root>
    <Popover.Trigger openOnHover openDelay={150} class="absolute inset-y-0 right-0 flex w-8 items-center justify-center rounded-lg outline-none hover:text-link focus-visible:ring-3 focus-visible:ring-ring/50 {muted}" aria-label="What does this do?"><Info class="size-4" /></Popover.Trigger>
    <Popover.Portal>
      <Popover.Content sideOffset={6} collisionPadding={12} class="z-50 max-w-72 rounded-xl border bg-popover px-3 py-2 text-sm shadow-lg outline-none">{text}</Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

{#snippet dialog(title, close, body, wide = false)}
  <Dialog.Root open onOpenChange={(open) => !open && close()}>
    <Dialog.Portal>
      <Dialog.Overlay class="fixed inset-0 z-40 bg-black/60" />
      <Dialog.Content class="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] {wide ? "max-w-2xl" : "max-w-md"} -translate-x-1/2 -translate-y-1/2 space-y-3 overflow-auto rounded-xl border bg-popover p-4 font-sans text-sm shadow-lg outline-none">
        <div class="flex items-center justify-between"><Dialog.Title class="text-base font-semibold">{title}</Dialog.Title><Button variant="ghost" size="sm" title="Close" aria-label="Close" onclick={close}>✕</Button></div>
        {@render body()}
        {#if error}<p role="alert" class="text-destructive">{error}</p>{/if}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
{/snippet}

{#snippet cvAskBody()}
  <p>{cvAsk}</p>
  <div class="flex flex-wrap justify-end gap-2">
    <Button variant="outline" size="sm" title="Your saved resume stays" onclick={() => (cvAsk = "")}>Cancel</Button>
    <Button variant="outline" size="sm" title="For a small edit: they still count" disabled={status.running} onclick={() => saveCv(true)}>Keep scores</Button>
    <Button size="sm" title="Replaces it and marks them old" disabled={status.running} onclick={() => saveCv(false)}>Replace</Button>
  </div>
{/snippet}

{#snippet cvBody()}
  <input type="file" accept=".docx,.pdf" class="hidden" bind:this={picker} onchange={(e) => (e.target.files[0] && pickCv(e.target.files[0]), (e.target.value = ""))} />
  {#if status.cv && !replacing}
    <p role="status" class="flex flex-wrap items-baseline gap-x-2"><span class="text-base font-semibold text-success">✓ Your resume is saved</span><span class="text-xs {muted}">{cvAdded}</span></p>
    {#if cvSaved}<!-- svelte-ignore a11y_no_noninteractive_tabindex (so the arrow keys can scroll it) -->
      <div role="region" tabindex="0" aria-label="Your saved resume" class="h-80 min-h-24 flex-1 overflow-auto rounded-lg border bg-muted/40 px-3 py-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"><p class="mb-2 text-xs {muted}">What AI sees</p><p class="break-words whitespace-pre-wrap">{cvSaved}</p></div>{/if}
    <div class="flex justify-end"><Button variant="outline" size="sm" title="Keeps the old one until you save" disabled={status.running} onclick={() => (replacing = true)}>Replace resume</Button></div>
  {:else}
    {#if status.cv}<p class="font-medium text-warning">Replaces your saved resume.</p>{/if}
    {#if pdf === "read"}<p role="status">Check nothing is missing. Your name should come first.</p>{/if}
    {#if cvFile}<p role="status" class="rounded-lg border px-3 py-2 break-words"><b>{cvFile.name}</b> is ready. Press Save to use it.</p>
    {:else}
      <!-- tall boxes: h-80, or in Settings all the height that is left, so the button under them is always in view -->
      <textarea maxlength="30000" aria-label="Your resume as text" placeholder="Paste your resume's text, or choose a file" bind:value={cvText}
        class="h-80 min-h-24 w-full flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>{/if}
    <!-- like "This is a minor edit" beside Publish on Wikipedia -->
    {#if status.cv}<label class="flex cursor-pointer items-center justify-end gap-2" title="They won't be marked Old resume"><input type="checkbox" class="size-4 accent-primary" bind:checked={smallEdit} />Small edit, keep my match scores</label>{/if}
    <div class="flex flex-wrap items-center justify-end gap-2"><span class="text-xs {muted}">Use a Word file to keep the layout.</span>
      <Button variant="outline" size="sm" title="Use a file instead of pasting" disabled={status.running || pdf === "reading"} onclick={() => picker.click()}>{#if pdf === "reading"}<Spinner plain />{/if}{pdf === "reading" ? "Reading it…" : "Choose Word or PDF"}</Button>
      {#if status.cv || cvFile}<Button variant="ghost" size="sm" title={status.cv ? "Keep the saved one" : "Don't use this file"} onclick={clearCv}>Cancel</Button>{/if}
      <Button size="sm" title="Use this as your resume" disabled={status.running || !(cvFile || cvText.trim())} onclick={() => saveCv()}>Save</Button>
    </div>
  {/if}
{/snippet}

{#snippet savedMark(changed)}<span role="status" class="mr-auto {changed ? "text-warning" : "text-success"}">{changed ? "Not saved yet" : "✓ Saved"}</span>{/snippet}

{#snippet wantsBody()}
  <WantsBox bind:value={about} {copy} {copied} />
  {#if wants.left_out && about === wants.text}<div role="status" class="rounded-lg border p-3"><p class="font-medium">The app understood this</p>
    <p class={muted}>Searches for: {wants.titles.join(", ") || "junior developer jobs"}</p>
    <p class={muted}>In: {[...wants.city, ...(wants.elsewhere ? [`the rest of ${wants.elsewhere}`] : []), "remote"].join(", ")}</p>
    {#each wants.order.filter((key) => wants[key].length > 1) as key, n}<p class={muted}>{n ? "Then" : "First"}: {wants[key].join(", then ")}</p>{/each}
    {#if wants.left_out?.length}<p class="text-warning">Not used: {wants.left_out.join(", ")}. Limit: 8 job titles, 4 cities.</p>{/if}
  </div>{/if}
  <div class="flex items-center justify-end gap-2">{#if reading}<span role="status" class="mr-auto {muted}"><Spinner class="mr-1.5" />AI is reading it…</span>{:else}{@render savedMark(about.trim() !== wants.text.trim())}{/if}
    <Button size="sm" title="Updates your searches and list. {uses(used.wants)}" disabled={reading || about.trim() === wants.text || about.trim().length < 10} onclick={saveWants}>{@render ai()}Save</Button></div>
{/snippet}

{#snippet blockedBody()}
  <textarea aria-label="Blocked companies" bind:value={blocked}
    class="h-80 min-h-24 w-full flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-base leading-relaxed outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
  <div class="flex items-center justify-end gap-2">{#if blocked.trim() || blocked !== blockedNow}{@render savedMark(blocked !== blockedNow)}{/if}<Button size="sm" title="Hides their jobs. No AI" disabled={blocked === blockedNow} onclick={saveBlocked}>Save</Button></div>
{/snippet}

<!-- one row, as in Chrome's settings: the label on the left and the menu on the right -->
{#snippet engineBody()}
  <label class="flex items-center justify-between gap-3 rounded-lg border p-3"><span class="min-w-0 font-medium">Search for ad uses</span>
    <select class="field-sizing-content h-8 shrink-0 rounded-lg border border-input bg-card px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="Where to look for full ads" value={engine} onchange={(e) => (localStorage.engine = engine = e.target.value)}>
      {#each Object.keys(ENGINES) as name}<option>{name}</option>{/each}
    </select></label>
{/snippet}

<!-- seven equal days in one row, as in Android's Clock, and every row ends at the same edges -->
{#snippet scheduleBody()}
  <div class="grid gap-2">
    <div class="grid grid-cols-7 gap-1">
      {#each DAYS as name, n}
        {@const on = schedule.days.includes(n)}
        <Button variant={on ? "secondary" : "outline"} size="sm" class="w-full min-w-0 px-0 {on ? "bg-clip-border" : "text-muted-foreground hover:bg-transparent dark:hover:bg-transparent"}" title={on ? `Don't run on ${name}` : `Run on ${name}`} aria-pressed={on} onclick={() => setSchedule({ days: on ? schedule.days.replace(n, "") : schedule.days + n })}>{name}</Button>
      {/each}
    </div>
    <Input type="time" class="w-full" aria-label="Time" value={schedule.time} onchange={(e) => e.target.value && setSchedule({ time: e.target.value })} />
    <select class="h-8 w-full min-w-0 rounded-lg border border-input bg-card px-2 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="Timezone" aria-label="Timezone" value={schedule.timezone} onchange={(e) => setSchedule({ timezone: e.target.value })}>
      {#each ZONES as zone}<option value={zone}>{zone.replaceAll("_", " ")}</option>{/each}
      {#if !ZONES.includes(schedule.timezone)}<option value={schedule.timezone}>{schedule.timezone}</option>{/if}
    </select>
  </div>
  <p class={muted}>Only gets new jobs. You choose which to match.</p>
  {#if status.claude_mail}<p class={muted}><Sparkles class="mr-1 inline size-3.5" aria-hidden="true" />{status.mailbox ? "Indeed's search uses" : "Indeed's search and alert emails use"} AI on some runs.</p>{/if}
{/snippet}

{#snippet docButton(what, text)}
  {@const now = busyWith === DOCS[what].path}
  {@const about = status.demo ? text : !status.cv ? "Add your resume first" : cutOff ? "Paste the full ad first." : `${text} ${uses(used[DOCS[what].path])}.`}
  <!-- one button to look at, but two to press: a button can't hold another. The (i) is for phones, which can't hover -->
  <span class="relative inline-flex"><Button variant="outline" class="pr-9 {status.cv ? '' : 'opacity-50'} {now ? "disabled:opacity-100" : ""}" title={about} disabled={status.cv ? cantWrite : status.demo} onclick={() => (status.cv ? runHere(DOCS[what].path) : openSettings("cv"))}>{#if now}{@render busy("Writing…")}{:else}{@render ai()}{DOCS[what].name}{/if}</Button>{@render info(about)}</span>
{/snippet}

{#snippet openDoc(what, text, note = "")}
  <Button variant="outline" title={text} aria-haspopup="dialog" onclick={() => ((doc = what), news?.running || (news = null))}>{#if busyWith === DOCS[what].path}{@render busy(`Writing ${DOCS[what].name.toLowerCase()}…`)}{:else}<Check class="size-4 text-success" />{DOCS[what].name}{/if}{#if note && busyWith !== DOCS[what].path}<span class="text-warning">{note}</span>{/if}</Button>
{/snippet}

{#snippet docBody()}
  {@const again = news?.id === job.id && news.path === DOCS[doc].path ? news : null}
  {#if again && !again.running}
    <p role="status" class="rounded-lg border p-3 {again.failed ? "text-destructive" : "text-success"}">{again.failed ? `${again.failed}. The old ${doc === "answers" ? "ones are" : "one is"} still here.`.replace("..", ".") : "Done"}</p>
  {/if}
  {@const isOld = doc === "cv" ? redo.cv : redo.letter}
  {#if isOld && !again?.running}<p class="text-warning">Made with your old resume. {doc === "cv" ? "Write it again to download it." : "Write again to use your new one."}</p>
  {:else if doc === "cv" && job.old?.cv && !again?.running}<p class={muted}>This used your old resume, so it can't be downloaded now.</p>{/if}
  <div class="space-y-3 {again?.running ? "opacity-50" : ""}">
  {#if doc === "letter"}
    <!-- like the page it becomes -->
    <div class="space-y-3 rounded-md bg-white px-5 py-4 text-[15px] leading-relaxed text-neutral-900">{#each job.message.split(/\n+/) as text}<p>{text}</p>{/each}</div>
  {:else if doc === "cv"}
    {@const real = job.cv.changes.filter((c) => !moved(c))}
    {@const order = job.cv.changes.filter(moved)}
    {#if real.length}
      <p class={muted}>Check these are true. <span class="rounded bg-success/20 px-1 text-foreground">New words</span> <s>Old words</s></p>
      <ul class="divide-y rounded-lg border">{#each real as c}<li class="px-3 py-2 leading-relaxed">{#each diff(c.was, c.now) as part}{#if part.kind === "new"}<span class="rounded bg-success/20 px-0.5">{part.text}</span>{:else if part.kind === "gone"}<s class={muted}>{part.text}</s>{:else}{part.text}{/if}{" "}{/each}</li>{/each}</ul>
    {:else}<p>No wording was changed.</p>{/if}
    {#if order.length}
      <details class={muted}><summary class="cursor-pointer">{order.length} line{order.length === 1 ? " has" : "s have"} the same words in a new order</summary>
        <ul class="mt-2 list-disc space-y-1 pl-5">{#each order as c}<li>{c.now}</li>{/each}</ul></details>
    {/if}
  {:else}
    <ul class="divide-y rounded-lg border">
      {#each [...job.pack.answers].sort((a, b) => unsure(b) - unsure(a)) as a (a.question)}
        <li class="flex items-start gap-2 px-3 py-2"><div class="min-w-0 flex-1"><p class={muted}>{a.question}</p><p>{a.answer}</p>{#if unsure(a)}<p class="text-warning">{a.note ?? "Guess"}. Check this</p>{/if}</div>
          <Button variant="outline" size="sm" aria-label="Copy the answer to: {a.question}" title="Copy this answer" onclick={() => copy(a.question, a.answer)}>{copied === a.question ? "Copied ✓" : "Copy"}</Button></li>
      {/each}
    </ul>
  {/if}
  </div>
  <div class="flex flex-wrap items-center justify-end gap-2">
    <Button variant={isOld ? "outline" : "ghost"} size="sm" class="mr-auto {again?.running ? "disabled:opacity-100" : ""}" title="{doc === "cv" ? "Replaces this version" : "Replaces this letter and its form answers"}. {uses(used[DOCS[doc].path])}" disabled={cantWrite} onclick={() => runHere(DOCS[doc].path)}>{#if again?.running}{@render busy("Writing…")}{:else}{@render ai()}Write again{/if}</Button>
    {#if doc === "letter"}<Button variant="outline" size="sm" title="Copy this letter" onclick={() => copy("Cover letter", job.message)}>{copied === "Cover letter" ? "Copied ✓" : "Copy"}</Button>{/if}
    {#if doc !== "answers" && status.cv && !(doc === "cv" && job.old?.cv)}
      <Button variant="outline" size="sm" title="Opens in a new tab" href="/api/jobs/{job.id}/{doc}.pdf?view=1" target="_blank" rel="noopener">Open PDF</Button>
      <Button size="sm" title="A Word file you can edit" disabled={saving} onclick={() => download(doc)}>{#if saving}<Spinner plain />{/if}{saving ? "Making it…" : "Download Word"}</Button>
    {/if}
  </div>
{/snippet}

{#snippet jobForm(name)}
  {#if name === shownForm}
    {@const f = FORMS[name]}
    {@const locked = name === "check" && (matchingHere || queuedHere)}
    {@const now = locked && pastedIn === job.id}
    <form class="space-y-2 text-sm" onsubmit={(e) => (e.preventDefault(), sendForm())}>
      {#if f.help}<p class={muted}>{f.help}</p>{/if}
      {@render takenOut(true)}
      <textarea maxlength={f.max ?? 30000} aria-label={f.hint} placeholder={f.ad && job.copied ? "Paste the original ad" : f.hint} bind:value={written} bind:this={area} disabled={locked}
        onkeydown={(e) => (e.isComposing ? undefined : e.key === "Escape" && name === "feedback" ? closeFeedback() : e.key === "Enter" && !e.shiftKey && (e.preventDefault(), sendForm()))}
        class="{f.ad ? "h-72" : "h-28"} w-full resize-none rounded-lg border border-input bg-background px-3 py-1.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm disabled:cursor-not-allowed disabled:opacity-50"></textarea>
      <div class="flex justify-end gap-2">{#if now}{@render cancel()}{:else if name === "feedback"}<Button variant="ghost" title="Closes this and keeps your text" onclick={closeFeedback}>Cancel</Button>{/if}<Button class={now ? "disabled:opacity-100" : ""} title="{f.title}{f.ai ? `. ${uses(used.check)}` : ""}" type="submit" disabled={!written.trim() || locked}>{#if now}{@render matchState()}{:else}{#if f.ai}{@render ai()}{/if}{f.send}{/if}</Button></div>
    </form>
  {/if}
{/snippet}

{#snippet takenOut(inJob)}
  {#if cut?.inJob === inJob}
    {#if cut.wrong && !cut.copied}<p class="text-warning">The job's title isn't here. Wrong page?</p>{/if}
    {#if cut.count > 50}<p class="flex flex-wrap items-center gap-x-2 {muted}">Took out {cut.count.toLocaleString()} characters that weren't the ad.
      <Button variant="ghost" size="sm" title="Bring back everything you pasted" onclick={() => (inJob ? (written = cut.raw) : (pasted = cut.raw), (cut = null))}>Put them back</Button></p>{/if}
    {#if cut.listed}<p class="mb-2 flex flex-wrap items-center gap-2">{cut.listed} jobs are listed on this page.
      <Button size="sm" title="Adds their titles, without the ads" disabled={status.running} onclick={() => addListed(cut.html)}>Add {cut.listed === 2 ? "both" : `all ${cut.listed}`}</Button></p>{/if}
  {/if}
{/snippet}

{#snippet part(name, text)}
  <div class="flex items-center justify-between"><h3 class="font-medium">{name}</h3><Button variant="outline" size="sm" title="Copy this text" aria-label="Copy: {name}" onclick={() => copy(name, text)}>{copied === name ? "Copied ✓" : "Copy"}</Button></div>
{/snippet}

{#if doc && job}{@render dialog(DOCS[doc].name, () => (doc = ""), docBody, true)}{/if}
{#if settings}<SettingsWindow bind:section {status} {api} {copy} {copied} {error} {done} parts={{ wants: wantsBody, cv: cvBody, blocked: blockedBody, engine: engineBody }}
  unsaved={{ wants: about.trim() !== wants.text.trim() && !reading, cv: !!(cvText.trim() || cvFile), blocked: blocked !== blockedNow }} close={() => ((settings = false), (error = ""))} />{/if}

{#if adding}{@render dialog("Add a job", () => (adding = false), addBody, true)}{/if}
{#if uncopied}{@render dialog("Copy this yourself", () => (uncopied = ""), uncopiedBody, true)}{/if}
{#if status.setup}<Setup {status} {api} {copy} {copied} {error} cv={cvBody} {done} />{/if}
<!-- after Settings and the setup, so it's on top of them -->
{#if cvAsk}{@render dialog("Replace your resume?", () => (cvAsk = ""), cvAskBody)}{/if}

{#if tip}<div class="pointer-events-none fixed z-50 rounded-lg border bg-popover px-2.5 py-1.5 text-sm shadow-lg" style:right="{tip.right}px" style:top="{tip.top}px" aria-hidden="true">{tip.text}</div>{/if}
<Sidebar.Provider bind:open={askOpen}>
<!-- with a job open they sit higher, so they never cover the buttons at the bottom of it -->
<Toaster duration={8000} offset={openId ? { bottom: 88 } : undefined} mobileOffset={openId ? { bottom: 88 } : undefined} />
<main inert={status.setup} class="mx-auto flex h-dvh min-w-0 max-w-7xl flex-1 flex-col gap-3 p-4 font-sans">
  <header class="@container flex flex-wrap items-center gap-2 max-sm:flex-nowrap">
    <h1 class="font-name text-lg font-bold whitespace-nowrap max-sm:min-w-0 max-sm:truncate sm:mr-2 sm:text-2xl">Job <span class="max-sm:hidden">Search</span> Copilot</h1>
    <div class="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-1 max-[379px]:gap-0.5 max-sm:shrink-0 max-sm:flex-nowrap sm:gap-2 order-last">
      <!-- on a phone, Add job, the schedule and Settings are in the three-dot menu at the end, as in Android's app bar: https://developer.android.com/training/appbar/actions.html -->
      <Button variant="outline" size="sm" class="max-sm:hidden" title="Paste a job from any site" aria-label="Add job" disabled={status.demo} onclick={openAdd}><Plus class="size-4" />Add job</Button>
      {#if otherRun}
        <span role="status" class="px-1 text-sm whitespace-nowrap {muted}"><Spinner class="sm:hidden" /><span class="max-sm:sr-only">{status.step || "Working"}…</span></span>
        {@render stop()}
      {/if}
      <!-- a phone has no room for it beside Stop, and it can't be used until that run ends -->
      <span class="contents {otherRun ? 'max-sm:hidden' : ''}">{@render newJobs()}</span>
      <Popover.Root bind:open={scheduleOpen} onOpenChange={(open) => open && loadSchedule()}>
        <Popover.Trigger disabled={status.demo}>
          {#snippet child({ props })}<Button {...props} variant="ghost" size="sm" class="px-1.5 max-sm:hidden" aria-label="Search schedule" title="Search schedule"><CalendarClock class="size-4.5" /></Button>{/snippet}
        </Popover.Trigger>
        <Popover.Portal>
          <!-- its own button is hidden on a phone, so there it opens under the three dots, and gives the focus back to them -->
          <Popover.Content customAnchor={phone.current ? moreButton : null} onCloseAutoFocus={(e) => phone.current && (e.preventDefault(), moreButton?.focus())} side="bottom" align="end" sideOffset={6} collisionPadding={12} class="z-50 max-h-(--bits-popover-content-available-height) w-80 max-w-[calc(100vw-1.5rem)] space-y-2 overflow-auto rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
            {#if schedule}
              <div class="flex items-center justify-between gap-3">
                <p class="text-base font-semibold">{!schedule.enabled ? "The schedule is off" : status.next_at ? `Next run ${dayTime(status.next_at)}` : "Pick at least one day"}</p>
                <Switch aria-label="Run on a schedule" title={schedule.enabled ? "Turn off" : "Turn on. Gets new jobs at the set time"} bind:checked={() => !!schedule.enabled, (enabled) => setSchedule({ enabled })} />
              </div>
              {#if schedule.enabled && status.next_at && status.next_at < status.fetch_at}<p class={muted}>Too early for new jobs, so that run will be skipped.</p>{/if}
              {@render scheduleBody()}
            {/if}
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
      <Button variant="ghost" size="sm" class="px-1.5 max-sm:hidden" aria-label="Settings" title="Settings" aria-haspopup="dialog" disabled={status.demo} onclick={() => openSettings()}><Settings class="size-4.5" /></Button>
      <Button bind:ref={askButton} variant={askOpen ? "secondary" : "ghost"} size="sm" class="max-sm:px-1.5" aria-label="Ask AI" aria-expanded={askOpen} title="Ask about your jobs, or tell the app what to do" onclick={() => (askOpen = !askOpen)}>{#if asking && !askOpen}<Spinner />{:else}{@render ai()}{/if}<span class={getting || otherRun ? "max-sm:hidden" : "max-[350px]:hidden"}>Ask AI</span></Button>
      <DropdownMenu.Root onOpenChangeComplete={(open) => !open && (afterMenu?.(), (afterMenu = null))}>
        <DropdownMenu.Trigger>
          {#snippet child({ props })}<Button {...props} bind:ref={moreButton} variant="ghost" size="sm" class="px-1.5 sm:hidden" aria-label="More" title="Add job, schedule and settings"><EllipsisVertical class="size-4.5" /></Button>{/snippet}
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={6} collisionPadding={12} preventScroll={false} class="z-50 w-44 rounded-xl border bg-popover p-1.5 text-sm shadow-lg outline-none">
            {#each [["Add job", Plus, openAdd], ["Schedule", CalendarClock, openSchedule], ["Settings", Settings, () => openSettings()]] as [label, Icon, open]}
              <DropdownMenu.Item class="{ROW} data-disabled:opacity-50" disabled={status.demo} onSelect={() => (afterMenu = open)}><Icon class="size-4" aria-hidden="true" />{label}</DropdownMenu.Item>
            {/each}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  </header>

  {#if status.demo}<p class="rounded-lg bg-accent px-3 py-2 text-sm">These ads are made up.</p>{/if}
  {#snippet jobList()}
    <section class="flex h-full flex-col" aria-label="Job list">
      <div class="mb-2 flex h-8 items-center gap-2 text-sm max-[359px]:text-xs" role="group" aria-label="List and filters">
        <!-- shadcn-svelte's Scroll Area: https://shadcn-svelte.com/docs/components/scroll-area. type="auto": its bar shows whenever the pills don't fit, and only then.
             The bar hangs in the gap under the row, so it covers nothing and the height stays. The focus ring is inside the pills, as it would be cut off here -->
        <ScrollArea.Root type="auto" class="min-w-0">
        <ScrollArea.Viewport class="w-full" onwheel={wheelAcross}>
        <div class="flex w-max items-center gap-2">
        <!-- which list, before the filters, as in Shopify's orders: https://help.shopify.com/en/manual/shopify-admin/productivity-tools/searching-filtering-views. It's a heading and not a pill, as it isn't a filter: it never turns pink, and the X doesn't change it. Twice the pills' gap sets it apart, not a line: https://v4-archive.patternfly.org/v4/design-guidelines/usage-and-behavior/toolbar. Always here, as it's the only way to another list -->
        <DropdownMenu.Root>
          <DropdownMenu.Trigger class="mr-2 flex h-8 shrink-0 items-center gap-1 rounded-md text-base font-semibold whitespace-nowrap outline-none hover:text-link focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset" title="Which jobs to show">{TABS[tab]}<ChevronDown class="size-4 shrink-0" aria-hidden="true" /></DropdownMenu.Trigger>
          {#snippet lists()}
            <DropdownMenu.RadioGroup bind:value={() => tab, (name) => ((tab = name), (shown = null))}>
              {#each Object.entries(TABS).filter(([name]) => !["closed", "low"].includes(name) || tab === name || status.counts[name]) as [name, label]}
                <DropdownMenu.RadioItem value={name} class={ROW}>{#snippet children({ checked })}{@render row(checked, label, status.counts[name] ?? 0)}{/snippet}</DropdownMenu.RadioItem>
              {/each}
            </DropdownMenu.RadioGroup>
          {/snippet}
          {@render floating(lists)}
        </DropdownMenu.Root>
        {#each Object.entries(FILTERS) as [name, f]}
          <DropdownMenu.Root>
            <DropdownMenu.Trigger class="flex h-8 shrink-0 items-center gap-1 rounded-full border pr-2 pl-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset whitespace-nowrap {picked(name).length ? "border-primary bg-primary/15 font-medium text-link" : "border-input hover:bg-foreground/5"}" title={f.label} aria-label={f.many || !picked(name).length ? pill(name) : `${f.label}: ${pill(name)}`}>{pill(name)}<ChevronDown class="size-3.5 shrink-0" aria-hidden="true" /></DropdownMenu.Trigger>
            {#snippet options()}
              {#if f.many}
                {#each choices(name) as [value, label, count] (value)}
                  <DropdownMenu.CheckboxItem closeOnSelect={false} class={ROW} bind:checked={() => picked(name).includes(value), (on) => toggle(name, value, on)}>{#snippet children({ checked })}{@render row(checked, label, count, true)}{/snippet}</DropdownMenu.CheckboxItem>
                {/each}
                {#if picked(name).length}
                  <DropdownMenu.Separator class="my-1 h-px bg-border" />
                  <DropdownMenu.Item closeOnSelect={false} class="{ROW} justify-center" onSelect={() => setFilter(name, [])}>Clear</DropdownMenu.Item>
                {/if}
              {:else}
                <DropdownMenu.RadioGroup bind:value={() => picked(name), (value) => setFilter(name, value)}>
                  {#each choices(name) as [value, label, count] (value)}
                    <DropdownMenu.RadioItem {value} class={ROW}>{#snippet children({ checked })}{@render row(checked, label, count)}{/snippet}</DropdownMenu.RadioItem>
                  {/each}
                </DropdownMenu.RadioGroup>
              {/if}
            {/snippet}
            {@render floating(options)}
          </DropdownMenu.Root>
        {/each}
        </div>
        </ScrollArea.Viewport>
        <ScrollArea.Scrollbar orientation="horizontal" class="flex h-2 translate-y-full touch-none p-0.5 select-none"><ScrollArea.Thumb class="flex-1 rounded-full bg-muted-foreground/60 hover:bg-muted-foreground" /></ScrollArea.Scrollbar>
        </ScrollArea.Root>
        {#if filtered}<Button variant="ghost" size="icon-xs" class="ml-auto shrink-0 rounded-full" title={shown ? "Close these results, and go back to your list" : "Clear, and show the whole list"} aria-label={shown ? "Close these results" : "Clear the filters"} onclick={() => (shown ? (shown = null) : (filters = { ...NONE }))}><X class="size-4" /></Button>{/if}
      </div>
      {#if status.tally?.applied && (tab === "new" || tab === "applied")}
        {@const t = status.tally}
        <div class="mb-2 flex items-center justify-between gap-2 text-sm">
          <span class={muted}>{t.applied} applied{t.interviews ? ` · ${t.interviews} interview${t.interviews === 1 ? "" : "s"}` : ""}{t.offers ? ` · ${t.offers} offer${t.offers === 1 ? "" : "s"}` : ""}</span>
          {#if t.due && tab === "new"}<Button variant="outline" size="sm" title="See applications to follow up" onclick={() => ((tab = "applied"), (shown = null))}>Follow up {t.due}</Button>{/if}
        </div>
      {/if}
      <!-- one box: this row is its header and stays while the jobs scroll under it, as in GitHub's list of issues. It's as tall as the row and the gap under it were, so the jobs haven't moved -->
      <div class="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border bg-card">
      {#if matching}{@render edge("Matching jobs to your resume", status.done / status.total)}{/if}
      <!-- how many jobs, or how many are ticked, and what can be done with them. Each kind looks different: the list's name is a heading, a filter is a round pill, an action is a button -->
      <!-- Match and Skip are always here, greyed out until jobs are ticked, so people can see what the ticks are for: https://cloudscape.design/patterns/general/disabled-and-read-only-states/
           They use aria-disabled then, as a button with disabled gets no hover text or focus. Pink is for one button: Match here, or else Get new jobs, when it can be pressed -->
      <div class="@container flex h-10 shrink-0 items-center gap-2 border-b pr-3 text-sm">
        {#if toReview}{@render tickMenu()}{/if}
        {#if tickedJobs.length}
          <span role="status" class="min-w-0 truncate font-medium tabular-nums">{tickedJobs.length} selected</span>
        {:else}
        {#if matching}<span class="ml-auto flex items-center gap-2 whitespace-nowrap tabular-nums"><span role="status"><Spinner class="mr-1.5" />Matching {status.done} of {status.total}</span>{@render stop("xs")}</span>
        {:else}
          <!-- without room for all of it, the number wraps to a second line, which is hidden. The empty span is what stays on the first -->
          <span class="flex h-5 min-w-0 flex-1 flex-wrap overflow-hidden {toReview ? "" : "ml-3"} {muted}"><span class="h-5 w-0"></span><span class="whitespace-nowrap">{filtered ? `${visible.length} of ` : ""}{jobs.length} job{jobs.length === 1 ? "" : "s"}</span></span>
        {/if}
        {/if}
        {#if toReview && (tickedJobs.length || !matching)}
          {@const idle = !tickedJobs.length && !skipping}
          {@const grey = idle ? "cursor-not-allowed opacity-50 hover:bg-background active:not-aria-[haspopup]:translate-y-0 dark:hover:bg-input/30" : ""}
          <div class="ml-auto flex shrink-0 items-center gap-2">
            <Button variant={idle ? "outline" : "default"} size="sm" class="tabular-nums {grey}" title={idle ? "Tick jobs to match them" : status.running ? "Wait until this run ends" : matchTitle} aria-disabled={idle || undefined} disabled={!idle && (status.demo || status.running || skipping || !matchable.length)} onclick={() => idle || matchTicked()}>{@render ai()}{idle ? "Match" : status.running ? "Busy" : matchLabel}</Button>
            <Button variant="outline" size="sm" class={grey} title={idle ? "Tick jobs to skip them" : "Move to Skipped"} aria-disabled={idle || undefined} disabled={!idle && (status.demo || skipping)} onclick={() => idle || skipTicked()}>{#if skipping}{@render busy("Skipping…")}{:else}Skip{/if}</Button>
          </div>
        {/if}
      </div>
      <ul class="min-h-0 flex-1 divide-y overflow-auto" onscroll={() => (tip = null)}>
        {#each visible as j (j.id)}
          {@const link = isLink(j.url)}
          {@const quick = link || toReview}
          {@const noAd = toReview && needsAd(j)}
          <!-- the open job has a pink bar and fill. The one under the mouse is only a little lighter -->
          <li id="job-{j.id}" class="group relative">
            <!-- the same space on all sides: the bar is 3 of the left side's 12 pixels. The last line leaves room for the icons, so nothing moves -->
            <button data-open title="See this job" class="flex w-full flex-col gap-0.5 border-l-3 py-3 pr-3 {toReview ? "pl-9" : "pl-2.25"} text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset {quick ? "[@media(hover:hover)]:[&>span:last-child]:pr-14" : ""} {j.id === openId ? "border-primary bg-accent" : "border-transparent group-hover:bg-foreground/7"}" onclick={() => pick(j.id)}
              onfocus={(e) => estimate(j) && !matchIds(status).includes(j.id) && e.currentTarget.matches(":focus-visible") && showTip(e.currentTarget.querySelector("[data-estimate]"), estimate(j))} onblur={() => (tip = null)} onkeydown={(e) => e.key === "Escape" && (tip = null)}>
              <!-- the right column goes down beside the company too, so a note under the score adds no height. Without one, the company has the whole width -->
              <span class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-0.5"><span class="min-w-0 leading-6 font-medium break-words">{j.title}</span>
                <span class="flex flex-col items-center {noAd || j.old ? "row-span-2" : ""}">{@render badge(j)}{#if noAd}<span class="-mx-3 text-xs font-medium whitespace-nowrap text-warning" title="Match needs the full ad">Full ad missing</span>{:else if j.old}<span class="text-xs font-medium text-warning" title="Scored with your old resume">Old resume</span>{/if}</span>
                <span class="truncate text-sm {muted} {noAd || j.old ? "" : "col-span-2"}">{[j.company, where(j)].filter(Boolean).join(" · ")}</span></span>
              {#if j.progress}<span class="block text-sm {j.progress.due ? 'text-warning' : j.outcome && j.outcome !== 'rejected' ? 'text-success' : muted}">{j.progress.text}</span>
              {:else}<span class="block text-sm {muted}">{[j.posted && (toReview && daysSince(j.posted) > OLD ? `${ago(j.posted)}, may be filled` : ago(j.posted)), SOURCES[j.source], showPay(j.pay)].filter(Boolean).join(" · ")}</span>{/if}
              {#if j.reason}<span class="block text-sm text-warning">{j.reason}</span>
              {:else if j.warnings[0]?.startsWith("you applied")}<span class="block text-sm text-warning">{j.warnings[0]}</span>{/if}
            </button>
            <!-- after the job in the code, as a button can't be inside another, and level with its title. Every job can be ticked: Match says how many it will do -->
            {#if toReview}<button type="button" role="checkbox" aria-checked={ticked.has(j.id)} class="absolute top-1.5 left-0.75 grid size-9 place-items-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset" title={leftOut(j) || "Tick to match or skip. Shift-click ticks a run"} aria-label="Tick: {j.title}{leftOut(j) && `. ${leftOut(j)}`}" onmousedown={(e) => e.shiftKey && e.preventDefault()} onclick={(e) => tickJob(e, j.id)}>{@render tickBox(ticked.has(j.id), false, !!leftOut(j))}</button>{/if}
            <!-- level with the last line, only with a mouse or keyboard: on a touch screen these are in the open job -->
            {#if quick}
              <div class="absolute right-3 bottom-3 hidden gap-2 opacity-0 group-hover:opacity-100 group-has-focus-visible:opacity-100 [@media(hover:hover)]:flex">
                {#if toReview}<Button variant="ghost" size="icon-xs" class="size-5" title="Skip" aria-label="Skip: {j.title}" onclick={(e) => skipHere(e, j)}><X class="size-4" /></Button>{/if}
                {#if link}<Button variant="ghost" size="icon-xs" class="size-5" title="Open ad in a new tab" aria-label="Open ad: {j.title}" href={j.url} target="_blank" rel="noopener noreferrer"><ExternalLink class="size-4" /></Button>{/if}
              </div>
            {/if}
          </li>
        {:else}
          <li class="p-6 text-center text-sm {muted}">{jobs.length ? "Nothing matches." : "Nothing here yet."}</li>
        {/each}
      </ul>
      </div>
    </section>
  {/snippet}
  {#snippet jobDetails()}
    <section class="h-full overflow-auto rounded-xl border bg-card p-4" aria-label="Job details">
      {#if job}
        {@const a = job.answer}
        {@const inReview = toReview || tab === "applied"}
        <!-- in the order you use it: is it worth it, the ad, what to send, then your decision -->
        <div class="flex min-h-full flex-col">
        <div class="flex-1 space-y-4">
          <div>
            <Button variant="ghost" size="sm" title="Back to the list" class="mb-2 md:hidden" onclick={() => (openId = null)}>← Back to the list</Button>
            <h2 class="text-lg font-bold break-words">{job.title}</h2>
            <p class={muted}>{[job.company, where(job), showPay(job.pay) || "pay not stated", job.posted && `posted ${ago(job.posted)}`].filter(Boolean).join(" · ")}</p>
            {#if job.warnings.length}<p class="mt-1 text-sm text-warning">{job.warnings.join(", ")}</p>{/if}
          </div>
          <div class="flex flex-wrap items-center gap-2">
            {#if !job.copied && isLink(job.url)}<Button variant="outline" title="Opens in a new tab" href={job.url} target="_blank" rel="noopener noreferrer"><span>Open ad on <span class="text-link">{adSite(job)}</span></span></Button>{/if}
            <Button variant="outline" title="Opens in a new tab" href={ENGINES[engine] + searchFor(job, engine)} target="_blank" rel="noopener noreferrer"><span>Search for ad on <span class="text-link">{engine}</span></span></Button>
          </div>
          {#if job.status === "applied" && job.progress}
            <div class="space-y-2 rounded-lg bg-background p-3 text-sm">
              {#if !job.outcome}<p class={job.progress.due ? "text-warning" : ""}>{job.progress.text}</p>{/if}
              <div class="flex flex-wrap items-center gap-2">
                {#each Object.entries(OUTCOMES) as [name, label]}<Button variant={job.outcome === name ? "default" : "outline"} size="sm" title={job.outcome === name ? "Press again to clear" : `Mark as ${label.toLowerCase()}`} aria-pressed={job.outcome === name} onclick={() => mark(name)}>{label}</Button>{/each}
                {#if !job.outcome && !job.followed_at}<Button variant="outline" size="sm" title="Stops the reminder" onclick={() => mark("followed")}>I followed up</Button>{/if}
              </div>
              {#if job.progress.due}
                {@render part("Follow-up message", job.follow_up)}
                <p class="whitespace-pre-wrap">{job.follow_up}</p>
              {/if}
            </div>
          {/if}
          {#if job.rough}
            <!-- an estimate: only part of the ad is known, so it's kept apart from a real match -->
            <div class="relative space-y-2 rounded-lg bg-background p-3 text-sm">
              <div class="flex flex-wrap items-center gap-2">{@render guess(job, "rounded-md px-2 py-0.5 font-medium whitespace-nowrap")}{#if job.score}{@render score()}{/if}<span class={muted}>{estimate(job)}</span></div>
              <p>{job.rough.why}</p>
              <p class={muted}>{!cutOff ? "Match it for a real score." : job.rough.verdict === "apply" ? "Worth getting the full ad." : job.rough.verdict === "skip" || job.rough.rank < 45 ? "Probably skip it." : "Get the full ad if you like it."}</p>
            </div>
          {:else if a}
            <div class="relative space-y-3 rounded-lg bg-background p-3 text-sm">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                  {#if estimate(job)}{@render guess(job, "rounded-md px-2 py-0.5 font-medium whitespace-nowrap")}{:else}<span class="rounded-md px-2 py-0.5 font-medium whitespace-nowrap {VERDICTS[job.verdict][1]}" title={hasScore(job) ? `${VERDICTS[job.verdict][0]}. ${SCORE}` : undefined}>{result(job)}{#if hasScore(job)}<span class="sr-only">, {VERDICTS[job.verdict][0].toLowerCase()}</span>{/if}</span>{/if}
                  {#if hasScore(job) && job.score}{@render score()}{/if}{#if estimate(job)}<span class={muted}>{estimate(job)}</span>{/if}
                  {#if redo.match}<span class="text-warning">Old resume</span>{/if}
                </div>
                {#if !cutOff || redo.match || ((matchingHere || queuedHere) && pastedIn !== job.id)}{@const now = (matchingHere || queuedHere) && pastedIn !== job.id}<span class="flex items-center gap-2">{#if now}{@render cancel("sm")}{/if}<Button variant={redo.match ? "outline" : "ghost"} size="sm" class="max-sm:px-1 {redo.match ? "" : muted} {now ? "disabled:opacity-100" : ""}" title="{redo.match ? "Uses your new resume" : "Read this ad again"}. {uses(used.check)}" disabled={status.demo || matchingHere || queuedHere} onclick={() => match()}>{#if now}{@render matchState()}{:else}{@render ai()}Match again{/if}</Button></span>{/if}
              </div>
              <!-- a poor match can have more points than a better one, so say why -->
              {#if job.down}<p class="text-destructive"><b>Marked down:</b> {job.down}</p>{/if}
              <p>{a.day_to_day}</p>
              <!-- cut off before its requirements: the rest of the answer would only be guesses -->
              {#if job.verdict !== "open"}
                <ul class="flex flex-wrap gap-x-4 gap-y-1">
                  {#each a.must_haves as m}<li title={m.why}><b class={MARKS[m.mark][1]} title={m.mark}>{MARKS[m.mark][0]}</b> {m.need}</li>{/each}
                </ul>
                {#if job.last_choice && !job.down?.startsWith("its work and place")}<p class={muted}>The work, on-site and city are your last choices.</p>{/if}
                {#if a.against_feedback && !job.down?.includes(a.against_feedback.trim())}<p class="text-destructive"><b>Your rule:</b> {a.against_feedback}</p>{/if}
                {#if a.deal_breaker && job.down !== a.deal_breaker.trim()}<p class="text-destructive"><b>Problem:</b> {a.deal_breaker}</p>{/if}
                {#if a.check_first}<p class="text-warning"><b>Check first:</b> {a.check_first}</p>{/if}
                <p><b>Likely reason for a no:</b> {a.rejection}</p>
              {/if}
            </div>
          {/if}

          {#if job.copied || cutOff || !a || job.rough}<div class="flex flex-wrap items-center gap-2">
            {#if job.copied || cutOff}
              <span class="relative inline-flex"><Button variant="outline" class="pr-9 pl-2.5" aria-label={copied === "bookmarklet" ? "Bookmarklet copied" : "Copy bookmarklet"} title="Copies whole job pages in one click" onclick={() => copy("bookmarklet", bookmarklet)}>{#if copied === "bookmarklet"}<Check class="size-4" />{:else}<Bookmark class="size-4" />{/if}</Button>{@render info("Press the icon, then paste as the URL of a new browser bookmark. Click that on a job's page, then paste below.")}</span>
            {/if}
            {#if !cutOff && (!a || job.rough) && shownForm !== "check"}<Button variant="outline" class={matchingHere || queuedHere ? "disabled:opacity-100" : ""} title="See how well this job suits you. {uses(used.check)}" disabled={status.demo || matchingHere || queuedHere} onclick={() => match()}>{#if matchingHere || queuedHere}{@render matchState()}{:else}{@render ai()}Match to my resume{/if}</Button>{#if matchingHere || queuedHere}{@render cancel()}{/if}{/if}
          </div>{/if}
          {#if copyHere}{@render copyAlert()}{/if}
          {@render jobForm("check")}
          {#if status.match_failed?.[job.id] && !matchingHere && !queuedHere}<p role="status" class="text-sm text-destructive">{status.match_failed[job.id]}</p>{/if}

          {#if inReview}
            {@const answers = job.pack?.answers ?? []}
            {@const mine = answers.filter(unsure).length}
            <!-- the same buttons before and after: once written, each opens what was written -->
            <div class="flex flex-wrap items-center gap-2">
              {#if job.message}{@render openDoc("letter", "Read, copy or download it", redo.letter ? "Old resume" : "")}{:else}{@render docButton("letter", "Writes a letter and form answers.")}{/if}
              {#if job.cv}{@render openDoc("cv", "See the changes, or download it", redo.cv ? "Old resume" : "")}{:else}{@render docButton("cv", "Rewords your resume, adding nothing new.")}{/if}
              {#if answers.length}{@render openDoc("answers", "Copy them into the application form", mine ? `${mine} to check` : "")}{/if}
            </div>
          {/if}
          {#if tab === "applied"}
            <Button variant="outline" class={busyWith === "prep" ? "disabled:opacity-100" : ""} title="Likely questions, with answers from your resume. {uses(used.prep)}" disabled={status.running || status.demo} onclick={() => runHere("prep")}>{#if busyWith === "prep"}{@render busy("Writing…")}{:else}{@render ai()}Interview practice{/if}</Button>
          {/if}
          {#if job.prep}
            <div class="space-y-3 rounded-lg border p-3 text-sm">
              <h3 class="font-medium">Interview practice</h3>
              <!-- answers stay hidden, so you can try first -->
              {#each job.prep.questions as p}
                <details><summary class="cursor-pointer">{p.question}</summary><p class="mt-1 pl-4 {p.say ? muted : 'text-warning'}" title={p.proof && `From: ${p.proof}`}>{p.say || "Not in your resume. Say so, then name something close."}</p></details>
              {/each}
              {#if job.prep.ask.length}<p class="font-medium">Ask them</p><ul class="list-disc space-y-1 pl-5">{#each job.prep.ask as text}<li>{text}</li>{/each}</ul>{/if}
            </div>
          {/if}

          {#if job.notes.length}
            <div class="space-y-1 rounded-lg border p-3 text-sm">
              <h3 class="font-medium">Your feedback</h3>
              {#each job.notes as n (n.id)}<p class="break-words {muted}">{n.text}</p>{/each}
            </div>
          {/if}
          <!-- left as you last had it when you go to another job -->
          <details class="text-xs {muted}">
            <summary class="w-fit cursor-pointer">Ad text{cutOff ? " (cut off)" : ""}</summary>
            <p class="mt-2 text-sm text-foreground break-words whitespace-pre-wrap">{job.full_text || job.text || "Only the title is known."}</p>
          </details>
        </div>
        <!-- like the footer of a shadcn card: at the bottom of the panel when the job is short, otherwise just last -->
        <div class="-mx-4 mt-4 space-y-3 border-t px-4 pt-3">
          <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <div class="flex flex-wrap items-center gap-x-1.5 text-xs {muted}">
              <span>Job {job.id} ·</span>
              <!-- Adzuna's terms ask for this on each ad (at least 116 by 23 pixels), and for the next one on pay it guessed -->
              {#if job.source === "Adzuna"}
                <a class="inline-flex h-[23px] min-w-[116px] items-center text-sm text-link underline" href="https://www.adzuna.com.au" target="_blank" rel="noreferrer">Jobs by Adzuna</a>
                {#if job.pay?.endsWith(" estimate")}<a class="flex w-fit items-center gap-1.5 text-sm text-link underline" title="Salary estimate powered by Adzuna Jobsworth" href="https://www.adzuna.co.uk/jobs/salary-predictor.html" target="_blank" rel="noreferrer"><Calculator class="size-5" aria-hidden="true" />Adzuna Jobsworth</a>{/if}
              {:else if job.source === "Himalayas"}
                <a class="text-link underline" href="https://himalayas.app" target="_blank" rel="noreferrer">From Himalayas</a>
              {:else if job.source === "Jobicy"}
                <a class="text-link underline" href="https://jobicy.com" target="_blank" rel="noreferrer">From Jobicy</a>
              {:else}<span>{SOURCES[job.source] ?? job.source}</span>{/if}
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" title="Later matching uses it" disabled={status.demo} aria-expanded={form === "feedback"} onclick={() => (form === "feedback" ? closeFeedback() : openForm("feedback"))}>Give feedback</Button>
              {#if !job.company.includes("not named")}<Button variant="secondary" size="sm" title="Hide its jobs. You confirm it below" disabled={status.demo} onclick={() => use("block", job.company)}>Block company</Button>{/if}
            </div>
          </div>
          {@render jobForm("feedback")}
        </div>
        <!-- stays in view while you read. Side by side with the list, the buttons are on the right with the main one last. On a phone they start from the left with it first -->
        {#snippet applied()}{#if toReview}<Button title="Move to Applied. Nothing is sent" onclick={() => decide("applied")}>I applied</Button>{/if}{/snippet}
        {#snippet skip()}{#if toReview}<Button variant="outline" title="Move to Skipped" onclick={() => decide("skipped")}>Skip</Button>{/if}{/snippet}
        {#snippet review()}{#if tab !== "new"}<Button variant="outline" title="Back to To review, and it stays there" onclick={() => decide("new")}>Move to review</Button>{/if}{/snippet}
        <div class="sticky -bottom-4 -mx-4 mt-4 -mb-4 flex gap-2 border-t bg-card px-4 py-3 md:justify-end">
          {#each wide.current ? [review, skip, applied] : [applied, skip, review] as button}{@render button()}{/each}
        </div>
        </div>
      {:else}
        <p class="p-6 text-center text-sm {muted}">Pick a job from the list.</p>
      {/if}
    </section>
  {/snippet}

  {#if wide.current}
    <!-- drag the line between them. The browser remembers the widths -->
    <Resizable.PaneGroup direction="horizontal" autoSaveId="panels" class="min-h-0 flex-1">
      <Resizable.Pane defaultSize={40} minSize={25}>{@render jobList()}</Resizable.Pane>
      <Resizable.Handle withHandle class="mx-2 bg-transparent after:w-4" />
      <Resizable.Pane defaultSize={60} minSize={30}>{@render jobDetails()}</Resizable.Pane>
    </Resizable.PaneGroup>
  {:else}
    <!-- the list is only hidden, so it stays where you scrolled to -->
    <div class="min-h-0 flex-1 {openId ? 'hidden' : ''}">{@render jobList()}</div>
    <div class="min-h-0 flex-1 {openId ? '' : 'hidden'}">{@render jobDetails()}</div>
  {/if}

</main>

<!-- as in Gmail: closed until asked for, then beside the list and the open job. It slides over them where there's no room -->
<Sidebar.Root side="right" title="Ask AI" onkeydown={(e) => e.key === "Escape" && closeAsk()}>
  <Sidebar.Header class="flex-row items-center gap-1 p-4 pb-2">
    <h2 class="mr-auto text-base font-semibold">Ask AI</h2>
    {#if said.length}<Button variant="ghost" size="sm" title="Clear messages" disabled={asking} onclick={() => ((said = []), (shown = null))}>Clear</Button>{/if}
    <Button variant="ghost" size="sm" class="px-1.5" title="Close" aria-label="Close" onclick={closeAsk}><X class="size-4" /></Button>
  </Sidebar.Header>
  <Sidebar.Content class="px-4 text-sm">
    <div class="min-h-0 flex-1 space-y-2 overflow-auto" role="log" {@attach (box) => void (said.at(-1)?.app, (box.scrollTop = box.scrollHeight))}>
      {#each said as s}
        {#if s.you}<p class="line-clamp-2 break-words {muted}">{s.you}</p>{/if}
        {#if s.found?.length}
          <!-- shadcn's Item, as its docs show it for a link: small, outlined, a title and a line under it -->
          <Item.Group class="gap-2">
            {#each s.all ? s.found : s.found.slice(0, FEW) as j}
              <div role="listitem">
                <Item.Root variant="outline" size="sm" class="w-full text-left hover:bg-accent/50">
                  {#snippet child({ props })}
                    <button type="button" {...props} title={j.ids ? "Show its jobs in the list" : "Open this job"} onclick={() => openFound(j)}>
                      <Item.Content><Item.Title>{j.title}</Item.Title><Item.Description>{j.note}</Item.Description></Item.Content>
                      <ChevronRight class="size-4 shrink-0" aria-hidden="true" />
                    </button>
                  {/snippet}
                </Item.Root>
              </div>
            {/each}
          </Item.Group>
          {#if s.found.length > FEW}<Button variant="ghost" size="sm" title={s.all ? "Show only the first few" : "Show the rest here"} onclick={() => (s.all = !s.all)}>{s.all ? "Show less" : `Show all ${s.found.length}`}</Button>{/if}
        {/if}
        {#if s.app || !s.found}<p class="break-words whitespace-pre-wrap">{#if !s.app}<Spinner class="mr-1.5" />{/if}{s.app || "Thinking…"}</p>{/if}
      {/each}
    </div>
  </Sidebar.Content>
  <Sidebar.Footer class="p-4 pt-2 text-sm">
    <!-- the first few of each group, then all, as in Gmail. Sparkles: it uses the AI plan -->
    {@const few = said.length ? 0 : 3}
    <div class="flex max-h-[50dvh] min-w-0 flex-col items-start gap-3 overflow-x-hidden overflow-y-auto">
      {#each [["No AI", ideas.filter((i) => i.find), "Answered from your saved jobs"], ["Uses AI", ideas.filter((i) => !i.find), uses()]] as [heading, group, title] (title)}
        {#if group.length && (allIdeas || few)}
          <div role="group" aria-label={heading} class="flex w-full min-w-0 flex-col items-start gap-1.5">
            <p class="text-xs font-medium {muted}">{heading}</p>
            {#each allIdeas ? group : group.slice(0, few) as idea (idea.text)}
              <Button variant="secondary" size="sm" class="h-auto max-w-full shrink-0 py-1.5 text-left whitespace-normal" {title} disabled={status.demo || asking} onclick={() => useIdea(idea)}>{#if !idea.find}{@render ai()}{/if}<span class="min-w-0 break-words">{idea.text}</span></Button>
            {/each}
          </div>
        {/if}
      {/each}
      {#if ideas.length}<Button variant="ghost" size="sm" title={allIdeas ? "Show fewer questions" : "Show every ready-made question"} aria-expanded={allIdeas} onclick={() => (allIdeas = !allIdeas)}>{allIdeas ? "Show less" : said.length ? "Suggestions" : "Show all"}</Button>{/if}
    </div>
    <!-- one row: the text, then the AI and Send, which stay at the bottom as the text grows. Enter sends, Shift+Enter starts a new line -->
    <form class="rounded-2xl border border-input bg-card p-1.5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50" onsubmit={(e) => (e.preventDefault(), ask())}>
      {#if chosen}<div class="flex flex-wrap gap-1.5 px-1 pt-0.5 pb-1">
        {#each [chosen?.tag, value].filter(Boolean) as tag, n}
          <button type="button" class="max-w-full truncate rounded-md bg-primary/15 px-2 py-0.5 font-medium text-link hover:bg-primary/25" title="Remove" aria-label="Remove {tag}" onclick={() => (n ? dropTag() : ((preset = value = ""), box.focus()))}>{tag} <span aria-hidden="true">✕</span></button>
        {/each}
      </div>{/if}
      <div class="flex items-end gap-2">
        <textarea rows="1" maxlength="30000" aria-label="Ask AI" placeholder={value ? "" : chosen?.hint ?? (openId ? "Ask about this job" : "Ask anything")} disabled={status.demo} bind:value={typed} bind:this={box} onkeydown={boxKey}
          class="field-sizing-content max-h-[min(12rem,30dvh)] min-w-0 flex-1 resize-none bg-transparent px-1.5 py-1 placeholder-shown:whitespace-nowrap placeholder-shown:overflow-hidden md:py-1.5 text-base outline-none md:text-sm"></textarea>
        <div class="flex shrink-0 items-center gap-1.5">
          {#if status.models && !status.demo}
            <select class="field-sizing-content h-8 min-w-0 rounded-md bg-card px-1 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50 {muted}" aria-label="AI model" title="AI model. The first uses the least of your plan" value={status.model} onchange={(e) => setModel(e.target.value)}>
              {#each Object.entries(status.models) as [name, label], i}<option value={name}>{tiers[i] ?? label}</option>{/each}
              {#if !(status.model in status.models)}<option value={status.model}>{status.model}</option>{/if}
            </select>
            {#if status.ai}{@render ring()}{/if}
          {/if}
          <Button type="submit" variant={canSend ? "default" : "ghost"} class="size-8 rounded-full p-0 disabled:opacity-100 {canSend ? "" : "bg-muted text-muted-foreground"}" aria-label={asking ? "Waiting for the answer" : "Send"} title={!chosen ? `${uses(used.ask)}` : chosen.title} disabled={!canSend}>{#if asking}<Spinner class="text-lg" />{:else}<ArrowUp class="size-4.5" />{/if}</Button>
        </div>
      </div>
    </form>
  </Sidebar.Footer>
</Sidebar.Root>
</Sidebar.Provider>
