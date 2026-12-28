<script>
  import { Button } from "$lib/ui/button"
  import { Input } from "$lib/ui/input"
  import { Switch } from "$lib/ui/switch"

  const TABS = { new: "To review", applied: "Applied", skipped: "Skipped", removed: "Removed", closed: "Closed" }
  const SKIP_REASONS = ["Too senior", "Wrong stack", "Location", "Pay", "Not interested"]
  const MARKS = { met: ["✓", "text-success"], partly: ["~", "text-warning"], missing: ["✗", "text-destructive"] }
  const VERDICTS = { apply: ["Apply", "bg-success/15 text-success"], maybe: ["If you have time", "bg-warning/15 text-warning"], skip: ["Poor match", "bg-muted text-muted-foreground"] }
  const LOG_COLOURS = { job: "mt-2 font-semibold", ok: "text-success", warn: "text-warning", error: "text-destructive" }
  const TYPES = ["Permanent", "Contract", "Casual", "Full time", "Part time"]
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
  const muted = "text-muted-foreground"
  const select = "h-8 rounded-lg border border-input bg-card px-2 text-sm"

  let tab = $state("new")
  let jobs = $state([])
  let openId = $state(null) // job picked in the list
  let job = $state(null) // that job in full
  let place = $state("all"), kind = $state("all"), type = $state("all"), q = $state("")
  let sort = $state(localStorage.getItem("sort") ?? "best")
  let status = $state({ counts: {}, missing: [] })
  let panel = $state("") // "log" or "schedule"
  let log = $state([])
  let schedule = $state(null)
  let undo = $state(null) // last decision: { id, title, was, text }
  let error = $state("")
  let copied = $state(false)
  let logBox = $state()

  // the low end of the pay as rough Australian dollars a year, only for sorting; 0 when unknown
  const RATES = { A$: 1, USD: 1.5, EUR: 1.7, GBP: 2 }
  const PERIODS = { hourly: 1976, hour: 1976, daily: 230, day: 230, weekly: 52, week: 52, monthly: 12, annual: 1, year: 1 }
  function yearly(pay) {
    const [, currency, low, period] = (pay ?? "").match(/^(A\$|[A-Z]{3} )([\d,.]+)(?:-[\d,.]+)? ?(?:an? )?(\w*)/) ?? []
    if (!low) return 0
    const amount = +low.replaceAll(",", "")
    const guess = amount < 250 ? "hourly" : amount < 3000 ? "daily" : "annual" // Adzuna doesn't name the period
    return amount * (PERIODS[period] ?? PERIODS[guess]) * (RATES[currency.trim()] ?? 0)
  }
  // "best" keeps the server's order
  const SORTS = {
    newest: (a, b) => (b.posted ?? "").localeCompare(a.posted ?? ""),
    pay: (a, b) => yearly(b.pay) - yearly(a.pay),
    company: (a, b) => a.company.localeCompare(b.company),
  }

  const visible = $derived(
    jobs
      .filter(
        (j) =>
          (place === "all" || (place === "Remote" ? j.place.startsWith("Remote") : place === "Hybrid" ? j.facts.includes("Hybrid") : j.place === place)) &&
          (type === "all" || (type === "none" ? !TYPES.some((t) => j.facts.includes(t)) : j.facts.includes(type))) &&
          (kind === "all" || (kind === "tech") === (j.kind === "tech")) &&
          `${j.title} ${j.company}`.toLowerCase().includes(q.toLowerCase()),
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
      if (panel === "log") log = await api("/log")
      if (status.running || was) await load()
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
  const decide = (to, reason = "") =>
    attempt(async () => {
      if (!job || job.id !== openId) return
      const { id, title } = job
      const at = visible.findIndex((j) => j.id === id)
      const next = visible[at + 1] ?? visible[at - 1]
      await api(`/jobs/${id}`, "POST", { status: to, reason })
      undo = { id, was: tab, title, text: { applied: "Marked as applied", skipped: "Skipped", new: "Moved to review" }[to] }
      jobs = jobs.filter((j) => j.id !== id)
      if (openId === id) next ? pick(next.id) : (openId = null)
      status = await api("/status")
    })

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
    if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
    const review = job && job.id === openId && tab === "new"
    if (e.key === "j" || e.key === "ArrowDown") move(1)
    else if (e.key === "k" || e.key === "ArrowUp") move(-1)
    else if (e.key === "o" && job) openAd()
    else if (e.key === "a" && review) apply()
    else if (e.key === "s" && review) decide("skipped")
    else if (e.key === "u" && undo) takeBack()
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

  const togglePanel = (name) =>
    attempt(async () => {
      panel = panel === name ? "" : name
      atEnd = true
      if (panel === "log") log = await api("/log")
      if (panel === "schedule") schedule = await api("/schedule")
    })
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
  const day = (text) => (text ? new Date(text + "T00:00").toLocaleDateString("en-AU", { day: "numeric", month: "short" }) : "")
  const clock = (t) => new Date(t * 1000).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })
