import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { VueQueryPlugin } from '@tanstack/vue-query'

import { ResponseError, type DocumentHit, type EntityRef, type SearchResultChunk } from 'src/generated/api'
import EntityChips from 'src/features/entities/EntityChips.vue'
import DocumentResultCard from 'src/features/search/DocumentResultCard.vue'
import SearchResultCard from 'src/features/search/SearchResultCard.vue'
import { createAppQueryClient } from 'src/shared/query'
import { until } from './until'

// The people of a search result (#996): chips, the card a chip opens, and the result cards.

const read = vi.fn()
vi.mock('src/shared/api', async () => ({
  ...(await vi.importActual<typeof import('src/shared/api')>('src/shared/api')),
  useApi: () => ({ default: { readEntityApiEntitiesEntityIdGet: read } })
}))

const people = (count: number): EntityRef[] => Array.from({ length: count }, (_, i) => ({ id: `e${i}`, name: `Osoba ${i}`, type: 'person' }))
const NOVAK = { id: 'e0', name: 'Jan Novák', type: 'person', birthYear: 1801, deathYear: 1875, mentionCount: 3, documentCount: 2, firstYear: 1851, lastYear: 1860, nameVariants: [], topSources: [], complete: true }

let mounted: VueWrapper | null = null
const global = () => ({
  plugins: [Quasar, [VueQueryPlugin, { queryClient: createAppQueryClient() }]] as never[],
  stubs: { RouterLink: { template: '<a><slot /></a>' } }
})
const chips = (wrapper: VueWrapper) => wrapper.findAll('[data-testid="entity-chip"]')
const popover = () => document.querySelector<HTMLElement>('[data-testid="entity-popover"]')
const button = (label: string) => Array.from(popover()?.querySelectorAll<HTMLElement>('.q-btn') ?? []).find(b => b.textContent?.includes(label))

beforeEach(() => { read.mockReset() })
afterEach(() => {
  mounted?.unmount()
  mounted = null
})

describe('EntityChips', () => {
  function mountChips (count: number, filtered: string[] = []) {
    const wrapper = mount(EntityChips, { attachTo: document.body, props: { entities: people(count), label: 'People:', filtered }, global: global() })
    mounted = wrapper
    return wrapper
  }

  it('shows ten at first and ten more per click, without a request', async () => {
    const wrapper = mountChips(25)
    const more = () => wrapper.find('[data-testid="entity-chips-more"]')
    expect([chips(wrapper).length, more().text()]).toEqual([10, '+15 more'])
    await more().trigger('click')
    expect([chips(wrapper).length, more().text()]).toEqual([20, '+5 more'])
    await more().trigger('click')
    expect([chips(wrapper).length, more().exists()]).toEqual([25, false])
    expect(read).not.toHaveBeenCalled()
  })

  it('shows nothing for a result without people', () => {
    expect(mountChips(0).find('[data-testid="entity-chips"]').exists()).toBe(false)
  })

  it('opens the card of a person, who can be added to the filter', async () => {
    read.mockResolvedValue(NOVAK)
    const wrapper = mountChips(2)
    await chips(wrapper)[0].trigger('click')
    await until(() => popover()?.textContent?.includes('Jan Novák') ?? false)
    expect(read.mock.lastCall?.[0]).toEqual({ entityId: 'e0' })
    expect(popover()!.textContent).toContain('3 mentions in the whole corpus, published 1851–1860')
    expect(button('Open details')).toBeDefined()
    button('Filter by this person')!.click()
    await flushPromises()
    expect(wrapper.emitted('filter')).toEqual([[NOVAK]])
  })

  it('marks a person of the filter, who is not offered to it again', async () => {
    read.mockResolvedValue(NOVAK)
    const wrapper = mountChips(2, ['e0'])
    expect(chips(wrapper).map(c => c.text().includes('(in the filter)'))).toEqual([true, false])
    await chips(wrapper)[0].trigger('click')
    await until(() => button('Open details') !== undefined)
    expect(button('Filter by this person')).toBeUndefined()
  })

  it('says when the person no longer exists or could not be read', async () => {
    const failure = (status: number) => new ResponseError(new Response('{}', { status }))
    read.mockRejectedValue(failure(404))
    const wrapper = mountChips(2)
    await chips(wrapper)[0].trigger('click')
    await until(() => popover()?.textContent?.includes('no longer available') ?? false)
    read.mockRejectedValue(failure(400))
    await chips(wrapper)[1].trigger('click')
    await until(() => popover()?.textContent?.includes('could not be loaded') ?? false)
    expect(button('Retry')).toBeDefined()
  })
})

describe('the result cards', () => {
  const chunk = (entities: EntityRef[], nerP: string[] = []) => ({
    id: 'c1', title: 'Passage', text: 'Text', entities, nerP, nerG: ['Lhota'], documentObject: { id: 'd1', title: 'Kronika' }
  }) as unknown as SearchResultChunk
  const passage = (c: SearchResultChunk) => mount(SearchResultCard, { props: { chunk: c, number: 1, filters: [] }, global: global() })
  const result = (hit: Partial<DocumentHit>) => mount(DocumentResultCard, {
    props: { hit: { document: { id: 'd1', title: 'Kronika' }, ...hit } as DocumentHit, number: 1, filteredPeople: ['e0'] }, global: global()
  })

  it('of a passage show its people instead of the recognized names, which stay without them', () => {
    const linked = passage(chunk(people(2), ['Jan Novák']))
    expect(chips(linked)).toHaveLength(2)
    expect(linked.text()).not.toContain('Jan Novák')
    expect(linked.text()).toContain('Lhota')
    const unlinked = passage(chunk([], ['Jan Novák']))
    expect(chips(unlinked)).toHaveLength(0)
    expect(unlinked.text()).toContain('Jan Novák')
  })

  it('of a document tell the people of the filter from those of its best passage, and count all', () => {
    const card = result({ match: 'text', chunk: chunk(people(3).slice(1)), entities: people(1), entityCount: 377 })
    expect(card.findAll('[data-testid="entity-chips"]').map(g => g.text().replace(/\s+/g, ' '))).toEqual([
      expect.stringMatching(/^Mentioned in this document:.*Osoba 0/), expect.stringMatching(/^People in this passage:.*Osoba 1.*Osoba 2/)])
    expect(card.get('[data-testid="document-result-people"]').text()).toBe('377 people mentioned in the whole document')
  })

  it('of a document without people, or in a store that does not list them, say nothing', () => {
    for (const entityCount of [0, null]) {
      const card = result({ entityCount })
      expect(card.find('[data-testid="document-result-people"]').exists()).toBe(false)
      expect(card.find('[data-testid="entity-chips"]').exists()).toBe(false)
    }
  })
})
