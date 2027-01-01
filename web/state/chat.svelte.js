// The Ask panel: the messages, its ready-made questions, and sending one
import { TABS, ago, count, daysSince, showPay, yearlyPay } from "./text.js"
import { app, api, attempt, poll } from "./app.svelte.js"
import { view, load } from "./view.svelte.js"
import { panel } from "./panel.svelte.js"

class Chat {
  said = $state([]) // what you asked and what the app answered: { you, app }
  typed = $state("")
  asking = $state(false)
  askOpen = $state(false) // the Ask panel beside the jobs
  askButton = $state(null)
  allIdeas = $state(false) // every ready-made question is shown, not only the first few
  canSend = $derived(!!(this.typed.trim() || this.value) && !this.asking && !app.status.demo)
  preset = $state("") // the first tag in the box
  value = $state("") // the second one, like a company's name
  chosen = $derived(PRESETS[this.preset])
  box = $state()
  lacked = $state.raw([]) // skills the ads ask for that aren't in your resume: [{ skill, jobs }]
  similarPay = $state.raw({}) // what jobs like the open one pay, in a sentence: { id, text }
  // the AI ones need something to read: jobs in the list, or more of the ad than its title
  readable = $derived(panel.openId ? panel.job?.id === panel.openId && !(panel.job.source.endsWith(" email") && !panel.job.has_full && !panel.job.full_text) : !!view.jobs.length)
  ideas = $derived((panel.openId ? JOB_IDEAS : LIST_IDEAS).filter((idea) => !idea.on || idea.on.includes(view.tab)).map((idea) => ({ ...idea, answer: idea.find?.() })).filter((idea) => (idea.find ? idea.answer : this.readable)))
}
export const chat = new Chat()

export function closeAsk() {
  chat.askOpen = false
  chat.askButton?.focus()
}
// ready-made starts for a message. Each is a tag inside the box
const PRESETS = {
  block: { tag: "Block", hint: "company name", title: "Hide this company's jobs" },
}
// put a tag in the box, or "" to empty it
export function use(name, given = "") {
  chat.preset = name
  chat.value = given
  chat.typed = ""
  panel.cut = null
  chat.askOpen = true // it takes the focus as it opens
  chat.box?.focus()
}
// one backspace at the start of the text removes a whole tag, the last one first
export function dropTag() {
  if (chat.value) chat.value = ""
  else chat.preset = ""
  chat.box.focus()
}
export function boxKey(e) {
  if (e.isComposing) return
  if (e.key === "Backspace" && chat.preset && !chat.box.selectionStart && !chat.box.selectionEnd) dropTag()
  else if (e.key === "Enter" && !e.shiftKey) ask()
  else return
  e.preventDefault()
}

