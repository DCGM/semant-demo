import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { effectScope } from 'vue'

import { normalizeCriteria } from 'src/features/explore/criteria'
import { chartFilters, chartsAvailability, useExploreCharts } from 'src/features/explore/useExploreCharts'
import ExploreVisualizations from 'src/features/explore/ExploreVisualizations.vue'
import LibraryHeatmap from 'src/features/analytics/LibraryHeatmap.vue'
import { DefaultApi, type CorpusDistributions } from 'src/generated/api'
import { loadEmbed } from 'src/shared/visualization/loadEmbed'
import { muteConsole } from './console'
import { until } from './until'

// Explore Visualizations, first slice (#618): charts of every document the applied filters match,
// for Documents without a text query, of the corpus or of a collection's documents (#768);
// explicit states for what cannot be charted.

vi.mock('src/shared/visualization/loadEmbed', () => ({ loadEmbed: vi.fn() }))

const requests: { path: string, body: Record<string, unknown>, signal?: AbortSignal | null, answer: (body: unknown, status?: number) => void }[] = []
const originalFetch = globalThis.fetch
// The composables call the generated client's method at once, before anything is awaited, but
// the request reaches `fetch` only a few ticks later: counting the calls catches a duplicate the
// moment it is started (#917 review).
let started: () => number = () => 0
/**
 * Waits until `count` requests were sent (#833, #917) and checks that exactly that many were
 * started: a duplicate started meanwhile, also one after an earlier check that nothing was
 * started, fails here.
 */
async function sent (count: number) {
  await until(() => requests.length >= count)
  expect(requests).toHaveLength(count)
  expect(started()).toBe(count)
}

