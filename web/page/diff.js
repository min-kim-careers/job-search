// What changed in a line of the resume, word by word, so only the new wording has to be read
const SMALL = new Set(["a", "an", "and", "the", "with"])
const plain = (word) => word.toLowerCase().replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}+#]+$/gu, "")
const key = (text) => text.split(/\s+/).map(plain).filter((w) => w && !SMALL.has(w)).sort().join(" ")

// the same words in another order
export const moved = ({ was, now }) => key(was) === key(now)

// [{ text, kind: "" | "new" | "gone" }], from the longest run of words the two lines share
export function diff(was, now) {
  const a = was.split(/\s+/), b = now.split(/\s+/)
  const same = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) same[i][j] = plain(a[i]) === plain(b[j]) ? same[i + 1][j + 1] + 1 : Math.max(same[i + 1][j], same[i][j + 1])
  const parts = []
  const add = (text, kind) => (parts.at(-1)?.kind === kind ? (parts.at(-1).text += " " + text) : parts.push({ text, kind }))
  let i = 0, j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && plain(a[i]) === plain(b[j])) add(b[j++], ""), i++
    else if (i < a.length && (j === b.length || same[i + 1][j] >= same[i][j + 1])) add(a[i++], "gone")
    else add(b[j++], "new")
  }
  return parts
}
