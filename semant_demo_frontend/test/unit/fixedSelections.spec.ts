import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { Quasar } from 'quasar'

import SavedFilterHeader from 'src/features/annotations/concordance/SavedFilterHeader.vue'
import SavedFiltersMenu from 'src/features/annotations/concordance/SavedFiltersMenu.vue'
import ConcordanceTable from 'src/features/annotations/concordance/ConcordanceTable.vue'
import { useAnnotationSelectionStore } from 'src/features/annotations/annotationSelectionStore'
import { defaultFilters, useConcordanceStore } from 'src/features/annotations/concordance/concordanceStore'
import { useSavedFiltersStore } from 'src/features/annotations/concordance/savedFiltersStore'
import { AnnotationSort, MemberState, type AnnotationListRow, type FixedSelectionMembers, type SavedSelection } from 'src/generated/api'

// Fixed selections of the annotation workspace (#825): saving the selected annotations with their
// versions, opening one as exactly its annotations (no filter applies, a filter change leaves it),
// what became of its annotations, and how the header, menu and rows tell them from live filters.

const base = '/api/user_collections/col-1/saved-selections'

const fixedSelection = (extra: Partial<SavedSelection> = {}): SavedSelection => ({
  id: 'f1',
  collectionId: 'col-1',
  kind: 'fixed',
  name: 'Evidence',
  query: null,
  memberCount: 4,
  unreadable: false,
  createdBy: 'u1',
  updatedBy: 'u1',
  createdAt: new Date(),
  updatedAt: new Date(),
  canEdit: true,
  ...extra
} as SavedSelection)

const wire = (s: SavedSelection) => ({
  id: s.id,
  collection_id: s.collectionId,
  kind: s.kind,
  name: s.name,
  query: null,
  member_count: s.memberCount,
  unreadable: s.unreadable,
  can_edit: s.canEdit,
  created_by: s.createdBy,
  updated_by: s.updatedBy,
  created_at: '2026-11-20T10:00:00Z',
  updated_at: '2026-11-20T10:00:00Z'
})

/** a unchanged, b changed, c deleted, d unchanged. */
const MEMBERS = {
  members: [
    { id: 'a', state: 'unchanged', saved_edit_version: 1, saved_attribute_version: 0, edit_version: 1, attribute_version: 0 },
    { id: 'b', state: 'changed', saved_edit_version: 0, saved_attribute_version: 0, edit_version: 2, attribute_version: 1 },
    { id: 'c', state: 'deleted', saved_edit_version: 0, saved_attribute_version: 0 },
    { id: 'd', state: 'unchanged', saved_edit_version: 0, saved_attribute_version: 0, edit_version: 0, attribute_version: 0 }
  ],
  unchanged: 2,
  changed: 1,
  deleted: 1
}

function fakeServer (responses: Record<string, (body: unknown) => [unknown, number?]>) {
  const requests: { method: string, path: string, params: URLSearchParams, body: unknown }[] = []
  const fetchMock = vi.fn((input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    requests.push({ method, path: url.pathname, params: url.searchParams, body })
    const handler = responses[`${method} ${url.pathname}`]
    const empty = url.pathname.endsWith('/annotations')
      ? { rows: [], total: 0, offset: 0, limit: 50 }
      : url.pathname.endsWith('/facets') ? { population: 'filtered', self_exclusion: true, facets: [] }
        : url.pathname.endsWith('/ids') ? { ids: [] } : []
    const [answer, status] = handler ? handler(body) : [empty, 200]
    return Promise.resolve(new Response(JSON.stringify(answer), { status: status ?? 200, headers: { 'Content-Type': 'application/json' } }))
  })
  return { requests, fetchMock }
}