// the Ask panel, as in Gmail: Claude works out what you want, and the app does it
// a few words that are in a job's title or company: show those jobs, without AI. Anything else goes to the AI
function byName(text, jobs) {
  const plain = (t) => ` ${t.toLowerCase().replace(/[^\p{L}\p{N}+#.]+/gu, " ").trim()} `
  const name = plain(text.replace(/^(find|search( for)?|show( me)?)\s+/i, "").replace(/\s+jobs?$/i, ""))
  if (name.trim().length < 2 || name.trim().split(" ").length > 5 || text.includes("?")) return []
  return jobs.filter((j) => plain(j.title).includes(name) || plain(j.company).includes(name)).map((j) => j.id)
}
// jobs an answer names, to click in the panel, like the sources under Gemini's answers. go: what a click does, if not open the job
export const FEW = 5 // the rest are behind Show all
const inPanel = (list, note = (j) => showPay(j.pay)) => list.map((j) => ({ id: j.id, title: j.title, note: [j.company, note(j)].filter(Boolean).join(" · ") }))
export function openFound(found) {
  if (found.ids) {
    panel.openId = null
    view.shown = found.ids
  } else {
    panel.openId = found.id // not pick(), which also scrolls the list to it
    app.copied = ""
  }
  if (innerWidth < 1024) chat.askOpen = false // the panel is over the job there
}
const companies = (list) => [...Map.groupBy(list.filter((j) => !j.company.includes("not named")), (j) => j.company)]
const SOON = 7, QUIET = 14 // days
const DECIDE = ["new", "low"] // the lists with jobs to decide on
const listed = (found, text = "") => (found.length ? { found, text } : null)
// ready-made questions, as in Gmail's side panel. find: answered here, without AI, and only in the panel, so the list and its filters stay as they are -> { found: what to list, of which the first few show, text: a note under it }, or null for no answer. They're worked out first, and one without an answer isn't offered. The rest go to the AI
// nothing that a button or a filter already does
// on: only for these lists. Each looks at the whole list that is open, whatever the filters
const LIST_IDEAS = [
  { text: "Which jobs pay the most?", find: () => {
    const paid = view.jobs.filter((j) => yearlyPay(j.pay)).sort((a, b) => yearlyPay(b.pay) - yearlyPay(a.pay))
    return listed(inPanel(paid), `Only ${paid.length} of ${view.jobs.length} jobs state yearly pay.`)
  } },
  { text: "Which good matches should I decide on soon?", on: DECIDE, find: () => listed(inPanel(view.jobs.filter((j) => j.verdict === "apply" && j.posted && daysSince(j.posted) >= SOON).sort((a, b) => a.posted.localeCompare(b.posted)), (j) => `posted ${ago(j.posted)}`), "Oldest first. They may be filled soon.") },
  { text: "What skills do these ads want that I don't have?", on: DECIDE, find: () => {
    const here = new Set(view.jobs.map((j) => j.id))
    const skills = chat.lacked.map((s) => ({ ids: s.jobs.filter((id) => here.has(id)), title: s.skill })).filter((s) => s.ids.length).sort((a, b) => b.ids.length - a.ids.length)
    return listed(skills.map((s) => ({ ...s, note: count(s.ids.length) })), "Common skills that aren't in your resume or preferences.")
  } },
  { text: "Which applications have had no reply for two weeks?", on: ["applied"], find: () => listed(inPanel(view.jobs.filter((j) => !j.outcome && j.decided_at && Date.now() / 1000 - j.decided_at >= QUIET * 86400), (j) => j.progress?.text)) },
  { text: "Which jobs have a letter ready to send?", on: DECIDE, find: () => listed(inPanel(view.jobs.filter((j) => j.written), () => "")) },
  { text: "Which jobs ask for 2 years of experience or less?", on: DECIDE, find: () => {
    const years = (j) => (j.facts ?? []).find((f) => /^\d+\+ years? asked/.test(f)) ?? ""
    return listed(inPanel(view.jobs.filter((j) => years(j) && parseInt(years(j)) <= 2), years), "Many ads don't say.")
  } },
  { text: "Which companies have more than one job here?", find: () => listed(companies(view.jobs).filter(([, list]) => list.length > 1).sort((a, b) => b[1].length - a[1].length).map(([name, list]) => ({ ids: list.map((j) => j.id), title: name, note: count(list.length) }))) },
  { text: "Which jobs should I apply for first, and why?", on: DECIDE },
  { text: "What kinds of jobs do I match best?", on: DECIDE },
  { text: "What other job titles should I search for?" },
  { text: "How could I change my job preferences to get better matches?" },
  { text: "What do jobs like these usually pay?" },
]
const JOB_IDEAS = [
  { text: "What do similar jobs pay?", find: () => (chat.similarPay.id === panel.openId && chat.similarPay.text ? { text: chat.similarPay.text } : null) },
  { text: "What skills does this ad want that I don't have?", on: DECIDE, find: () => {
    const skills = chat.lacked.filter((s) => s.jobs.includes(panel.openId)).map((s) => s.skill)
    return skills.length ? { text: `${skills.join(", ")}. ${skills.length === 1 ? "It isn't" : "They aren't"} in your resume or preferences.` } : null
  } },
  { text: "What other jobs does this company have here?", find: () => (panel.job?.id === panel.openId && !panel.job.company.includes("not named") ? listed(inPanel(view.jobs.filter((j) => j.id !== panel.openId && j.company === panel.job.company))) : null) },
  { text: "What would I do all day?" },
  { text: "Explain this ad in simple words" },
  { text: "Are there any warning signs in this ad?" },
  { text: "How much experience do they really want?" },
  { text: "What does it say about hours and working from home?" },
  { text: "What would make me stand out for this job?" },
  { text: "What should I learn first for this job?" },
]
export function useIdea({ text, find, answer }) {
  chat.allIdeas = false
  if (!find) return ask(text)
  chat.said = [...chat.said, { you: text, found: answer.found, app: answer.text }]
}

export async function ask(idea = "") {
  const words = idea || [chat.value, chat.typed.trim()].filter(Boolean).join(" ")
  if (!words || chat.asking) return
  let named = idea || chat.preset || chat.value ? [] : byName(words, view.jobs), more = ""
  if (!idea && !chat.preset && !chat.value && view.toReview && app.status.counts.low) { // the other half of the jobs to review
    const other = view.tab === "new" ? "low" : "new", there = byName(words, (await attempt(() => api(`/jobs?status=${other}`))) ?? [])
    if (named.length) more = there.length ? ` ${there.length} more in ${TABS[other]}.` : ""
    else if (there.length) {
      view.tab = other
      await load(other)
      named = there
      more = ` ${there.length === 1 ? "It's" : "They're"} in ${TABS[other]}.`
    }
  }
  if (named.length) {
    use("")
    chat.said = [...chat.said, { you: words, found: inPanel(named.map((id) => view.jobs.find((j) => j.id === id)).filter(Boolean)), app: `Showing ${named.length} job${named.length === 1 ? "" : "s"} with that in the title or company.${more} The ✕ above the list brings your list back.` }]
    view.shown = named
    panel.openId = null
    return
  }
  const text = words, tag = idea ? (panel.openId ? "ask" : "") : chat.preset
  chat.asking = true
  if (!idea) use("") // what was being typed stays
  const history = chat.said.filter((s) => s.you && (s.app || s.found?.length)).slice(-4).map((s) => ({ you: s.you, app: [...(s.found ?? []).slice(0, FEW).map((j) => `${j.id ?? ""} ${j.title}`), s.app].join("\n") })) // the jobs too, so "the first one" makes sense
  chat.said = [...chat.said, { you: PRESETS[tag] ? `${PRESETS[tag].tag}: ${text}` : text, app: "" }]
  try {
    const answer = await api("/ask", "POST", { text, tag, job: panel.openId, history }, idea ? "ready-made question" : "message box")
    chat.said.at(-1).app = answer.reply
    if (answer.show) {
      view.tab = "new"
      view.shown = answer.show
      panel.openId = null
    }
    const id = panel.openId
    await poll()
    await load()
    if (answer.show) chat.said.at(-1).found = inPanel(view.visible)
    if (id) {
      const found = await api(`/jobs/${id}`)
      if (id === panel.openId) panel.job = found
    }
  } catch (e) {
    chat.said.at(-1).app = e.message
  }
  chat.asking = false
}
