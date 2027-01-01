// What is set once: the resume, job preferences, blocked companies, the schedule and the search engine
import { ago } from "./text.js"
import { app, api, attempt, notice, poll } from "./app.svelte.js"
import { load } from "./view.svelte.js"
import { panel } from "./panel.svelte.js"


// where to look for the whole ad, in your own browser
export const ENGINES = {
  Google: "https://www.google.com/search?q=",
  Bing: "https://www.bing.com/search?q=",
  DuckDuckGo: "https://duckduckgo.com/?q=",
  SEEK: "https://www.seek.com.au/jobs?keywords=",
  LinkedIn: "https://www.linkedin.com/jobs/search/?keywords=",
}
class Prefs {
  cvText = $state("") // your resume, pasted
  cvFile = $state(null) // or a Word file of it, chosen but not saved yet
  cvSaved = $state("") // the text of the saved one, as the AI gets it
  cvAsk = $state("") // what replacing the resume does to the match scores, while it asks
  smallEdit = $state(false) // the new one is nearly the same, so its match scores still count
  replacing = $state(false) // the saved one is being replaced
  pdf = $state("") // "reading" a PDF of it, or "read": its text is in cvText for you to check
  picker = $state() // the hidden file input for it
  schedule = $state(null) // when it runs by itself
  scheduleOpen = $state(false)
  wants = $state(null) // what you want, and what the app made of it
  about = $state("") // the text, while you change it
  reading = $state(false) // Claude is reading it
  blocked = $state("") // blocked companies, one on each line, while you change them
  blockedNow = $derived(this.wants?.blocked.join("\n") ?? "") // the ones that are saved
  settings = $state(false) // the Settings window is open
  section = $state({ sources: "adzuna", schedule: "wants" }[localStorage.settings] ?? (localStorage.settings || "wants")) // the part of it to show. The browser remembers the last one
  cvAt = $derived(app.status.cv)
  cvAdded = $derived(!this.cvAt ? "" : Date.now() / 1000 - this.cvAt < 90 ? "Saved just now" : `Added ${ago(new Date(this.cvAt * 1000).toLocaleDateString("en-CA"))}`)
  engine = $state(localStorage.engine in ENGINES ? localStorage.engine : "Google") // the browser remembers it
}
export const prefs = new Prefs()

export const ZONES = [...new Set([Intl.DateTimeFormat().resolvedOptions().timeZone, ...Intl.supportedValuesOf("timeZone")])] // this device's first
export const openSchedule = () => ((prefs.scheduleOpen = true), loadSchedule())
export const loadSchedule = () => attempt(async () => (prefs.schedule = await api("/schedule")))
export const setSchedule = (fields) =>
  attempt(async () => {
    prefs.schedule = await api("/schedule", "PATCH", fields)
    app.status = await api("/status")
  })
// opening it only reads what's saved
export const openSettings = (name = prefs.section) =>
  attempt(async () => {
    prefs.wants = await api("/wants")
    prefs.about = prefs.wants.text
    prefs.blocked = prefs.blockedNow
    clearCv()
    prefs.section = name
    prefs.settings = true
  })
// after the first-time setup. If something didn't fit, Job preferences opens and says so
export async function done(saved) {
  if (saved?.left_out?.length) {
    await openSettings("wants")
    prefs.wants = saved
  }
  return poll()
}
export const saveWants = () =>
  attempt(async () => {
    prefs.reading = true
    try {
      prefs.wants = await api("/wants", "PATCH", { text: prefs.about }, "Save job preferences")
      prefs.about = prefs.wants.text
      const id = panel.openId
      await load()
      if (id && id === panel.openId) panel.job = await api(`/jobs/${id}`)
      app.status = await api("/status")
    } finally {
      prefs.reading = false
    }
  })
export const saveBlocked = () =>
  attempt(async () => {
    const typed = prefs.about === prefs.wants.text // nothing is being changed in the other section
    prefs.wants = await api("/wants", "PATCH", { blocked: prefs.blocked.split("\n") })
    prefs.blocked = prefs.blockedNow
    if (typed) prefs.about = prefs.wants.text
    await load()
    app.status = await api("/status")
  })
export function clearCv() {
  prefs.cvText = prefs.pdf = ""
  prefs.cvFile = null
  prefs.replacing = prefs.smallEdit = false
}
// keep your resume in the app: a Word file, or its text
// small: true keeps the match scores, false doesn't. Without it, the app asks first if any would be marked old
export const saveCv = (small = prefs.smallEdit || undefined) =>
  attempt(async () => {
    prefs.cvAsk = ""
    const answer = await fetch(`/api/cv${small === undefined ? "" : `?small=${small}`}`, { method: "PUT", headers: { "X-From": "Save resume" }, body: prefs.cvFile ?? prefs.cvText })
    if (!answer.ok) {
      const why = (await answer.json()).detail ?? "Couldn't save that resume"
      if (answer.status === 409) return void (prefs.cvAsk = why)
      throw new Error(why)
    }
    const first = !app.status.cv
    app.status = await api("/status")
    clearCv()
    if (!first) notice({ kind: "done", title: "Resume replaced" })
    await showOld()
  })
// which scores are from an older resume has changed
async function showOld() {
  await load()
  const id = panel.openId
  if (!id) return
  const found = await api(`/jobs/${id}`)
  if (id === panel.openId) panel.job = found
}
// a PDF's text goes in the box first, as it can come out wrong. Nothing is saved until you press Save
const readPdf = (file) =>
  attempt(async () => {
    prefs.pdf = "reading"
    try {
      const answer = await fetch("/api/cv/pdf", { method: "POST", headers: { "X-From": "Choose PDF" }, body: file })
      const said = await answer.json()
      if (!answer.ok) throw new Error(said.detail ?? "Couldn't read that PDF")
      prefs.cvText = said.text
      prefs.pdf = "read"
    } finally {
      if (prefs.pdf === "reading") prefs.pdf = ""
    }
  })
export const pickCv = (file) => (/\.pdf$/i.test(file.name) ? ((prefs.cvFile = null), readPdf(file)) : (prefs.cvFile = file))