describe('fixed selections store', () => {
  const originalFetch = globalThis.fetch
  beforeEach(() => { setActivePinia(createPinia()) })
  afterEach(() => { globalThis.fetch = originalFetch })

  async function opened (responses: Record<string, (body: unknown) => [unknown, number?]> = {}) {
    const server = fakeServer({
      [`GET ${base}`]: () => [[wire(fixedSelection())]],
      [`GET ${base}/f1/members`]: () => [MEMBERS],
      [`GET ${base}/f1/annotations`]: () => [{ rows: [], total: 3, offset: 0, limit: 50 }],
      ...responses
    })
    globalThis.fetch = server.fetchMock as typeof fetch
    const concordance = useConcordanceStore()
    await concordance.open('col-1')
    const store = useSavedFiltersStore()
    await store.load('col-1')
    return { store, concordance, server, selection: useAnnotationSelectionStore() }
  }

  it('saves the selected annotations with the versions they were selected at, leaving the workspace as it is', async () => {
    const { store, concordance, server, selection } = await opened({
      [`POST ${base}`]: () => [wire(fixedSelection({ id: 'f2', name: 'Picked', memberCount: 2 })), 201]
    })
    await concordance.setFilters({ text: 'Praha' })
    selection.add([['x', 3], ['y', 0]], { x: 2 })
    await store.saveSelection('Picked')

    const post = server.requests.find(r => r.method === 'POST' && r.path === base)!
    expect(post.body).toEqual({
      name: 'Picked',
      members: [{ id: 'x', edit_version: 3, attribute_version: 2 }, { id: 'y', edit_version: 0, attribute_version: 0 }]
    })
    expect(store.items.map(s => s.name)).toEqual(['Evidence', 'Picked'])
    expect(store.activeId).toBeNull()
    expect(concordance.fixed).toBeNull()
    expect(concordance.filters.text).toBe('Praha')
  })

  it('opens exactly its annotations in document order, knows what became of them and selects the existing ones', async () => {
    const { store, concordance, server, selection } = await opened()
    await concordance.setFilters({ text: 'Praha', tagIds: ['tag-1'] })
    selection.add([['a', 1], ['elsewhere', 0]])

    await store.open(store.items[0]!)
    expect(store.active?.id).toBe('f1')
    expect(store.modified).toBe(false)
    expect(concordance.fixed).toBe('f1')
    expect(concordance.filters).toEqual(defaultFilters()) // no filter applies to it
    const read = server.requests.filter(r => r.path.endsWith('/annotations')).at(-1)!
    expect(read.path).toBe(`${base}/f1/annotations`)
    expect(read.params.get('sort')).toBe('document')
    expect(concordance.total).toBe(3)
    expect(concordance.fixedExisting?.map(m => m.id)).toEqual(['a', 'b', 'd'])
    expect(concordance.hiddenSelected).toBe(1) // "elsewhere" is no annotation of the selection

    await concordance.selectAllMatches()
    expect([...selection.ids].sort()).toEqual(['a', 'b', 'd', 'elsewhere'])
    expect(selection.versionOf('b')).toBe(2) // at its current version, so a review is not refused
    expect(selection.attributeVersionOf('b')).toBe(1)
    expect(server.requests.some(r => r.path.endsWith('/annotations/ids'))).toBe(false)
  })

  it('keeps the fixed selection open when the order changes and leaves it when a filter changes', async () => {
    const { store, concordance, server } = await opened()
    await store.open(store.items[0]!)

    await concordance.setFilters({ sort: AnnotationSort.year, descending: true })
    let read = server.requests.filter(r => r.path.endsWith('/annotations')).at(-1)!
    expect(read.path).toBe(`${base}/f1/annotations`)
    expect([read.params.get('sort'), read.params.get('descending')]).toEqual(['year', 'true'])
    expect(store.active?.id).toBe('f1')

    await concordance.setFilters({ text: 'Praha' })
    read = server.requests.filter(r => r.path.endsWith('/annotations')).at(-1)!
    expect(read.path).toBe('/api/user_collections/col-1/annotations')
    expect(read.params.get('q')).toBe('Praha')
    expect(concordance.fixed).toBeNull()
    expect(store.active).toBeNull()

    await store.open(store.items[0]!)
    await store.close()
    expect(concordance.fixed).toBeNull()
    expect(server.requests.at(-1)?.path).not.toContain('/saved-selections/f1/')
  })

  it('goes back to the default filters when the open fixed selection is deleted', async () => {
    const { store, concordance } = await opened({ [`DELETE ${base}/f1`]: () => [null, 200] })
    await store.open(store.items[0]!)
    await store.remove('f1')
    expect(concordance.fixed).toBeNull()
    expect(store.activeId).toBeNull()
    expect(store.items).toEqual([])
  })

  it('cannot save a live filter while a fixed selection is open', async () => {
    const { store, concordance, server } = await opened()
    expect(store.savable).toBe(true)
    await store.open(store.items[0]!)
    expect(store.savable).toBe(false)
    await store.saveAs('Would be the whole collection')
    expect(server.requests.some(r => r.method === 'POST' && r.path === base)).toBe(false)
    await store.close()
    expect(concordance.fixed).toBeNull()
    expect(store.savable).toBe(true)
  })

  it('refreshes what became of its annotations on request', async () => {
    let changed = 1
    const { store, concordance, server } = await opened({
      [`GET ${base}/f1/members`]: () => [{ ...MEMBERS, changed }]
    })
    await store.open(store.items[0]!)
    changed = 2
    const before = server.requests.filter(r => r.path.endsWith('/members')).length
    await concordance.loadFixedMembers()
    expect(server.requests.filter(r => r.path.endsWith('/members')).length).toBe(before + 1)
    expect(concordance.fixedMembers?.changed).toBe(2)
  })

  it('closes a fixed selection deleted elsewhere and says so', async () => {
    let gone = false
    const missing = (answer: unknown): [unknown, number?] => gone ? [{ detail: 'Not found' }, 404] : [answer]
    const { store, concordance } = await opened({
      [`GET ${base}/f1/members`]: () => missing(MEMBERS),
      [`GET ${base}/f1/annotations`]: () => missing({ rows: [], total: 3, offset: 0, limit: 50 })
    })
    await store.open(store.items[0]!)
    gone = true
    await concordance.load()
    await flushPromises()
    expect(concordance.fixed).toBeNull()
    expect(concordance.fixedGone).toContain('deleted')
    expect(store.active).toBeNull()
  })
})

