import { describe, expect, it } from 'vitest'

import { BM25_STOPWORDS, bm25Lower, excerptWindow, searchTerms, termRanges } from 'src/features/search/queryMatches'
import { markedParts } from 'src/shared/textMarks'

// The words of a search query marked in a result's text the way BM25 matched them (#925): whole
// words, lowercased letter by letter, without the `en` stopwords, diacritics folding or morphology. The store's
// agreement with these cases is checked by semant_demo_backend/tests/integration/test_search_highlighting.py.

/** The marked words of `text` for `query`; `joins` as `SearchResultChunk.textJoins`. */
const marked = (query: string, text: string, joins: number[] = []) =>
  termRanges(text, searchTerms(query) ?? [], joins).map(r => text.slice(r.start, r.end))

describe('words of a search query in a result text', () => {
  it.each([
    ['Masaryk a Beneš', 'Masaryk a Beneš jednali', ['Masaryk', 'Beneš']], // not "a": a stopword
    ['Brno', 'v Brně a v BRNO', ['BRNO']], // no morphology
    ['brno', 'Brno-Královo Pole', ['Brno']], // a hyphen splits words
    ['Masa', 'Masaryk', []], // whole words only
    ['Kral', 'Králové', []], // no diacritics folding
    ['Haus', 'das Hauſ', []], // OCR long s
    ['straße', 'Straße, STRASSE', ['Straße']],
    ['1900', 'roku 1900. a 19000', ['1900']],
    ['Beneš'.normalize('NFD'), 'Masaryk a Beneš', ['Beneš']], // a pasted decomposed query
    ['Beneš', 'Beneš'.normalize('NFD'), []], // decomposed text: BM25 does not match it either
    ['(Masaryk*', 'Masaryk', ['Masaryk']], // no regex injection
    ['the', 'the end', []]
  ])('%j in %j marks %j', (query, text, words) => {
    expect(marked(query, text)).toEqual(words)
  })

  it('marks every occurrence, in text order', () => {
    expect(marked('lhota obce', 'Obec Lhota; LHOTA u obce Lhota.')).toEqual(['Lhota', 'LHOTA', 'obce', 'Lhota'])
  })

  it('marks all words of a long question, whatever their number', () => {
    const query = 'What did Tomáš Garrigue Masaryk say about the relationship between Czechs and Germans in 1918 and later years'
    const text = 'In 1918 Masaryk spoke about Germans; later years differ.'
    expect(marked(query, text)).toEqual(['1918', 'Masaryk', 'about', 'Germans', 'later', 'years'])
  })

  it('keeps words with surrogate pairs whole and offsets in UTF-16 units', () => {
    const text = '😀 𝐀𝐁 Karel 😀'
    expect(termRanges(text, searchTerms('karel 𝐀𝐁') ?? [])).toEqual([{ start: 3, end: 7 }, { start: 8, end: 13 }])
  })

  it('lowercases letter by letter, as Weaviate does', () => {
    expect(bm25Lower('İSTANBUL')).toBe('istanbul') // not "i" with a combining dot
    expect(bm25Lower('ΟΔΟΣ')).toBe('οδοσ') // not a final "ς"
    expect(marked('istanbul', 'İstanbul')).toEqual(['İstanbul'])
    expect(marked('İstanbul', 'v ISTANBULU a Istanbul')).toEqual(['Istanbul'])
    expect(marked('ΟΔΟΣ', 'η οδος, η ΟΔΟΣ')).toEqual(['ΟΔΟΣ'])
    expect(marked('οδος', 'η οδος, η ΟΔΟΣ')).toEqual(['οδος'])
  })

  // The display text joins a line-end hyphenation ("Mas-\naryk" shows "Masaryk"); BM25 indexed two words.
  it('splits words where the display text joined two stored words', () => {
    expect(marked('Masaryk', 'Masaryk a Masaryk', [3])).toEqual(['Masaryk'])
    expect(marked('aryk', 'Masaryk a Masaryk', [3])).toEqual(['aryk'])
    // Both parts marked are one marked word (one <mark>, counted once when a preview hides it).
    expect(termRanges('Masaryk a Masaryk', ['aryk', 'mas'], [3])).toEqual([{ start: 0, end: 7 }]) // the second is one word
    expect(termRanges('Masaryk a Masaryk', ['aryk', 'mas'], [3, 13])).toEqual([{ start: 0, end: 7 }, { start: 10, end: 17 }])
    expect(marked('mas', 'Ma Masaryk', [3, 6])).toEqual(['Mas']) // a join at a word's start, then one inside
    expect(marked('Brno', 'Brno Pole', [4])).toEqual(['Brno']) // a join at a word's end splits nothing
    expect(marked('xa b c', 'xabc', [2, 2, 3])).toEqual(['xabc']) // a repeated join; touching parts are one mark
    expect(marked('xa c', 'xabc', [2, 2, 3])).toEqual(['xa', 'c']) // an unmarked part between
  })

  it('has no terms without a query, and none for stopwords alone', () => {
    expect(searchTerms(null)).toBeNull()
    expect(searchTerms('   ')).toBeNull()
    expect(searchTerms('The AND of')).toEqual([])
    expect(searchTerms('Brno brno BRNO, Praha')).toEqual(['brno', 'praha'])
    expect(termRanges('', ['brno'])).toEqual([])
    expect(termRanges('Brno', [])).toEqual([])
  })

  it('leaves out exactly the 33 stopwords of the store preset, in any case', () => {
    expect(BM25_STOPWORDS.size).toBe(33)
    expect(searchTerms('THE With about')).toEqual(['about'])
  })
})

