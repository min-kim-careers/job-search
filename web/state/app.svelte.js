// What the whole page shares: the server's status, requests to it, pop-ups and copying
import { toast } from "svelte-sonner"
import Notice from "../shared/Notice.svelte"
import { MediaQuery } from "svelte/reactivity"
import { DASHED, OUTLINE, VERDICTS } from "./text.js"
import { view, load } from "./view.svelte.js"
import { panel, WRITTEN, openForm, pick } from "./panel.svelte.js"
import { chat } from "./chat.svelte.js"

class App {
  status = $state({ counts: {} })
  error = $state("")
  locked = $derived(!!this.status.demo && !this.status.site) // a demo without the public site's pretend runs: nothing that uses AI can be pressed
  used = $derived(this.status.ai?.uses ?? {}) // { what it does: tokens }. batch: for each job
  getting = $derived(this.status.running && this.status.step === "Getting new jobs") // the step's name in daily.py
  otherRun = $derived(this.status.running && !this.getting && !this.checking && !this.matching && !panel.busyWith && !matchIds(this.status).length) // one whose progress shows nowhere else, so it's in the top bar
  matching = $derived(this.status.running && this.status.total > 0) // several jobs to the resume
  checking = $derived(this.status.running && this.status.step === "Checking emails") // the same
  // the model menu, from the least of the plan used to the most. Models of a second AI in it need their names, to tell them apart
  tiers = $derived(Object.keys(this.status.models ?? {}).length === 3 ? ["Light", "Standard", "Strong"] : [])
  moreButton = $state(null) // the three-dot menu, only on a phone
  afterMenu = null // what was picked in it. It opens once the menu has closed, or the menu would take the focus back and close it
  copied = $state("") // which part was just copied
  uncopied = $state("") // text the browser wouldn't copy, to show instead
  // finished matches: one toast for those that ended together, with the best one. Only what ends while the page is open
  reported = null
  tip = $state(null) // the note on why, under the tag it's about: { text, right, top }
}
export const app = new App()

export const wide = new MediaQuery("min-width: 768px") // the list and the job side by side, or one at a time on a phone
// matches go by job, not by run, as several can wait: the server says which it's reading and which are queued
export const matchIds = (s) => [...(s.matching ?? []), ...(s.queued ?? [])]
export const phone = new MediaQuery("width < 40rem") // the same width as sm: in the classes

// from: the button that was pressed, for the server's log, which also tells the page apart from other programs. Fixed words only: never what the owner typed
export async function api(path, method = "GET", body, from = "page") {
  const r = await fetch("/api" + path, { method, headers: { "X-From": from, ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) }).catch(() => ({ ok: false, json: async () => ({}) }))
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The app isn't answering. Try again soon")
  return data
}

// run something and show its error, if any
export async function attempt(work) {
  try {
    app.error = ""
    return await work()
  } catch (e) {
    app.error = e.message
  }
}

// every alert is a toast that goes by itself, and several stack, as in https://sonner.emilkowal.ski. Notice.svelte draws it: kind is done, warning or error (the default).
// An open window or the setup shows its own error, beside what caused it
export const LOST = "Can't reach the app"
export const notice = (componentProps, more = {}) => toast.custom(Notice, { ...more, componentProps })
export function showReports(reports) {
  const last = reports.at(-1)?.at ?? 0
  for (const r of app.reported === null ? [] : reports.filter((r) => r.at > app.reported)) {
    const open = openAction(r.id)
    if (r.why) {
      notice({ title: r.count > 1 ? `${r.count} jobs couldn't be matched` : `Couldn't match ${r.title}`, text: r.why, action: open })
      continue
    }
    // the same labels as in the list: an ad that can't be scored has an estimate, dashed, and says why
    const known = r.verdict === "open" ? r.rough : r
    const score = known ? { text: `${known.rank}% match${r.verdict === "open" ? "?" : ""}`, look: r.verdict === "open" ? `${DASHED} ${OUTLINE[known.verdict]}` : VERDICTS[r.verdict][1] } : { text: VERDICTS[r.verdict][0], look: VERDICTS[r.verdict][1] }
    const note = r.copied ? app.status.copy_site.text : r.verdict !== "open" ? "" : "Too little in the ad to score. Paste the full ad."
    notice({ title: r.title, text: r.company, note, action: open, score: { ...score, more: r.count > 1 ? `Best of ${r.count} matched` : "" } })
  }
  app.reported = Math.max(app.reported ?? 0, last)
}
const openAction = (id) => ({ label: "Open", title: "Show this job", run: (e, close) => (openMatched(id), close()) })
// its new score may have put it in another list. The filters stay as they are
const openMatched = (id) =>
  attempt(async () => {
    if (view.jobs.some((j) => j.id === id)) return pick(id)
    const found = await api(`/jobs/${id}`)
    const name = found.status === "new" && (await api("/jobs?status=low")).some((j) => j.id === id) ? "low" : found.status
    if (name === view.tab) pick(id)
    else [view.opening, view.tab] = [id, name]
  })