describe('fixed selection header, menu and rows', () => {
  beforeEach(() => { setActivePinia(createPinia()) })

  function members (): FixedSelectionMembers {
    return {
      members: MEMBERS.members.map(m => ({
        id: m.id,
        state: m.state as MemberState,
        savedEditVersion: m.saved_edit_version,
        savedAttributeVersion: 0,
        editVersion: m.edit_version,
        attributeVersion: m.attribute_version
      })),
      unchanged: 2,
      changed: 1,
      deleted: 1
    }
  }

  it('labels it Fixed and shows how many of its annotations exist, changed or were deleted', async () => {
    const concordance = useConcordanceStore()
    const store = useSavedFiltersStore()
    const wrapper = mount(SavedFilterHeader, {
      props: { tags: [], attributes: [], definitionsReady: true },
      global: { plugins: [[Quasar, {}]] }
    })
    store.items = [fixedSelection()]
    store.activeId = 'f1'
    concordance.fixed = 'f1'
    concordance.fixedMembers = members()
    await wrapper.vm.$nextTick()
    const find = (id: string) => wrapper.find(`[data-testid="${id}"]`)
    expect(find('saved-filter-kind').text()).toBe('Fixed')
    expect(find('fixed-selection-summary').text()).toBe('3 of 4 annotations · 1 changed since selected')
    expect(find('fixed-selection-deleted').text()).toContain('1 deleted')
    expect(find('saved-filter-status').exists()).toBe(false) // never "unsaved changes"
    expect(find('saved-filter-save-as').exists()).toBe(false)

    concordance.fixed = null // a filter change left it
    await wrapper.vm.$nextTick()
    expect(store.active).toBeNull()
    wrapper.unmount()
  })

  it('tells fixed selections from live filters in the menu and saves only a non-empty selection', async () => {
    const store = useSavedFiltersStore()
    store.items = [fixedSelection({ memberCount: 2 }), { ...fixedSelection({ id: 'l1', name: 'Live one' }), kind: 'live', memberCount: null, query: {} } as SavedSelection]
    store.load = vi.fn() as never
    const wrapper = mount(SavedFiltersMenu, {
      props: { collectionId: 'col-1', people: [], me: 'u1' },
      global: { plugins: [[Quasar, {}]] },
      attachTo: document.body
    })
    await wrapper.find('[data-testid="saved-filters-menu"]').trigger('click')
    await flushPromises()
    const captions = Array.from(document.querySelectorAll('[data-testid="saved-filters-caption"]')).map(e => e.textContent?.trim())
    expect(captions).toEqual(['Fixed · 2 annotations · by you', 'Live filter · by you'])
    const save = () => document.querySelector('[data-testid="saved-filters-save-selection"]') as HTMLElement
    expect(save().getAttribute('aria-disabled')).toBe('true')
    useAnnotationSelectionStore().add([['x', 0]])
    await flushPromises()
    expect(save().getAttribute('aria-disabled')).not.toBe('true')
    expect(save().textContent).toContain('Save 1 selected annotation as fixed')
    wrapper.unmount()
  })

  it('marks the rows changed since the fixed selection was saved', () => {
    const row = (id: string) => ({ id, revision: 1, textStatus: 'ready', text: id, documentAvailable: true, type: 'pos' }) as AnnotationListRow
    const wrapper = mount(ConcordanceTable, {
      props: { rows: [row('a'), row('b')], tags: [], selected: new Set<string>(), changed: new Set(['b']) },
      global: { plugins: [[Quasar, {}]] }
    })
    const rows = wrapper.findAll('[data-testid="kwic-row"]')
    expect(rows[0]!.find('[data-testid="kwic-changed"]').exists()).toBe(false)
    expect(rows[1]!.find('[data-testid="kwic-changed"]').text()).toBe('Changed')
    wrapper.unmount()
  })
})