beforeEach(() => {
  const methods = [
    vi.spyOn(DefaultApi.prototype, 'corpusDistributionsApiAnalyticsCorpusDistributionsPost'),
    vi.spyOn(DefaultApi.prototype, 'corpusLibraryYearsApiAnalyticsCorpusLibraryYearsPost')
  ]
  started = () => methods.reduce((sum, method) => sum + method.mock.calls.length, 0)
  vi.mocked(loadEmbed).mockResolvedValue(async (element) => {
    (element as HTMLElement).innerHTML = '<svg></svg>'
    const view = { addSignalListener: () => view }
    return { finalize: vi.fn(), view } as never
  })
  globalThis.fetch = vi.fn((url: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((resolve, reject) => {
    init?.signal?.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' })))
    requests.push({
      path: new URL(String(url), 'http://test').pathname,
      body: JSON.parse(String(init?.body)),
      signal: init?.signal,
      answer: (body, status = 200) => resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
    })
  })) as typeof fetch
})

afterEach(() => {
  globalThis.fetch = originalFetch
  requests.length = 0
  vi.restoreAllMocks()
})

const NO_DOCUMENT_FILTERS = { year_min: null, year_max: null, title_contains: [], libraries: [], languages: [] }

const distributionsBody = (total: number, changes: Record<string, unknown> = {}) => ({
  scope: 'searchable_corpus',
  unit: 'documents',
  filters: NO_DOCUMENT_FILTERS,
  chunk_filters: { languages: [], classifications: {} },
  total_documents: total,
  computed_at: '2026-11-08T12:00:00Z',
  data_source: 'live_aggregation',
  publication_year: { available: true, years: [{ year: 1905, count: total }], unknown_count: 0 },
  libraries: { available: true, values: [{ value: 'mzk', count: total }], other_count: 0, unknown_count: 0 },
  languages: { available: true, values: [{ value: 'ces', count: total }], other_count: 0, unknown_count: 0 },
  ...changes
})

const filtered = (textQuery: string | null = null) => normalizeCriteria({
  textQuery,
  documentFilters: { yearMin: 1900, libraries: ['mzk'] },
  chunkFilters: { languages: ['ces'], classifications: { complexity: ['easy'] } }
})

describe('chartsAvailability', () => {
  it('charts Documents without a text query, and names why other criteria are not charted', () => {
    // With or without a collection scope (#768: then its documents are counted).
    expect(chartsAvailability(filtered(), 'documents')).toBe('documents')
    expect(chartsAvailability(normalizeCriteria({}), 'documents')).toBe('documents')
    // A text query: only its ranked results are charted (#620), not the filtered corpus; a
    // collection's search too.
    expect(chartsAvailability(filtered('Brno'), 'documents')).toBe('ranked')
    expect(chartsAvailability(filtered('Brno'), 'passages')).toBe('ranked')
    // Filter-only passages are not retrievable; document counts are not shown in their place.
    expect(chartsAvailability(filtered(), 'passages')).toBe('passages')
  })

  it('send the document filters and the chunk filters of the criteria, without the text query', () => {
    expect(chartFilters(filtered('Brno'))).toEqual({
      filters: { yearMin: 1900, yearMax: null, titleContains: [], libraries: ['mzk'], languages: [] },
      chunkFilters: { languages: ['ces'], classifications: { complexity: ['easy'] }, entities: [] }
    })
  })
})

describe('useExploreCharts', () => {
  it('counts the documents of the filters per dimension, and not again for the same filters', async () => {
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(filtered(), null)
    await sent(1)
    expect(requests.map(r => r.path)).toEqual(['/api/analytics/corpus/distributions'])
    expect(requests[0].body).toEqual({
      filters: { year_min: 1900, year_max: null, title_contains: [], libraries: ['mzk'], languages: [] },
      chunk_filters: { languages: ['ces'], classifications: { complexity: ['easy'] }, entities: [] }
    })
    // Shown again (a view switch) while counting and once counted: no new request.
    charts.show(filtered(), null)
    requests[0].answer(distributionsBody(7))
    await until(() => charts.distributions.value)
    charts.show(filtered(), null)
    expect(started()).toBe(1)
    expect(charts.distributions.value?.totalDocuments).toBe(7)

    // An explicit Search counts again.
    charts.show(filtered(), null, { force: true })
    await sent(2)
    scope.stop()
  })

  it('sends no chunk filters when none are set', async () => {
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(normalizeCriteria({ documentFilters: { languages: ['ces'] } }), null)
    await sent(1)
    expect(requests[0].body).toEqual({ filters: { ...NO_DOCUMENT_FILTERS, languages: ['ces'] } })
    scope.stop()
  })

  it('drops the late answer of earlier filters and counts again after a failure', async () => {
    muteConsole('error')
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(filtered(), null)
    await sent(1)
    charts.show(normalizeCriteria({}), null)
    await sent(2)
    expect(requests[0].signal?.aborted).toBe(true)
    requests[1].answer(distributionsBody(10))
    requests[0].answer(distributionsBody(7))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(10)

    charts.show(filtered(), null)
    await sent(3)
    requests[2].answer({ detail: 'Weaviate unavailable' }, 503)
    await until(() => charts.error.value)
    expect([charts.error.value !== null, charts.distributions.value]).toEqual([true, null])
    charts.show(filtered(), null) // the same filters, but the last count failed
    await sent(4)
    scope.stop()
  })
})

describe('useExploreCharts with a collection (#768)', () => {
  const collectionBody = (total: number, id = 'c1') => distributionsBody(total, { scope: 'user_collection', user_collection_id: id })

  it('sends the collection, and counts again for another collection or none, aborting the count in flight', async () => {
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(filtered(), 'c1')
    await sent(1)
    expect(requests[0].body).toMatchObject({ user_collection_id: 'c1' })
    requests[0].answer(collectionBody(3))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(3)
    charts.show(filtered(), 'c1')
    expect(started()).toBe(1)

    // The same filters in another collection.
    charts.show(filtered(), 'c2')
    await sent(2)
    expect(requests[1].body).toMatchObject({ user_collection_id: 'c2' })
    // Signed out meanwhile: the collection is gone, the corpus is counted; c2's late answer is dropped.
    charts.show(filtered(), null)
    await sent(3)
    expect(requests[1].signal?.aborted).toBe(true)
    expect(requests[2].body).not.toHaveProperty('user_collection_id')
    requests[2].answer(distributionsBody(40))
    requests[1].answer(collectionBody(5, 'c2'))
    await until(() => charts.distributions.value)
    expect([charts.distributions.value?.scope, charts.distributions.value?.totalDocuments]).toEqual(['searchable_corpus', 40])
    scope.stop()
  })

  it('counts a collection again after documents were added to it, and Retry keeps the collection', async () => {
    muteConsole('error')
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(normalizeCriteria({}), 'c1')
    await sent(1)
    requests[0].answer(collectionBody(3))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(3)

    charts.markStale('c2') // another collection: these counts are still current
    charts.show(normalizeCriteria({}), 'c1')
    expect(started()).toBe(1)
    charts.markStale('c1')
    charts.show(normalizeCriteria({}), 'c1')
    await sent(2)

    requests[1].answer({ detail: 'Weaviate unavailable' }, 503)
    await until(() => charts.error.value)
    expect(charts.error.value).not.toBeNull()
    void charts.retry()
    await sent(3)
    expect(requests[2].body).toMatchObject({ user_collection_id: 'c1' })
    scope.stop()
  })

  it('drops the counts of another population as soon as it is requested, but keeps them for other filters', async () => {
    // Review of #769: switching collection, or to the corpus (signed out) and back, never leaves
    // the previous population's counts in place while the new ones are counted.
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(normalizeCriteria({}), 'c1')
    await sent(1)
    requests[0].answer(collectionBody(3))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(3)

    charts.show(filtered(), 'c1') // other filters, same collection: the shown counts stay meanwhile
    await sent(2)
    expect([charts.loading.value, charts.distributions.value?.userCollectionId]).toEqual([true, 'c1'])
    requests[1].answer(collectionBody(2))
    await until(() => !charts.loading.value)
    expect(charts.distributions.value?.totalDocuments).toBe(2)

    charts.show(filtered(), 'c2')
    expect([charts.loading.value, charts.distributions.value]).toEqual([true, null])
    await sent(3)
    requests[2].answer(collectionBody(4, 'c2'))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.userCollectionId).toBe('c2')

    charts.show(filtered(), null)
    expect(charts.distributions.value).toBeNull()
    await sent(4)
    requests[3].answer(distributionsBody(40))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(40)
    charts.show(filtered(), 'c2')
    expect(charts.distributions.value).toBeNull()
    scope.stop()
  })

  it('never keeps a collection\'s unfiltered counts as the corpus', async () => {
    const scope = effectScope()
    const charts = scope.run(() => useExploreCharts())!
    charts.show(normalizeCriteria({}), 'c1')
    await sent(1)
    requests[0].answer(collectionBody(3))
    await until(() => charts.distributions.value)
    expect(charts.distributions.value?.totalDocuments).toBe(3)
    expect(charts.corpus.value).toBeNull()
    charts.show(normalizeCriteria({}), null)
    await sent(2)
    requests[1].answer(distributionsBody(40))
    await until(() => charts.corpus.value)
    expect(charts.corpus.value?.totalDocuments).toBe(40)
    scope.stop()
  })
})