describe('markedParts', () => {
  it('splits a text into marked and unmarked parts that join to the text', () => {
    const text = 'Pan Novák z Lhoty'
    const parts = markedParts(text, [{ start: 4, end: 9 }, { start: 12, end: 17 }])
    expect(parts).toEqual([
      { text: 'Pan ', match: false }, { text: 'Novák', match: true }, { text: ' z ', match: false }, { text: 'Lhoty', match: true }
    ])
    expect(parts.map(p => p.text).join('')).toBe(text)
  })

  it('joins overlapping and touching ranges and clips them to the slice', () => {
    expect(markedParts('abcdef', [{ start: 0, end: 2 }, { start: 2, end: 3 }, { start: 1, end: 2 }])).toEqual([
      { text: 'abc', match: true }, { text: 'def', match: false }
    ])
    expect(markedParts('abcdef', [{ start: 0, end: 4 }], 2, 5)).toEqual([{ text: 'cd', match: true }, { text: 'e', match: false }])
    expect(markedParts('abc', [], 2, 2)).toEqual([])
  })
})

describe('excerptWindow', () => {
  const words = (n: number, word = 'slovo') => Array.from({ length: n }, () => word).join(' ')

  it('shows a short text whole, a long one from its start when the first match fits', () => {
    expect(excerptWindow('Krátký text', 20, { start: 0, end: 6 })).toEqual({ start: 0, end: 11 })
    const text = `Lhota ${words(20)}`
    expect(excerptWindow(text, 20, { start: 0, end: 5 })).toEqual({ start: 0, end: 20 })
    expect(excerptWindow(text, 20)).toEqual({ start: 0, end: 20 }) // no match: as before
    expect(excerptWindow('slovo  slovo slovo', 7)).toEqual({ start: 0, end: 5 }) // trailing spaces trimmed
  })

  it('shows a window around a later first match, from a word to a word', () => {
    const text = `${words(20)} Lhota ${words(20)}`
    const first = { start: text.indexOf('Lhota'), end: text.indexOf('Lhota') + 5 }
    const window = excerptWindow(text, 40, first)
    const shown = text.slice(window.start, window.end)

    expect(shown).toContain('Lhota')
    expect(shown.length).toBeLessThanOrEqual(40)
    expect(shown.indexOf('Lhota')).toBeGreaterThan(0) // some text before the match
    expect(shown).toMatch(/^slovo( slovo)* Lhota( slovo)*$/) // whole words only
  })

  it('ends with the text when the match is near its end', () => {
    const text = `${words(30)} Lhota slovo`
    const at = text.indexOf('Lhota')
    const window = excerptWindow(text, 40, { start: at, end: at + 5 })

    expect(window.end).toBe(text.length)
    expect(text.slice(window.start, window.end)).toMatch(/^slovo( slovo)* Lhota slovo$/)
  })

  it('begins at the match in text without spaces, never splitting a surrogate pair', () => {
    const text = `${'x'.repeat(50)} Lhota${'😀'.repeat(30)}`
    const at = text.indexOf('Lhota')
    const window = excerptWindow(text, 20, { start: at, end: at + 5 })

    expect(window.start).toBe(at)
    expect(window.end - window.start).toBeLessThanOrEqual(20)
    expect(text.slice(window.start, window.end)).toBe(`Lhota${'😀'.repeat(7)}`)
  })
})
