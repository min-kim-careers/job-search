// Fixed words and looks, and how dates, pay and scores are written. Nothing here changes while the page is open

export const ROW = "flex h-9 cursor-pointer items-center gap-2.5 rounded-lg px-2.5 outline-none select-none data-highlighted:bg-foreground/10" // a row of the menus above the list
export const TABS = { new: "To review", low: "Low match", applied: "Applied", skipped: "Skipped", removed: "Removed", closed: "Closed" }
export const MARKS = { met: ["✓", "text-success"], partly: ["~", "text-warning"], missing: ["✗", "text-destructive"] }
export const VERDICTS = { apply: ["Good match", "bg-success/15 text-success"], maybe: ["Fair match", "bg-warning/15 text-warning"], open: ["Needs full ad", "bg-primary/15 text-link"], skip: ["Poor match", "bg-destructive/15 text-destructive"] }
// where jobs are fetched from: the name saved with each job, and the one shown
export const SOURCES = { "Company site": "Company sites", Himalayas: "Himalayas", Jobicy: "Jobicy", Adzuna: "Adzuna", "SEEK email": "SEEK", "LinkedIn email": "LinkedIn", "Indeed email": "Indeed", Indeed: "Indeed", Pasted: "Added by you" }
export const OUTCOMES = { interview: "Interview", offer: "Offer", rejected: "Rejected" }
export const OLD = 21 // days: the job may be filled
export const muted = "text-muted-foreground"
// no AI's name is shown outside Settings. What is said about each button that uses AI: it also has the sparkles icon, ai(). The amount is what it used last time with this model, if known
const amount = (n) => (n ? `, ~${n < 10000 ? Math.max(1, Math.round(n / 1000)) : Math.round(n / 10000) * 10}k tokens` : "")
export const uses = (n) => `Uses AI${amount(n)}`
export const WAIT = "Waits 20 hours so job sites don't block you."
export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
// timestamp -> "3:10 pm", with the day if it isn't today
export const when = (at) => new Date(at * 1000).toLocaleString("en-AU", { hour: "numeric", minute: "2-digit", ...(new Date(at * 1000).toDateString() === new Date().toDateString() ? {} : { weekday: "short" }) })
// timestamp -> "Yesterday 12:00 pm"
export function dayTime(at) {
  const day = new Date(at * 1000), from = (d) => new Date(d).setHours(0, 0, 0, 0), days = Math.round((from(day) - from(Date.now())) / 864e5)
  const name = { "-1": "Yesterday", 0: "Today", 1: "Tomorrow" }[days] ?? day.toLocaleDateString("en-AU", Math.abs(days) < 7 ? { weekday: "short" } : { day: "numeric", month: "short" })
  return `${name} ${day.toLocaleTimeString("en-AU", { hour: "numeric", minute: "2-digit", hour12: true })}`
}
// timestamp -> "2h 9m" from now
export function timeLeft(at) {
  const mins = Math.max(1, Math.ceil((at * 1000 - Date.now()) / 60000))
  return [Math.floor(mins / 60) && `${Math.floor(mins / 60)}h`, mins % 60 && `${mins % 60}m`].filter(Boolean).join(" ")
}
export const yearlyPay = (pay) => { // the middle of a stated yearly pay, as in yearly() in rules.py, or 0
  const m = /^A\$([\d,]+)(?:-([\d,]+))?( a year| a week)?$/.exec(pay ?? "")
  if (!m) return 0
  const [low, high] = [m[1], m[2] ?? m[1]].map((n) => +n.replaceAll(",", "") * (m[3] === " a week" ? 52 : 1))
  return low >= 20000 && high <= 500000 ? (low + high) / 2 : 0
}
export const count = (n, one = "job") => `${n} ${one}${n === 1 ? "" : "s"}`

export const where = (j) => (j.style && !j.place.startsWith("Remote") ? `${j.place}, ${j.style.toLowerCase()}` : j.place)
// where its link goes: a known site's name, or the address of any other
export const adSite = ({ source, url }) => (source === "Company site" ? "company site" : ["SEEK", "LinkedIn", "Indeed", "Adzuna", "Himalayas", "Jobicy"].find((name) => new URL(url).hostname.includes(name.toLowerCase())) ?? new URL(url).hostname.replace("www.", ""))
export const SCORE = "How well it matches, not your odds of getting it."
export const hasScore = (j) => j.verdict && j.verdict !== "open" && j.rank != null
// the colour says how good it is. The word is in its title, and read out
// a score worked out without the whole ad, and why. It gets a question mark, as Lichess gives a rating that isn't certain yet, and an outline in place of a fill
export const estimate = (j) => (j.rough && (j.has_full || j.full_text) ? "Estimate: not matched yet." : !(j.rough || hasScore(j)) || (!j.rough && (j.has_full || j.full_text || !(j.source === "Adzuna" || j.source.endsWith(" email")))) ? "" : j.source.endsWith(" email") && !j.has_full && !j.full_text ? "Estimate: only the title is saved." : "Estimate: the full ad isn't saved.")
export const DASHED = "outline-[1.5px] -outline-offset-[1.5px] outline-dashed" // an estimate, not a real match
export const OUTLINE = { apply: "text-success outline-success/50", maybe: "text-warning outline-warning/50", skip: "text-destructive outline-destructive/50" }
export const result = (j) => (hasScore(j) ? `${j.rank}% match` : VERDICTS[j.verdict][0])
export const tag = "inline-flex h-6 items-center rounded-md px-2 text-xs font-medium whitespace-nowrap"
export const isLink = (url) => /^https?:\/\//.test(url)

// "A$80,000-80,000" reads better as "A$80,000 a year"
export function showPay(pay) {
  const short = (pay ?? "").replace(/([\d,.]+)-\1(?![\d,.])/, "$1")
  return /^A\$\d{2,3},\d{3}(-[\d,]+)?$/.test(short) ? short + " a year" : short
}
// "2026-12-22" -> "6 days ago", in this device's time
export const daysSince = (date) => Math.max(0, Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date + "T00:00")) / 86400000))
export function ago(date) {
  const days = daysSince(date)
  return days === 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`
}
