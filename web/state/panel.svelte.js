// The open job, what is typed or pasted in it, and what the AI writes for it. Also Add job, as both take a pasted ad
import { tick } from "svelte"
import { app, api, attempt, notice, poll, run } from "./app.svelte.js"
import { view, load } from "./view.svelte.js"
import { prefs } from "./prefs.svelte.js"
import { chat } from "./chat.svelte.js"

class Panel {
  openId = $state(null) // job picked in the list
  job = $state(null) // that job in full
  // while a button's work runs, that button shows it, in the same spot (see busy()), and nothing else does
  busyWith = $derived(app.status.running && this.news?.running && this.news.id === this.openId ? this.news.path : "") // what the open job waits for: pack, cv or prep
  matchingHere = $derived(!!this.openId && !!app.status.matching?.includes(this.openId)) // the open one
  queuedHere = $derived(!this.matchingHere && !!this.openId && !!app.status.queued?.includes(this.openId))
  pastedIn = $state(null) // the job whose full ad was just sent, and is still in its box
  form = $state("") // the one that is open
  written = $state("") // what is in it
  unsent = {} // feedback that was typed but not saved: { id: the job's, text }
  area = $state()
  news = $state(null) // how the last thing written for a job went: { id, title, path, running, failed: why }
  saving = $state(false) // the Word file is being made
  doc = $state("") // the one that is open: letter, cv or answers
  cut = $state(null) // what was taken out of a pasted page: { count, raw, inJob, wrong, copied, listed: jobs the page links to, html }
  adding = $state(false) // the window to add a job is open
  pasted = $state("") // what is in it
  pasteBox = $state()
  cutOff = $derived(!!this.job && !this.job.full_text && (this.job.source === "Adzuna" || this.job.source.endsWith(" email"))) // only part of the ad is known
  shownForm = $derived(this.form || ((this.cutOff || this.job?.copied || ((this.matchingHere || this.queuedHere) && this.pastedIn === this.openId)) && !app.status.demo ? "check" : "")) // the box to show: with no full ad, the one to paste it in is always there
  redo = $derived(view.toReview && this.job?.old ? this.job.old : {}) // what is old in the open job. Not once applied: what was sent stays as it is
  copyHere = $derived(this.shownForm === "check" && this.written.trim() ? isCopy(this.written) : !!this.job?.copied) // the pasted ad, or else the saved one
  // a letter and a resume both need the whole ad
  cantWrite = $derived(app.status.running || app.status.demo || !app.status.cv || this.cutOff)
}
export const panel = new Panel()

// what can be typed or pasted in an open job. ad: it's for a full ad
export const FORMS = {
  check: { hint: "Paste the full ad for a real score (optional)", ad: true, send: "Match to my resume", title: "See how well this job suits you", ai: true },
  feedback: { help: 'What do you like or dislike? To use it for every job, write a rule, such as "No more night shifts".', hint: "Too much support work", max: 500, send: "Save feedback", title: "Later matching uses it" },
}
export const DOCS = { letter: { name: "Cover letter", path: "pack" }, cv: { name: "Resume", path: "cv" }, answers: { name: "Form answers", path: "pack" } }
export const WRITTEN = { pack: "Cover letter", cv: "Resume", prep: "Interview practice" } // by the path that writes it
export const unsure = (a) => a.guess || a.answer.includes("Decide this yourself") // the second: from before every answer was filled in
export const isCopy = (text) => !!app.status.copy_site && new RegExp(app.status.copy_site.words, "i").test(text) // still has text that a site that copies ads added
export function pick(id) {
  panel.openId = id
  app.copied = ""
  requestAnimationFrame(() => document.getElementById(`job-${id}`)?.scrollIntoView({ block: "nearest" }))
}
// the same for the open job: how it goes is shown there
export const runHere = (path, body = {}) =>
  attempt(async () => {
    const id = panel.openId
    await api(`/jobs/${id}/${path}`, "POST", body, WRITTEN[path])
    app.status.running = true
    panel.news = { id, title: panel.job.title, path, running: true }
    app.copied = ""
    openForm("")
    await poll()
  })
// match the open job. It starts now, or waits in the queue if something else is running
export const match = (body = {}) =>
  attempt(async () => {
    const id = panel.openId
    await api(`/jobs/${id}/check`, "POST", body, body.full_text ? "Match a pasted ad" : "Match in the open job")
    if (id === panel.openId) {
      app.copied = ""
      if (body.full_text) panel.pastedIn = id // a pasted ad stays in its box, greyed out, until it's matched
      else openForm("")
    }
    Object.assign(app.status, { running: true, queued: [...(app.status.queued ?? []), id] })
    if (app.status.match_failed) delete app.status.match_failed[id]
    await poll()
  })
