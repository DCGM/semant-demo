import type { HelpArticle } from './manual'

/**
 * Local search of Help (#875): the sections of the articles whose title, heading or text holds
 * every word of the query, ignoring case and diacritics. Runs in the browser over the bundled
 * manual, with no request, so it works signed out and without the server.
 */

export interface HelpMatch {
  article: HelpArticle
  /** The matching section's heading id; `null` for the article's opening text. */
  section: string | null
  heading: string
  /** A short excerpt of the section's text, the query's words marked. */
  snippet: { text: string, match: boolean }[]
}

const SNIPPET_LENGTH = 180
const MAX_RESULTS = 50

/** `text` lowercased without diacritics, character for character (the same length). */
export function foldText (text: string): string {
  let folded = ''
  for (const unit of text) {
    const plain = unit.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
    const lower = unit.toLowerCase()
    folded += plain.length === unit.length ? plain : lower.length === unit.length ? lower : unit
  }
  return folded
}

export function queryTerms (query: string): string[] {
  return [...new Set(foldText(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean))]
}

function snippetOf (text: string, terms: string[]): HelpMatch['snippet'] {
  const folded = foldText(text)
  const first = Math.min(...terms.map((term) => folded.indexOf(term)).filter((at) => at >= 0))
  let start = Number.isFinite(first) ? Math.max(0, first - 40) : 0
  if (start > 0) {
    const space = text.indexOf(' ', start)
    start = space >= 0 && space < first ? space + 1 : start
  }
  let end = Math.min(text.length, start + SNIPPET_LENGTH)
  if (end < text.length) {
    const space = text.lastIndexOf(' ', end)
    end = space > start ? space : end
  }
  const window = folded.slice(start, end)
  const marked = new Array<boolean>(end - start).fill(false)
  for (const term of terms) {
    for (let at = window.indexOf(term); at >= 0; at = window.indexOf(term, at + term.length)) {
      marked.fill(true, at, at + term.length)
    }
  }
  const parts: HelpMatch['snippet'] = []
  for (let i = 0; i < marked.length; i++) {
    const last = parts[parts.length - 1]
    const ch = text[start + i]
    if (last && last.match === marked[i]) last.text += ch
    else parts.push({ text: ch, match: marked[i] })
  }
  if (start > 0) parts.unshift({ text: '… ', match: false })
  if (end < text.length) parts.push({ text: ' …', match: false })
  return parts
}

/**
 * The sections matching `query`, best first: a word in the section's heading counts most, in
 * the article's title next, in the text least; ties keep the manual's order.
 */
export function searchHelp (articles: HelpArticle[], query: string): HelpMatch[] {
  const terms = queryTerms(query)
  if (!terms.length) return []
  const scored: { match: HelpMatch, score: number, position: number }[] = []
  let position = 0
  for (const article of articles) {
    const title = foldText(article.title)
    for (const section of article.sections) {
      position++
      const heading = foldText(section.heading)
      const text = foldText(section.text)
      let score = 0
      const all = terms.every((term) => {
        const inHeading = heading.includes(term)
        const inTitle = title.includes(term)
        const inText = text.includes(term)
        score += (inHeading ? 4 : 0) + (inTitle ? 2 : 0) + (inText ? 1 : 0)
        return inHeading || inTitle || inText
      })
      if (!all) continue
      scored.push({
        match: { article, section: section.id, heading: section.heading, snippet: snippetOf(section.text, terms) },
        score,
        position
      })
    }
  }
  return scored.sort((a, b) => b.score - a.score || a.position - b.position)
    .slice(0, MAX_RESULTS)
    .map(({ match }) => match)
}
