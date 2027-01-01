// The list of jobs: which one is shown, its filters, the ticks, and decisions with their Undo
import { tick } from "svelte"
import { toast } from "svelte-sonner"
import { daysSince, hasScore, uses } from "./text.js"
import { app, api, attempt, matchIds, notice, run } from "./app.svelte.js"
import { panel, pick } from "./panel.svelte.js"

const savedFilters = () => {
  let saved = {}
  try { saved = JSON.parse(localStorage.filters) } catch { saved = { how: localStorage.how } } // how: from before there were three
  const list = (v) => (Array.isArray(v) ? v : v ? [v] : []) // one word: from before several could be ticked
  return { how: list(saved?.how), city: list(saved?.city), days: saved?.days || "" }
}
class View {

  tab = $state("new")
  toReview = $derived(this.tab === "new" || this.tab === "low") // not decided yet. Low match: see is_low() in store.py
  jobs = $state([])
  shown = $state(null) // job numbers Claude was asked to show, in order. null = all
  ticked = $state.raw(new Set()) // ids of the jobs ticked in the list
  tickMenuOpen = $state(false) // its hover text would cover the open menu
  lastTick = null // where a Shift-click starts
  skipping = $state(false) // the ticked jobs are being skipped
  opening = null // job to open once its tab has loaded
  filters = $state(savedFilters())
  filtered = $derived(!!this.shown || Object.values(this.filters).some((v) => v.length))
  visible = $derived(this.shown ? this.shown.map((id) => this.jobs.find((j) => j.id === id)).filter(Boolean) : this.jobs.filter((j) => passes(j)))

  // ticking jobs, as in Gmail's inbox. Only ticked jobs that are in the shown list count, and another list or filter clears them, so nothing happens to a job you can't see
  tickedJobs = $derived(this.toReview ? this.visible.filter((j) => this.ticked.has(j.id)) : [])
  matchable = $derived(this.tickedJobs.filter(canMatch).slice(0, app.status.batch ?? 0)) // as many as one run does
  matchIn = $derived(new Set(this.matchable.map((j) => j.id)))
  // on the button: how many will run, or why none can
  matchLabel = $derived(this.matchable.length ? `Match ${this.matchable.length}${this.matchable.length < this.tickedJobs.length ? ` of ${this.tickedJobs.length}` : ""}` : this.tickedJobs.some((j) => matchIds(app.status).includes(j.id)) ? "Already matching" : this.tickedJobs.every(hasScore) ? "Already matched" : this.tickedJobs.some(hasScore) ? "None to match" : "Needs full ad")
  matchTitle = $derived(!this.matchable.length ? "Needs the full ad, and no score from your current resume" : `${this.matchable.length === this.tickedJobs.length ? "" : this.tickedJobs.filter(canMatch).length > this.matchable.length ? `At most ${app.status.batch} a run. ` : "Leaves out jobs already matched or without the full ad. "}${uses((app.used.batch ?? 0) * this.matchable.length)}`)
}
export const view = new View()