</script>

<svelte:window onkeydown={onkey} />

{#snippet badge(j)}
  {#if j.verdict}
    <span class="rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap {VERDICTS[j.verdict][1]}">{j.label} · {j.fit}</span>
  {:else if tab === "new"}
    <span class="rounded-md bg-muted px-1.5 py-0.5 text-xs whitespace-nowrap {muted}">{j.source.endsWith(" email") ? "Title only" : "Not judged yet"}</span>
  {/if}
{/snippet}

<main class="mx-auto flex h-dvh max-w-7xl flex-col gap-3 p-4 font-sans">
  <header class="flex flex-wrap items-center gap-2">
    <h1 class="mr-2 text-xl font-bold">Jobs</h1>
    <nav class="flex flex-wrap gap-1">
      {#each Object.entries(TABS) as [name, label]}
        <Button variant={tab === name ? "secondary" : "ghost"} size="sm" aria-pressed={tab === name} onclick={() => (tab = name)}>
          {label} <span class={muted}>{status.counts[name] ?? 0}</span>
        </Button>
      {/each}
    </nav>
    <div class="ml-auto flex items-center gap-1">
      <Button variant={panel === "log" ? "secondary" : "ghost"} size="sm" onclick={() => togglePanel("log")}>Log</Button>
      <Button variant={panel === "schedule" ? "secondary" : "ghost"} size="sm" onclick={() => togglePanel("schedule")}>Schedule</Button>
      {#if status.running}
        <Button variant="destructive" size="sm" disabled={status.stop} onclick={() => attempt(() => api("/stop", "POST"))}>{status.stop ? "Stopping…" : "Stop"}</Button>
      {:else}
        <Button size="sm" disabled={status.demo} onclick={() => attempt(async () => (await api("/run", "POST"), (panel = "log"), poll()))}>Run now</Button>
      {/if}
    </div>
  </header>

  {#if error}<p role="alert" class="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>{/if}
  {#if status.problem}<p role="alert" class="rounded-lg bg-warning/12 px-3 py-2 text-sm text-warning">⚠ {status.problem}</p>{/if}
  {#if status.demo}<p class="rounded-lg bg-accent px-3 py-2 text-sm">These are made-up ads, to try the dashboard.</p>{/if}
  {#if status.missing.length}<p class="text-sm {muted}">Not set up yet: {status.missing.join(" and ")}. Add the keys to .env, then restart.</p>{/if}

  {#if panel === "log"}
    <pre bind:this={logBox} onscroll={() => (atEnd = logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight < 20)} class="max-h-56 shrink-0 overflow-auto rounded-xl border bg-card p-3 text-xs break-words whitespace-pre-wrap">{#each log as l (l.id)}<div class={LOG_COLOURS[l.level]}>{clock(l.time)}  {l.msg}</div>{:else}Nothing has run yet.{/each}</pre>
  {:else if panel === "schedule" && schedule}
    <div class="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-3 text-sm">
      <label class="flex items-center gap-2 font-medium">
        <Switch bind:checked={() => !!schedule.enabled, (on) => setSchedule({ enabled: on })} /> Run by itself
      </label>
      <div class="flex gap-1">
        {#each DAYS as name, n}
          {@const on = schedule.days.includes(n)}
          <Button variant={on ? "secondary" : "ghost"} size="sm" aria-pressed={on} onclick={() => setSchedule({ days: on ? schedule.days.replace(n, "") : schedule.days + n })}>{name}</Button>
        {/each}
      </div>
      <Input type="time" class="w-auto" aria-label="Time" value={schedule.time} onchange={(e) => setSchedule({ time: e.target.value })} />
      <select class={select} aria-label="Timezone" value={schedule.timezone} onchange={(e) => setSchedule({ timezone: e.target.value })}>
        {#each schedule.timezones as tz}<option value={tz}>{tz.replaceAll("_", " ")}</option>{/each}
      </select>
      <span class={muted}>{status.next ? `Next: ${status.next}` : "Off"}</span>
    </div>
  {/if}

  <div class="grid min-h-0 flex-1 gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
    <section class="flex min-h-0 flex-col gap-2 {openId ? 'hidden md:flex' : ''}" aria-label="Job list">
      <div class="grid grid-cols-2 gap-2 xl:grid-cols-4">
        <Input type="search" class="col-span-full" placeholder="Search" aria-label="Search" bind:value={q} />
        <select class="{select} min-w-0" aria-label="Sort by" bind:value={sort} onchange={() => localStorage.setItem("sort", sort)}>
          <option value="best">{tab === "new" ? "Best match" : "Latest change"}</option>
          <option value="newest">Newest ad</option><option value="pay">Highest pay</option><option value="company">Company A-Z</option>
        </select>
        <select class="{select} min-w-0" aria-label="Place" bind:value={place}>
          <option value="all">All places</option>
          {#each ["Sydney", "Melbourne", "Remote", "Hybrid", "Australia"] as p}<option>{p}</option>{/each}
        </select>
        <select class="{select} min-w-0" aria-label="Job type" bind:value={type}>
          <option value="all">All job types</option>
          {#each TYPES as t}<option>{t}</option>{/each}
          <option value="none">Not stated</option>
        </select>
        <select class="{select} min-w-0" aria-label="Field" bind:value={kind}>
          <option value="all">All fields</option><option value="tech">Tech</option><option value="other">Other</option>
        </select>
      </div>
      <ul class="min-h-0 flex-1 divide-y overflow-auto rounded-xl border bg-card">
        {#each visible as j (j.id)}
          <li id="job-{j.id}">
            <button class="w-full px-3 py-2 text-left border-l-3 hover:bg-accent/50 {j.id === openId ? "border-primary bg-accent" : "border-transparent"}" onclick={() => pick(j.id)}>
              <span class="flex items-start justify-between gap-2"><span class="min-w-0 font-medium break-words">{j.title}</span>{@render badge(j)}</span>
              <span class="block text-sm {muted}">{[j.company, j.place, day(j.posted), j.source].filter(Boolean).join(" · ")}</span>
              <span class="block text-sm"><span class={j.pay ? "font-medium" : muted}>{showPay(j.pay) || "Pay not stated"}</span><span class={muted}>{j.facts.map((f) => " · " + f).join("")}</span></span>
              {#if j.reason}<span class="block text-sm text-warning">{j.reason}</span>
              {:else if j.warnings.length}<span class="block text-sm text-warning">{j.warnings.join(", ")}</span>{/if}
            </button>
          </li>
        {:else}
          <li class="p-6 text-center text-sm {muted}">{jobs.length ? "Nothing matches these filters." : "Nothing here yet."}</li>
        {/each}
      </ul>
      <p class="hidden text-xs md:block {muted}">Keys: J and K move · A apply · S skip · O open ad · U undo</p>
    </section>

    <section class="min-h-0 overflow-auto rounded-xl border bg-card p-4 {openId ? '' : 'hidden md:block'}" aria-label="Job details">
      {#if job}
        {@const a = job.answer}
        <Button variant="ghost" size="sm" class="mb-2 md:hidden" onclick={() => (openId = null)}>← Back to the list</Button>
        <h2 class="text-lg font-bold break-words">{job.title}</h2>
        <p class={muted}>{[job.company, job.place, showPay(job.pay), `posted ${day(job.posted)}`].filter(Boolean).join(" · ")}</p>

        <div class="my-3 flex flex-wrap items-center gap-2">
          {#if tab === "new"}
            <Button onclick={apply}>Apply</Button>
            <Button variant="outline" onclick={() => decide("skipped")}>Skip</Button>
            {#each SKIP_REASONS as r}<Button variant="ghost" size="sm" class={muted} title="Skip: {r}" onclick={() => decide("skipped", r)}>{r}</Button>{/each}
          {:else}
            {#if isLink(job.url)}<Button variant="outline" onclick={openAd}>Open ad</Button>{/if}
            <Button variant="outline" onclick={() => decide("new")}>Move to review</Button>
          {/if}
        </div>

        {#if a}
          <div class="space-y-3 rounded-lg bg-background p-3 text-sm">
            <p><span class="mr-1 rounded-md px-1.5 py-0.5 font-medium {VERDICTS[job.verdict][1]}">{VERDICTS[job.verdict][0]}</span> <b>{job.label}</b>, fit {job.fit} out of 5</p>
            {#if job.source === "Adzuna"}<p class="text-warning">Not fully checked: only part of the ad was available.</p>{/if}
            <p>{a.day_to_day}</p>
            <ul class="space-y-1">
              {#each a.must_haves as m}
                <li class="flex gap-2"><b class={MARKS[m.mark][1]} title={m.mark}>{MARKS[m.mark][0]}</b><span>{m.need} <span class={muted}>({m.why})</span></span></li>
              {/each}
            </ul>
            {#if a.years}<p>Asks for {a.years}+ years of experience.</p>{/if}
            {#if a.deal_breaker}<p class="text-destructive"><b>Problem:</b> {a.deal_breaker}</p>{/if}
            {#if a.check_first}<p class="text-warning"><b>Check first:</b> {a.check_first}</p>{/if}
            <p><b>Likely reason for a no:</b> {a.rejection}</p>
            <p class={muted}>Fit: {Object.entries(a.fit).map(([k, v]) => `${k} ${v}`).join(", ")}. Effort to apply: {a.effort}. Judged by {job.model}.</p>
          </div>
        {/if}
        {#if job.warnings.length}<p class="mt-3 text-sm text-warning">⚠ {job.warnings.join(", ")}</p>{/if}
        {#if job.message}
          <div class="mt-3 rounded-lg border p-3 text-sm">
            <div class="mb-1 flex items-center justify-between"><b>Draft message</b><Button variant="outline" size="sm" onclick={copyMessage}>{copied ? "Copied ✓" : "Copy"}</Button></div>
            <p class="whitespace-pre-wrap">{job.message}</p>
          </div>
        {/if}

        <h3 class="mt-4 mb-1 font-semibold">The ad</h3>
        <p class="text-sm break-words whitespace-pre-wrap">{job.source.endsWith(" email") ? `Alert emails only give the title, so open the ad to read it.\n${job.text}` : job.text}</p>
        <p class="mt-4 text-xs {muted}">Rule score {job.points}: {job.why.join(", ")}</p>
        {#if job.source === "Adzuna"}
          <a class="mt-1 inline-flex h-[23px] min-w-[116px] items-center text-sm text-primary underline" href="https://www.adzuna.com.au" target="_blank" rel="noreferrer">Jobs by Adzuna</a>
        {:else if job.source === "Himalayas"}
          <a class="mt-1 inline-block text-sm text-primary underline" href="https://himalayas.app" target="_blank" rel="noreferrer">From Himalayas</a>
        {/if}
      {:else}
        <p class="p-6 text-center text-sm {muted}">Pick a job from the list.</p>
      {/if}
    </section>
  </div>

  {#if undo}
    <div role="status" class="fixed inset-x-4 bottom-4 mx-auto flex max-w-md items-center gap-3 rounded-xl border bg-popover px-4 py-2 text-sm shadow-lg">
      <span class="min-w-0 flex-1 truncate">{undo.text}: {undo.title}</span>
      <Button variant="ghost" size="sm" onclick={takeBack}>Undo</Button>
      <Button variant="ghost" size="sm" aria-label="Hide" onclick={() => (undo = null)}>✕</Button>
    </div>
  {/if}
</main>
