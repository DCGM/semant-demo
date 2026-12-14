import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Dialog, Notify, QLayout, QPageContainer, Quasar } from 'quasar'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { Cardinality, ComparisonPart, RetrievalMode, SavedSelectionKind, SpanType, type Attribute, type SavedSelection } from 'src/generated/api'

import CollectionAnnotationsPage from 'src/features/annotations/concordance/CollectionAnnotationsPage.vue'
import { defaultFilters, onlyChange, useConcordanceStore } from 'src/features/annotations/concordance/concordanceStore'
import { concordanceChips } from 'src/features/annotations/concordance/filterChips'
import { liveQueryOf } from 'src/features/annotations/concordance/savedFilters'
import { useAnnotationSelectionStore } from 'src/features/annotations/annotationSelectionStore'
import {
  QUERY, SELECTION, comparisonTable, defaultOther, isMultiValued, partCount, partLabel, sameSubsetReason, savedSpec, subsetChoices, subsetFilters,
  type SubsetContext
} from 'src/features/annotations/statistics/compare'

// Subset comparison (#821): which subsets can be compared and how, the table of one dimension, the
// list restricted to a fixed set of annotations (*Only*), and the page: opening a comparison, reading
// it, and listing exactly one part of it.

const saved = (id: string, name: string, q: Record<string, unknown> = {}): SavedSelection => ({
  id, name, kind: SavedSelectionKind.live, query: { filters: q }, createdAt: new Date(), updatedAt: new Date()
} as unknown as SavedSelection)

function context (over: Partial<SubsetContext> = {}): SubsetContext {
  return { filters: { ...defaultFilters(), text: 'Karel' }, selectedIds: ['x1', 'x2'], saved: [saved('s1', '1920s', { tagIds: ['t1'] })], ...over }
}

describe('subsets of a comparison', () => {
  it('are the current filters, the selection and the saved live filters; ranked or empty ones are not offered', () => {
    expect(subsetChoices(context()).map(c => [c.value, c.disabled])).toEqual([[QUERY, null], [SELECTION, null], ['saved:s1', null]])
    const ranked = context({ filters: { ...defaultFilters(), similarity: 'x', mode: RetrievalMode.hybrid }, selectedIds: [] })
    expect(subsetChoices(ranked).map(c => !!c.disabled)).toEqual([true, true, false])
    expect(subsetFilters(QUERY, ranked)).toBeNull()
    expect(subsetChoices(context({ saved: [saved('s2', 'Ranked', { rankingQuery: 'meaning' })] }))[2]!.disabled).toBeTruthy()
  })

  it('are sent as annotation queries: the selection as its ids with every status', () => {
    const ctx = context()
    expect(subsetFilters(QUERY, ctx)).toMatchObject({ q: 'Karel' })
    expect(subsetFilters(SELECTION, ctx)).toEqual({ types: Object.values(SpanType), annotationIds: ['x1', 'x2'] })
    expect(subsetFilters(savedSpec('s1'), ctx)).toMatchObject({ tagIds: ['t1'], q: null })
    expect(subsetFilters(savedSpec('gone'), ctx)).toBeNull()
    expect(defaultOther(QUERY, ctx)).toBe(SELECTION)
    expect(defaultOther(QUERY, context({ selectedIds: [] }))).toBe('saved:s1')
    expect(defaultOther(QUERY, context({ selectedIds: [], saved: [] }))).toBeNull()
  })

  it('have nothing to compare when they are the same subset or have the same filters', () => {
    const ctx = context({ filters: { ...defaultFilters(), tagIds: ['t1'] } })
    expect(sameSubsetReason(SELECTION, SELECTION, ctx)).toContain('the same subset')
    expect(sameSubsetReason(QUERY, savedSpec('s1'), ctx)).toContain('"Current filters" has the same filters as "1920s"')
    expect(sameSubsetReason(QUERY, SELECTION, ctx)).toBeNull()
  })
})

