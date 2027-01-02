// The public demo has no server: this answers the page's requests in the browser, from made-up jobs recorded in data.json.
// Changes are kept in memory only, so a refresh resets them. Nothing is sent anywhere
import recorded from "./data.json"

// move every date so the jobs always look as fresh as on the day they were recorded
const days = Math.floor((Date.now() / 1000 - recorded["/status"].recorded) / 86400)
const fresh = (v) =>
  Array.isArray(v) ? v.map(fresh)
  : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, fresh(x)]))
  : typeof v === "number" && v > 1.7e9 && v < 3e9 ? v + days * 86400
  : typeof v === "string" && /^\d{4}-\d\d-\d\d$/.test(v) ? new Date(Date.parse(v) + days * 864e5).toISOString().slice(0, 10)
  : v
const data = fresh(recorded)

const files = import.meta.glob("./files/*", { query: "?url", import: "default", eager: true }) // made once by the real app
const fileOf = (id, what, kind) => files[`./files/${what === "cv" ? "cv" : `letter-${id}`}.${kind}`]

const TABS = ["new", "low", "applied", "skipped", "removed", "closed"]
const lists = Object.fromEntries(TABS.map((t) => [t, data[`/jobs?status=${t}`]]))
const low = new Set(lists.low.map((j) => j.id))
const now = () => Date.now() / 1000
const refuse = (detail, status = 400) => Response.json({ detail }, { status })
const ok = () => Response.json({ ok: true })

// Some jobs start without a score, for Match to fill in, and some only arrive with Get new jobs
const ARRIVE = [5, 6], UNMATCHED = { 5: 82, 6: 72, 7: 62 } // job: its estimate before it is matched
const FROM_MATCH = ["answer", "label", "fit", "verdict", "rank", "score", "facts", "weak", "down", "model"]
const scores = {}, arriving = []
for (const [key, estimate] of Object.entries(UNMATCHED)) {
  const id = +key, job = data[`/jobs/${id}`], row = lists.new.find((j) => j.id === id)
  const keep = (from) => Object.fromEntries(FROM_MATCH.filter((k) => k in from).map((k) => [k, from[k]]))
  scores[id] = { job: keep(job), row: keep(row) }
  const rough = { rank: estimate, verdict: estimate >= 75 ? "apply" : "maybe", why: "Title and city fit.", start: 48, parts: [{ name: "Kind of work", points: 7 }, { name: "Title, skills and city", points: estimate - 55 }] }
  const blank = { answer: null, label: null, fit: null, verdict: null, rank: null, rough, message: null, pack: null, written: 0 }
  Object.assign(job, blank, { score: rough, down: "" })
  Object.assign(row, blank, { ready: true })
  delete row.answer
}
for (const id of ARRIVE) arriving.push(...lists.new.splice(lists.new.findIndex((j) => j.id === id), 1))
const place = (j) => j.rank ?? j.rough?.rank ?? -1
const sortNew = () => lists.new.sort((a, b) => place(b) - place(a))
sortNew()

// one pretend run at a time, as in the real app. Jobs to match wait in the queue
let run = null, queue = [], runs = 0, result = { text: "", job: null }, fetched = 0
const reports = []
function start(step, seconds, finish, matching = []) {
  run = { id: ++runs, step, started: now(), seconds, matching, timer: setTimeout(() => { run = null; finish(); next() }, seconds * 1000) }
  return ok()
}
function next() {
  if (run || !queue.length) return
  const ids = queue
  queue = []
  start("Matching", 3 + ids.length, () => {
    const done = run0.matching
    for (const id of done) if (scores[id]) {
      Object.assign(data[`/jobs/${id}`], scores[id].job, { rough: null })
      for (const t of TABS) for (const j of lists[t]) if (j.id === id) Object.assign(j, scores[id].row, { rough: null, ready: false })
    }
    sortNew()
    const best = done.map((id) => data[`/jobs/${id}`]).sort((a, b) => place(b) - place(a))[0]
    if (best) reports.push({ at: now(), count: done.length, why: "", id: best.id, title: best.title, company: best.company, rank: best.rank, verdict: best.verdict, rough: null, copied: false })
  }, ids)
  const run0 = run // cancel() can take jobs out of it
}
function stop(id) {
  queue = id ? queue.filter((i) => i !== id) : []
  if (!run || (id && !run.matching.includes(id))) return ok()
  if (id) run.matching = run.matching.filter((i) => i !== id)
  if (!id || !run.matching.length) clearTimeout(run.timer), (run = null), next()
  return ok()
}
function write(id, what) {
  if (run) return refuse("Something else is running. Try again when it ends", 409)
  const { letters, changes } = data.written
  return start("Writing", 4, () => {
    if (what === "pack") change(id, { message: letters[id], pack: data["/jobs/4"].pack, written: 1 })
    if (what === "cv") change(id, { cv: { changes } })
    if (what === "prep") change(id, { prep: data["/jobs/1"].prep })
  })
}

