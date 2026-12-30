<script>
  import { Button } from "$lib/ui/button"
  import { Input } from "$lib/ui/input"
  import * as Resizable from "$lib/ui/resizable"
  import { untrack } from "svelte"
  import { MediaQuery } from "svelte/reactivity"

  const TABS = { new: "To review", applied: "Applied", skipped: "Skipped", removed: "Removed", closed: "Closed" }
  const MARKS = { met: ["✓", "text-success"], partly: ["~", "text-warning"], missing: ["✗", "text-destructive"] }
  const VERDICTS = { apply: ["Apply", "bg-success/15 text-success"], maybe: ["Maybe", "bg-warning/15 text-warning"], open: ["Needs full ad", "bg-primary/15 text-link"], skip: ["Poor match", "bg-muted text-muted-foreground"] }
  // where jobs are fetched from: the name saved with each job, and the one shown
  const SOURCES = { "Company site": "Company sites", Himalayas: "Himalayas", Adzuna: "Adzuna", "SEEK email": "SEEK", "LinkedIn email": "LinkedIn", Indeed: "Indeed", Pasted: "Added by you" }
  const OUTCOMES = { interview: "Interview", offer: "Offer", rejected: "Rejected" }
  const OLD = 21 // days: the job may be filled
  const muted = "text-muted-foreground"
  const wide = new MediaQuery("min-width: 768px") // the list and the job side by side, or one at a time on a phone

  let tab = $state("new")
  let jobs = $state([])
  let openId = $state(null) // job picked in the list
  let job = $state(null) // that job in full
  let q = $state("")
  let shown = $state(null) // job numbers Claude was asked to show, in order. null = all
  let status = $state({ counts: {} })
  let undo = $state(null) // last decision: { id, title, was, text }
  let error = $state("")
  let said = $state([]) // what you asked and what the app answered: { you, app }
  let typed = $state("")
  let asking = $state(false)
  // ready-made starts for a message. Each is a tag inside the box. ad: the box is for a full ad
  const PRESETS = {
    titles: { tag: "Search for", hint: "junior developer, web developer" },
    profile: { tag: "Update profile", hint: "I'm OK with on-call work now" },
    schedule: { tag: "Schedule", hint: "weekdays at 7am, or off" },
    block: { tag: "Block", hint: "company name" },
    feedback: { tag: "Feedback", hint: "too much support work" },
    check: { tag: "Full ad", hint: "paste the full ad", ad: true, send: "Check" },
    pack: { tag: "Apply pack", hint: "paste the full ad", ad: true, send: "Make pack" },
    add: { tag: "Add a job", hint: "paste the whole ad, from any site", ad: true, send: "Add" },
    contact: { tag: "Message to", hint: "Sam, we worked together", send: "Write" },
  }
  let preset = $state("") // the first tag in the box
  let value = $state("") // the second one, like a company's name
  const chosen = $derived(PRESETS[preset])
  let box = $state()
  let opening = null // job to open once its tab has loaded
  const cutOff = $derived(!!job && !job.full_text && (job.source === "Adzuna" || job.source.endsWith(" email"))) // only part of the ad is known
  let copied = $state("") // which part was just copied

  const visible = $derived(
    (shown ? shown.map((id) => jobs.find((j) => j.id === id)).filter(Boolean) : jobs).filter((j) => `${j.title} ${j.company} ${j.place}`.toLowerCase().includes(q.trim().toLowerCase())),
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
      const now = await api("/status")
      const was = status.running, counts = JSON.stringify(status.counts) // read now, as another check may have come back first
      status = now
      if (status.running || was || JSON.stringify(status.counts) !== counts) await load() // the assistant may have changed something
      if (was && !status.running && said.length) said.push({ you: "", app: status.result?.text || status.problem || "Finished." })
      if (was && !status.running && status.result?.job) {
        if (tab === "new") pick(status.result.job)
        else [opening, tab] = [status.result.job, "new"]
      }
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
    openId = opening
    opening = null
    attempt(() => load(name))
  })
  $effect(() => {
    const id = openId
    if (untrack(() => preset)) preset = value = typed = "" // it was about the other job
    if (!id) return void (job = null)
    attempt(async () => {
      const found = await api(`/jobs/${id}`)
      if (id === openId) job = found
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

  // save the decision and go to the next job
  const decide = (to) =>
    attempt(async () => {
      if (!job || job.id !== openId) return
      const { id, title, decided_at: at0 } = job
      const at = visible.findIndex((j) => j.id === id)
      const next = visible[at + 1] ?? visible[at - 1]
      await api(`/jobs/${id}`, "POST", { status: to })
      undo = { id, was: tab, at: at0, title, text: { applied: "Marked as applied", skipped: "Skipped", new: "Moved to review" }[to] }
      jobs = jobs.filter((j) => j.id !== id)
      if (openId === id) next ? pick(next.id) : (openId = null)
      status = await api("/status")
    })

  const takeBack = () =>
    attempt(async () => {
      const { id, was, at } = undo
      await api(`/jobs/${id}`, "POST", ["applied", "skipped"].includes(was) ? { status: was, at } : { status: "new" })
      undo = null
      await load()
      status = await api("/status")
      if (jobs.some((j) => j.id === id)) pick(id)
    })

  // a button that starts something straight away, without asking Claude what it means
  const run = (name, path, body) =>
    attempt(async () => {
      await api(path, "POST", body)
      status.running = true // so even a very quick one is reported when it ends
      said = [...said, { you: name, app: "Started. This can take a few minutes." }]
      if (preset) use("")
      await poll()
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
    if (text.length < 600 || preset || status.demo || (e.target !== box && /INPUT|TEXTAREA/.test(e.target.tagName))) return
    e.preventDefault()
    const words = (job?.title.toLowerCase().match(/\w{3,}/g) ?? []), found = text.toLowerCase()
    use(job && tab === "new" && words.filter((w) => found.includes(w)).length >= words.length * 0.6 ? "check" : "add")
    typed = text.slice(0, 30000)
  }
  // put a tag in the box, or "" to empty it
  function use(name, given = "") {
    preset = name
    value = given
    typed = ""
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
    else if (e.key === "Enter" && !e.shiftKey && !chosen?.ad) ask()
    else return
    e.preventDefault()
  }
  const makePack = () => (cutOff ? use("pack") : run("Make the apply pack", `/jobs/${openId}/pack`, {}))
  // timestamp -> "2h 9m" from now
  function timeLeft(at) {
    const mins = Math.max(1, Math.ceil((at * 1000 - Date.now()) / 60000))
    return [Math.floor(mins / 60) && `${Math.floor(mins / 60)}h`, mins % 60 && `${mins % 60}m`].filter(Boolean).join(" ")
  }

  // the box at the bottom: Claude works out what you want, and the app does it
  async function ask() {
    const words = [value, typed.trim()].filter(Boolean).join(" ")
    if (!words || asking) return
    if (preset === "add") return run(chosen.tag, "/jobs", { text: words })
    if (preset === "contact") return run(`Message to ${words}`, `/jobs/${openId}/contact`, { who: words })
    if (chosen?.ad) return run(chosen.tag, `/jobs/${openId}/check`, { full_text: words, pack: preset === "pack" })
    const text = words, tag = ["add", "contact"].includes(preset) ? "" : preset
    asking = true
    use("")
    const history = said.filter((s) => s.you && s.app).slice(-4)
    said = [...said, { you: tag ? `${PRESETS[tag].tag}: ${text}` : text, app: "" }]
    try {
      const answer = await api("/ask", "POST", { text, tag, job: openId, history })
      said.at(-1).app = answer.reply
      if (answer.show) {
        tab = "new"
        shown = answer.show
        openId = null
        q = ""
      }
      const id = openId
      await poll()
      await load()
      if (id) {
        const found = await api(`/jobs/${id}`)
        if (id === openId) job = found
      }
    } catch (e) {
      said.at(-1).app = e.message
    }
    asking = false
  }

  const isLink = (url) => /^https?:\/\//.test(url)
  const openAd = () => isLink(job?.url ?? "") && window.open(job.url, "_blank", "noopener,noreferrer")

  function onkey(e) {
    if (e.target.closest?.("[data-slot=resizable-handle]")) return // it uses the keys itself
    if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
    if (e.key === "ArrowDown") move(1)
    else if (e.key === "ArrowUp") move(-1)
    else return
    e.preventDefault()
  }

  async function copy(part, text) {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      // plain http on another device: browsers only allow the old way
      const box = Object.assign(document.createElement("textarea"), { value: text })
      document.body.append(box)
      box.select()
      document.execCommand("copy")
      box.remove()
    }
    copied = part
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

{#snippet badge(j)}
  {#if j.verdict}
    <span class="rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap {VERDICTS[j.verdict][1]}">{VERDICTS[j.verdict][0]}</span>
  {:else if tab === "new"}
    <span class="rounded-md bg-muted px-1.5 py-0.5 text-xs whitespace-nowrap {muted}">{j.source.endsWith(" email") && !j.has_full ? "Title only" : j.weak ? "Weak match" : "Not checked yet"}</span>
  {/if}
{/snippet}

{#snippet part(name, text)}
  <div class="flex items-center justify-between"><h3 class="font-medium">{name}</h3><Button variant="outline" size="sm" aria-label="Copy: {name}" onclick={() => copy(name, text)}>{copied === name ? "Copied ✓" : "Copy"}</Button></div>
{/snippet}

<main class="mx-auto flex h-dvh max-w-7xl flex-col gap-3 p-4 font-sans">
  <header class="flex flex-wrap items-center gap-2">
    <h1 class="bg-linear-to-r from-primary to-primary-end bg-clip-text text-lg font-black whitespace-nowrap text-transparent sm:mr-2 sm:text-2xl">Job <span class="max-sm:hidden">Search</span> Copilot</h1>
    <div class="ml-auto flex min-w-0 items-center gap-1 sm:gap-2 md:order-last">
      {#if status.running}
        <span role="status" class="hidden min-w-0 truncate text-sm sm:block {muted}">{status.last || "Working…"}</span>
        <Button variant="destructive" size="sm" disabled={status.stop} onclick={() => attempt(() => api("/stop", "POST"))}>{status.stop ? "Stopping…" : "Stop"}</Button>
      {:else}
        <Button variant="outline" size="sm" class="max-[379px]:px-1.5" disabled={status.demo || !status.waiting} onclick={() => run("Check waiting jobs", "/judge")}>{#if status.waiting}Check {Math.min(status.batch, status.waiting)}<span class="max-sm:hidden">jobs</span>{:else}All checked{/if}</Button>
        <Button size="sm" class="max-[379px]:px-1.5" disabled={status.demo || !!status.fetch_at} onclick={() => run("Get new jobs", "/run")}>{status.fetch_at ? `New in ${timeLeft(status.fetch_at)}` : "Get new jobs"}</Button>
      {/if}
    </div>
    <nav class="flex flex-wrap items-center min-[380px]:gap-1.5 md:gap-1">
      {#each Object.entries(TABS).filter(([name]) => name !== "closed" || tab === name || status.counts.closed) as [name, label]}
        <Button variant={tab === name ? "secondary" : "ghost"} size="sm" class="px-1 sm:px-1.5 xl:px-2.5" aria-pressed={tab === name} onclick={() => ((tab = name), (shown = null))}>
          {#if name === "new"}<span class="sm:hidden">Review</span><span class="max-sm:hidden">{label}</span>{:else}{label}{/if} <span class={muted}>{status.counts[name] ?? 0}</span>
        </Button>
      {/each}
    </nav>
  </header>

  {#if error}<p role="alert" class="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>{/if}
  {#if status.problem}<p role="alert" class="rounded-lg bg-warning/12 px-3 py-2 text-sm text-warning">⚠ {status.problem}</p>{/if}
  {#if status.demo}<p class="rounded-lg bg-accent px-3 py-2 text-sm">These are made-up ads, to try the dashboard.</p>{/if}
  {#snippet jobList()}
    <section class="flex h-full flex-col" aria-label="Job list">
      <div class="mb-2 flex items-center gap-2 text-sm">
        <div class="relative min-w-0 flex-1">
          <!-- the browser's own X is hidden: some don't have one -->
          <Input type="search" id="search" class="bg-card pr-9 [&::-webkit-search-cancel-button]:hidden" placeholder="Search" aria-label="Search" bind:value={q} />
          {#if q}<button class="absolute inset-y-0 right-0 w-9 {muted} hover:text-foreground" aria-label="Clear the search" onclick={() => ((q = ""), document.getElementById("search").focus())}>✕</button>{/if}
        </div>
        <span class={muted}>{visible.length === jobs.length ? "" : `${visible.length} of `}{jobs.length} jobs</span>
        {#if shown}<Button variant="outline" size="sm" onclick={() => (shown = null)}>Show all</Button>{/if}
      </div>
      {#if status.tally && (tab === "new" || tab === "applied")}
        {@const t = status.tally}
        <div class="mb-2 flex items-center justify-between gap-2 text-sm">
          <span class={t.week >= t.goal ? "text-success" : muted}>{t.week} of {t.goal} applications in the last 7 days{t.interviews ? ` · ${t.interviews} interview${t.interviews === 1 ? "" : "s"}` : ""}{t.offers ? ` · ${t.offers} offer${t.offers === 1 ? "" : "s"}` : ""}</span>
          {#if t.due && tab === "new"}<Button variant="outline" size="sm" onclick={() => ((tab = "applied"), (shown = null))}>Follow up {t.due}</Button>{/if}
        </div>
      {/if}
      <ul class="min-h-0 flex-1 divide-y overflow-auto rounded-xl border bg-card">
        {#each visible as j (j.id)}
          <li id="job-{j.id}">
            <button class="w-full px-3 py-2 text-left border-l-3 hover:bg-accent/50 {j.id === openId ? "border-primary bg-accent" : "border-transparent"}" onclick={() => pick(j.id)}>
              <span class="flex items-start justify-between gap-2"><span class="min-w-0 font-medium break-words">{j.title}</span>{@render badge(j)}</span>
              <span class="block truncate text-sm {muted}">{[j.company, j.place].filter(Boolean).join(" · ")}</span>
              {#if j.progress}<span class="block text-sm {j.progress.due ? 'text-warning' : j.outcome && j.outcome !== 'rejected' ? 'text-success' : muted}">{j.progress.text}</span>
              {:else}<span class="block text-sm {muted}">{[showPay(j.pay), j.posted && (tab === "new" && daysSince(j.posted) > OLD ? `${ago(j.posted)}, may be filled` : ago(j.posted)), SOURCES[j.source]].filter(Boolean).join(" · ")}</span>{/if}
              {#if j.reason}<span class="block text-sm text-warning">{j.reason}</span>
              {:else if j.warnings[0]?.startsWith("you applied")}<span class="block text-sm text-warning">{j.warnings[0]}</span>{/if}
            </button>
          </li>
        {:else}
          <li class="p-6 text-center text-sm {muted}">{jobs.length ? "Nothing matches." : "Nothing here yet."}</li>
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

        <div class="my-3 flex flex-wrap items-center gap-2">
          {#if isLink(job.url)}<Button variant="outline" onclick={openAd}>Open ad</Button>{/if}
          {#if tab === "new" || tab === "applied"}<Button variant="outline" disabled={status.running || status.demo} onclick={makePack}>{job.message ? "Redo apply pack" : "Make apply pack"}</Button>{/if}
          {#if tab === "new"}
            <Button onclick={() => decide("applied")}>I applied</Button>
            <Button variant="outline" onclick={() => decide("skipped")}>Skip</Button>
          {:else}
            <Button variant="outline" onclick={() => decide("new")}>Move to review</Button>
          {/if}
        </div>
        {#if job.status === "applied" && job.progress}
          <div class="mb-3 space-y-2 rounded-lg bg-background p-3 text-sm">
            {#if !job.outcome}<p class={job.progress.due ? "text-warning" : ""}>{job.progress.text}</p>{/if}
            <div class="flex flex-wrap items-center gap-2">
              {#each Object.entries(OUTCOMES) as [name, label]}<Button variant={job.outcome === name ? "default" : "outline"} size="sm" aria-pressed={job.outcome === name} onclick={() => mark(name)}>{label}</Button>{/each}
              {#if !job.outcome && !job.followed_at}<Button variant="outline" size="sm" onclick={() => mark("followed")}>I followed up</Button>{/if}
            </div>
            {#if job.progress.due}
              {@render part("Follow-up message", job.follow_up)}
              <p class="whitespace-pre-wrap">{job.follow_up}</p>
            {/if}
          </div>
        {/if}
        <div class="mb-3 flex flex-wrap items-center gap-2 text-sm">
          {#if cutOff}<Button variant="secondary" size="sm" disabled={status.running || status.demo} onclick={() => use("check")}>Paste full ad</Button>
          {:else}<Button variant="secondary" size="sm" disabled={status.running || status.demo} onclick={() => run("Check this job again", `/jobs/${openId}/check`, {})}>Check again</Button>{/if}
          {#if tab === "new" || tab === "applied"}<Button variant="secondary" size="sm" disabled={status.running || status.demo} onclick={() => use("contact")}>Message someone</Button>{/if}
          {#if tab === "applied"}<Button variant="secondary" size="sm" disabled={status.running || status.demo} onclick={() => run("Interview practice", `/jobs/${openId}/prep`)}>Interview practice</Button>{/if}
          <Button variant="secondary" size="sm" disabled={status.demo} onclick={() => use("feedback")}>Give feedback</Button>
          {#if !job.company.includes("not named")}<Button variant="secondary" size="sm" disabled={status.demo} onclick={() => use("block", job.company)}>Block company</Button>{/if}
        </div>

        {#if a}
          <div class="space-y-3 rounded-lg bg-background p-3 text-sm">
            <p><span class="mr-1 rounded-md px-1.5 py-0.5 font-medium {VERDICTS[job.verdict][1]}">{VERDICTS[job.verdict][0]}</span> {a.day_to_day}</p>
            <ul class="flex flex-wrap gap-x-4 gap-y-1">
              {#each a.must_haves as m}<li title={m.why}><b class={MARKS[m.mark][1]} title={m.mark}>{MARKS[m.mark][0]}</b> {m.need}</li>{/each}
            </ul>
            {#if a.against_feedback}<p class="text-destructive"><b>Your rule:</b> {a.against_feedback}</p>{/if}
            {#if a.deal_breaker}<p class="text-destructive"><b>Problem:</b> {a.deal_breaker}</p>{/if}
            {#if job.source === "Adzuna" && !job.full_text}<p class={muted}>{job.verdict === "open" ? "The ad was cut off before it said what it needs, so this isn't a real answer yet. Press Open ad, copy all of it, then press Paste full ad." : "Based on part of the ad only."}</p>{/if}
            {#if a.check_first}<p class="text-warning"><b>Check first:</b> {a.check_first}</p>{/if}
            <p><b>Likely reason for a no:</b> {a.rejection}</p>
          </div>
        {/if}
        {#if job.warnings.length}<p class="mt-3 text-sm text-warning">{job.warnings.join(", ")}</p>{/if}
        {#if job.message}
          <div class="mt-3 space-y-3 rounded-lg border p-3 text-sm">
            {@render part("Letter", job.message)}
            <p class="whitespace-pre-wrap">{job.message}</p>
            {#if job.pack?.points.length}
              {@render part("Resume points", job.pack.points.map((p) => p.text).join("\n"))}
              <ul class="space-y-1.5">
                {#each job.pack.points as p}<li title="From: {p.proof}">{p.text} <span class={muted}>({p.where})</span></li>{/each}
              </ul>
            {/if}
            {#if job.pack?.answers.length}
              <h3 class="font-medium">Form answers</h3>
              <dl class="space-y-1.5">
                {#each job.pack.answers as a}<div><dt class={muted}>{a.question}</dt><dd class={a.answer.startsWith("Decide this") ? "text-warning" : ""}>{a.answer}</dd></div>{/each}
              </dl>
            {/if}
            <p class={muted}>Check every line before you send it.</p>
          </div>
        {/if}
        {#if job.contact}
          <div class="mt-3 space-y-3 rounded-lg border p-3 text-sm">
            {@render part("Message", job.contact)}
            <p class="whitespace-pre-wrap">{job.contact}</p>
            <p class={muted}>Check every line before you send it.</p>
          </div>
        {/if}
        {#if job.prep}
          <div class="mt-3 space-y-3 rounded-lg border p-3 text-sm">
            <h3 class="font-medium">Interview practice</h3>
            <!-- answers stay hidden, so you can try first -->
            {#each job.prep.questions as p}
              <details><summary class="cursor-pointer">{p.question}</summary><p class="mt-1 pl-4 {p.say ? muted : 'text-warning'}" title={p.proof && `From: ${p.proof}`}>{p.say || "Nothing in your resume covers this. Say so, then name the closest thing you've done."}</p></details>
            {/each}
            {#if job.prep.ask.length}<p class="font-medium">Ask them</p><ul class="list-disc space-y-1 pl-5">{#each job.prep.ask as text}<li>{text}</li>{/each}</ul>{/if}
          </div>
        {/if}
        {#if job.notes.length}
          <div class="mt-3 space-y-1 rounded-lg border p-3 text-sm">
            <h3 class="font-medium">Your feedback</h3>
            {#each job.notes as n (n.id)}<p class="break-words {muted}">{n.text}</p>{/each}
          </div>
        {/if}

        <!-- left as you last had it when you go to another job -->
        <details class="mt-4">
          <summary class="cursor-pointer font-semibold">The ad{job.full_text ? " (in full)" : ""}</summary>
          <p class="mt-2 text-sm break-words whitespace-pre-wrap">{job.full_text || job.text || "Only the title is known."}</p>
        </details>
        <p class="mt-4 text-xs {muted}">Job {job.id}. {job.source}</p>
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

  <section class="shrink-0 text-sm" aria-label="Ask Claude">
    {#if said.length}
      <div class="relative mb-2 rounded-xl border bg-card p-3 pr-10" role="log">
        <div class="max-h-40 space-y-2 overflow-auto" {@attach (box) => void (said.at(-1).app, (box.scrollTop = box.scrollHeight))}>
          {#each said as s}
            {#if s.you}<p class="line-clamp-2 break-words {muted}">{s.you}</p>{/if}
            <p class="break-words whitespace-pre-wrap">{s.app || "Thinking…"}</p>
          {/each}
        </div>
        <Button variant="ghost" size="sm" class="absolute top-1 right-1" aria-label="Clear" disabled={asking} onclick={() => (said = [])}>✕</Button>
      </div>
    {/if}
    {#if preset === "add"}<p class="mb-2 {muted}">Copy a whole ad from any job site and paste it here.</p>
    {:else if preset === "contact"}<p class="mb-2 {muted}">Who is it, and how do you know them? You send it yourself.</p>
    {:else if chosen?.ad}<p class="mb-2 {muted}">Press Open ad, copy the whole ad and paste it here{preset === "pack" ? " to get your letter, resume points and form answers" : " for a proper check"}.</p>
    {:else if !openId && !status.demo}
      <div class="mb-2 flex flex-wrap items-center gap-1.5">
        <Button variant="secondary" size="sm" onclick={() => use("add")}>Add a job</Button>
        <Button variant="secondary" size="sm" onclick={() => use("titles")}>Change job titles</Button>
        <Button variant="secondary" size="sm" onclick={() => use("profile")}>Update my profile</Button>
        <Button variant="secondary" size="sm" onclick={() => use("schedule")}>Schedule</Button>
        <Button variant="secondary" size="sm" onclick={() => use("block")}>Block a company</Button>
      </div>
    {/if}
    <form class="flex items-end gap-2" onsubmit={(e) => (e.preventDefault(), ask())}>
      <!-- Enter sends, Shift+Enter starts a new line. A pasted ad is only sent with the button -->
      <div class="flex min-h-10 min-w-0 flex-1 flex-wrap items-center gap-1.5 rounded-xl border border-input bg-card px-2 py-1.5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50">
        {#each [chosen?.tag, value].filter(Boolean) as tag, n}
          <button type="button" class="max-w-full truncate rounded-md bg-primary/15 px-2 py-0.5 font-medium text-link hover:bg-primary/25" aria-label="Remove {tag}" onclick={() => (n ? dropTag() : ((preset = value = ""), box.focus()))}>{tag} <span aria-hidden="true">✕</span></button>
        {/each}
        <textarea rows="1" maxlength="30000" aria-label="Ask Claude" placeholder={value ? "" : chosen?.hint ?? (openId ? "Ask about this job" : "Ask Claude anything")} disabled={status.demo} bind:value={typed} bind:this={box} onkeydown={boxKey}
          class="field-sizing-content max-h-32 min-w-24 flex-1 resize-none bg-transparent px-1 text-base outline-none md:text-sm"></textarea>
      </div>
      <Button type="submit" class="h-10 rounded-xl" disabled={!(typed.trim() || value) || asking || status.demo}>{asking ? "…" : (chosen?.send ?? "Send")}</Button>
    </form>
  </section>

  {#if undo}
    <div role="status" class="fixed inset-x-4 bottom-18 mx-auto flex max-w-md items-center gap-3 rounded-xl border bg-popover px-4 py-2 text-sm shadow-lg">
      <span class="min-w-0 flex-1 truncate">{undo.text}: {undo.title}</span>
      {#if undo.id}<Button variant="ghost" size="sm" onclick={takeBack}>Undo</Button>{/if}
      <Button variant="ghost" size="sm" aria-label="Hide" onclick={() => (undo = null)}>✕</Button>
    </div>
  {/if}
</main>
