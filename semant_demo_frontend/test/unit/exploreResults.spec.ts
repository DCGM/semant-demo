import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

import { FilterType, type SearchFilter, type SearchResultChunk } from 'src/generated/api'
import { classificationBadges } from 'src/features/search/classifications'
import {
  criteriaKey, effectiveMode, emptyLocation, fromSearchCriteria, hasFilters, locationQuery, normalizeCriteria,
  parseLocationQuery, sameCriteria, textQueryTooLong, toSearchCriteria, type ExploreLocation
} from 'src/features/explore/criteria'
import { hasChunkFilters } from 'src/features/analytics/corpusOverview'
import { chartFilters } from 'src/features/explore/useExploreCharts'
import { useExploreLocation, type AppliedReason } from 'src/features/explore/useExploreLocation'
import { hasMorePassages, passageCoverage, usePassageSearch, type PassageQuery, type PassageResults } from 'src/features/explore/usePassageSearch'
import {
  criteriaChips, criteriaOfFilterValues, historyFiltersOf, nominalValuesOf, offeredCriteria, withNominalValues,
  withYearRange, yearRangeOf
} from 'src/features/search/searchFilters'
import { muteConsole } from './console'

const flush = () => new Promise((resolve) => setTimeout(resolve, 0))
const NOW = new Date('2026-11-06T12:00:00Z')

const criteria = (overrides: Parameters<typeof normalizeCriteria>[0] = {}) => normalizeCriteria(overrides)
const location = (overrides: Partial<ExploreLocation> = {}): ExploreLocation => ({ ...emptyLocation(), ...overrides })

// The configured search filters as the server describes them (configs/search_filters.yaml).
const YEAR: SearchFilter = { id: 'year_range', name: 'Year range', type: FilterType.interval, description: '', targetProperty: 'yearIssued', minValue: 1800, maxValue: 1950 }
const LANGUAGE: SearchFilter = {
  id: 'language',
  name: 'Language',
  type: FilterType.nominal,
  description: '',
  targetProperty: 'language',
  values: [{ userForm: 'Czech', backendForm: 'ces' }, { userForm: 'German', backendForm: 'deu' }]
}
const COMPLEXITY: SearchFilter = {
  id: 'complexity',
  name: 'Complexity',
  type: FilterType.nominal,
  description: '',
  targetProperty: 'complexity',
  values: [{ userForm: 'Easy', backendForm: 'easy' }, { userForm: 'Very Easy', backendForm: 'very_easy' }]
}
const FILTERS = [YEAR, LANGUAGE, COMPLEXITY]
const [NOVAK, NAMESAKE] = ['5e3a0000-0000-4000-8000-0000000e4101', '5e3a0000-0000-4000-8000-0000000e4102']

describe('search criteria', () => {
  it('are canonical: order, repeats, blanks and empty lists do not make them differ', () => {
    const a = criteria({ textQuery: ' Lhota ', chunkFilters: { languages: ['deu', 'ces', 'ces'], classifications: { style: ['b', 'a'], complexity: [] } } })
    const b = criteria({ textQuery: 'Lhota', chunkFilters: { languages: ['ces', 'deu'], classifications: { style: ['a', 'b'] } } })
    expect(sameCriteria(a, b)).toBe(true)
    expect(a.chunkFilters.classifications).toEqual({ style: ['a', 'b'] })
    expect(criteria({ textQuery: '   ' }).textQuery).toBeNull()
    expect(criteriaKey(a)).not.toBe(criteriaKey(criteria({ textQuery: 'Lhota' })))
  })

  it('default to Passages for a text query and to Documents without, unless a mode is chosen', () => {
    expect(effectiveMode(location({ criteria: criteria({ textQuery: 'x' }) }))).toBe('passages')
    expect(effectiveMode(location({ criteria: criteria({ documentFilters: { yearMin: 1900 } }) }))).toBe('documents')
    expect(effectiveMode(location({ criteria: criteria({ textQuery: 'x' }), mode: 'documents' }))).toBe('documents')
  })
})