// Ask AI: the ready-made questions, answered from the made-up jobs
const name = (j) => `${j.title} at ${j.company}`
const needs = (j, ...marks) => (j.answer?.must_haves ?? []).filter((m) => marks.includes(m.mark)).map((m) => m.need)
const LIST_ANSWERS = {
  "Which jobs should I apply for first, and why?": () => {
    const best = lists.new.filter((j) => j.verdict === "apply").slice(0, 3)
    return best.length ? best.map((j, n) => `${n + 1}. ${name(j)}, ${j.rank}%. You have ${needs(data[`/jobs/${j.id}`], "met").join(" and ") || "most of what it asks for"}.`).join("\n") : "None of the jobs here are a strong match yet. Match the ones without a score first."
  },
  "What kinds of jobs do I match best?": () => "Junior developer jobs that ask for Python and React, as you've used both in paid work. Jobs that need AWS or Node fit less well.",
  "What other job titles should I search for?": () => "Python Developer, Backend Developer, Software Engineer and Application Support Developer. They ask for the same skills as your resume.",
  "How could I change my job preferences to get better matches?": () => "Say how many years of experience you have, and whether you'd take contract work. Both change which jobs come first.",
  "What do jobs like these usually pay?": () => "The junior jobs here that state yearly pay in Australian dollars are between A$75,000 and A$90,000.",
}
const JOB_ANSWERS = {
  "What would I do all day?": (j) => j.answer?.day_to_day || j.full_text || j.text,
  "Explain this ad in simple words": (j) => `${j.company} wants a ${j.title}${j.place ? ` in ${j.place}` : ""}. ${j.answer?.day_to_day ?? ""}${j.pay ? ` It pays ${j.pay}.` : " It doesn't say what it pays."}`,
  "Are there any warning signs in this ad?": (j) => j.answer?.deal_breaker || [!j.pay && "It doesn't state the pay.", !j.full_text && "Only the start of the ad is saved, so check the rest."].filter(Boolean).join(" ") || "Nothing stands out. It states the pay and what the work is.",
  "How much experience do they really want?": (j) => (/(\d+) years/.exec(j.full_text ?? j.text) ? `It asks for at least ${/(\d+) years/.exec(j.full_text ?? j.text)[1]} years. You have three.` : "The ad gives no number of years."),
  "What does it say about hours and working from home?": (j) => {
    const said = (j.full_text ?? j.text).match(/[^.]*(hybrid|full-time|days a week|contract|anywhere|remote)[^.]*/gi)
    return said ? `It says: "${said.map((t) => t.trim()).join(". ")}."` : "It says nothing about either."
  },
  "What would make me stand out for this job?": (j) => (needs(j, "met").length ? `Your paid work with ${needs(j, "met").join(" and ")}. Start with the booking system at Harbour Bookings.` : "Your three years of paid work on a booking system staff used every day."),
  "What should I learn first for this job?": (j) => `${needs(j, "missing", "partly")[0] ?? "Nothing new. Practise explaining your past work"}.`,
}
async function reply({ text, job }) {
  await new Promise((done) => setTimeout(done, 900))
  const found = job ? JOB_ANSWERS[text]?.(data[`/jobs/${job}`]) : LIST_ANSWERS[text]?.()
  return Response.json({ reply: found ?? "This is a demo without real AI, so it can only answer the suggested questions." })
}

// the same rule as progress() in store.py
function progress(j) {
  const since = (t) => Math.floor((now() - (t ?? now())) / 86400), ago = (n) => (n < 1 ? "today" : n === 1 ? "yesterday" : `${n} days ago`), days = since(j.decided_at)
  if (j.outcome) return { text: { offer: "Offer", interview: "Interview", rejected: "Rejected" }[j.outcome], due: false, order: { offer: 0, interview: 1, rejected: 5 }[j.outcome] }
  if (days >= 30) return { text: `No reply in ${days} days. Treat it as a no`, due: false, order: 4 }
  if (!j.followed_at && days >= 7 && days <= 21) return { text: `Applied ${ago(days)}. Follow up now`, due: true, order: 2 }
  return { text: j.followed_at ? `Followed up ${ago(since(j.followed_at))}` : `Applied ${ago(days)}`, due: false, order: 3 }
}

function change(id, fields) {
  const job = Object.assign(data[`/jobs/${id}`], fields)
  if (job.status === "applied") fields.progress = job.progress = progress(job)
  for (const t of TABS) for (const j of lists[t]) if (j.id === id) Object.assign(j, fields)
}