describe('the table of a compared dimension', () => {
  const facet = {
    facet: 'year',
    total: { a: 10, b: 4, both: 2 },
    values: [{ value: '1930', counts: { a: 2, b: 4, both: 2 } }, { value: '1920', counts: { a: 6, b: 0, both: 0 } }],
    missing: { a: 2, b: 0, both: 0 }
  }

  it('orders years in time, ends with Missing and has each subset its own denominator', () => {
    const table = comparisonTable(facet, { tags: [], documents: [] }, [])
    expect(table.lines.map(l => l.label)).toEqual(['1920', '1930', 'Unknown year'])
    expect(table.largestShare).toBe(1) // all of B is from 1930
    const y1930 = table.lines[1]!.counts
    expect([ComparisonPart.a, ComparisonPart.b, ComparisonPart.aOnly, ComparisonPart.both, ComparisonPart.bOnly]
      .map(p => partCount(y1930, p))).toEqual([2, 4, 0, 2, 2])
  })

  it('names a listed part and its value', () => {
    const table = comparisonTable(facet, { tags: [], documents: [] }, [])
    const names = { a: 'Current filters', b: '1920s' }
    expect(partLabel(ComparisonPart.aOnly, table.lines[0]!, 'Year', names)).toBe('In "Current filters", not "1920s" · Year: 1920')
    expect(partLabel(ComparisonPart.b, null, 'Year', names)).toBe('In "1920s"')
    const attribute = { id: 'r', name: 'Role', cardinality: Cardinality.multi } as Attribute
    expect(isMultiValued('attribute:r', [attribute])).toBe(true)
  })
})

describe('the list restricted to fixed annotations', () => {
  it('is a removable filter chip that restores the filters before it, never saved in a live filter', () => {
    const before = { ...defaultFilters(), text: 'x' }
    const f = { ...before, ...onlyChange(['a1', 'a2'], 'Selected', before) }
    expect(f.text).toBe('')
    expect(f.types).toEqual(Object.values(SpanType))
    const [chip] = concordanceChips(f, [], [], [])
    expect(chip).toMatchObject({ key: 'only', label: 'Selected (2)', remove: { ...before, only: null } })
    // Restricted again: the first filters are the ones kept.
    const again = { ...f, ...onlyChange(['a1'], 'In both', f) }
    expect(again.only!.previous).toEqual(before)
    expect(liveQueryOf(f, []).filters?.annotationIds).toBeUndefined()
  })
})

