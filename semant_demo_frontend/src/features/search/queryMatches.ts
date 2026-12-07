/**
 * The words of a text query in a search result's text, matched the way BM25 matched them
 * (#925, #740): whole words of Weaviate's `word` tokenization (runs of letters and digits),
 * lowercased letter by letter as Weaviate does (`bm25Lower`), without the store's stopwords,
 * without diacritics folding or morphology. The browser only marks them in the text it shows;
 * it never decides which results match.
 *
 * The shown text is the server's display text: a hyphenated line break of the stored text is
 * joined there ("Mas-\naryk" shows "Masaryk"), but BM25 indexed two words, so the words are
 * split at the joins the server reports (`SearchResultChunk.textJoins`).
 *
 * The query is composed (NFC), as the server searches it; the shown text is never normalized,
 * so ranges are UTF-16 offsets of exactly that text (a word in decomposed text stays unmarked,
 * as BM25 does not match it either).
 */
import { wordMatches, type TextRange } from 'src/shared/textMarks'

/**
 * The `en` stopword preset of the `Chunks` collection (Weaviate's default, `weaviate_utils/README.md`),
 * which BM25 leaves out of a query. Checked on Weaviate 1.40.1 (#925): these 33 words, in any
 * case, match nothing on their own; other common English words do match.
 */
export const BM25_STOPWORDS: ReadonlySet<string> = new Set([
  'a', 'an', 'and', 'are', 'as', 'at', 'be', 'but', 'by', 'for', 'if', 'in', 'into', 'is', 'it', 'no', 'not',
  'of', 'on', 'or', 'such', 'that', 'the', 'their', 'then', 'there', 'these', 'they', 'this', 'to', 'was',
  'will', 'with'
])

/**
 * A word lowercased as Weaviate's tokenizer does it: Go's `strings.ToLower`, which maps each
 * letter on its own (simple case mapping). `toLowerCase()` of a whole word uses full,
 * context-sensitive mapping instead: a final capital sigma becomes `ς` where Go gives `σ`, and
 * `İ` becomes `i` with a combining dot where Go gives `i`. One letter at a time, `İ` is the
 * only letter whose full lowercase differs from its simple one.
 */
export function bm25Lower (word: string): string {
  let lower = ''
  for (const letter of word) lower += letter === '\u0130' ? 'i' : letter.toLowerCase()
  return lower
}

/**
 * The terms of a text query that BM25 searches, lowercase and distinct; `null` without a text
 * query. A query of stopwords alone has no terms (`[]`): it is a text query whose words occur
 * in no passage's text.
 *
 * The one source of the terms results are marked with (#740 decision 4): when lexical search
 * changes its terms (morphological expansion, #880), they are to come from the search here.
 */
export function searchTerms (query: string | null | undefined): string[] | null {
  if (!query?.trim()) return null
  const terms = new Set<string>()
  for (const [word] of wordMatches(query.normalize('NFC'))) {
    const lower = bm25Lower(word)
    if (!BM25_STOPWORDS.has(lower)) terms.add(lower)
  }
  return [...terms]
}

/**
 * The ranges of the words of `text` that are one of `terms` (from `searchTerms`), in text order.
 * `joins` are the offsets where the display text joined two stored words (`textJoins`, ascending):
 * a word is split there, so a part of it may be marked, as BM25 matched that part. Marked parts
 * of one word next to each other are one range: the reader sees one marked word.
 */
export function termRanges (text: string, terms: readonly string[], joins: readonly number[] = []): TextRange[] {
  if (!text || !terms.length) return []
  const wanted = new Set(terms)
  const ranges: TextRange[] = []
  let next = 0 // the first join not before the current word
  const mark = (start: number, end: number) => {
    const last = ranges[ranges.length - 1]
    if (last?.end === start) last.end = end // only parts of one word touch
    else ranges.push({ start, end })
  }
  for (const found of wordMatches(text)) {
    const end = found.index + found[0].length
    let start = found.index
    while (next < joins.length && joins[next] <= start) next++
    for (; next < joins.length && joins[next] < end; next++) {
      if (wanted.has(bm25Lower(text.slice(start, joins[next])))) mark(start, joins[next])
      start = joins[next]
    }
    if (wanted.has(bm25Lower(text.slice(start, end)))) mark(start, end)
  }
  return ranges
}

/** Characters of a window shown before its first match, about a quarter of the window. */
const LEAD_FRACTION = 0.25

/**
 * The part of `text` an excerpt of at most `length` characters shows: from the start, unless
 * `first` (the first match) would not fit; then a window that shows it with some text before
 * it, starting and ending at word boundaries where the text has them.
 */
export function excerptWindow (text: string, length: number, first?: TextRange): TextRange {
  if (text.length <= length) return { start: 0, end: text.length }
  if (!first || first.end <= length) return { start: 0, end: trimmedEnd(text, 0, cutEnd(text, length)) }
  // As far left as the lead allows, but not so far that the window ends before the text does.
  let start = Math.max(0, Math.min(first.start - Math.round(length * LEAD_FRACTION), text.length - length))
  if (start > 0 && !/\s/.test(text[start - 1] ?? '')) {
    // Begin at the next word; the match itself begins one at the latest.
    const space = text.slice(start, first.start).search(/\s/)
    start = space >= 0 ? start + space + 1 : first.start
  }
  while (start < first.start && /\s/.test(text[start] ?? '')) start++
  let end = Math.max(first.end, Math.min(text.length, start + length))
  if (end < text.length && !/\s/.test(text[end] ?? '')) {
    // End after the last whole word, unless only the match fits.
    const space = text.slice(first.end, end).search(/\s\S*$/)
    end = space >= 0 ? first.end + space : Math.max(first.end, cutEnd(text, end))
  }
  return { start, end: trimmedEnd(text, first.end, end) }
}

/** `end`, or one less where it would split a surrogate pair. */
function cutEnd (text: string, end: number): number {
  return /[\uD800-\uDBFF]/.test(text[end - 1] ?? '') ? end - 1 : end
}

/** `end` moved back over whitespace, not before `min`. */
function trimmedEnd (text: string, min: number, end: number): number {
  while (end > min && /\s/.test(text[end - 1] ?? '')) end--
  return end
}

/** Shown with a passage whose text has none of the query's words (found by meaning, or by its title or classifications). */
export const NO_WORD_MATCH = "The search words don't occur in this passage's text."
