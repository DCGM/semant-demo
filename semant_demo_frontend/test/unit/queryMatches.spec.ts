import { describe, expect, it } from 'vitest'

import {
  BM25_STOPWORDS, CZECH_FUNCTION_WORDS, bm25Lower, excerptWindow, saysNoWordMatch, searchTerms, termRanges
} from 'src/features/search/queryMatches'
import { markedParts } from 'src/shared/textMarks'

// The words of a search query marked in a result's text the way BM25 matched them (#925): whole
// words, lowercased letter by letter, without the `en` stopwords, diacritics folding or morphology. The store's
// agreement with these cases is checked by semant_demo_backend/tests/integration/test_search_highlighting.py.
// Common Czech function words, which BM25 does match, are not marked (#1029).

/** The marked words of `text` for `query`; `joins` as `SearchResultChunk.textJoins`. */
const marked = (query: string, text: string, joins: number[] = []) =>
  termRanges(text, searchTerms(query)?.marked ?? [], joins).map(r => text.slice(r.start, r.end))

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
    expect(termRanges(text, searchTerms('karel 𝐀𝐁')?.marked ?? [])).toEqual([{ start: 3, end: 7 }, { start: 8, end: 13 }])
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
    expect(searchTerms('The AND of')).toEqual({ searched: [], marked: [] })
    expect(searchTerms('Brno brno BRNO, Praha')).toEqual({ searched: ['brno', 'praha'], marked: ['brno', 'praha'] })
    expect(termRanges('', ['brno'])).toEqual([])
    expect(termRanges('Brno', [])).toEqual([])
  })

  it('leaves out exactly the 33 stopwords of the store preset, in any case', () => {
    expect(BM25_STOPWORDS.size).toBe(33)
    expect(searchTerms('THE With about')).toEqual({ searched: ['about'], marked: ['about'] })
  })
})

describe('Czech function words in a search query (#1029)', () => {
  const question = 'Co se psalo o Janu Husovi po jeho úmrtí'

  it('searches them, as BM25 does, but does not mark them', () => {
    expect(searchTerms(question)).toEqual({
      searched: ['co', 'se', 'psalo', 'o', 'janu', 'husovi', 'po', 'jeho', 'úmrtí'],
      marked: ['psalo', 'janu', 'husovi', 'úmrtí']
    })
    const text = 'Co se po jeho úmrtí psalo o Janu Husovi, to se ví.'
    expect(marked(question, text)).toEqual(['úmrtí', 'psalo', 'Janu', 'Husovi'])
  })

  it('leaves keyword queries and English stopwords as they were', () => {
    expect(marked('Jan Hus', 'Mistr Jan Hus a jan HUS')).toEqual(['Jan', 'Hus', 'jan', 'HUS'])
    expect(searchTerms('Jan Hus')).toEqual({ searched: ['jan', 'hus'], marked: ['jan', 'hus'] })
    expect(searchTerms('THE With about')).toEqual({ searched: ['about'], marked: ['about'] })
    expect(marked('the end', 'the end')).toEqual(['end'])
  })

  it('recognises them in any case, and only as whole words', () => {
    expect(searchTerms('Co CO cO Se SE')?.marked).toEqual([])
    expect(searchTerms('Coufal Sebestián Tomáš')?.marked).toEqual(['coufal', 'sebestián', 'tomáš'])
    expect(marked('CO SE Coufal', 'co se Coufal, Cosel')).toEqual(['Coufal'])
  })

  it('covers frequent and older forms missing from the Lucene list', () => {
    const query = 'Kdy byly postaveny kostely v této obci'
    expect(searchTerms(query)?.marked).toEqual(['postaveny', 'kostely', 'obci'])
    expect(marked(query, 'Kdy byly v této obci postaveny kostely?')).toEqual(['obci', 'postaveny', 'kostely'])
    expect(searchTerms('že ne jsi mu jest jenž týž r')?.marked).toEqual([])
  })

  it('marks nothing for a query of function words alone', () => {
    expect(searchTerms('co se po jeho')).toEqual({ searched: ['co', 'se', 'po', 'jeho'], marked: [] })
    expect(marked('co se po jeho', 'Co se po jeho smrti stalo')).toEqual([])
  })

  it('is lowercase and composed, as the terms it is compared with', () => {
    for (const word of CZECH_FUNCTION_WORDS) {
      expect(bm25Lower(word)).toBe(word)
      expect(word.normalize('NFC')).toBe(word)
      expect(word).toMatch(/^\p{L}+$/u) // one word of the `word` tokenization
    }
  })

  it('holds no content words that occur as names or are searched for', () => {
    const words = ['dnes', 'nový', 'nové', 'první', 'strana', 'zprávy', 'zpět', 'pravé', 'téma', 'jan', 'hus', 'den',
      'tito', 'ano', 'díky', 'ob', 'teto', 'mít', 'tři']
    for (const word of words) {
      expect(CZECH_FUNCTION_WORDS.has(word)).toBe(false)
    }
  })
})

describe('the note that the query words do not occur in a passage', () => {
  const says = (query: string, text: string, joins: number[] = []) => {
    const terms = searchTerms(query)
    if (!terms) throw new Error('no text query')
    return saysNoWordMatch(text, terms, joins, termRanges(text, terms.marked, joins))
  }

  it('is said where none of the searched words occurs', () => {
    expect(says('Lhota', 'v obci Lhoty')).toBe(true)
    expect(says('Lhota se', 'v obci Lhoty')).toBe(true)
    expect(says('Lhota', 'v obci Lhota')).toBe(false)
    expect(says('the', 'the end')).toBe(true) // stopwords alone: BM25 matched nothing, as before
    expect(says('masaryk', 'Masaryk', [3])).toBe(true) // only parts of a joined word
  })

  it('is not said where BM25 matched only function words', () => {
    expect(says('Lhota se', 'tak se stalo')).toBe(false)
    expect(says('Lhota SE', 'Tak SE stalo')).toBe(false)
  })

  it('is not said for a query of function words alone', () => {
    expect(says('co se', 'tak se stalo')).toBe(false)
    expect(says('co se', 'Milá Marie')).toBe(false)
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