export const cancelMatch = () =>
  attempt(async () => {
    const id = panel.openId
    await api(`/jobs/${id}/cancel`, "POST")
    for (const list of ["matching", "queued"]) app.status[list] = (app.status[list] ?? []).filter((i) => i !== id)
    if (panel.pastedIn === id) [panel.form, panel.pastedIn] = ["check", null] // the text stays
    const found = await api(`/jobs/${id}`)
    if (id === panel.openId) panel.job = found
    await poll()
  })
export function openForm(name) {
  panel.form = name
  panel.written = name === "feedback" && panel.unsent.id === panel.openId ? panel.unsent.text : ""
  panel.cut = null
  if (name) tick().then(() => panel.area?.focus())
}
export function closeFeedback() {
  panel.unsent = { id: panel.openId, text: panel.written }
  openForm("")
}
export const sendForm = () => {
  const text = panel.written.trim()
  if (!text || (panel.shownForm === "check" && (panel.matchingHere || panel.queuedHere))) return
  if (panel.shownForm === "check") return match({ full_text: text })
  attempt(async () => {
    const id = panel.openId, { title } = panel.job
    const { reply } = await api("/ask", "POST", { text, tag: "feedback", job: id, history: [] }, "Give feedback")
    notice(reply.startsWith("Noted") ? { kind: "done", title: "Feedback saved", text: title } : { kind: "warning", title: reply })
    panel.unsent = {}
    openForm("")
    const found = await api(`/jobs/${id}`)
    if (id === panel.openId) panel.job = found
  })
}
// put a pasted page in its box, then swap it for only the ad. If that fails, the whole copy still works
async function pasteAd(e, inJob) {
  const text = e.clipboardData.getData("text/plain").replaceAll("\r\n", "\n"), copy = e.clipboardData.getData("text/html")
  const html = copy.length < 3e6 ? copy : copy.replace(/ style="[^"]*"/g, "") // mostly styling, in a big page
  e.preventDefault()
  const raw = text.slice(0, 30000), put = (t) => (inJob ? (panel.written = t) : (panel.pasted = t))
  put(raw)
  panel.cut = null
  try {
    const found = await api("/clean", "POST", { text: text.slice(0, 3e6), html: html.length < 3e6 ? html : "", job: inJob ? panel.openId : null })
    const ad = found.text.slice(0, 30000), count = text.length - ad.length
    if (!ad || (inJob ? panel.written : panel.pasted) !== raw) return
    const results = !inJob && found.listed >= 8 // a page of search results, not an ad
    put(results ? "" : ad)
    if (count > 50 || !found.right || found.copied || found.listed > 1) panel.cut = { count: results ? 0 : count, raw, inJob, wrong: !found.right, copied: found.copied, listed: found.listed > 1 ? found.listed : 0, html }
  } catch {}
}
export const addListed = (html) => {
  panel.cut = null
  run("Add jobs from a page", "/jobs/page", { html })
}
// fetched rather than linked to, so a problem is shown here instead of being saved as a file
export const download = (what) =>
  attempt(async () => {
    panel.saving = true
    try {
      const answer = await fetch(`/api/jobs/${panel.openId}/${what}.docx`)
      if (!answer.ok) throw new Error((await answer.json()).detail ?? "Couldn't make that file")
      const name = decodeURIComponent(answer.headers.get("content-disposition")?.split("''")[1] ?? `${what}.docx`)
      const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await answer.blob()), download: name })
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 60000)
    } finally {
      panel.saving = false
    }
  })
// what came of an application. Pressing the same one again clears it
export const mark = (what) =>
  attempt(async () => {
    const id = panel.openId
    await api(`/jobs/${id}/outcome`, "POST", { what: what === panel.job.outcome ? "" : what })
    const found = await api(`/jobs/${id}`)
    if (id === panel.openId) panel.job = found
    await load()
    app.status = await api("/status")
  })
// a whole ad pasted anywhere on the page goes to the right place: the open job if it's that one, or a new job
export function onpaste(e) {
  const text = e.clipboardData?.getData("text/plain") ?? ""
  if (text.length < 600 || app.status.demo || prefs.settings || app.status.setup) return
  if (e.target === panel.area) return FORMS[panel.shownForm]?.ad && !panel.written ? pasteAd(e, true) : undefined
  if (panel.adding) return e.target === panel.pasteBox && !panel.pasted ? pasteAd(e, false) : undefined
  if (chat.preset || (e.target !== chat.box && /INPUT|TEXTAREA/.test(e.target.tagName))) return
  const words = (panel.job?.title.toLowerCase().match(/\w{3,}/g) ?? []), found = text.toLowerCase()
  const inJob = !!panel.job && view.toReview && words.filter((w) => found.includes(w)).length >= words.length * 0.6
  inJob ? FORMS[panel.shownForm]?.ad || openForm("check") : openAdd()
  pasteAd(e, inJob)
}
export function openAdd() {
  panel.adding = true
  panel.pasted = ""
  panel.cut = null
}