describe('people in the criteria (#996)', () => {
  const novak = criteria({ chunkFilters: { entities: [NOVAK.toUpperCase(), NOVAK] } })

  // Each of these rebuilds or tests the filters by field: a filter lost there would show
  // unfiltered results as filtered.
  it('are a filter that no step on the way to a request loses', () => {
    expect(novak.chunkFilters.entities).toEqual([NOVAK])
    expect(sameCriteria(novak, criteria())).toBe(false)
    expect(hasFilters(novak)).toBe(true)
    expect(toSearchCriteria(novak).chunkFilters?.entities).toEqual([NOVAK])
    expect(fromSearchCriteria(toSearchCriteria(novak))).toEqual(novak)
    expect(chartFilters(novak).chunkFilters.entities).toEqual([NOVAK])
    expect(hasChunkFilters({ entities: [NOVAK] })).toBe(true)
    expect(withNominalValues(novak, COMPLEXITY, ['easy']).chunkFilters.entities).toEqual([NOVAK])
    expect(offeredCriteria(novak, [])).toEqual({ criteria: novak, dropped: [] })
  })

  it('that cannot be ids are left out of a link and named', () => {
    const { location: parsed, invalid } = parseLocationQuery({ entities: [NOVAK, 'Jan Novák'] }, NOW)
    expect([parsed.criteria.chunkFilters.entities, invalid]).toEqual([[NOVAK], ['People']])
  })

  it('have a chip each, by name, which removes only that person', () => {
    const chips = criteriaChips(criteria({ chunkFilters: { entities: [NOVAK, NAMESAKE] } }), FILTERS, id => id === NOVAK ? 'Jan Novák' : 'Unknown person')
    expect(chips.map(c => c.label)).toEqual(['Person: Jan Novák', 'Person: Unknown person'])
    expect(chips[1].without).toEqual(novak)
  })
})

describe('the Explore URL', () => {
  it('round-trips the applied criteria, mode, view and search vector', () => {
    const applied = location({
      criteria: criteria({
        textQuery: 'požár v Lhotě',
        documentFilters: { yearMin: 1850, yearMax: 1900, titleContains: ['Kronika'], libraries: ['mzk'], languages: ['ces'] },
        chunkFilters: { languages: ['ces', 'deu'], classifications: { complexity: ['easy'], style: ['formal', 'informal'] }, entities: [NOVAK, NAMESAKE] }
      }),
      mode: 'passages',
      view: 'results',
      vector: 'second'
    })
    const query = locationQuery(applied)
    expect(query).toEqual({
      q: 'požár v Lhotě',
      year_min: '1850',
      year_max: '1900',
      title_contains: ['Kronika'],
      libraries: ['mzk'],
      languages: ['ces'],
      chunk_languages: ['ces', 'deu'],
      chunk_classifications: ['complexity:easy', 'style:formal', 'style:informal'],
      entities: [NOVAK, NAMESAKE],
      mode: 'passages',
      view: 'results',
      vector: 'second'
    })
    // As the router hands it back: single values as strings, repeated ones as arrays.
    expect(parseLocationQuery(query as never, NOW)).toEqual({ location: applied, invalid: [] })
  })

  it('has no parameters for the empty criteria and ignores parameters it does not use', () => {
    expect(locationQuery(emptyLocation())).toEqual({})
    expect(parseLocationQuery({ chunk: 'c1', from: 'search' }, NOW)).toEqual({ location: emptyLocation(), invalid: [] })
  })

  it('leaves out malformed values and names them', () => {
    const { location: parsed, invalid } = parseLocationQuery({
      q: ['one', 'two'],
      year_min: 'abc',
      year_max: '2999',
      chunk_classifications: ['complexity:easy', 'complexity', ':easy'],
      libraries: Array.from({ length: 51 }, (_, i) => `lib${i}`),
      mode: 'charts',
      view: 'visualizations'
    }, NOW)

    expect(parsed).toEqual(location({
      criteria: criteria({ chunkFilters: { classifications: { complexity: ['easy'] } } }),
      view: 'visualizations'
    }))
    expect(invalid).toEqual([
      'Text query (given more than once)', 'Publication year from: abc', 'Publication year to: 2999', 'Library',
      'Passage filter: complexity', 'Passage filter: :easy', 'Results mode: charts'
    ])
  })

  it('refuses reversed years and a too long text query', () => {
    expect(parseLocationQuery({ year_min: '1900', year_max: '1850' }, NOW).invalid).toEqual(['Publication years 1900–1850'])
    const long = parseLocationQuery({ q: 'x'.repeat(1001) }, NOW)
    expect([long.location.criteria.textQuery, long.invalid]).toEqual([null, ['Text query (too long)']])
  })

  it('measures a text query as the server does: composed, stripped, in code points (#925)', () => {
    const decomposed = 'č'.normalize('NFD') // two code points, one composed
    expect(textQueryTooLong(decomposed.repeat(1000))).toBe(false)
    expect(textQueryTooLong(`  ${'x'.repeat(1000)}  `)).toBe(false)
    expect(textQueryTooLong('𝐀'.repeat(1000))).toBe(false) // 2000 UTF-16 units, 1000 code points
    expect(textQueryTooLong('\u0958'.repeat(501))).toBe(true) // a composition exclusion: composing lengthens it
    expect(textQueryTooLong('x'.repeat(1001))).toBe(true)
    // Stripped as Python strips: a BOM stays (trim() would drop it), U+0085 goes (trim() would keep it).
    expect(textQueryTooLong(`${'x'.repeat(1000)}\uFEFF`)).toBe(true)
    expect(textQueryTooLong(`${'x'.repeat(1000)}\u0085 `)).toBe(false)
  })
})

