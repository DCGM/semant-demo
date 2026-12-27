import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { QSelect, Quasar } from 'quasar'
import { VueQueryPlugin } from '@tanstack/vue-query'

import { ResponseError, type EntityItem } from 'src/generated/api'
import EntitySelect from 'src/features/entities/EntitySelect.vue'
import { MAX_IDS, usePeople } from 'src/features/entities/usePeople'
import { createAppQueryClient } from 'src/shared/query'
import { until } from './until'

// The People field of Explore and the names of people held by id only (#996).

const list = vi.fn()
vi.mock('src/shared/api', async () => ({
  ...(await vi.importActual<typeof import('src/shared/api')>('src/shared/api')),
  useApi: () => ({ default: { listEntitiesApiEntitiesGet: list } })
}))

const NOVAK: EntityItem = { id: 'e1', name: 'Jan Novák', description: 'hejtman', birthYear: 1801, deathYear: 1875, mentionCount: 3, firstYear: 1851, lastYear: 1860 }
const NAMESAKE: EntityItem = { id: 'e2', name: 'Jan Novák', description: 'lékař', mentionCount: 1, firstYear: 1878, lastYear: 1878 }
const answer = (items: EntityItem[], total = items.length) => ({ items, total, offset: 0, limit: 20 })
const failure = (status: number, detail: string) => new ResponseError(new Response(JSON.stringify({ detail }), { status }))

let mounted: VueWrapper | null = null
const plugins = () => [Quasar, [VueQueryPlugin, { queryClient: createAppQueryClient() }]] as never[]

beforeEach(() => { list.mockReset() })
afterEach(() => {
  mounted?.unmount()
  mounted = null
})

describe('the People field', () => {
  function field (modelValue: string[] = []) {
    mounted = mount(EntitySelect, { attachTo: document.body, props: { modelValue, nameOf: (id: string) => `name of ${id}` }, global: { plugins: plugins() } })
    return mounted
  }
  /** Types as Quasar does after its delay. */
  async function type (text: string) {
    await mounted!.get('input').trigger('focusin') // it searches only while focused
    mounted!.getComponent(QSelect).vm.filter(text)
    await flushPromises()
  }
  const shown = (id: string) => Array.from(document.querySelectorAll(`[data-testid="${id}"]`)).map(e => e.textContent!.replace(/\s+/g, ' ').trim())

  it('finds people while a name is typed and tells namesakes apart', async () => {
    list.mockResolvedValue(answer([NOVAK, NAMESAKE], 25))
    field()
    await type(' nov ')
    expect(list.mock.lastCall?.[0]).toEqual({ q: 'nov', type: 'person', prefix: true, figures: true, limit: 20, offset: 0 })
    await until(() => shown('entity-option').length === 2)
    expect(shown('entity-option')).toEqual([
      'Jan Novák (1801–1875)hejtman3 mentions, published 1851–1860', 'Jan Novák' + 'lékař' + '1 mention, published in 1878'])
    expect(shown('entity-select-scope')).toEqual(['Mentions are counted over the whole corpus.'])
    expect(shown('entity-select-more')[0]).toContain('23 more people')
  })

  it('shows the rest of many people of one name, and can retry', async () => {
    list.mockResolvedValueOnce(answer([NOVAK], 2))
    field()
    await type('jan novák')
    await until(() => shown('entity-select-more').length === 1)
    const showMore = () => document.querySelector<HTMLElement>('[data-testid="entity-select-more"]')!.click()
    list.mockRejectedValueOnce(failure(400, 'busy'))
    showMore()
    await until(() => shown('entity-select-more')[0]?.includes('busy'))
    list.mockResolvedValueOnce(answer([NAMESAKE], 2))
    showMore()
    await until(() => shown('entity-option').length === 2)
    expect(list.mock.lastCall?.[0]).toMatchObject({ q: 'jan novák', offset: 1 })
    expect(shown('entity-select-more')).toEqual([])
  })

  it('adds the chosen person by id to those already chosen, and hands over what is known of them', async () => {
    list.mockResolvedValue(answer([NAMESAKE]))
    const select = field(['e1'])
    expect(select.text()).toContain('name of e1')
    await type('nov')
    await until(() => shown('entity-option').length === 1)
    document.querySelector<HTMLElement>('[data-testid="entity-option"]')!.click()
    await flushPromises()
    expect(select.emitted('update:modelValue')).toEqual([[['e1', 'e2']]])
    expect(select.emitted('chosen')).toEqual([[NAMESAKE]])
  })

  it('says what to type, that nobody matches, and why a search failed', async () => {
    field()
    await type('n')
    expect(list).not.toHaveBeenCalled()
    await until(() => shown('entity-select-note').length === 1)
    expect(shown('entity-select-note')).toEqual(['Type at least 2 letters of a name.'])
    list.mockResolvedValue(answer([]))
    await type('nikdo')
    expect(shown('entity-select-note')).toEqual(['No person matches “nikdo”.'])
    list.mockRejectedValue(failure(400, 'The search text must contain a letter or a digit'))
    await type('...')
    await until(() => shown('entity-select-note')[0]?.includes('must contain'))
    expect(shown('entity-select-note')[0]).toContain('must contain a letter or a digit')
  })
})

describe('the names of people held by id', () => {
  function names (ids: string[]) {
    const wanted = ref(ids)
    let people!: ReturnType<typeof usePeople>
    mounted = mount(defineComponent(() => {
      people = usePeople(wanted)
      return () => h('div')
    }), { global: { plugins: plugins() } })
    return { wanted, people }
  }

  it('are read together, once; an id without an identity is an unknown person', async () => {
    list.mockResolvedValue(answer([NOVAK]))
    const { wanted, people } = names(['gone', 'e1', 'e1'])
    expect(people.nameOf('e1')).toBe('Loading name…')
    await flushPromises()
    expect([people.nameOf('e1'), people.nameOf('gone')]).toEqual(['Jan Novák (1801–1875)', 'Unknown person'])
    people.remember(NAMESAKE)
    wanted.value = ['e1', 'e2']
    await flushPromises()
    expect(people.nameOf('e2')).toBe('Jan Novák')
    expect(list.mock.calls.map(([request]) => request)).toEqual([{ ids: ['e1', 'gone'], limit: MAX_IDS }])
  })

  it('that could not be loaded are not called unknown and can be read again', async () => {
    list.mockRejectedValue(failure(400, 'x'))
    const { people } = names(['e1'])
    await until(() => people.nameOf('e1') !== 'Loading name…')
    expect(people.nameOf('e1')).toBe('Name could not be loaded')
    list.mockResolvedValue(answer([NOVAK]))
    people.retry()
    await until(() => people.nameOf('e1') === 'Jan Novák (1801–1875)')
    people.retry()
    expect(list).toHaveBeenCalledTimes(2)
  })

  it('are read in batches the server accepts', async () => {
    list.mockResolvedValue(answer([]))
    names(Array.from({ length: MAX_IDS + 1 }, (_, i) => `e${i}`))
    await flushPromises()
    expect(list.mock.calls.map(([request]) => request.ids.length)).toEqual([MAX_IDS, 1])
  })
})
