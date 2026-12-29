<script>
  import { Button } from "$lib/ui/button"
  import { Input } from "$lib/ui/input"
  import { Switch } from "$lib/ui/switch"
  import * as Resizable from "$lib/ui/resizable"
  import { MediaQuery } from "svelte/reactivity"

  const TABS = { new: "To review", applied: "Applied", skipped: "Skipped", removed: "Removed", closed: "Closed" }
  const MARKS = { met: ["✓", "text-success"], partly: ["~", "text-warning"], missing: ["✗", "text-destructive"] }
  const VERDICTS = { apply: ["Apply", "bg-success/15 text-success"], maybe: ["Maybe", "bg-warning/15 text-warning"], open: ["Needs full ad", "bg-primary/15 text-link"], skip: ["Poor match", "bg-muted text-muted-foreground"] }
  const LOG_COLOURS = { job: "mt-2 font-semibold", ok: "text-success", warn: "text-warning", error: "text-destructive" }
  const TYPES = ["Permanent", "Contract", "Casual", "Full time", "Part time"]
  // where jobs are fetched from: the name saved with each job, and the one shown
  const SOURCES = { "Company site": "Company sites", Himalayas: "Himalayas", Adzuna: "Adzuna", "SEEK email": "SEEK", "LinkedIn email": "LinkedIn", Indeed: "Indeed" }
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
  const muted = "text-muted-foreground"
  const wide = new MediaQuery("min-width: 768px") // the list and the job side by side, or one at a time on a phone
  const select = "h-8 rounded-lg border border-input bg-card px-2 text-sm"
  const textBox = "block w-full rounded-lg border border-input bg-transparent px-2.5 py-1.5 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"

  let tab = $state("new")
  let jobs = $state([])
  let openId = $state(null) // job picked in the list
  let job = $state(null) // that job in full
  let q = $state("")
  const NO_FILTERS = { Place: [], Pay: [], Type: [], Field: [], Posted: [], Source: [], noPay: true }
  let picked = $state({ ...NO_FILTERS, ...JSON.parse(localStorage.getItem("filters") ?? "{}") }) // what is ticked under each filter button
  let openFilter = $state("") // the filter button whose list is showing
  let sort = $state(localStorage.getItem("sort") ?? "best")
  let status = $state({ counts: {}, missing: [] })
  let showLog = $state(false) // the progress of a run, until it is closed
  let log = $state([])
  let schedule = $state(null)
  let undo = $state(null) // last decision: { id, title, was, text }
  let error = $state("")
  let copied = $state(false)
  let writing = $state(null) // the job a message was last asked for
  let logBox = $state()
  let drafts = $state({}) // {job id: text in its feedback box}
  let ads = $state({}) // {job id: text in its full ad box}
  const MAX_NOTE = 500
  let filePicker = $state()
  let popup = $state("Settings") // which window: Settings, Schedule or My prompt
  let opened = $state("") // the open row of Settings, one at a time
  let settings = $state(null) // what is set up (never the keys), loaded when Settings opens
  let form = $state({}) // typed in Settings: service, key, models, app_id, app_key, profile
  let saving = $state(""), saved = $state({}) // {box, ok, text}: the result under a box in Settings
  const chosen = $derived(settings?.services.find((s) => s.id === form.service))
  const draft = $derived((drafts[openId] ?? "").trim())
  const fullAd = $derived((ads[openId] ?? "").trim())
  const titleOnly = $derived(!!job?.source.endsWith(" email") && !job.full_text)

  // the low (or high) end of the pay as rough Australian dollars a year, for sorting and the Pay filter; 0 when unknown
  const RATES = { A$: 1, USD: 1.5, EUR: 1.7, GBP: 2 }
  const PERIODS = { hourly: 1976, hour: 1976, daily: 230, day: 230, weekly: 52, week: 52, monthly: 12, annual: 1, year: 1 }
  function yearly(pay, end = "low") {
    const [, currency, low, high, period] = (pay ?? "").match(/^(A\$|[A-Z]{3} )([\d,.]+)(?:-([\d,.]+))? ?(?:an? )?(\w*)/) ?? []
    if (!low) return 0
    const amount = +((end === "high" && high) || low).replaceAll(",", "")
    const guess = amount < 250 ? "hourly" : amount < 3000 ? "daily" : "annual" // Adzuna doesn't name the period
    return amount * (PERIODS[period] ?? PERIODS[guess]) * (RATES[currency.trim()] ?? 0)
  }
  // "best" keeps the server's order
  const SORTS = {
    newest: (a, b) => (b.posted ?? "").localeCompare(a.posted ?? ""),
    pay: (a, b) => yearly(b.pay) - yearly(a.pay),
    company: (a, b) => a.company.localeCompare(b.company),
  }

  // the filter buttons. Nothing ticked means show everything; "any" makes it pick-one, with that as the first choice
  const POSTED = { Today: 0, "Last 3 days": 3, "Last 7 days": 7, "Last 14 days": 14, "Last 30 days": 30 }
  const FILTERS = {
    Place: {
      options: ["Sydney", "Melbourne", "Remote", "Hybrid", "Australia"],
      has: (j, o) => (o === "Remote" ? j.place.startsWith("Remote") : o === "Hybrid" ? j.facts.includes("Hybrid") : j.place === o),
    },
    Pay: {
      any: "Any pay",
      options: ["$60K+", "$70K+", "$80K+", "$100K+", "$120K+", "$150K+"],
      has: (j, o) => (yearly(j.pay) ? yearly(j.pay, "high") >= parseInt(o.slice(1)) * 1000 : picked.noPay),
    },
    Type: { options: [...TYPES, "Not stated"], has: (j, o) => (o === "Not stated" ? !TYPES.some((t) => j.facts.includes(t)) : j.facts.includes(o)) },
    Field: { options: ["Tech", "Other"], has: (j, o) => (o === "Tech") === (j.kind === "tech") },
    Posted: { any: "Any time", options: Object.keys(POSTED), has: (j, o) => !!j.posted && daysSince(j.posted) <= POSTED[o] },
    Source: { options: Object.values(SOURCES), has: (j, o) => SOURCES[j.source] === o },
  }
  const filtering = $derived(Object.keys(FILTERS).some((name) => picked[name].length))
  function setFilters(changes) {
    picked = { ...picked, ...changes }
    saveView()
  }
  // kept in the app, so every device shows the same. The browser's copy only avoids a flicker while the page loads
  function saveView() {
    localStorage.setItem("filters", JSON.stringify(picked))
    localStorage.setItem("sort", sort)
    attempt(() => api("/view", "PUT", { filters: picked, sort }))
  }
  attempt(async () => {
    const saved = await api("/view")
    if (saved.filters) picked = { ...NO_FILTERS, ...saved.filters }
    if (saved.sort) sort = saved.sort
  })
  const tick = (name, option) => setFilters({ [name]: picked[name].includes(option) ? picked[name].filter((o) => o !== option) : [...picked[name], option] })

  const visible = $derived(
    jobs
      .filter(
        (j) =>
          Object.entries(FILTERS).every(([name, f]) => !picked[name].length || picked[name].some((o) => f.has(j, o))) &&
          `${j.title} ${j.company} ${j.place}`.toLowerCase().includes(q.trim().toLowerCase()),
      )
      .sort(SORTS[sort] ?? (() => 0)),
  )

  async function api(path, method = "GET", body) {
    const r = await fetch("/api" + path, { method, headers: body && { "Content-Type": "application/json" }, body: body && JSON.stringify(body) })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The app had a problem (${r.status})`)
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

  async function load(name = tab) {
    const found = await api(`/jobs?status=${name}`)
    if (name === tab) jobs = found // the tab may have changed while loading
  }

  async function poll() {
    try {
      const was = status.running
      status = await api("/status")
      if (showLog) log = await api("/log")
      if (status.running || was) await load()
      if (was && !status.running && openId) {
        const id = openId, found = await api(`/jobs/${id}`)
        if (id === openId) job = found
      }
      if (error === "Can't reach the app") error = ""
    } catch {
      error = "Can't reach the app"
    }
  }

  $effect(() => {
    poll()
    const timer = setInterval(poll, 3000)
    return () => clearInterval(timer)
  })
  $effect(() => {
    const name = tab
    openId = null
    attempt(() => load(name))
  })
  $effect(() => {
    const id = openId
    if (!id) return void (job = null)
    attempt(async () => {
      const found = await api(`/jobs/${id}`)
      if (id === openId) job = found
    })
  })
  // follow new log lines, but only while the log is already at the bottom, so you can scroll up to read
  let atEnd = true
  const lastLine = $derived(log.at(-1)?.id)
  $effect(() => {
    if (lastLine && logBox && atEnd) logBox.scrollTop = logBox.scrollHeight
  })

  function pick(id) {
    openId = id
    copied = false
    requestAnimationFrame(() => document.getElementById(`job-${id}`)?.scrollIntoView({ block: "nearest" }))
  }

  function move(step) {
    const at = visible.findIndex((j) => j.id === openId)
    const next = visible[at < 0 ? 0 : Math.min(visible.length - 1, Math.max(0, at + step))]
    if (next) pick(next.id)
  }

  // save the decision and go to the next job
  const decide = (to) =>
    attempt(async () => {
      if (!job || job.id !== openId) return
      const { id, title } = job
      const at = visible.findIndex((j) => j.id === id)
      const next = visible[at + 1] ?? visible[at - 1]
      if (draft) await saveNote()
      await api(`/jobs/${id}`, "POST", { status: to })
      undo = { id, was: tab, title, text: { applied: "Marked as applied", skipped: "Skipped", new: "Moved to review" }[to] }
      jobs = jobs.filter((j) => j.id !== id)
      if (openId === id) next ? pick(next.id) : (openId = null)
      status = await api("/status")
    })

  const blockCompany = () =>
    attempt(async () => {
      const { id, company } = job
      const name = prompt("Block every company with this in its name. Shorten it to cover similar names, for example to one word.", company)?.trim()
      if (!name) return
      const { removed } = await api(`/jobs/${id}/block`, "POST", { name })
      undo = { title: name, text: `${removed} job${removed === 1 ? "" : "s"} removed. Blocked` }
      await load()
      if (openId === id) visible[0] ? pick(visible[0].id) : (openId = null)
      status = await api("/status")
    })

  async function saveNote() {
    const id = openId
    const found = await api(`/jobs/${id}/notes`, "POST", { text: draft })
    drafts[id] = ""
    if (id === openId) job = found
  }
  // have the AI judge this job again, with new feedback or the full ad if either was typed
  const checkAgain = (full_text = "") =>
    attempt(async () => {
      const id = openId
      if (draft) await saveNote()
      await api(`/jobs/${id}/check`, "POST", { full_text })
      if (full_text) ads[id] = ""
      status.running = true // so the next poll knows to reload the job
    })
  const startRun = (path) => attempt(async () => (await api(path, "POST"), (showLog = true), poll()))
  function getNew() {
    if (!status.clash || confirm(`The schedule runs next at ${status.next}. If you get new jobs now, that run won't get any, it will only check the ones you have. Get them now anyway?`)) startRun("/run")
  }
  const writeMessage = () => attempt(async () => (await api(`/jobs/${openId}/message`, "POST"), (writing = openId), (copied = false), (status.running = true)))
  const deleteNote = (id) =>
    attempt(async () => {
      const left = await api(`/notes/${id}`, "PATCH", { text: "" })
      if (job) job.notes = left.filter((n) => n.job_id === job.id)
    })

  function useSettings(s) {
    settings = s
    const now = s.services.find((x) => x.id === s.service)
    form = { service: s.service, key: "", models: now.models, app_id: "", app_key: "", profile: s.profile, blocked: "", titles: s.titles.join("\n"), resume: s.resume }
  }
  const openSettings = (name, row = "") =>
    attempt(async () => {
      schedule = await api("/schedule")
      saved = {}
      popup = name
      opened = row
      useSettings(await api("/settings"))
    })
  const TEXT_BOXES = ["resume", "profile", "titles", "blocked"]
  // put the text of a chosen file in the box, to check before saving
  async function readResume(e) {
    const file = e.target.files[0]
    if (!file) return
    e.target.value = "" // so the same file can be chosen again
    saving = "resume"
    try {
      const r = await fetch("/api/settings/resume/read", { method: "POST", body: file })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(data.detail ?? "The app couldn't read that file")
      form.resume = data.text
      saved = { box: "resume", ok: true, text: "Read, not saved yet. Check the text, then press Save." }
    } catch (error) {
      saved = { box: "resume", ok: false, text: error.message }
    }
    saving = ""
  }
  // save one box of Settings, or remove its key when there is no body
  // My prompt has one Save. Only what changed is sent: new job titles make the next search look back a week
  async function savePrompt(newText, newTitles) {
    saving = "prompt"
    const typed = { ...form }
    try {
      if (newText) await api("/settings/profile", "PUT", { text: typed.profile })
      if (newTitles) await api("/settings/titles", "PUT", { titles: typed.titles.split("\n") })
      useSettings(await api("/settings"))
      saved = { box: "prompt", ok: true, text: "Saved." }
      poll()
    } catch (e) {
      saved = { box: "prompt", ok: false, text: e.message }
    }
    saving = ""
  }
  async function suggestTitles() {
    saving = "suggest"
    try {
      form.titles = (await api("/settings/titles/suggest", "POST")).titles.join("\n")
      saved = { box: "prompt", ok: true, text: "Check these, then save." }
    } catch (e) {
      saved = { box: "prompt", ok: false, text: e.message }
    }
    saving = ""
  }
  async function change(box, path, body) {
    if (!body && !confirm("Remove this key from the app?")) return
    saving = box
    try {
      const typed = form
      useSettings(await api(`/settings/${path}`, body ? "PUT" : "DELETE", body))
      for (const b of TEXT_BOXES) if (b !== box) form[b] = typed[b] // keep what is being typed in the other boxes
      saved = { box, ok: true, text: body ? (TEXT_BOXES.includes(box) ? "Saved." : "Saved. It works.") : "Removed." }
      poll()
    } catch (e) {
      saved = { box, ok: false, text: e.message }
    }
    saving = ""
  }
  // each company blocked or unblocked is saved straight away
  async function saveBlocked(names) {
    saving = "blocked"
    try {
      const adding = names.length > settings.blocked.length
      settings.blocked = (await api("/settings/blocked", "PUT", { names })).blocked
      if (adding) form.blocked = ""
      saved = {}
    } catch (e) {
      saved = { box: "blocked", ok: false, text: e.message }
    }
    saving = ""
  }
  function toggleRow(e, row) {
    e.preventDefault() // the browser would open it by itself too
    opened = opened === row ? "" : row
    saved = {}
  }
  const showModal = (dialog) => dialog.showModal()

  const takeBack = () =>
    attempt(async () => {
      const { id, was } = undo
      await api(`/jobs/${id}`, "POST", { status: ["applied", "skipped"].includes(was) ? was : "new" })
      undo = null
      await load()
      status = await api("/status")
      if (jobs.some((j) => j.id === id)) pick(id)
    })

  const isLink = (url) => /^https?:\/\//.test(url)
  const openAd = () => isLink(job?.url ?? "") && window.open(job.url, "_blank", "noopener,noreferrer")
  function apply() {
    openAd()
    decide("applied")
  }

  function onkey(e) {
    if (settings || e.target.closest?.("[data-slot=resizable-handle]")) return // they use the keys themselves
    if (e.key === "Escape") openFilter = ""
    if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
    if (e.key === "ArrowDown") move(1)
    else if (e.key === "ArrowUp") move(-1)
    else return
    e.preventDefault()
  }

  async function copyMessage() {
    try {
      await navigator.clipboard.writeText(job.message)
    } catch {
      // plain http on another device: browsers only allow the old way
      const box = Object.assign(document.createElement("textarea"), { value: job.message })
      document.body.append(box)
      box.select()
      document.execCommand("copy")
      box.remove()
    }
    copied = true
  }

  const setSchedule = (fields) =>
    attempt(async () => {
      schedule = await api("/schedule", "PATCH", fields)
      status = await api("/status")
    })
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
  // timestamp -> "2h 9m" from now; keeps counting down because the page asks for the status every few seconds
  function timeLeft(t) {
    const mins = Math.max(1, Math.ceil((t * 1000 - Date.now()) / 60000))
    return [Math.floor(mins / 60) && `${Math.floor(mins / 60)}h`, mins % 60 && `${mins % 60}m`].filter(Boolean).join(" ")
  }
  const clock = (t) => new Date(t * 1000).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })
</script>

<!-- a click anywhere else closes the open filter -->
<svelte:window onkeydown={onkey} onclick={(e) => e.target.closest("[data-filter]") || (openFilter = "")} />

{#snippet badge(j)}
  {#if j.verdict}
    <span class="rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap {VERDICTS[j.verdict][1]}">{VERDICTS[j.verdict][0]}</span>
  {:else if tab === "new"}
    <span class="rounded-md bg-muted px-1.5 py-0.5 text-xs whitespace-nowrap {muted}">{j.source.endsWith(" email") && !j.has_full ? "Title only" : j.weak ? "Weak match" : "Not checked yet"}</span>
  {/if}
{/snippet}

{#snippet write(label)}
  <Button variant="outline" size="sm" disabled={status.running || status.demo} onclick={writeMessage}>{status.running && writing === job.id ? "Writing…" : label}</Button>
{/snippet}

<!-- the bottom of a box in Settings: Save, Remove key and the result -->
{#snippet arrow(place)}
  <svg viewBox="0 0 24 24" class="size-3 shrink-0 {place}" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><path d="m5 9 7 7 7-7" /></svg>
{/snippet}

{#snippet foot(box, off, remove)}
  <div class="flex items-center justify-between">
    <Button type="submit" size="sm" disabled={off || !!saving || status.demo}>{saving === box ? "Checking…" : "Save"}</Button>
    {#if remove}<Button variant="destructive" size="sm" disabled={!!saving} onclick={() => change(box, remove)}>Remove key</Button>{/if}
  </div>
  {#if saved.box === box}<p role="status" class={saved.ok ? "text-success" : "text-destructive"}>{saved.text}</p>{/if}
{/snippet}

<main class="mx-auto flex h-dvh max-w-7xl flex-col gap-3 p-4 font-sans">
  <!-- title and main buttons, then tabs on the left with My prompt and Settings on the right (under the tabs if there is no room). Wide screen: all in one row -->
  <header class="flex flex-wrap items-center gap-2">
    <h1 class="order-1 sm:mr-2 bg-linear-to-r from-primary to-primary-end bg-clip-text text-lg font-black whitespace-nowrap max-[379px]:text-base text-transparent sm:text-2xl">Job Searcher</h1>
    <div class="order-2 ml-auto flex items-center gap-1 md:gap-2 xl:order-4 xl:ml-0">
      {#if status.running}
        <Button variant="destructive" size="sm" disabled={status.stop} onclick={() => attempt(() => api("/stop", "POST"))}>{status.stop ? "Stopping…" : "Stop"}</Button>
      {:else}
        <!-- the bright one is the one to press next -->
        <Button variant={status.fetch_at ? "default" : "outline"} size="sm" class="max-[379px]:px-1.5" disabled={status.demo || !status.waiting} onclick={() => startRun("/judge")}>{#if status.waiting}Check {Math.min(status.batch, status.waiting)}<span class="hidden sm:inline">of {status.waiting} jobs</span>{:else}All checked{/if}</Button>
        <span title={status.fetch_at ? "Job sites are checked once a day, so they don't block the app" : ""}>
          <Button variant={status.fetch_at ? "outline" : "default"} size="sm" class="max-[379px]:px-1.5" disabled={status.demo || !!status.fetch_at} onclick={getNew}>
            {#if status.fetch_at}<span>New <span class="max-sm:hidden">jobs</span> in {timeLeft(status.fetch_at)}</span>{:else}Get new jobs{/if}
          </Button>
        </span>
      {/if}
    </div>
    <div class="order-3 flex w-full flex-wrap items-center gap-2 xl:contents">
      <nav class="flex flex-wrap items-center min-[380px]:gap-1.5 md:gap-1 xl:order-2">
        {#each Object.entries(TABS).filter(([name]) => name !== "closed" || tab === name || status.counts.closed) as [name, label]}
          <Button variant={tab === name ? "secondary" : "ghost"} size="sm" class="px-1 sm:px-1.5 xl:px-2.5" aria-pressed={tab === name} onclick={() => (tab = name)}>
            {#if name === "new"}<span class="sm:hidden">Review</span><span class="max-sm:hidden">{label}</span>{:else}{label}{/if} <span class={muted}>{status.counts[name] ?? 0}</span>
          </Button>
        {/each}
      </nav>
      <div class="ml-auto flex gap-2 xl:order-3">
        {#if !status.resume && status.ai}<Button variant="outline" size="sm" class="border-primary font-semibold text-link" onclick={() => openSettings("Settings", "resume")}>Upload resume</Button>{/if}
        <Button variant="outline" size="sm" onclick={() => openSettings("My prompt")}>My prompt</Button>
        <Button variant="outline" size="sm" onclick={() => openSettings("Schedule")}>Schedule</Button>
        <Button variant="outline" size="sm" onclick={() => openSettings("Settings")}>Settings</Button>
      </div>
    </div>
  </header>

  {#if error}<p role="alert" class="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>{/if}
  {#if status.problem}<p role="alert" class="rounded-lg bg-warning/12 px-3 py-2 text-sm text-warning">⚠ {status.problem}</p>{/if}
  {#if status.demo}<p class="rounded-lg bg-accent px-3 py-2 text-sm">These are made-up ads, to try the dashboard.</p>{/if}
  {#if status.missing.length}<p class="text-sm {muted}">Not set up yet: {status.missing.join(" and ")}. Add the keys in Settings.</p>{/if}

  {#if showLog}
    <div class="relative shrink-0">
      <pre bind:this={logBox} onscroll={() => (atEnd = logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight < 20)} class="max-h-56 overflow-auto rounded-xl border bg-card p-3 text-xs break-words whitespace-pre-wrap">{#each log as l (l.id)}<div class={LOG_COLOURS[l.level]}>{clock(l.time)}  {l.msg}</div>{:else}Nothing has run yet.{/each}</pre>
      <Button variant="ghost" size="sm" class="absolute top-1 right-3 bg-card" aria-label="Hide the log" onclick={() => (showLog = false)}>✕</Button>
    </div>
  {/if}

  <!-- search and filters; on a phone they make way for the open job -->
  <section class="relative grid-cols-3 items-center gap-2 text-sm md:flex md:flex-wrap {openId ? 'hidden' : 'grid'}" aria-label="Search and filters">
    <div class="relative col-span-full md:min-w-28 md:flex-1 lg:w-60 lg:flex-none">
      <!-- the browser's own X is hidden: some don't have one -->
      <Input type="search" id="search" class="bg-card pr-9 [&::-webkit-search-cancel-button]:hidden" placeholder="Search" aria-label="Search" bind:value={q} />
      {#if q}<button class="absolute inset-y-0 right-0 w-9 {muted} hover:text-foreground" aria-label="Clear the search" onclick={() => ((q = ""), document.getElementById("search").focus())}>✕</button>{/if}
    </div>
    {#each Object.entries(FILTERS) as [name, f]}
      {@const on = picked[name]}
      <div class="md:relative" data-filter>
        <!-- same look as the Sort box -->
        <button class="{select} flex w-full items-center justify-between gap-1.5 hover:bg-accent {on.length ? 'border-primary font-medium text-link' : ''}" aria-label="{name}: {on.join(', ') || 'any'}" aria-expanded={openFilter === name} onclick={() => (openFilter = openFilter === name ? "" : name)}>
          <span class="truncate">{on.length ? on[0].replace("Last ", "") + (on.length > 1 ? ` +${on.length - 1}` : "") : name}</span>
          {@render arrow("")}
        </button>
        {#if openFilter === name}
          <div role="group" aria-label={name} class="absolute inset-x-0 top-full z-10 mt-1 rounded-xl border bg-card p-1.5 shadow-lg md:right-auto md:w-max md:min-w-52">
            {#if f.any}
              <label class="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-accent">
                <input type="radio" name="filter" class="size-4 accent-primary" checked={!on.length} onchange={() => setFilters({ [name]: [] })} /> {f.any}
              </label>
            {/if}
            {#each f.options as o}
              <label class="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-accent">
                <input type={f.any ? "radio" : "checkbox"} name="filter" class="size-4 accent-primary" checked={on.includes(o)} onchange={() => (f.any ? setFilters({ [name]: [o] }) : tick(name, o))} />
                {o} <span class="ml-auto pl-4 {muted}">{jobs.filter((j) => f.has(j, o)).length}</span>
              </label>
            {/each}
            {#if name === "Pay"}
              <label class="mt-1 flex cursor-pointer items-center gap-2 border-t px-2 pt-2.5 pb-1.5">
                <input type="checkbox" class="size-4 accent-primary" checked={picked.noPay} onchange={() => setFilters({ noPay: !picked.noPay })} /> Include jobs with no pay listed
              </label>
            {/if}
          </div>
        {/if}
      </div>
    {/each}
  </section>

  {#snippet jobList()}
    <section class="flex h-full flex-col" aria-label="Job list">
      <div class="mb-2 flex items-center gap-2 text-sm">
        <span class={muted}>{visible.length === jobs.length ? "" : `${visible.length} of `}{jobs.length} jobs</span>
        {#if filtering}<Button variant="ghost" size="sm" onclick={() => setFilters(NO_FILTERS)}>Reset</Button>{/if}
        <div class="relative ml-auto">
          <!-- its own arrow, so it lines up with the filter buttons -->
          <select class="{select} w-full appearance-none truncate pr-7" aria-label="Sort by" bind:value={sort} onchange={saveView}>
            <option value="best">{tab === "new" ? "Best match" : "Latest"}</option>
            <option value="newest">Newest ad</option><option value="pay">Top pay</option><option value="company">Company</option>
          </select>
          {@render arrow("pointer-events-none absolute top-2.5 right-2")}
        </div>
      </div>
      <ul class="min-h-0 flex-1 divide-y overflow-auto rounded-xl border bg-card">
        {#each visible as j (j.id)}
          <li id="job-{j.id}">
            <button class="w-full px-3 py-2 text-left border-l-3 hover:bg-accent/50 {j.id === openId ? "border-primary bg-accent" : "border-transparent"}" onclick={() => pick(j.id)}>
              <span class="flex items-start justify-between gap-2"><span class="min-w-0 font-medium break-words">{j.title}</span>{@render badge(j)}</span>
              <span class="block truncate text-sm {muted}">{[j.company, j.place].filter(Boolean).join(" · ")}</span>
              <span class="block text-sm {muted}">{[showPay(j.pay), j.posted && ago(j.posted), SOURCES[j.source]].filter(Boolean).join(" · ")}</span>
              {#if j.reason}<span class="block text-sm text-warning">{j.reason}</span>
              {:else if j.warnings[0]?.startsWith("you applied")}<span class="block text-sm text-warning">{j.warnings[0]}</span>{/if}
            </button>
          </li>
        {:else}
          <li class="p-6 text-center text-sm {muted}">{jobs.length ? "Nothing matches these filters." : "Nothing here yet."}</li>
        {/each}
      </ul>
    </section>
  {/snippet}
  {#snippet jobDetails()}
    <section class="h-full overflow-auto rounded-xl border bg-card p-4" aria-label="Job details">
      {#if job}
        {@const a = job.answer}
        <Button variant="ghost" size="sm" class="mb-2 md:hidden" onclick={() => (openId = null)}>← Back to the list</Button>
        <h2 class="text-lg font-bold break-words">{job.title}</h2>
        <p class={muted}>{[job.company, job.place, showPay(job.pay) || "pay not stated", job.posted && `posted ${ago(job.posted)}`].filter(Boolean).join(" · ")}</p>
        {#if tab === "new" && !job.company.includes("not named")}<button class="text-xs {muted} underline hover:text-destructive" onclick={blockCompany}>Block company</button>{/if}

        <div class="my-3 flex flex-wrap items-center gap-2">
          {#if tab === "new"}
            <Button onclick={apply}>Apply</Button>
            <Button variant="outline" onclick={() => decide("skipped")}>Skip</Button>
          {:else}
            {#if isLink(job.url)}<Button variant="outline" onclick={openAd}>Open ad</Button>{/if}
            <Button variant="outline" onclick={() => decide("new")}>Move to review</Button>
          {/if}
        </div>

        {#if a}
          <div class="space-y-3 rounded-lg bg-background p-3 text-sm">
            <p><span class="mr-1 rounded-md px-1.5 py-0.5 font-medium {VERDICTS[job.verdict][1]}">{VERDICTS[job.verdict][0]}</span> {a.day_to_day}</p>
            <ul class="flex flex-wrap gap-x-4 gap-y-1">
              {#each a.must_haves as m}<li title={m.why}><b class={MARKS[m.mark][1]} title={m.mark}>{MARKS[m.mark][0]}</b> {m.need}</li>{/each}
            </ul>
            {#if a.against_feedback}<p class="text-destructive"><b>Your rule:</b> {a.against_feedback}</p>{/if}
            {#if a.deal_breaker}<p class="text-destructive"><b>Problem:</b> {a.deal_breaker}</p>{/if}
            {#if job.source === "Adzuna" && !job.full_text}<p class={muted}>{job.verdict === "open" ? "The ad was cut off before it said what it needs, so this isn't a real answer yet. Paste the full ad below." : "Based on part of the ad only."}</p>{/if}
            {#if a.check_first}<p class="text-warning"><b>Check first:</b> {a.check_first}</p>{/if}
            <p><b>Likely reason for a no:</b> {a.rejection}</p>
            <details class={muted}>
              <summary class="cursor-pointer">How it was scored</summary>
              <div class="mt-2 space-y-2">
                {#each a.must_haves as m}<p>{m.need}{m.core ? " (core)" : ""}: {m.why}{#if m.quote} <span class="italic">Ad: "{m.quote}"</span>{/if}</p>{/each}
                {#if a.years}<p>Asks for {a.years}+ years of experience.</p>{/if}
                <p>{job.label}. Fit: {Object.entries(a.fit).map(([k, v]) => `${k} ${v}`).join(", ")}. Effort to apply: {a.effort}. Checked by {job.model}.</p>
              </div>
            </details>
          </div>
        {/if}
        {#if job.warnings.length}<p class="mt-3 text-sm text-warning">{job.warnings.join(", ")}</p>{/if}
        {#if job.message}
          <div class="mt-3 rounded-lg border p-3 text-sm">
            <div class="mb-1 flex items-center justify-between"><h3 class="font-medium">Draft message</h3><span class="flex gap-1">{@render write("Write again")}<Button variant="outline" size="sm" onclick={copyMessage}>{copied ? "Copied ✓" : "Copy"}</Button></span></div>
            <p class="whitespace-pre-wrap">{job.message}</p>
          </div>
        {:else if !titleOnly && ["new", "applied"].includes(tab)}
          <div class="mt-3">{@render write("Write a message")}</div>
        {/if}

        <div class="mt-3 space-y-2 rounded-lg border p-3 text-sm">
          <h3 class="font-medium">Feedback</h3>
          {#each job.notes as n (n.id)}<div class="flex items-center gap-2 border-l-2 pl-2"><p class="min-w-0 flex-1 break-words {muted}">{n.text}</p><Button variant="ghost" size="sm" onclick={() => deleteNote(n.id)}>Delete</Button></div>{/each}
          <textarea rows="2" maxlength={MAX_NOTE} aria-label="Feedback" bind:value={drafts[job.id]} placeholder="e.g. Too much support work" class={textBox}></textarea>
          <div class="flex flex-wrap items-center gap-2">
            <Button size="sm" disabled={!draft} onclick={() => attempt(saveNote)}>Save</Button>
            {#if !titleOnly}<Button variant="outline" size="sm" disabled={status.running || status.demo} onclick={() => checkAgain()}>{draft ? "Save and check again" : a ? "Check again" : `Ask ${status.ai ?? "the AI"}`}</Button>{/if}
            {#if status.running}<span class={muted}>{status.ai ?? "The AI"} is working...</span>{/if}
          </div>
        </div>

        <!-- left as you last had it when you go to another job -->
        <details class="mt-4">
          <summary class="cursor-pointer font-semibold">The ad{job.full_text ? " (in full)" : ""}</summary>
          <p class="mt-2 text-sm break-words whitespace-pre-wrap">{job.full_text || job.text || "Only the title is known."}</p>
        </details>
        {#if !job.full_text && (titleOnly || job.source === "Adzuna")}
          <div class="mt-3 space-y-2 text-sm">
            <p class={muted}>{titleOnly ? "Alert emails only give the title." : "Adzuna only gives the start of the ad."}
              {#if isLink(job.url)}<a class="text-link underline" href={job.url} target="_blank" rel="noopener noreferrer">Open the ad</a>{:else}Open the ad{/if}, copy all of it and paste it here for a proper check.</p>
            <textarea rows="2" maxlength="30000" aria-label="The full ad" bind:value={ads[job.id]} placeholder="Paste the full ad" class={textBox}></textarea>
            <Button size="sm" disabled={fullAd.length < 100 || status.running || status.demo} onclick={() => checkAgain(fullAd)}>Check full ad</Button>
          </div>
        {/if}
        <p class="mt-4 text-xs {muted}">{job.source}. Rule score {job.points}: {job.why.join(", ")}</p>
        {#if job.source === "Adzuna"}
          <a class="mt-1 inline-flex h-[23px] min-w-[116px] items-center text-sm text-link underline" href="https://www.adzuna.com.au" target="_blank" rel="noreferrer">Jobs by Adzuna</a>
        {:else if job.source === "Himalayas"}
          <a class="mt-1 inline-block text-sm text-link underline" href="https://himalayas.app" target="_blank" rel="noreferrer">From Himalayas</a>
        {/if}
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

  {#if settings}
    <dialog use:showModal onclose={() => (settings = null)} aria-label={popup} class="m-auto max-h-[85dvh] w-[calc(100%-2rem)] max-w-xl space-y-4 overflow-auto rounded-xl border bg-background p-4 sm:p-5 text-sm text-foreground backdrop:bg-black/50">
      <div class="flex items-center justify-between"><h2 class="text-base font-semibold">{popup}</h2><form method="dialog"><Button type="submit" variant="ghost" size="sm" aria-label="Close">✕</Button></form></div>
      {#if popup === "My prompt"}
      {@const newText = form.profile !== settings.profile}
      {@const newTitles = form.titles !== settings.titles.join("\n")}
      <form class="space-y-3" onsubmit={(e) => (e.preventDefault(), savePrompt(newText, newTitles))}>
        <p class={muted}>Everything {status.ai ?? "the AI"} should know when it checks a job: your skills and experience, what you want, and what to leave out. Write it however you like, without your name or contact details. Your resume is sent with it.</p>
        <textarea rows="16" maxlength="10000" aria-label="My prompt" bind:value={form.profile} class="{textBox} h-[40dvh] bg-card"></textarea>
        <div class="flex items-center justify-between gap-2">
          <label for="titles" class="font-medium">Jobs to search for</label>
          <Button variant="ghost" size="sm" disabled={!!saving || status.demo} onclick={suggestTitles}>{saving === "suggest" ? "Choosing…" : "Choose for me"}</Button>
        </div>
        <textarea id="titles" rows="4" placeholder="Built-in searches for junior developer jobs" bind:value={form.titles} class="{textBox} bg-card"></textarea>
        <p class={muted}>One job title on each line, 8 at most.</p>
        {@render foot("prompt", (!newText && !newTitles) || (newText && form.profile.trim().length < 50), "")}
      </form>
      {:else if popup === "Schedule"}
      <section class="space-y-3" aria-label="Schedule">
        <div class="flex flex-wrap items-center gap-3">
          <label class="flex items-center gap-2 font-medium">
            <Switch bind:checked={() => !!schedule.enabled, (on) => setSchedule({ enabled: on })} /> Run by itself
          </label>
          <div class="flex flex-wrap gap-1">
            {#each DAYS as name, n}
              {@const on = schedule.days.includes(n)}
              <Button variant={on ? "secondary" : "ghost"} size="sm" aria-pressed={on} onclick={() => setSchedule({ days: on ? schedule.days.replace(n, "") : schedule.days + n })}>{name}</Button>
            {/each}
          </div>
          <Input type="time" class="w-auto" aria-label="Time" value={schedule.time} onchange={(e) => setSchedule({ time: e.target.value })} />
          <select class="{select} max-w-full" aria-label="Timezone" value={schedule.timezone} onchange={(e) => setSchedule({ timezone: e.target.value })}>
            {#each schedule.timezones as tz}<option value={tz}>{tz.replaceAll("_", " ")}</option>{/each}
          </select>
          <span class={muted}>{status.next ? `Next: ${status.next}` : "Off"}</span>
          {#if status.clash && status.fetch_at}<span class="text-warning">Too soon after the last time you got jobs, so that run will only check the ones you have.</span>{/if}
        </div>
      </section>
      {:else}
      <div class="divide-y overflow-hidden rounded-xl border bg-card">
        <details class="group" open={opened === "resume"}>
          <summary class="flex cursor-pointer list-none items-center gap-3 px-4 py-3 hover:bg-accent/50 [&::-webkit-details-marker]:hidden" onclick={(e) => toggleRow(e, "resume")}>
            <span class="font-medium">Resume</span><span class="ml-auto truncate {muted}">{settings.resume ? "Added" : "None yet"}</span><span class="{muted} transition-transform group-open:rotate-90" aria-hidden="true">›</span>
          </summary>
          <form class="space-y-3 px-4 pb-4" onsubmit={(e) => (e.preventDefault(), change("resume", "resume", { text: form.resume }))}>
            <p class={muted}>The AI uses it to check jobs and write messages. Your name and contact details are taken out, but check the text yourself. The file isn't kept.</p>
            <input type="file" accept=".pdf,.docx,.txt,.md" class="hidden" bind:this={filePicker} onchange={readResume} />
            <Button variant="outline" size="sm" disabled={!!saving} onclick={() => filePicker.click()}>{form.resume ? "Choose another file" : "Choose a file"}</Button>
            {#if form.resume || settings.resume}<textarea rows="8" maxlength="15000" aria-label="Resume text" bind:value={form.resume} class={textBox}></textarea>{/if}
            {@render foot("resume", form.resume === settings.resume, "")}
          </form>
        </details>
        <details class="group" open={opened === "blocked"}>
          <summary class="flex cursor-pointer list-none items-center gap-3 px-4 py-3 hover:bg-accent/50 [&::-webkit-details-marker]:hidden" onclick={(e) => toggleRow(e, "blocked")}>
            <span class="font-medium">Blocked companies</span><span class="ml-auto truncate {muted}">{settings.blocked.length}</span><span class="{muted} transition-transform group-open:rotate-90" aria-hidden="true">›</span>
          </summary>
          <section class="space-y-3 px-4 pb-4" aria-label="Blocked companies">
            <p class={muted}>New ads from them are removed.</p>
            <form class="flex gap-2" onsubmit={(e) => (e.preventDefault(), saveBlocked([form.blocked.trim(), ...settings.blocked]))}>
              <Input class="min-w-0 flex-1" aria-label="Company to block" placeholder="Company name" maxlength="100" bind:value={form.blocked} />
              <Button type="submit" size="sm" class="h-8" disabled={form.blocked.trim().length < 2 || !!saving || status.demo}>Block</Button>
            </form>
            {#if saved.box === "blocked"}<p role="alert" class="text-destructive">{saved.text}</p>{/if}
            {#if settings.blocked.length}
              <ul class="max-h-64 divide-y overflow-auto rounded-lg border">
                {#each settings.blocked as name (name)}
                  <li class="flex items-center gap-2 py-1 pr-1 pl-3">
                    <span class="min-w-0 flex-1 break-words">{name}</span>
                    <Button variant="ghost" size="sm" aria-label="Unblock {name}" disabled={!!saving || status.demo} onclick={() => saveBlocked(settings.blocked.filter((x) => x !== name))}>Unblock</Button>
                  </li>
                {/each}
              </ul>
            {/if}
          </section>
        </details>
        <details class="group" open={opened === "ai"}>
          <summary class="flex cursor-pointer list-none items-center gap-3 px-4 py-3 hover:bg-accent/50 [&::-webkit-details-marker]:hidden" onclick={(e) => toggleRow(e, "ai")}>
            <span class="font-medium">AI</span><span class="ml-auto truncate {muted}">{status.ai ?? "Not connected"}</span><span class="{muted} transition-transform group-open:rotate-90" aria-hidden="true">›</span>
          </summary>
          <form class="space-y-3 px-4 pb-4" onsubmit={(e) => (e.preventDefault(), change("ai", "ai", { service: form.service, key: form.key, models: form.models }))}>
            <div class="space-y-2 {muted}"><p>{chosen.cost} <a class="text-link underline" href={chosen.get_key} target="_blank" rel="noreferrer">{form.service === "plan" ? "How it works" : "Get a key"}</a></p><p>Add a comma and a second model as a backup if the first is busy. Saving sends each one a tiny test.</p></div>
            <!-- a typed key is cleared when the service changes, so it can't be sent to the wrong one -->
            <select class="{select} w-full" aria-label="AI service" bind:value={form.service} onchange={() => ((form.key = ""), (form.models = chosen.models))}>
              {#each settings.services as s}<option value={s.id}>{s.name}{s.set ? " ✓" : ""}{s.id === settings.service ? " (in use)" : ""}</option>{/each}
            </select>
            <Input type="password" autocomplete="off" aria-label="AI key" placeholder={chosen.set ? `Key saved${chosen.end ? ` (…${chosen.end})` : ""}. Paste a new one to replace it` : "Paste the key"} bind:value={form.key} />
            <label class="flex items-center gap-2">Model <Input class="flex-1" autocapitalize="off" bind:value={form.models} /></label>
            {@render foot("ai", !form.key.trim() && (!chosen.set || (form.service === settings.service && form.models.trim() === chosen.models)), chosen.saved && form.service)}
          </form>
        </details>
        <details class="group" open={opened === "adzuna"}>
          <summary class="flex cursor-pointer list-none items-center gap-3 px-4 py-3 hover:bg-accent/50 [&::-webkit-details-marker]:hidden" onclick={(e) => toggleRow(e, "adzuna")}>
            <span class="font-medium">Adzuna</span><span class="ml-auto truncate {muted}">{settings.adzuna.set ? "Connected" : "Not connected"}</span><span class="{muted} transition-transform group-open:rotate-90" aria-hidden="true">›</span>
          </summary>
          <form class="space-y-3 px-4 pb-4" onsubmit={(e) => (e.preventDefault(), change("adzuna", "adzuna", { app_id: form.app_id, app_key: form.app_key }))}>
            <div class="space-y-2 {muted}"><p>Free. Both values are on one page. <a class="text-link underline" href="https://developer.adzuna.com/" target="_blank" rel="noreferrer">Get the keys</a></p></div>
            <Input autocomplete="off" aria-label="Adzuna application ID" placeholder={settings.adzuna.set ? "ID saved. Paste a new one to replace it" : "Application ID"} bind:value={form.app_id} />
            <Input type="password" autocomplete="off" aria-label="Adzuna application key" placeholder={settings.adzuna.set ? "Key saved. Paste a new one to replace it" : "Application key"} bind:value={form.app_key} />
            {@render foot("adzuna", !(form.app_id.trim() && form.app_key.trim()), settings.adzuna.saved && "adzuna")}
          </form>
        </details>
      </div>
      {#if settings.open_to.length}<p class="text-xs text-warning">No login: any device that can reach {settings.open_to.join(" or ")} can open this app and change these settings.</p>
      {:else}<p class="text-xs {muted}">Only this computer can open the app.</p>{/if}
      {/if}
    </dialog>
  {/if}

  {#if undo}
    <div role="status" class="fixed inset-x-4 bottom-4 mx-auto flex max-w-md items-center gap-3 rounded-xl border bg-popover px-4 py-2 text-sm shadow-lg">
      <span class="min-w-0 flex-1 truncate">{undo.text}: {undo.title}</span>
      {#if undo.id}<Button variant="ghost" size="sm" onclick={takeBack}>Undo</Button>{/if}
      <Button variant="ghost" size="sm" aria-label="Hide" onclick={() => (undo = null)}>✕</Button>
    </div>
  {/if}
</main>