describe('configured filters as criteria', () => {
  it('edit the publication year; an end at the filter bound leaves it open', () => {
    let c = withYearRange(criteria(), YEAR, { min: 1850, max: 1950 })
    expect([c.documentFilters.yearMin, c.documentFilters.yearMax]).toEqual([1850, null])
    expect(yearRangeOf(c, YEAR)).toEqual({ min: 1850, max: 1950 })
    c = withYearRange(c, YEAR, { min: 1800, max: 1950 })
    expect([c.documentFilters.yearMin, c.documentFilters.yearMax]).toEqual([null, null])
    // A year from a link outside the bounds is shown clamped and kept until moved.
    expect(yearRangeOf(criteria({ documentFilters: { yearMin: 1500 } }), YEAR)).toEqual({ min: 1800, max: 1950 })
  })

  it('edit the passage language and the classifications by stored property', () => {
    let c = withNominalValues(criteria(), LANGUAGE, ['deu', 'ces'])
    c = withNominalValues(c, COMPLEXITY, ['easy'])
    expect(c.chunkFilters).toEqual({ languages: ['ces', 'deu'], classifications: { complexity: ['easy'] }, entities: [] })
    expect(c.documentFilters.languages).toEqual([]) // not the document language
    expect(nominalValuesOf(c, COMPLEXITY)).toEqual(['easy'])
    expect(withNominalValues(c, COMPLEXITY, null).chunkFilters.classifications).toEqual({})
  })

  it('keep only the offered passage filters, in their configured spelling, naming the rest', () => {
    const { criteria: offered, dropped } = offeredCriteria(criteria({
      documentFilters: { libraries: ['nkp'] },
      chunkFilters: { languages: ['CES', 'eng'], classifications: { complexity: ['EASY', 'trivial'], mood: ['calm'] } }
    }), FILTERS)
    expect(offered).toEqual(criteria({
      documentFilters: { libraries: ['nkp'] },
      chunkFilters: { languages: ['ces'], classifications: { complexity: ['easy'] } }
    }))
    expect(dropped).toEqual(['Passage language: eng', 'Complexity: trivial', 'Mood: calm'])
  })

  it('uses the last valued classification filter for offered criteria, chips and result badges', () => {
    const oldStyle: SearchFilter = {
      id: 'old_style',
      name: 'Old Style',
      type: FilterType.nominal,
      description: '',
      targetProperty: 'style',
      values: [{ backendForm: 'formal', userForm: 'Old Formal' }, { backendForm: 'legacy', userForm: 'Old Legacy' }]
    }
    const currentStyle: SearchFilter = {
      ...oldStyle,
      id: 'current_style',
      name: 'Current Style',
      values: [{ backendForm: 'formal', userForm: 'Current Formal' }, { backendForm: 'modern', userForm: 'Current Modern' }]
    }
    const repeated = [oldStyle, currentStyle,
      { ...oldStyle, id: 'empty_style', name: 'Empty Style', values: [] },
      { ...oldStyle, id: 'interval_style', name: 'Interval Style', type: FilterType.interval }]
    const { criteria: offered, dropped } = offeredCriteria(criteria({
      chunkFilters: { classifications: { style: ['FORMAL', 'MODERN', 'legacy'] } }
    }), repeated)

    expect(offered.chunkFilters.classifications).toEqual({ style: ['formal', 'modern'] })
    expect(dropped).toEqual(['Style: legacy'])
    const chips = criteriaChips(offered, repeated)
    expect(chips.map(c => c.label)).toEqual(['Current Style: Current Formal', 'Current Style: Current Modern'])
    expect(chips[0].without.chunkFilters.classifications).toEqual({ style: ['modern'] })
    expect(chips.map(c => c.label)).toEqual(classificationBadges({ style: ['formal', 'modern'] }, repeated)
      .map(b => `${b.category}: ${b.value}`))
    expect(criteriaChips(criteria({ chunkFilters: { classifications: { style: ['legacy'] } } }), repeated)[0].label).toBe('Current Style: Legacy')

    // Single-definition configurations keep their existing category and value labels.
    const single = criteria({ chunkFilters: { classifications: { complexity: ['easy'] } } })
    expect(offeredCriteria(single, FILTERS).criteria).toEqual(single)
    expect(criteriaChips(single, FILTERS).map(c => c.label)).toEqual(['Complexity: Easy'])
  })

  it('convert to and from the search history form', () => {
    const c = criteria({ textQuery: 'Lhota', documentFilters: { yearMin: 1850, libraries: ['mzk'] }, chunkFilters: { languages: ['ces'], classifications: { complexity: ['easy'] } } })
    const kept = historyFiltersOf(c, FILTERS)
    expect(kept).toEqual([
      { id: 'year_range', minValue: 1850, maxValue: 1950 },
      { id: 'language', values: ['ces'] },
      { id: 'complexity', values: ['easy'] }
    ])
    // The history cannot hold the library (no widget); the rest comes back.
    const values = { year_range: { min: 1850, max: 1950 }, language: ['ces'], complexity: ['easy'] }
    expect(criteriaOfFilterValues('Lhota', values, FILTERS)).toEqual(criteria({
      textQuery: 'Lhota', documentFilters: { yearMin: 1850 }, chunkFilters: { languages: ['ces'], classifications: { complexity: ['easy'] } }
    }))
  })

  it('are shown as chips that each remove one value', () => {
    const c = criteria({ documentFilters: { yearMax: 1900, libraries: ['mzk'] }, chunkFilters: { languages: ['ces', 'deu'] } })
    const chips = criteriaChips(c, FILTERS)
    expect(chips.map(chip => chip.label)).toEqual(['Year Range: to 1900', 'Library: mzk', 'Language: Czech', 'Language: German'])
    expect(chips[2].without.chunkFilters.languages).toEqual(['deu'])
    expect(chips[0].without.documentFilters).toMatchObject({ yearMax: null, libraries: ['mzk'] })
  })
})