function decide(id, { status, at, keep }) {
  change(id, { status, decided_at: status === "new" ? null : at ?? now(), ...(keep == null ? {} : { keep: +keep }) })
  const from = TABS.find((t) => lists[t].some((j) => j.id === id))
  const to = status === "new" && low.has(id) && !data[`/jobs/${id}`].keep ? "low" : status
  const [job] = lists[from].splice(lists[from].findIndex((j) => j.id === id), 1)
  lists[to].push(job)
  lists[to].sort((a, b) => (to === "new" || to === "low" ? place(b) - place(a) : (b.decided_at ?? 0) - (a.decided_at ?? 0)))
  if (to === "applied") lists[to].sort((a, b) => a.progress.order - b.progress.order)
}

function status() {
  const applied = lists.applied, count = (is) => applied.filter(is).length
  return {
    ...data["/status"],
    site: true, // the screens turn on what this file can answer
    running: !!run, id: runs, step: run?.step ?? "", last: "", started: run?.started ?? 0, matching: run?.matching ?? [], queued: queue, reports, result,
    progress: run?.step === "Getting new jobs" ? Math.min(1, (now() - run.started) / run.seconds) : null,
    fetched_at: fetched, fetch_at: fetched && fetched + 20 * 3600,
    counts: Object.fromEntries(TABS.filter((t) => lists[t].length).map((t) => [t, lists[t].length])),
    cv: data["/status"].recorded, // there is a resume
    tally: { applied: applied.length, interviews: count((j) => j.interview_at), offers: count((j) => j.outcome === "offer"), due: count((j) => j.progress.due) },
  }
}

async function answer(path, method, body) {
  const id = +path.match(/^\/jobs\/(\d+)/)?.[1]
  if (method === "GET") {
    const [, what, kind] = path.match(/^\/jobs\/\d+\/(letter|cv)\.(docx)$/) ?? []
    if (what) {
      const title = `Alex Sample ${what === "cv" ? "Resume" : "Cover Letter"} - ${data[`/jobs/${id}`].company}.${kind}`
      return new Response(await (await real(fileOf(id, what, kind))).blob(), { headers: { "content-disposition": `attachment; filename*=UTF-8''${encodeURIComponent(title)}` } })
    }
    if (path === "/status") return Response.json(status())
    return data[path] !== undefined ? Response.json(data[path]) : refuse("Not in the demo", 404)
  }
  if (method === "POST" && data[`/jobs/${id}`]) {
    if (path === `/jobs/${id}`) return decide(id, body), ok()
    if (path === `/jobs/${id}/outcome`) return change(id, body.what === "followed" ? { followed_at: now() } : { outcome: body.what || null, interview_at: body.what === "interview" ? (data[`/jobs/${id}`].interview_at ?? now()) : body.what ? data[`/jobs/${id}`].interview_at : null }), ok()
    const what = path.split("/")[3]
    if (what === "check") {
      if (!queue.includes(id) && !run?.matching.includes(id)) queue.push(id)
      return next(), ok()
    }
    if (what === "cancel") return stop(id)
    if (["pack", "cv", "prep"].includes(what)) return write(id, what)
  }
  if (method === "POST" && path === "/ask") return reply(body)
  if (method === "POST" && path === "/stop") return stop()
  if (method === "POST" && path === "/run") {
    if (run) return refuse("Something else is running. Try again when it ends", 409)
    return start("Getting new jobs", 6, () => {
      fetched = now()
      result = { text: `${arriving.length} new jobs added`, job: null }
      lists.new.push(...arriving.splice(0))
      sortNew()
    })
  }
  if (method === "POST" && path === "/judge") {
    queue.push(...(body.jobs ?? []).filter((i) => !queue.includes(i) && !run?.matching.includes(i)))
    return next(), ok()
  }
  return refuse("This is a demo, so that's turned off")
}

const real = window.fetch.bind(window)
window.fetch = async (url, options = {}) => {
  const path = String(url)
  if (!path.startsWith("/api/")) return real(url, options)
  const body = typeof options.body === "string" ? JSON.parse(options.body) : {}
  return answer(path.slice(4), options.method ?? "GET", body)
}

// PDFs open from a plain link, which doesn't go through fetch
for (const event of ["mousedown", "click"])
  addEventListener(event, (e) => {
    const link = e.target.closest?.("a[href^='/api/jobs/']"), [, id, what] = link?.getAttribute("href").match(/jobs\/(\d+)\/(letter|cv)\.pdf/) ?? []
    if (id) link.href = fileOf(id, what, "pdf")
  }, true)
