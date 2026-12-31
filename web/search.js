// What to search for to find a job's whole ad. Extras in the title or company would lead somewhere else
const EXTRA = /^(contract|permanent|casual|temp(orary)?|(full|part)[ -]?time|remote|hybrid|on-?site|wanted|urgent|sydney|melbourne|australia|nsw|vic|[\s/,&])+$/i

export function cleanTitle(title, city = "") {
  const parts = title.replace(/\s*[([][^)\]]*[)\]]/g, " ").split(/\s+[-–|]\s+|,\s/).map((s) => s.replace(/\s+/g, " ").trim()).filter((s) => s && !EXTRA.test(s) && s.toLowerCase() !== city.toLowerCase())
  // the first part is usually the whole job title. One word, or a code like "RP 26 Roster", isn't
  let name = parts.shift() ?? title
  while (parts.length && (!name.includes(" ") || /\b\d{2,}\b/.test(name))) name = name.includes(" ") ? parts.shift() : `${name} ${parts.shift()}`
  return name
}

export const cleanCompany = (company) =>
  company.includes("not named") ? "" : company.split(/\s+[-–|]\s+|,\s/)[0].replace(/\b(pty|ltd|limited|inc|corporation|au|professional services)\b\.?/gi, " ").replace(/\s+/g, " ").trim()

export function searchFor(job, engine) {
  const { city = "", country = "Australia" } = job
  const title = cleanTitle(job.title, city), company = cleanCompany(job.company)
  const e = encodeURIComponent, words = `${title} ${company}`.trim()
  if (engine === "SEEK") return e(words) + (city && `&where=${city}`)
  if (engine === "LinkedIn") return e(words) + `&location=${e(city ? `${city}, ${country}` : country)}`
  // plain words, no quotes: with them, a page that differs by one word is hidden. The title comes first, as Bing only uses the first 10 words
  return e(`${words} ${city || country} ${topLine(job.text, title)}`.trim())
}

const HEADING = /^((company|job|role|position)? ?(description|overview|summary)|the role|about (us|the role))\s*:?\s*(?=[A-Z])/i
const FACTS = /\$\s?\d|\b(employment type|position classification|work type|working hours|salary range|location) ?:/i // pay, hours and so on, not a sentence

// A line from the top of the ad, to tell it from the company's other ads. Best is one about the job: "About us" is the same in all of them
export function topLine(text, title) {
  const said = (text ?? "").replace(/(\s+n\b)+\s/g, ". ").split(/[.!?|\n]+\s+/)
    .map((s) => s.trim().replace(HEADING, "").split(/\s+/)).filter((w) => w.length >= 8 && !FACTS.test(w.join(" ")))
  const role = title.toLowerCase().split(/\W+/).filter((w) => w.length > 3)
  const about = said.find((w) => /\b(looking for|seeking|seek|join|opportunity|the role|this role|you will|you'll|responsible for)\b/i.test(w.join(" ")) || role.filter((r) => w.join(" ").toLowerCase().includes(r)).length >= 2)
  return (about ?? said[0] ?? []).slice(0, 14).join(" ").replace(/[^\p{L}\p{N}$'’+#&. -]/gu, " ").replace(/\s+/g, " ").trim()
}

// Runs on a job site's page when the owner clicks their bookmark. It copies what Ctrl+A would, plus the ad's facts that many sites keep in the page's code.
// One pass over the page, which it doesn't change, and no requests
function copyPage() {
  const skip = /^(script|style|noscript|svg|iframe|template|img|picture|video|audio|canvas|object|input|hr)$/
  const safe = (s) => s.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt()};`)
  const read = (n) => {
    if (n.nodeType === 3) return safe(n.data)
    const tag = n.localName
    if (n.nodeType !== 1 || skip.test(tag) || getComputedStyle(n).display === "none") return ""
    if (tag === "br") return "<br>"
    let out = `<${tag}`
    for (const a of ["href", "role", "aria-label"]) if (n.hasAttribute(a)) out += ` ${a}="${safe(n.getAttribute(a))}"`
    out += ">"
    const given = tag === "slot" ? n.assignedNodes() : []
    for (const child of given.length ? given : (n.shadowRoot || n).childNodes) out += read(child)
    return `${out}</${tag}>`
  }
  let html = read(document.body)
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) if (s.text.includes("JobPosting")) html += `<script type="application/ld+json">${s.text}</script>`
  const text = document.body.innerText
  let given = false
  const give = (e) => {
    e.preventDefault()
    e.stopImmediatePropagation()
    e.clipboardData.setData("text/plain", text)
    e.clipboardData.setData("text/html", html)
    given = true
  }
  addEventListener("copy", give, true)
  const ok = document.execCommand("copy") && given
  removeEventListener("copy", give, true)
  const note = document.createElement("div")
  note.textContent = ok ? "Page copied. Paste it in Job Search Copilot" : "This page couldn't be copied. Use Ctrl+A, then Ctrl+C"
  note.style.cssText = "position:fixed;top:16px;right:16px;z-index:2147483647;padding:12px 16px;border-radius:8px;background:#2a1a40;color:#fff;font:16px sans-serif"
  document.body.append(note)
  setTimeout(() => note.remove(), 2500)
}
export const bookmarklet = `javascript:${encodeURIComponent(`(${copyPage.toString().replace(/\n\s*/g, "\n")})()`)}`