describe('useExploreLocation', () => {
  const Page = { render: () => null }

  async function setup (initial: string) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { name: 'search', path: '/search', component: Page },
        { name: 'document', path: '/documents/:id', component: Page }
      ]
    })
    await router.push(initial)
    const calls: { reason: AppliedReason, invalid: string[], q: string | null }[] = []
    let explore!: ReturnType<typeof useExploreLocation>
    const Host = defineComponent({
      setup () {
        explore = useExploreLocation('search', (loc, { reason, invalid }) => calls.push({ reason, invalid, q: loc.criteria.textQuery }))
        return () => h('div')
      }
    })
    mount(Host, { global: { plugins: [router] } })
    await router.isReady()
    return { router, calls, explore: () => explore }
  }

  it('applies the URL, records applied criteria in history and restores them on Back/Forward', async () => {
    const { router, calls, explore } = await setup('/search?q=one')
    expect(calls).toEqual([{ reason: 'navigation', invalid: [], q: 'one' }])

    await explore().apply(location({ criteria: criteria({ textQuery: 'two', chunkFilters: { languages: ['ces'] } }) }))
    expect(router.currentRoute.value.fullPath).toBe('/search?q=two&chunk_languages=ces')
    expect(calls.at(-1)).toEqual({ reason: 'apply', invalid: [], q: 'two' })
    expect(calls).toHaveLength(2) // the URL change it made is not applied a second time

    router.back()
    await flush()
    expect(calls.at(-1)).toEqual({ reason: 'navigation', invalid: [], q: 'one' })
    expect(explore().applied.value.criteria.chunkFilters.languages).toEqual([])
    router.forward()
    await flush()
    expect(explore().applied.value.criteria).toEqual(criteria({ textQuery: 'two', chunkFilters: { languages: ['ces'] } }))
  })

  it('searches again when the applied criteria are applied unchanged, without a new history entry', async () => {
    const { router, calls, explore } = await setup('/search?q=one')
    const push = vi.spyOn(router, 'push')
    await explore().apply(location({ criteria: criteria({ textQuery: 'one' }) }))
    expect(calls.map(c => c.reason)).toEqual(['navigation', 'apply'])
    expect(router.currentRoute.value.fullPath).toBe('/search?q=one')
    expect(push).not.toHaveBeenCalled()
  })

  it('replaces malformed URL values and reports them', async () => {
    const { router, calls } = await setup('/search?q=one&year_min=soon')
    await flush()
    expect(calls[0]).toEqual({ reason: 'navigation', invalid: ['Publication year from: soon'], q: 'one' })
    expect(router.currentRoute.value.fullPath).toBe('/search?q=one')
    expect(calls).toHaveLength(1)
  })

  it('ignores the URLs of other pages and changes nothing when coming back to the same search', async () => {
    const { router, calls } = await setup('/search?q=one')
    await router.push({ name: 'document', params: { id: 'd1' }, query: { q: 'other', from: 'search' } })
    await router.push('/search?q=one')
    expect(calls).toHaveLength(1)
  })
})