describe('ExploreVisualizations', () => {
  const distributions = (total: number, changes: Partial<CorpusDistributions> = {}): CorpusDistributions => ({
    scope: 'searchable_corpus',
    unit: 'documents',
    filters: { yearMin: 1900, titleContains: [], libraries: [], languages: [] },
    chunkFilters: { languages: [], classifications: {} },
    totalDocuments: total,
    computedAt: new Date('2026-11-08T12:00:00Z'),
    dataSource: 'live_aggregation',
    publicationYear: { available: true, years: [{ year: 1905, count: total }], unknownCount: 0 },
    libraries: { available: true, values: [{ value: 'mzk', count: total }], otherCount: 0, unknownCount: 0 },
    languages: { available: true, values: [{ value: 'ces', count: total }], otherCount: 0, unknownCount: 0 },
    ...changes
  })
  const view = (props: Record<string, unknown>) => mount(ExploreVisualizations, {
    props: { availability: 'documents', distributions: null, loading: false, slow: false, error: null, invalid: false, ...props },
    global: { plugins: [[Quasar, {}]] }
  })
  const testIds = (wrapper: ReturnType<typeof view>) =>
    wrapper.findAll('[data-testid]').map(e => e.attributes('data-testid')).filter(id => id?.startsWith('charts-'))

  it('shows the number of matching documents and their charts, counted per dimension for passage filters', async () => {
    const wrapper = view({ distributions: distributions(1234, { chunkFilters: { languages: ['ces'], classifications: {} } }) })
    await flushPromises()
    expect(wrapper.get('[data-testid="charts-total"]').text()).toBe('1,234')
    const scope = wrapper.get('[data-testid="charts-scope"]').text()
    expect(scope).toContain('documents match the applied filters')
    expect(scope).toContain('distinct documents')
    expect(scope).toContain('different filters may be met by different passages')
    expect(wrapper.find('[data-testid="corpus-years"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="corpus-libraries"]').exists()).toBe(true)
  })

  it('says when the counts are of the whole corpus, and leaves out the per-dimension note without passage filters', async () => {
    const wrapper = view({ distributions: distributions(10, { filters: { titleContains: [], libraries: [], languages: [] } }) })
    await flushPromises()
    const scope = wrapper.get('[data-testid="charts-scope"]').text()
    expect(scope).toContain('the whole searchable corpus')
    expect(scope).not.toContain('passages')
  })

  it('tells an empty population apart from the loading and failed states', async () => {
    expect(testIds(view({ distributions: distributions(0) }))).toContain('charts-empty')
    expect(testIds(view({ loading: true }))).toEqual(['charts-loading'])
    const failed = view({ error: 'The corpus overview could not be loaded.' })
    expect(failed.get('[data-testid="charts-error"]').text()).toContain('could not be counted')
    await failed.get('[data-testid="charts-retry"]').trigger('click')
    expect(failed.emitted('retry')).toHaveLength(1)
    // A refused filter cannot succeed by trying again.
    expect(view({ error: 'invalid', invalid: true }).find('[data-testid="charts-retry"]').exists()).toBe(false)
  })

  it('charts nothing for filter-only passages, and says why', async () => {
    const wrapper = view({ availability: 'passages', distributions: distributions(10) })
    expect(testIds(wrapper)).toEqual(['charts-passages', 'charts-show-documents'])
    expect(wrapper.find('[data-testid="corpus-years"]').exists()).toBe(false)
    const passages = view({ availability: 'passages' })
    await passages.get('[data-testid="charts-show-documents"]').trigger('click')
    expect(passages.emitted('showDocuments')).toHaveLength(1)
  })

  // #768: what the counts describe comes from their answer, never from the requested scope.
  const ofCollection = (total: number, changes: Partial<CorpusDistributions> = {}) =>
    distributions(total, { scope: 'user_collection', userCollectionId: 'c1', ...changes })
  const label = (id: string) => (id === 'c1' ? 'Kroniky a dopisy' : `Collection ${id}`)
  const unfiltered = { titleContains: [], libraries: [], languages: [] }

  it('names the collection and its documents as the unit of every chart', async () => {
    const wrapper = view({ distributions: ofCollection(6, { filters: unfiltered }), collectionLabel: label, userCollectionId: 'c1' })
    await flushPromises()
    const scope = wrapper.get('[data-testid="charts-scope"]').text()
    expect(scope).toMatch(/^6\s+documents of collection\s+Kroniky a dopisy\./)
    expect(scope).toContain('also those without a passage in it')
    expect(scope).not.toContain('searchable corpus')
    for (const card of ['corpus-years', 'corpus-libraries', 'corpus-languages']) {
      expect(wrapper.get(`[data-testid="${card}"]`).text()).toContain('of 6 collection documents')
    }
  })

  it('says that passage filters consider every passage of a collection document', async () => {
    const wrapper = view({
      distributions: ofCollection(1, { filters: unfiltered, chunkFilters: { languages: ['ces'], classifications: {} } }),
      collectionLabel: label,
      userCollectionId: 'c1'
    })
    await flushPromises()
    const scope = wrapper.get('[data-testid="charts-scope"]').text()
    expect(scope).toMatch(/^1\s+document of collection\s+Kroniky a dopisy\s+matches the applied filters\./)
    expect(scope).toContain('All passages of each document count, not only those in the collection.')
  })

  it('shows no counts of another population while the charted one is counted, not even dimmed', async () => {
    // Review of #769: the corpus while a collection is counted, another collection, a collection
    // after signing out; only the loading state, never the previous population's numbers.
    const cases = [
      { distributions: distributions(10, { filters: unfiltered }), userCollectionId: 'c1' },
      { distributions: ofCollection(6), userCollectionId: 'c2' },
      { distributions: ofCollection(6), userCollectionId: null }
    ]
    for (const props of cases) {
      const wrapper = view({ ...props, loading: true, collectionLabel: label })
      await flushPromises()
      expect(testIds(wrapper)).toEqual(['charts-loading'])
      expect(wrapper.find('[data-testid="corpus-years"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="heatmap"]').exists()).toBe(false)
    }
    // Other filters of the same collection: the shown counts stay, dimmed, until answered.
    const refiltered = view({ distributions: ofCollection(6), userCollectionId: 'c1', loading: true, collectionLabel: label })
    await flushPromises()
    expect(refiltered.get('[data-testid="charts-collection-name"]').text()).toBe('Kroniky a dopisy')
    expect(refiltered.find('[data-testid="corpus-years"]').exists()).toBe(true)
  })

  it('shows no counts while the page checks a handed-over collection, not even its own', async () => {
    // Review of #796: the counts of earlier filters of the same collection are not shown under
    // the handed-over filters, which are not counted until the check ends; nor a ranking's.
    const ranked = { searching: false, searchError: null, counts: { total: 2 }, slow: false, error: null, invalid: false, vectorName: null }
    const cases = [
      { distributions: ofCollection(6), userCollectionId: 'c1' },
      { availability: 'ranked', ranked, userCollectionId: 'c1' },
      { error: 'failed', userCollectionId: 'c1' }
    ]
    for (const props of cases) {
      const wrapper = view({ ...props, checking: true, collectionLabel: label })
      await flushPromises()
      expect(testIds(wrapper)).toEqual(['charts-loading'])
      expect(wrapper.text()).toContain('Checking the collection…')
      expect(wrapper.find('[data-testid="corpus-years"]').exists()).toBe(false)
    }
  })

  it('tells an empty collection apart from a collection without matching documents', async () => {
    const empty = view({ distributions: ofCollection(0, { filters: unfiltered }), collectionLabel: label, userCollectionId: 'c1' })
    expect(empty.get('[data-testid="charts-empty"]').text()).toContain('This collection has no documents.')
    const none = view({ distributions: ofCollection(0), collectionLabel: label, userCollectionId: 'c1' })
    expect(none.get('[data-testid="charts-empty"]').text()).toContain('No documents of this collection match these filters.')
    expect(view({ distributions: distributions(0) }).get('[data-testid="charts-empty"]').text())
      .toContain('No documents match these filters.')
  })

  it('counts the heatmap of the same collection', async () => {
    const wrapper = view({ distributions: ofCollection(6, { filters: unfiltered }), collectionLabel: label, userCollectionId: 'c1' })
    await flushPromises()
    await wrapper.get('[data-testid="heatmap-show"]').trigger('click')
    const heatmap = () => requests.filter(r => r.path === '/api/analytics/corpus/library-years')
    await until(() => heatmap().length)
    expect(heatmap()).toHaveLength(1)
    expect(started()).toBe(1)
    expect(heatmap()[0].body).toMatchObject({ user_collection_id: 'c1' })
  })
})