export async function poll() {
  try {
    const now = await api("/status")
    const before = app.status, was = app.status.running, counts = JSON.stringify(app.status.counts) // read now, as another check may have come back first
    app.status = now
    if (app.status.running || was || JSON.stringify(app.status.counts) !== counts) await load(view.tab, app.matching || matchIds(app.status).length > 0) // the assistant may have changed something.
    // Nothing moves while jobs are matched or queued: a pasted ad takes away its estimate, and so its place, so its row would jump far down the list instead of showing Queued
    const ended = was && (!app.status.running || app.status.id !== before.id) // another may have started since
    const matched = !!panel.openId && matchIds(before).includes(panel.openId) && !matchIds(app.status).includes(panel.openId)
    if (matched && panel.pastedIn === panel.openId) {
      if (app.status.match_failed?.[panel.openId] || app.status.stop) panel.form = "check" // keep the box open with its text, to try again
      else openForm("")
      panel.pastedIn = null
    }
    if (ended && panel.news?.running) {
      panel.news = { ...panel.news, running: false, failed: app.status.failed }
      // a failure is in status.problem, which has its own toast. An open document says "Done" itself
      if (!app.status.failed && !app.status.stop && !(panel.doc && panel.news.id === panel.openId)) notice({ kind: "done", title: `${WRITTEN[panel.news.path]} ready`, text: panel.news.title, action: panel.news.id === panel.openId ? null : openAction(panel.news.id) })
    } else if (ended) {
      const text = app.status.result?.text
      if (text && text !== before.result?.text) notice({ kind: text.startsWith("Not added") ? "warning" : "done", title: text }) // the same text: left from an earlier run
      if (chat.said.length && (text || before.total || !matchIds(before).length)) chat.said.push({ you: "", app: app.status.problem || "Finished." })
    }
    if (was && !app.status.running && app.status.result?.job) {
      if (view.tab === "new") pick(app.status.result.job)
      else [view.opening, view.tab] = [app.status.result.job, "new"]
    }
    if ((ended || matched) && panel.openId) {
      const id = panel.openId, found = await api(`/jobs/${id}`)
      if (id === panel.openId) panel.job = found
    }
    if (app.error === LOST) app.error = ""
  } catch {
    app.error = LOST
  }
}

// a button that starts something straight away, without asking Claude what it means
export const run = (name, path, body) =>
  attempt(async () => {
    await api(path, "POST", body, name)
    app.status.running = true // so even a very quick one is reported when it ends
    chat.said = [...chat.said, { you: name, app: "Started. Takes a few minutes." }]
    panel.adding = false
    await poll()
  })
// how it went is shown inside Get new jobs
export const checkEmails = () =>
  attempt(async () => {
    await api("/emails", "POST", undefined, "Check emails")
    Object.assign(app.status, { running: true, step: "Checking emails" })
    await poll()
  })
export const setModel = (name) =>
  attempt(async () => {
    await api("/model", "PATCH", { name })
    app.status.model = name
  })
export const showTip = (el, text) => ((r) => (app.tip = { text, right: Math.max(8, innerWidth - r.right), top: r.bottom + 40 > innerHeight ? r.top - 40 : r.bottom + 4 }))(el.getBoundingClientRect())

export async function copy(part, text) {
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
  app.copied = ok ? part : ""
  if (!ok) app.uncopied = text
}