const hit = (id: string): SearchResultChunk => ({
  id, text: `text of ${id}`, startPageId: 'p', fromPage: 1, toPage: 1, document: `doc-${id}`, order: 1, documentObject: { id: `doc-${id}` }
})

const serverHit = (id: string) => ({ id, text: `text of ${id}`, start_page_id: 'p', from_page: 1, to_page: 1, document: `doc-${id}`, order: 1, document_object: { id: `doc-${id}` } })

/** A search answer as the server sends it (snake_case): the ranking and its first `readCount` passages. */
const ranking = (ranked: string[], readCount = ranked.length, more: Partial<{ bounded: boolean, total_count: number | null, items: string[] }> = {}) => ({
  ranked_ids: ranked,
  items: (more.items ?? ranked.slice(0, readCount)).map(serverHit),
  read_count: readCount,
  retrieval_limit: 1000,
  bounded: more.bounded ?? false,
  total_count: 'total_count' in more ? more.total_count : ranked.length,
  criteria: { text_query: 'q', document_filters: {}, chunk_filters: {} },
  time_spent: 0.2
})

/** A later page as the server sends it. */
const read = (ids: string[]) => ({ items: ids.map(serverHit), time_spent: 0.01 })

const ids = (count: number, from = 0) => Array.from({ length: count }, (_, i) => `c${from + i}`)

