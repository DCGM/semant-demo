/**
 * The words of a text query in a search result's text, matched the way BM25 matched them
 * (#925, #740): whole words of Weaviate's `word` tokenization (runs of letters and digits),
 * lowercased letter by letter as Weaviate does (`bm25Lower`), without the store's stopwords,
 * without diacritics folding or morphology. The browser only marks them in the text it shows;
 * it never decides which results match.
 *
 * A mark means "a query word BM25 matched, excluding common Czech function words" (#1029):
 * BM25 searches "co", "se", "po" (the store has only the `en` stopwords), but marking them
 * floods a natural-language query's results with noise. So marks are a subset of BM25's
 * matches, never a superset; retrieval itself does not change.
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
 * Common Czech function words (pronouns, prepositions, conjunctions, particles, forms of "být"),
 * which BM25 searches but results do not mark (#1029). Applied after `bm25Lower`, to whole
 * query words: "Co" and "CO" are left unmarked, "Coufal" is marked.
 *
 * Based on Apache Lucene's Czech analyzer stop list,
 * `lucene/analysis/common/src/resources/org/apache/lucene/analysis/cz/stopwords.txt`
 * (Apache License 2.0), completed by word class: Lucene's list misses frequent forms ("že",
 * "ne", "jsi", "mu", "této") and the older ones of the chronicles ("jest", "jenž", "týž"), so
 * each class below holds all its forms. Left out of Lucene's list: content words that occur as
 * names or are searched for ("dnes", "nový", "nové", "první", "strana", "zprávy", "zpět",
 * "pravé", "téma"), the web-site words ("článku", "články", "napište", "tipy", "cz", "re",
 * "neg", "pta"), the verbs "mít", "máte", "může" and "teto" ("aunt", Lucene's "této" without
 * its accent). Not added, though function words, as they are also names or content words:
 * "tito", "ano", "díky", "ob" (the river). Numerals are not function words here ("tři králové").
 * Czech only: other languages' lists collide with Czech words (German "den").
 */