describe('LibraryHeatmap with a collection (#768)', () => {
  const heatmapBody = (id: string | null, library: string) => ({
    scope: id ? 'user_collection' : 'searchable_corpus',
    ...(id ? { user_collection_id: id } : {}),
    unit: 'documents',
    filters: NO_DOCUMENT_FILTERS,
    total_documents: 2,
    computed_at: '2026-11-18T12:00:00Z',
    available: true,
    rows: [{ library, kind: 'value', total_documents: 2, years: [{ year: 1905, count: 2 }], unknown_year_count: 0 }]
  })
  const mountHeatmap = (userCollectionId: string | null) => mount(LibraryHeatmap, {
    props: { filters: {}, userCollectionId, view: { window: { start: 1900, end: 1909 }, width: 1 } },
    global: { plugins: [[Quasar, {}]] }
  })

  it('drops the rows of another collection while its own are counted, and keeps them dimmed for other filters', async () => {
    const wrapper = mountHeatmap('c1')
    const note = () => wrapper.find('[data-testid="heatmap-note"]').exists()
    await sent(1)
    requests[0].answer(heatmapBody('c1', 'mzk'))
    await until(note)
    expect(note()).toBe(true)

    await wrapper.setProps({ filters: { yearMin: 1900 } }) // same collection: still shown, dimmed
    await sent(2)
    expect(wrapper.find('.library-heatmap--stale [data-testid="heatmap-note"]').exists()).toBe(true)
    requests[1].answer(heatmapBody('c1', 'mzk'))
    await until(() => !wrapper.find('.library-heatmap--stale').exists())
    expect(wrapper.find('.library-heatmap--stale').exists()).toBe(false)

    for (const [index, id] of [[2, 'c2'], [3, null]] as const) {
      await wrapper.setProps({ userCollectionId: id })
      await sent(index + 1)
      expect(requests[index].signal?.aborted).toBe(false)
      // Pending: no row, note or table of the previous scope.
      expect(wrapper.find('[data-testid="heatmap-note"]').exists()).toBe(false)
      expect(wrapper.text()).toContain('Counting the documents per library and period…')
      expect(wrapper.text()).not.toContain('Show data table')
      requests[index].answer(heatmapBody(id, 'nkp'))
      await until(note)
      expect(note()).toBe(true)
    }
  })
})