describe('usePassageSearch', () => {
  const originalFetch = globalThis.fetch
  const requests: { path: string, body: Record<string, unknown>, answer: (body: unknown, status?: number) => void }[] = []

  afterEach(() => {
    globalThis.fetch = originalFetch
    requests.length = 0
  })

  function serve () {
    globalThis.fetch = vi.fn((url: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((resolve) => {
      requests.push({
        path: new URL(String(url), 'http://test').pathname,
        body: JSON.parse(String(init?.body)),
        answer: (body, status = 200) => resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
      })
    })) as typeof fetch
  }

  const query = (text: string, userCollectionId: string | null = null): PassageQuery => ({
    criteria: criteria({ textQuery: text, chunkFilters: { languages: ['ces'] } }), vector: null, userCollectionId
  })
  const sentCriteria = (text: string) => ({ text_query: text, document_filters: { year_min: null, year_max: null, title_contains: [], libraries: [], languages: [] }, chunk_filters: { languages: ['ces'], classifications: {}, entities: [] } })

  it('ranks once, then Load more reads the next 100 ranked ids under the same search', async () => {
    serve()
    const search = usePassageSearch()
    const ranked = ids(125)
    const first = search.search(query('Lhota', 'c1'))
    await flush()
    expect(requests[0].path).toMatch(/\/api\/search\/passages$/)
    expect(requests[0].body).toEqual({ criteria: sentCriteria('Lhota'), limit: 20, type: 'hybrid', vector: null, user_collection_id: 'c1' })
    requests[0].answer(ranking(ranked, 20))
    const results = await first
    expect(results?.items.map(i => i.id)).toEqual(ids(20))
    expect(results?.rankedIds).toEqual(ranked) // the population, for Load more and visualizations (#528)
    expect(hasMorePassages(results!)).toBe(true)

    const more = search.loadMore()
    await flush()
    // Not a new ranking: the next ranked ids, with the search's criteria and collection.
    expect(requests[1].path).toMatch(/\/api\/search\/passages\/read$/)
    expect(requests[1].body).toEqual({ ids: ids(100, 20), criteria: sentCriteria('Lhota'), user_collection_id: 'c1' })
    expect(search.loadingMore.value).toBe(true)
    requests[1].answer(read(ids(100, 20).filter(id => id !== 'c30'))) // c30 is gone meanwhile: left out
    await more
    expect(search.results.value?.items).toHaveLength(119)
    expect(search.results.value?.readCount).toBe(120)

    const last = search.loadMore()
    await flush()
    expect(requests[2].body).toMatchObject({ ids: ids(5, 120) })
    requests[2].answer(read(ids(5, 120)))
    await last
    const current = search.results.value!
    expect(current.items.map(i => i.id)).toEqual(ranked.filter(id => id !== 'c30'))
    expect([current.id, current.rankedIds, hasMorePassages(current), search.loadingMore.value]).toEqual([results?.id, ranked, false, false])

    await search.loadMore() // nothing left to read
    expect(requests).toHaveLength(3)
  })

  it('drops the late answers of an earlier search and of its Load more', async () => {
    serve()
    const search = usePassageSearch()
    const first = search.search(query('one'))
    await flush()
    requests[0].answer(ranking(['a', 'b'], 1))
    await first
    const more = search.loadMore()
    await flush()
    const second = search.search(query('two'))
    await flush()
    expect(search.results.value).toBeNull() // no earlier results while the new search runs

    requests[1].answer(read(['b']))
    await more
    expect([search.results.value, search.loading.value]).toEqual([null, true])
    requests[2].answer(ranking(['new']))
    const found = await second
    expect([found?.items.map(i => i.id), found?.rankedIds]).toEqual([['new'], ['new']]) // the new ranking replaces the old
    expect([search.loading.value, search.loadingMore.value]).toEqual([false, false])
  })

  it('loads up to a ranked id a Load more page at a time, sharing a running Load more (#1021)', async () => {
    serve()
    const search = usePassageSearch()
    const first = search.search(query('Lhota'))
    await flush()
    requests[0].answer(ranking(ids(250), 20))
    await first

    const clicked = search.loadMore() // the user's Load more runs when the citation is clicked
    const upTo = search.loadUpTo('c150')
    await flush()
    expect(requests).toHaveLength(2) // the same page is not read twice
    expect(requests[1].body).toMatchObject({ ids: ids(100, 20) })
    requests[1].answer(read(ids(100, 20)))
    await clicked
    await flush()
    expect(requests[2].body).toMatchObject({ ids: ids(100, 120) })
    requests[2].answer(read(ids(100, 120)))
    expect(await upTo).toBe(true)
    expect(search.results.value?.readCount).toBe(220) // not the rest of the ranking

    expect(await search.loadUpTo('c5')).toBe(true) // loaded already: nothing read
    expect(await search.loadUpTo('unranked')).toBe(false)
    expect(requests).toHaveLength(3)
  })

  it('stops loading up to an id when a load fails or another search replaces it', async () => {
    muteConsole('error')
    serve()
    const search = usePassageSearch()
    const first = search.search(query('one'))
    await flush()
    requests[0].answer(ranking(ids(300), 20))
    await first

    const failing = search.loadUpTo('c250')
    await flush()
    requests[1].answer({ detail: 'Collection not found' }, 404)
    expect(await failing).toBe(false)
    expect(requests).toHaveLength(2)
    expect(search.loadMoreError.value).toBe('Collection not found')

    const replaced = search.loadUpTo('c250')
    await flush()
    const second = search.search(query('two'))
    requests[2].answer(read(ids(100, 20)))
    expect(await replaced).toBe(false)
    await flush()
    expect(requests.map(r => r.path.endsWith('/read'))).toEqual([false, true, true, false]) // nothing more read for the old search
    requests[3].answer(ranking(['new']))
    await second

    // No longer wanted (a later citation): the page being read ends, no next one is read.
    let wanted = true
    const third = search.search(query('three'))
    await flush()
    requests[4].answer(ranking(ids(300), 20))
    await third
    const stopped = search.loadUpTo('c250', () => wanted)
    await flush()
    wanted = false
    requests[5].answer(read(ids(100, 20)))
    expect(await stopped).toBe(false)
    await flush()
    expect(requests).toHaveLength(6)
    expect(search.results.value?.readCount).toBe(120)
  })

  it('reports a refused search with the server reason and keeps loaded passages when Load more fails', async () => {
    const logged = muteConsole('error')
    serve()
    const search = usePassageSearch()
    const refused = search.search(query('one'))
    await flush()
    requests[0].answer({ detail: 'Passages cannot be filtered by complexity: this corpus database is not recorded.' }, 422)
    expect(await refused).toBeNull()
    expect(search.error.value).toBe('Passages cannot be filtered by complexity: this corpus database is not recorded.')

    const ok = search.search(query('two', 'c1'))
    await flush()
    expect(search.error.value).toBeNull()
    requests[1].answer(ranking(['a', 'b'], 1))
    await ok
    const more = search.loadMore()
    await flush()
    requests[2].answer({ detail: 'Collection not found' }, 404) // e.g. unshared since the search
    await more
    expect(search.results.value?.items.map(i => i.id)).toEqual(['a'])
    expect(search.results.value?.readCount).toBe(1) // Load more can try again
    expect(search.loadMoreError.value).toBe('Collection not found')
    expect(logged).toHaveBeenCalled()
  })
})

describe('passage coverage', () => {
  const results = (items: number, coverage: Partial<Pick<PassageResults, 'bounded' | 'totalCount'>> = {}): PassageResults => ({
    id: 1,
    query: { criteria: criteria({ textQuery: 'q' }), vector: null, userCollectionId: null },
    rankedIds: ids(coverage.totalCount ?? items),
    items: Array.from({ length: items }, (_, i) => hit(String(i))),
    readCount: items,
    retrievalLimit: 1000,
    bounded: false,
    totalCount: items,
    timeSpent: 0,
    ...coverage
  })

  it('says whether the passages are all matches or the best up to the limit, and how many are shown', () => {
    expect(passageCoverage(results(1))).toBe('All 1 matching passage.')
    expect(passageCoverage(results(37))).toBe('All 37 matching passages.')
    expect(passageCoverage(results(20, { totalCount: 37 }))).toBe('37 matching passages (20 shown).')
    expect(passageCoverage(results(20, { bounded: true, totalCount: null }))).toBe(
      'The best 1,000 passages by relevance (20 shown); more may match. Refine the query or filters to reach others.')
  })
})