export const CZECH_FUNCTION_WORDS: ReadonlySet<string> = new Set([
  // personal and reflexive pronouns
  'já', 'mě', 'mne', 'mi', 'mně', 'mnou', 'ty', 'tebe', 'tě', 'tobě', 'ti', 'tebou', 'on', 'jeho',
  'jej', 'ho', 'něho', 'něj', 'jemu', 'mu', 'němu', 'něm', 'jím', 'ním', 'ona', 'jí', 'ní', 'ji',
  'ni', 'ono', 'my', 'nás', 'nám', 'námi', 'vy', 'vás', 'vám', 'vámi', 'oni', 'ony', 'jich', 'nich',
  'jim', 'nim', 'je', 'ně', 'jimi', 'nimi', 'sebe', 'se', 'sobě', 'si', 'sebou',
  // possessive pronouns
  'můj', 'má', 'mé', 'moje', 'mého', 'mému', 'mém', 'mým', 'mou', 'mojí', 'mí', 'moji', 'mých',
  'mými', 'tvůj', 'tvá', 'tvé', 'tvoje', 'tvého', 'tvému', 'tvém', 'tvým', 'tvou', 'tvojí', 'tví',
  'tvoji', 'tvých', 'tvými', 'svůj', 'svá', 'své', 'svoje', 'svého', 'svému', 'svém', 'svým',
  'svou', 'svojí', 'sví', 'svoji', 'svých', 'svými', 'náš', 'naše', 'našeho', 'našemu', 'našem',
  'naším', 'naši', 'naší', 'našich', 'našim', 'našimi', 'váš', 'vaše', 'vašeho', 'vašemu', 'vašem',
  'vaším', 'vaši', 'vaší', 'vašich', 'vašim', 'vašimi', 'její', 'jejího', 'jejímu', 'jejím',
  'jejích', 'jejími', 'jejich',
  // demonstrative pronouns ("tito" left out: Josip Broz Tito)
  'ten', 'ta', 'to', 'toho', 'tomu', 'tom', 'tím', 'té', 'tu', 'tou', 'těch', 'těm', 'těmi', 'těmu',
  'tento', 'tato', 'toto', 'tohoto', 'tomuto', 'tomto', 'tímto', 'této', 'tuto', 'touto', 'tyto',
  'těchto', 'těmto', 'těmito', 'tenhle', 'tahle', 'tohle', 'tohohle', 'tomhle', 'tuhle', 'tyhle',
  'těchhle', 'týž', 'táž', 'též', 'téhož', 'témuž', 'témž', 'tutéž', 'tentýž', 'tatáž', 'totéž',
  'onen', 'oné', 'onoho', 'onomu', 'onom', 'oním', 'onu', 'onou', 'oněch', 'oněm', 'oněmi',
  'takový', 'taková', 'takové', 'takového', 'takovému', 'takovém', 'takovým', 'takovou', 'takoví',
  'takových',
  // interrogative and relative pronouns
  'kdo', 'koho', 'komu', 'kom', 'kým', 'co', 'čeho', 'čemu', 'čem', 'čím', 'čí', 'který', 'která',
  'které', 'kterého', 'kterému', 'kterém', 'kterým', 'kterou', 'kteří', 'kterých', 'kterými',
  'jenž', 'jež', 'jehož', 'jemuž', 'němuž', 'němž', 'jímž', 'jíž', 'již', 'jejž', 'jichž', 'nichž',
  'jimž', 'nimž', 'jimiž', 'nimiž', 'jejíž', 'jejichž', 'což', 'jaký', 'jaká', 'jaké', 'jakého',
  'jakému', 'jakém', 'jakým', 'jakou', 'jací', 'jakých', 'jakými',
  // indefinite and negative pronouns
  'něco', 'někdo', 'nic', 'nikdo', 'nějaký', 'nějaká', 'nějaké', 'nějakého', 'nějakým', 'nějakou',
  'žádný', 'žádná', 'žádné', 'žádného', 'žádnou', 'nikoho', 'ničeho', 'ničím', 'něčeho', 'něčem',
  'někoho', 'někomu', 'všechen', 'všechna', 'všechno', 'vše', 'všeho', 'všemu', 'všem', 'vším',
  'všichni', 'všechny', 'všech', 'všemi', 'sám', 'sama', 'samo', 'sami', 'samy',
  // forms of "být"
  'být', 'jsem', 'jsi', 'jseš', 'jest', 'jsme', 'jste', 'jsou', 'byl', 'byla', 'bylo', 'byli',
  'byly', 'budu', 'budeš', 'bude', 'budem', 'budeme', 'budete', 'budou', 'bych', 'bys', 'by',
  'bychom', 'byste', 'abych', 'abys', 'aby', 'abychom', 'abyste', 'kdybych', 'kdybys', 'kdyby',
  'kdybychom', 'kdybyste', 'není', 'nejsem', 'nejsi', 'nejsme', 'nejste', 'nejsou', 'nebyl',
  'nebyla', 'nebylo', 'nebyli', 'nebyly', 'nebude', 'nebudou', 'buď', 'buďte', 'ses', 'sis',
  // prepositions ("díky" left out: also "thanks")
  'bez', 'beze', 'do', 'k', 'ke', 'ku', 'mezi', 'na', 'nad', 'nade', 'o', 'od', 'ode', 'po',
  'pod', 'pode', 'pro', 'před', 'přede', 'přes', 'přese', 'při', 's', 'skrz', 'skrze', 'u', 'v',
  've', 'z', 'ze', 'za', 'kromě', 'krom', 'mimo', 'naproti', 'proti', 'podle', 'podél', 'okolo',
  'kolem', 'vedle', 'během', 'kvůli', 'vůči', 'dle', 'vyjma', 'včetně', 'ohledně',
  // conjunctions
  'a', 'i', 'ani', 'nebo', 'anebo', 'neb', 'či', 'ale', 'avšak', 'však', 'nýbrž', 'leč', 'ač',
  'ačkoli', 'ačkoliv', 'třebaže', 'přestože', 'že', 'když', 'jestli', 'jestliže', 'li', 'pokud',
  'zda', 'protože', 'poněvadž', 'neboť', 'tudíž', 'proto', 'tedy', 'totiž', 'jak', 'jako', 'jakoby',
  'než', 'nežli', 'až', 'zatímco', 'jelikož', 'takže', 'tak', 'sice', 'ať', 'aniž', 'jakmile',
  'přičemž', 'načež', 'jakož',
  // particles and pronominal adverbs ("ano" left out: also a party's name)
  'ne', 'už', 'ještě', 'také', 'taky', 'jen', 'jenom', 'pouze', 'snad', 'prý', 'asi', 'vždyť',
  'přece', 'tam', 'zde', 'tady', 'teď', 'nyní', 'kde', 'kam', 'kdy', 'odkud', 'kudy', 'proč', 'pak',
  'potom', 'tehdy', 'jinak', 'velmi',
  // other common words of Lucene's list
  'další', 'jiné', 'více',
  // abbreviations ("r." for "roku", "č." for "číslo")
  'atd', 'atp', 'aj', 'tj', 'tzv', 'např', 'resp', 'r', 'č'
])

/**
 * The terms of a text query, lowercase and distinct (`searchTerms`):
 * - `searched`: the terms BM25 searches, the query's words without the store's stopwords;
 * - `marked`: the searched terms results mark, without `CZECH_FUNCTION_WORDS`.
 */
export interface QueryTerms {
  searched: readonly string[]
  marked: readonly string[]
}

/**
 * The terms of a text query (`QueryTerms`); `null` without a text query. A query of stopwords
 * alone searches nothing (`searched` is empty): it is a text query whose words occur in no
 * passage's text. A query of function words alone searches them and marks nothing.
 *
 * The one source of the terms results are marked with (#740 decision 4): when lexical search
 * changes its terms (morphological expansion, #880), they are to come from the search here,
 * and the expanded terms go through the same function-word filter.
 */
export function searchTerms (query: string | null | undefined): QueryTerms | null {
  if (!query?.trim()) return null
  const searched = new Set<string>()
  for (const [word] of wordMatches(query.normalize('NFC'))) {
    const lower = bm25Lower(word)
    if (!BM25_STOPWORDS.has(lower)) searched.add(lower)
  }
  return { searched: [...searched], marked: [...searched].filter(term => !CZECH_FUNCTION_WORDS.has(term)) }
}

/**
 * Whether a result says that the query's words do not occur in its passage `text`: none of
 * the searched terms occurs there (`marks` are its `termRanges` of the marked terms). Not said
 * where BM25 matched only unmarked function words, nor for a query of function words alone,
 * which marks nothing anywhere.
 */
export function saysNoWordMatch (text: string, terms: QueryTerms, joins: readonly number[], marks: readonly TextRange[]): boolean {
  if (marks.length) return false
  if (terms.searched.length && !terms.marked.length) return false
  return !termRanges(text, terms.searched, joins).length
}

/**
 * The ranges of the words of `text` that are one of `terms` (`marked` or `searched` of
 * `searchTerms`), in text order.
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