// the filters above the list, as in LinkedIn's job search. The browser remembers them. Work type and City are lists, as several can be ticked: a job passes with any of them.
// "" in those lists is "Not stated": jobs whose ad doesn't say, as putting them under another choice would be a guess
// a list the AI picked (shown) is shown whole, and the filters stay saved for after it
export const FILTERS = {
  how: { label: "Work type", many: true, fits: (j, v) => (j.style || "") === v },
  city: { label: "City", many: true, fits: (j, v) => (j.city || "") === v },
  days: { label: "Date posted", fits: (j, v) => !v || (!!j.posted && daysSince(j.posted) <= +v) },
}
const WITHIN = { "": "Any time", 3: "Past 3 days", 7: "Past week", 14: "Past 2 weeks" }
export const NONE = { how: [], city: [], days: "" }
const passes = (j, but) => Object.entries(FILTERS).every(([name, f]) => name === but || !view.filters[name].length || [view.filters[name]].flat().some((v) => f.fits(j, v)))
// what each menu offers: [value, name, how many jobs it would leave with the other filters on]
export const choices = (name) => {
  const found = view.jobs.filter((j) => passes(j, name)), count = (v) => found.filter((j) => FILTERS[name].fits(j, v)).length
  const all = name === "days" ? ["", "3", "7", "14"] : name === "how" ? ["Remote", "Hybrid", "On-site", ""] : [...[...new Set([...view.jobs.map((j) => j.city), ...view.filters.city].filter(Boolean))].sort(), ""]
  return all.map((v) => [v, name === "days" ? WITHIN[v] : v || "Not stated", count(v)])
}
export const picked = (name) => (view.shown ? NONE[name] : view.filters[name])
export const setFilter = (name, value) => ((view.filters[name] = value), (view.shown = null))
export const toggle = (name, v, on) => setFilter(name, on ? [...picked(name), v] : picked(name).filter((x) => x !== v))
// what a pill says, as on eBay: its name and how many are ticked, like "City (1)", or the choice itself if only one can be picked: https://playbook.ebay.com/design-system/components/filter-chip
export const pill = (name) => {
  const now = picked(name), { label, many } = FILTERS[name]
  return !now.length ? label : many ? `${label} (${now.length})` : WITHIN[now]
}
// an ordinary mouse wheel only goes up and down, so over the filters it moves them sideways. At either end, or if they all fit, the page gets it as usual
export function wheelAcross(e) {
  if (e.ctrlKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return // zooming, or already sideways
  const el = e.currentTarget, before = el.scrollLeft
  el.scrollLeft += e.deltaMode ? e.deltaY * 20 : e.deltaY // deltaMode: counted in lines, as Firefox may do
  if (el.scrollLeft !== before) e.preventDefault()
}
export const canMatch = (j) => (j.ready || j.old) && !matchIds(app.status).includes(j.id) // see can_match() in store.py. old: its score is from an older resume
// Match leaves this job out, ticked or not, as its full ad isn't saved. Its row says "Full ad missing"
export function needsAd(j) {
  if (canMatch(j) || matchIds(app.status).includes(j.id)) return false
  const part = !j.has_full && !j.full_text && (j.source === "Adzuna" || j.source.endsWith(" email")) // as extract() in judge.py
  return !j.verdict || j.verdict === "open" || part
}
// why Match leaves a ticked job out, or "". Its tick is green then, as Skip still works on it, so there are as many pink ticks as the button says
export function leftOut(j) {
  if (!view.ticked.has(j.id) || view.matchIn.has(j.id)) return ""
  if (canMatch(j)) return `Over the limit of ${app.status.batch} for one go`
  if (matchIds(app.status).includes(j.id)) return "Already matching"
  return needsAd(j) ? "Needs the full ad to match" : "Already matched"
}
export const untick = () => ((view.ticked = new Set()), (view.lastTick = null))
export const tickAll = (list) => ((view.ticked = new Set(list.map((j) => j.id))), (view.lastTick = null))
// with Shift, every job from the last one ticked to this one
export function tickJob(e, id) {
  const ids = view.visible.map((j) => j.id), to = ids.indexOf(id), from = e.shiftKey ? ids.indexOf(view.lastTick) : -1
  const on = !view.ticked.has(id), now = new Set(view.ticked)
  for (const i of from < 0 ? [id] : ids.slice(Math.min(from, to), Math.max(from, to) + 1)) on ? now.add(i) : now.delete(i)
  view.ticked = now
  view.lastTick = id
}
export const matchTicked = async () => {
  await run(`Match ${view.matchable.length} job${view.matchable.length === 1 ? "" : "s"}`, "/judge", { jobs: view.matchable.map((j) => j.id) })
  if (!app.error) untick()
}

// still: keep the order on the page, so jobs don't jump while they are matched. They are sorted by their new scores when it ends
export async function load(name = view.tab, still = false) {
  const found = await api(`/jobs?status=${name}`)
  if (still) {
    const at = new Map(view.jobs.map((j, i) => [j.id, i])), place = (j) => at.get(j.id) ?? view.jobs.length
    found.sort((a, b) => place(a) - place(b))
  }
  if (name === view.tab) view.jobs = found // the tab may have changed while loading
}

export function move(step) {
  const at = view.visible.findIndex((j) => j.id === panel.openId)
  const next = view.visible[at < 0 ? 0 : Math.min(view.visible.length - 1, Math.max(0, at + step))]
  if (next) pick(next.id)
}

// It is saved at once, so closing the page keeps it. Undo is a second save that puts the old status, and time, back.
// save the decision and go to the next job. chosen: one in the list, which may not be open
export const decide = (to, chosen = panel.job?.id === panel.openId ? panel.job : null) =>
  attempt(async () => {
    if (!chosen) return
    const { id, decided_at, title } = chosen, open = panel.openId === id
    const at = view.visible.findIndex((j) => j.id === id)
    const next = view.visible[at + 1] ?? view.visible[at - 1]
    await api(`/jobs/${id}`, "POST", to === "new" ? { status: to, keep: true } : { status: to })
    offerUndo({ ids: [id], to, was: view.tab, at: decided_at, open }, { applied: "Marked as applied", skipped: "Job skipped", new: "Moved to review" }[to], title)
    view.jobs = view.jobs.filter((j) => j.id !== id)
    if (panel.openId === id) next ? pick(next.id) : (panel.openId = null)
    app.status = await api("/status")
    return next
  })
// Skip in the list. With the keyboard, go on to the next job's
export async function skipHere(e, j) {
  const next = await decide("skipped", j)
  if (e.detail === 0 && next) tick().then(() => document.querySelector(`#job-${next.id} [data-open]`)?.focus())
}

// Skip all ticked jobs, with one Undo for them. If one fails, the ones before it are still skipped and can be undone
export const skipTicked = () =>
  attempt(async () => {
    const list = view.tickedJobs, done = []
    view.skipping = true
    try {
      for (const { id } of list) {
        await api(`/jobs/${id}`, "POST", { status: "skipped" })
        done.push(id)
      }
    } finally {
      view.skipping = false
      if (done.length) {
        offerUndo({ ids: done, to: "skipped", was: view.tab }, done.length === 1 ? "Job skipped" : `${done.length} jobs skipped`, done.length === 1 ? list[0].title : "")
        view.jobs = view.jobs.filter((j) => !done.includes(j.id))
        untick()
        if (done.includes(panel.openId)) panel.openId = null
      }
    }
    await load()
    app.status = await api("/status")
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
    app.status = await api("/status")
    const [id] = ids
    if (open && view.jobs.some((j) => j.id === id)) pick(id)
    if (e.detail === 0) tick().then(() => document.querySelector(`#job-${id} [data-open]`)?.focus()) // pressed with the keyboard
  })