describe('the comparison in the statistics view', () => {
  const originalFetch = globalThis.fetch
  let requests: { path: string, method: string, body: Record<string, unknown> | undefined }[]
  const fullComparison = {
    total: { a: 4, b: 2, both: 1 },
    facets: [{
      facet: 'tag',
      total: { a: 4, b: 2, both: 1 },
      values: [{ value: 't1', counts: { a: 3, b: 1, both: 1 } }, { value: 't2', counts: { a: 1, b: 1, both: 0 } }],
      missing: { a: 0, b: 0, both: 0 }
    }]
  }
  let comparison: unknown
  let savedList: unknown[]

  beforeEach(() => {
    setActivePinia(createPinia())
    comparison = fullComparison
    savedList = []
    requests = []
    globalThis.fetch = vi.fn(async (input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const path = new URL(String(input)).pathname
      const method = init?.method ?? 'GET'
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
      requests.push({ path, method, body })
      const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } })
      if (path.endsWith('/saved-selections') && method === 'POST') {
        return json({ id: 'new', name: body?.name, kind: 'live', query: body?.query, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }, 201)
      }
      if (path.endsWith('/saved-selections')) return json(savedList)
      if (path.endsWith('/annotations/compare')) return json(comparison)
      if (path.endsWith('/annotations/compare/ids')) {
        if (body?.part === 'a') return json({ detail: '6000 annotations; at most 5000 can be selected at once. Narrow the subsets.' }, 400)
        return json({ ids: ['a7'], versions: { a7: 1 } })
      }
      if (path.endsWith('/annotations/facets')) return json({ population: 'filtered', self_exclusion: true, facets: [] })
      if (path.endsWith('/annotations/ids')) return json({ ids: [], versions: {} })
      if (path.endsWith('/annotations/documents')) return json([])
      if (path.endsWith('/annotations/query')) return json({ rows: [], total: 1, offset: 0, limit: 50 })
      if (path.endsWith('/annotations')) return json({ rows: [], total: 0, offset: 0, limit: 50 })
      return json([])
    }) as typeof fetch
  })
  afterEach(() => {
    globalThis.fetch = originalFetch
    document.body.innerHTML = ''
  })

  async function mountPage (query = '') {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ name: 'collectionAnnotations', path: '/collections/:collectionId/annotations', component: CollectionAnnotationsPage }]
    })
    await router.push(`/collections/c1/annotations${query}`)
    await router.isReady()
    const InLayout = defineComponent({ render: () => h(QLayout, () => [h(QPageContainer, () => h(RouterView))]) })
    const wrapper = mount(InLayout, {
      global: { plugins: [router, [Quasar, { plugins: { Dialog, Notify } }], [VueQueryPlugin, { queryClient: new QueryClient() }]] as never },
      attachTo: document.body
    })
    await flushPromises()
    return { wrapper, router }
  }

  const compareReads = () => requests.filter(r => r.path.endsWith('/annotations/compare'))

  it('compares the current filters with the selection and lists exactly one part of a value', async () => {
    const store = useConcordanceStore()
    const { wrapper, router } = await mountPage('?view=statistics')
    await store.setFilters({ text: 'Karel' })
    useAnnotationSelectionStore().add([['a1', 1], ['a7', 1]])
    await flushPromises()
    expect(compareReads()).toHaveLength(0) // nothing until asked

    await wrapper.get('[data-testid="statistics-compare-open"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: 'query', b: 'selection' })
    expect(compareReads()).toHaveLength(1)
    expect(compareReads()[0]!.body).toMatchObject({
      a: { q: 'Karel' }, b: { types: Object.values(SpanType), annotation_ids: ['a1', 'a7'] }, facets: ['tag']
    })
    expect(wrapper.find('[data-testid="annotation-statistics"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="compare-part-both"]').text()).toContain('1')
    expect(wrapper.get('[data-testid="compare-cell-t1-a_only"]').text()).toBe('2')
    expect(wrapper.get('[data-testid="compare-denominators"]').text()).toContain('A 4, B 2')

    await wrapper.get('[data-testid="compare-cell-t1-both"] button').trigger('click')
    await flushPromises()
    const asked = requests.filter(r => r.path.endsWith('/annotations/compare/ids'))
    expect(asked.at(-1)!.body).toMatchObject({ part: 'both', facet: 'tag', value: 't1' })
    expect(router.currentRoute.value.query).toEqual({})
    expect(store.filters.only).toMatchObject({ ids: ['a7'], label: 'In both "Current filters" and "Selected annotations" · Tag: Unknown tag', live: false })
    expect(store.filters.text).toBe('')
    const listed = requests.filter(r => r.path.endsWith('/annotations/query'))
    expect(listed.at(-1)!.body).toMatchObject({ annotation_ids: ['a7'], types: Object.values(SpanType), limit: 50 })
    expect([...useAnnotationSelectionStore().ids]).toEqual(['a1', 'a7']) // the selection is left as it is

    // The way back: the comparison as it was, the user's query intact.
    await wrapper.get('[data-testid="only-bar-back"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: 'query', b: 'selection' })
    expect(store.filters).toMatchObject({ only: null, text: 'Karel' })
    expect(compareReads().at(-1)!.body).toMatchObject({ a: { q: 'Karel' } })
    expect(wrapper.get('[data-testid="compare-status-note"]').text())
      .toContain('A confirmed, proposals; B confirmed, proposals, rejected')

    // The selection as compared: changing it is said, and compared again only when asked.
    useAnnotationSelectionStore().add([['a9', 1]])
    await flushPromises()
    expect(compareReads().at(-1)!.body).toMatchObject({ b: { annotation_ids: ['a1', 'a7'] } })
    expect(wrapper.get('[data-testid="compare-selection-changed"]').text()).toContain('2 annotations then, 3 now')
    // Swapping keeps the compared selection and its notice.
    await wrapper.get('[data-testid="compare-swap"]').trigger('click')
    await flushPromises()
    expect(compareReads().at(-1)!.body).toMatchObject({ a: { annotation_ids: ['a1', 'a7'] } })
    expect(wrapper.find('[data-testid="compare-selection-changed"]').exists()).toBe(true)
    await wrapper.get('[data-testid="compare-selection-refresh"]').trigger('click')
    await flushPromises()
    expect(compareReads().at(-1)!.body).toMatchObject({ a: { annotation_ids: ['a1', 'a7', 'a9'] } })
    expect(wrapper.find('[data-testid="compare-selection-changed"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('lists exactly the selected annotations from the selection bar, read as a request body', async () => {
    const store = useConcordanceStore()
    const { wrapper } = await mountPage()
    await store.setFilters({ text: 'Karel' })
    useAnnotationSelectionStore().add([['a1', 1], ['a2', 1]])
    await flushPromises()
    await wrapper.get('[data-testid="show-only-selected"]').trigger('click')
    await flushPromises()
    expect(store.filters).toMatchObject({ only: { ids: ['a1', 'a2'], label: 'Selected', returnTo: null }, text: '' })
    expect(wrapper.find('[data-testid="only-bar-back"]').exists()).toBe(false)
    expect(requests.filter(r => r.path.endsWith('/annotations/query')).at(-1)!.body).toMatchObject({ annotation_ids: ['a1', 'a2'] })
    expect(wrapper.get('[data-testid="concordance-chip-only"]').text()).toContain('Selected (2)')
    useAnnotationSelectionStore().remove(['a2']) // it follows the selection
    await flushPromises()
    expect(store.filters.only).toMatchObject({ ids: ['a1'], live: true })
    expect(requests.filter(r => r.path.endsWith('/annotations/query')).at(-1)!.body).toMatchObject({ annotation_ids: ['a1'] })
    expect(wrapper.get('[data-testid="only-bar-note"]').text()).toContain('1 annotation, follows the selection')
    await wrapper.get('[data-testid="concordance-chip-only"] .q-chip__icon--remove').trigger('click')
    await flushPromises()
    expect(store.filters).toMatchObject({ only: null, text: 'Karel' }) // the filters before are back
    wrapper.unmount()
  })

  it('says why a part cannot be listed or a subset cannot be compared, and asks for B when there is none', async () => {
    const { wrapper, router } = await mountPage('?view=statistics&compare=tag&a=query&b=selection')
    const notify = vi.fn()
    ;(wrapper.vm as unknown as { $q: { notify: unknown } }).$q.notify = notify // the page's $q is the app's
    useAnnotationSelectionStore().add([['a1', 1]])
    await flushPromises()
    await wrapper.get('[data-testid="compare-part-a"] button').trigger('click')
    await flushPromises()
    // The refusal's message is read from the response body: a few more microtasks.
    for (let i = 0; i < 10 && !notify.mock.calls.length; i++) await flushPromises()
    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringContaining('at most 5000 can be selected') }))
    expect(router.currentRoute.value.query.view).toBe('statistics')

    useAnnotationSelectionStore().clearSelection()
    await flushPromises()
    expect(wrapper.get('[data-testid="compare-selection-changed"]').text()).toContain('1 annotation then, 0 now')
    await wrapper.get('[data-testid="compare-selection-refresh"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="compare-unavailable"]').text()).toContain('No annotations are selected')
    await router.push({ query: { view: 'statistics', compare: 'tag', a: 'query' } })
    await flushPromises()
    expect(wrapper.find('[data-testid="compare-choose"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('does not compare a subset with itself and lets either subset be cleared', async () => {
    const store = useConcordanceStore()
    const { wrapper, router } = await mountPage('?view=statistics&compare=tag&a=query&b=query')
    await store.setFilters({ text: 'Karel' })
    await flushPromises()
    expect(compareReads()).toHaveLength(0) // the same subset: nothing to compare
    expect(wrapper.get('[data-testid="compare-unavailable"]').text()).toContain('A and B are the same subset')

    await wrapper.findAll('.compare__subset')[0]!.get('.q-field__focusable-action').trigger('click') // clear A
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: '', b: 'query' })
    expect(wrapper.get('[data-testid="compare-choose"]').text()).toContain('Choose subset A')
    await wrapper.get('[data-testid="compare-swap"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: 'query' })
    expect(wrapper.get('[data-testid="compare-choose"]').text()).toContain('Choose subset B')
    wrapper.unmount()
  })

  it('names a deleted saved filter of a link instead of comparing something else', async () => {
    savedList = [{ id: 's1', name: '1920s', kind: 'live', query: { filters: { tagIds: ['t1'] } }, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }]
    const { wrapper } = await mountPage('?view=statistics&compare=tag&a=saved:gone&b=saved:s1')
    expect(wrapper.get('[data-testid="compare-unavailable"]').text()).toBe('Subset A cannot be compared now: This saved filter no longer exists.')
    expect(compareReads()).toHaveLength(0)
    expect(wrapper.text()).toContain('Deleted saved filter')
    wrapper.unmount()
  })

  it('saves the current filters from the comparison as the missing subset', async () => {
    const store = useConcordanceStore()
    const { wrapper, router } = await mountPage('?view=statistics')
    await store.setFilters({ text: 'Karel' })
    await wrapper.get('[data-testid="statistics-compare-open"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: 'query' })
    expect(wrapper.get('[data-testid="compare-choose"]').text()).toContain('save them, then change the filters above')
    await wrapper.get('[data-testid="compare-save"]').trigger('click')
    await flushPromises()
    const input = document.body.querySelector<HTMLInputElement>('.q-dialog input')!
    input.value = 'Karel'
    input.dispatchEvent(new Event('input'))
    await flushPromises()
    Array.from(document.body.querySelectorAll<HTMLButtonElement>('.q-dialog button')).find(b => b.textContent?.includes('Save'))!.click()
    for (let i = 0; i < 5; i++) await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', compare: 'tag', a: 'query', b: 'saved:new' })
    // The same filters as A until the current filters change.
    expect(wrapper.get('[data-testid="compare-unavailable"]').text()).toContain('Change the current filters above')
    wrapper.unmount()
  })

  it('compares by the distribution shown and returns to it', async () => {
    const { wrapper, router } = await mountPage('?view=statistics&dimension=type&by=tag')
    const crosstabReads = () => requests.filter(r => r.path.endsWith('/annotations/crosstab')).length
    const before = crosstabReads()
    await wrapper.get('[data-testid="statistics-compare-open"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toMatchObject({ compare: 'type', dimension: 'type', by: 'tag' })
    expect(crosstabReads()).toBe(before) // not read behind the comparison
    await wrapper.get('[data-testid="compare-back"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ view: 'statistics', dimension: 'type', by: 'tag' })
    wrapper.unmount()
  })

  it('offers no saving when a saved filter is chosen: the current filters are a choice then', async () => {
    savedList = [{ id: 's1', name: '1920s', kind: 'live', query: { filters: { tagIds: ['t1'] } }, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }]
    const { wrapper } = await mountPage('?view=statistics&compare=tag&a=saved:s1')
    expect(wrapper.get('[data-testid="compare-choose"]').text()).not.toContain('save them')
    expect(wrapper.find('[data-testid="compare-save"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('opens with the first subset that can be compared as A', async () => {
    const store = useConcordanceStore()
    savedList = [{ id: 's1', name: '1920s', kind: 'live', query: { filters: { tagIds: ['t1'] } }, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }]
    const { wrapper, router } = await mountPage('?view=statistics')
    await store.setFilters({ similarity: 'war', mode: RetrievalMode.hybrid })
    useAnnotationSelectionStore().add([['a1', 1]])
    await flushPromises()
    await wrapper.get('[data-testid="statistics-compare-open"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toMatchObject({ a: 'selection', b: 'saved:s1' })
    expect(wrapper.get('[data-testid="compare-personal"]').text()).toContain('yours alone')
    wrapper.unmount()
  })

  it('does not offer to list more annotations than can be listed at once, and says why', async () => {
    comparison = { total: { a: 12000, b: 6000, both: 5500 }, facets: [{ facet: 'tag', total: { a: 12000, b: 6000, both: 5500 }, values: [{ value: 't1', counts: { a: 12000, b: 6000, both: 5500 } }], missing: { a: 0, b: 0, both: 0 }, truncated: false }] }
    const { wrapper } = await mountPage('?view=statistics&compare=tag&a=query&b=selection')
    useAnnotationSelectionStore().add([['a1', 1]])
    await flushPromises()
    const both = wrapper.get('[data-testid="compare-part-both"]')
    expect(both.find('button').exists()).toBe(false)
    expect(both.get('.compare__too-many').attributes('title')).toContain('list one value of the table instead')
    expect(wrapper.get('[data-testid="compare-part-b_only"] button').text()).toBe('500')
    wrapper.unmount()
  })

  it('says when a subset has no annotations instead of an empty table', async () => {
    comparison = { total: { a: 0, b: 2, both: 0 }, facets: [{ facet: 'tag', total: { a: 0, b: 2, both: 0 }, values: [], missing: { a: 0, b: 0, both: 0 }, truncated: false }] }
    const { wrapper } = await mountPage('?view=statistics&compare=tag&a=query&b=selection')
    useAnnotationSelectionStore().add([['a1', 1]])
    await flushPromises()
    expect(wrapper.get('[data-testid="compare-empty"]').text()).toContain('Subset A has no annotations')
    expect(wrapper.find('[data-testid="compare-table-tag"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
