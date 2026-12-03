/**
 * Marking ranges of a text without changing it: the lexical matches of the annotation
 * concordance (#663) and of search results (#925) are both rendered from these parts.
 */

/** A word as Weaviate's `word` tokenization splits text: a run of letters and digits. */
const WORD = /[\p{L}\p{N}]+/gu

/** The words of `text`, each with its `index`. */
export function wordMatches (text: string) {
  return text.matchAll(WORD)
}

/** A piece of a text, marked or not; the pieces joined are the text unchanged. */
export interface MarkedPart {
  text: string
  match: boolean
}

/** A range of a text, in UTF-16 offsets: `start` inclusive, `end` exclusive. */
export interface TextRange {
  start: number
  end: number
}

/**
 * `text.slice(from, to)` in parts, the characters inside any of `ranges` marked. Ranges may
 * overlap, touch or reach outside the slice; marked characters next to each other form one part.
 */
export function markedParts (text: string, ranges: readonly TextRange[], from = 0, to = text.length): MarkedPart[] {
  if (from >= to) return []
  const marked = new Array<boolean>(to - from).fill(false)
  for (const range of ranges) {
    const start = Math.max(range.start, from)
    const end = Math.min(range.end, to)
    if (start < end) marked.fill(true, start - from, end - from)
  }
  const parts: MarkedPart[] = []
  let start = 0
  for (let i = 1; i <= marked.length; i++) {
    if (i === marked.length || marked[i] !== marked[start]) {
      parts.push({ text: text.slice(from + start, from + i), match: marked[start] })
      start = i
    }
  }
  return parts
}
