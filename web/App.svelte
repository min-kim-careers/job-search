<script>
  // The page: what runs by itself, and where each part goes. What they share is in state/
  import * as Resizable from "$lib/ui/resizable"
  import * as Sidebar from "$lib/ui/sidebar"
  import { tick, untrack } from "svelte"
  import { toast } from "svelte-sonner"
  import { Toaster } from "./lib/ui/sonner/index.js"
  import TopBar from "./page/TopBar.svelte"
  import JobList from "./page/JobList.svelte"
  import JobPanel from "./page/JobPanel.svelte"
  import AskPanel from "./page/AskPanel.svelte"
  import Windows from "./page/Windows.svelte"
  import { app, LOST, api, attempt, notice, poll, showReports, wide } from "./state/app.svelte.js"
  import { view, load, move, untick } from "./state/view.svelte.js"
  import { panel, onpaste } from "./state/panel.svelte.js"
  import { prefs } from "./state/prefs.svelte.js"
  import { chat } from "./state/chat.svelte.js"

  $effect(() => {
    if (chat.askOpen) tick().then(() => setTimeout(() => chat.box?.focus({ preventScroll: true })))
  })
  $effect(() => void (localStorage.filters = JSON.stringify(view.filters)))
  $effect(() => {
    void [view.tab, view.shown, JSON.stringify(view.filters)]
    untrack(untick)
  })
  $effect(() => {
    const text = app.error
    // untrack: a toast changes the list of toasts it also reads, which would start this again without end
    untrack(() => {
      if (text !== LOST) toast.dismiss(LOST)
      if (!text || panel.doc || prefs.settings || panel.adding || app.uncopied || app.status.setup) return
      // without a connection nothing on the page is current, so that one stays until it's back
      notice({ title: text }, text === LOST ? { id: LOST, duration: Infinity } : {})
    })
  })
  // what went wrong in a run: once for each problem in this browser, not again after a refresh. A job that couldn't be matched says why itself
  $effect(() => {
    const { problem, problem_at: at } = app.status
    if (!problem || !at || localStorage.problemSeen === String(at)) return
    localStorage.problemSeen = at
    untrack(() => notice({ kind: "warning", title: problem }))
  })
  $effect(() => {
    const reports = app.status.reports
    if (reports) untrack(() => showReports(reports))
  })
  $effect(() => {
    poll()
    const timer = setInterval(poll, 3000)
    return () => clearInterval(timer)
  })
  $effect(() => {
    const name = view.tab
    panel.openId = view.opening
    view.opening = null
    attempt(() => load(name))
  })
  $effect(() => {
    const id = panel.openId
    if (untrack(() => chat.preset)) chat.preset = chat.value = chat.typed = "" // it was about the other job
    panel.form = panel.written = panel.doc = ""
    panel.cut = panel.pastedIn = null
    if (!id) return void (panel.job = null)
    attempt(async () => {
      const found = await api(`/jobs/${id}`)
      if (id !== panel.openId) return
      panel.job = found
    })
  })
  $effect(() => void (localStorage.settings = prefs.section))
  $effect(() => {
    if (prefs.cvAt && (prefs.settings || app.status.setup)) api("/cv").then((r) => (prefs.cvSaved = r.text), () => (prefs.cvSaved = ""))
  })
  $effect(() => {
    if (chat.askOpen && view.jobs.length + (prefs.cvAt ?? 0)) api("/skills").then((r) => (chat.lacked = r), () => (chat.lacked = []))
  })
  $effect(() => {
    const id = panel.openId
    if (chat.askOpen && id) api(`/jobs/${id}/pay`).then((text) => id === panel.openId && (chat.similarPay = { id, text }), () => {})
  })
  function onkey(e) {
    if (e.target.closest?.("[data-slot=resizable-handle]")) return // it uses the keys itself
    if (prefs.settings || panel.adding || e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return
    if (e.key === "ArrowDown") move(1)
    else if (e.key === "ArrowUp") move(-1)
    else return
    e.preventDefault()
  }
</script>

<svelte:window onkeydown={onkey} {onpaste} />

<Windows />

{#if app.tip}<div class="pointer-events-none fixed z-50 rounded-lg border bg-popover px-2.5 py-1.5 text-sm shadow-lg" style:right="{app.tip.right}px" style:top="{app.tip.top}px" aria-hidden="true">{app.tip.text}</div>{/if}

<Sidebar.Provider bind:open={chat.askOpen}>
<!-- with a job open they sit higher, so they never cover the buttons at the bottom of it -->
<Toaster duration={8000} offset={panel.openId ? { bottom: 88 } : undefined} mobileOffset={panel.openId ? { bottom: 88 } : undefined} />
<main inert={app.status.setup} class="mx-auto flex h-dvh min-w-0 max-w-7xl flex-1 flex-col gap-3 p-4 font-sans">
  <TopBar />

  {#if app.status.demo}<p class="rounded-lg bg-accent px-3 py-2 text-sm">Demo with made-up jobs. Refresh to reset.</p>{/if}

  {#if wide.current}
    <!-- drag the line between them. The browser remembers the widths -->
    <Resizable.PaneGroup direction="horizontal" autoSaveId="panels" class="min-h-0 flex-1">
      <Resizable.Pane defaultSize={40} minSize={25}><JobList /></Resizable.Pane>
      <Resizable.Handle withHandle class="mx-2 bg-transparent after:w-4" />
      <Resizable.Pane defaultSize={60} minSize={30}><JobPanel /></Resizable.Pane>
    </Resizable.PaneGroup>
  {:else}
    <!-- the list is only hidden, so it stays where you scrolled to -->
    <div class="min-h-0 flex-1 {panel.openId ? 'hidden' : ''}"><JobList /></div>
    <div class="min-h-0 flex-1 {panel.openId ? '' : 'hidden'}"><JobPanel /></div>
  {/if}

</main>

<AskPanel />
</Sidebar.Provider>
