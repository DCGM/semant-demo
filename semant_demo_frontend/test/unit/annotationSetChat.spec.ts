import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Dialog, QLayout, QPageContainer, Quasar } from 'quasar'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

import CollectionAnnotationsPage from 'src/features/annotations/concordance/CollectionAnnotationsPage.vue'
import { useAnnotationSelectionStore } from 'src/features/annotations/annotationSelectionStore'
import { useConcordanceStore } from 'src/features/annotations/concordance/concordanceStore'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import { linkAnnotationCitations } from 'src/features/annotations/annotationCitations'
import { useAnnotationSetChat, type AnnotationSet } from 'src/features/annotations/useAnnotationSetChat'

// The workspace AI Chat about an annotation set (#978): the checked annotations or every filtered
// annotation, resolved when the first question is sent and fixed for the conversation; a change of
// the selection or filters offers a new one. Citations of the labels the server gave link to their
// annotations; other labels stay text, and a citation opens its annotation without changing the
// selection.

const encoder = new TextEncoder()

const listed = (id: string, text: string) => ({
  id, text, tag_id: 't1', type: 'auto', document_id: null, chunk_id: null, start: null, end: null
})

describe('linkAnnotationCitations', () => {
  it('links only labels of the answer\'s sources, outside code', () => {
    const html = '<p>See [A1] and [A2, A9], not [A9] or <code>[A1]</code>.</p>'
    const out = linkAnnotationCitations(html, { A1: 'x1', A2: 'x2' })
    expect(out).toContain('[<button type="button" class="annotation-cite" data-annotation-id="x1" aria-label="Open annotation A1">A1</button>]')
    expect(out).toContain('data-annotation-id="x2"')
    expect(out).toContain('</button>, A9]')
    expect(out).toContain('not [A9] or')
    expect(out).toContain('<code>[A1]</code>')
    expect(linkAnnotationCitations(html, undefined)).toBe(html)
  })

  it('reads citations as the server does: any label inside a bracketed group', () => {
    const out = linkAnnotationCitations('<p>[see A1] and [A1–A2]</p>', { A1: 'x1', A2: 'x2' })
    expect(out.match(/class="annotation-cite"/g)).toHaveLength(3)
    expect(out).toContain('[see <button')
    expect(out).toContain('</button>–<button')
  })
})

describe('useAnnotationSetChat', () => {
  it('drops a set resolved after its conversations ended (another collection or account)', async () => {
    setActivePinia(createPinia())
    const fetchSpy = vi.fn()
    const originalFetch = globalThis.fetch
    globalThis.fetch = fetchSpy as unknown as typeof fetch
    let release!: (set: AnnotationSet) => void
    const chat = useAnnotationSetChat(() => new Promise(resolve => { release = resolve }))
    const asking = chat.conversation('filters').send('Q')
    expect(chat.resolving.value.filters).toBe(true)
    expect(chat.conversation('filters').isStreaming.value).toBe(true) // the input waits
    expect(chat.conversation('selection').isStreaming.value).toBe(false)
    chat.clear()
    release({ scope: 'filters', collectionId: 'c1', ids: ['r1'], result: { kind: 'complete' }, seed: 0, source: '' })
    await asking
    expect(chat.set('filters')).toBeNull()
    expect(chat.conversation('filters').messages.value).toEqual([])
    expect(fetchSpy).not.toHaveBeenCalled()
    globalThis.fetch = originalFetch
  })

  it('reports a set that cannot be resolved and sends nothing', async () => {
    setActivePinia(createPinia())
    const chat = useAnnotationSetChat(() => Promise.reject(new Error('6000 annotations match; narrow the filters.')))
    await chat.conversation('filters').send('Q')
    expect(chat.resolveError.value.filters).toContain('narrow the filters')
    expect(chat.conversation('filters').messages.value).toEqual([])
  })
})

describe('the AI Chat about an annotation set', () => {
  const originalFetch = globalThis.fetch
  let chats: { body: Record<string, unknown>, controller: ReadableStreamDefaultController<Uint8Array> }[]
  let resolved: Record<string, unknown>[]
  let rowReads: string[]
  let matches: string[]
  let resolveFails = false

  beforeEach(() => {
    setActivePinia(createPinia())
    chats = []
    resolveFails = false
    resolved = []
    rowReads = []
    matches = ['r1', 'r2']
    globalThis.fetch = vi.fn(async (input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const url = new URL(String(input))
      const path = url.pathname
      const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } })
      if (path.endsWith('/ai/discuss_annotations')) {
        let controller!: ReadableStreamDefaultController<Uint8Array>
        const body = new ReadableStream<Uint8Array>({ start (c) { controller = c } })
        chats.push({ body: JSON.parse(String(init?.body)), controller })
        return new Response(body)
      }
      if (path.endsWith('/annotations/ids')) {
        const request = JSON.parse(String(init?.body))
        if (!request.within) resolved.push(request)
        if (!request.within && resolveFails) return new Response(JSON.stringify({ detail: 'Too many annotations match; narrow the filters.' }), { status: 400, headers: { 'Content-Type': 'application/json' } })
        return json({ ids: request.within ?? matches, versions: {}, result: { kind: 'complete', mode: 'lexical' } })
      }
      if (path.endsWith('/c1/tags')) return json([{ id: 't1', name: 'Person', color: '#ff0000', examples: [] }])
      if (path.endsWith('/annotations/documents')) return json([])
      if (path.endsWith('/annotations/facets')) return json({ population: 'filtered', self_exclusion: true, facets: [] })
      if (path.endsWith('/annotations')) {
        const id = url.searchParams.get('annotation_id')
        if (id) {
          rowReads.push(id)
          return json({ rows: id === 'gone' ? [] : [listed(id, `Text of ${id}`)], total: id === 'gone' ? 0 : 1, offset: 0, limit: 1 })
        }
        return json({ rows: [listed('r1', 'Reform now'), listed('r2', 'Schools')], total: 2, offset: 0, limit: 50 })
      }
      return json([])
    }) as typeof fetch
  })
  afterEach(() => {
    globalThis.fetch = originalFetch
    document.body.innerHTML = ''
  })

  async function mountPage () {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ name: 'collectionAnnotations', path: '/collections/:collectionId/annotations', component: CollectionAnnotationsPage }]
    })
    await router.push('/collections/c1/annotations')
    await router.isReady()
    const target = document.createElement('div')
    document.body.appendChild(target)
    useRightSidebarStore().targetEl = target
    const InLayout = defineComponent({ render: () => h(QLayout, () => [h(QPageContainer, () => h(RouterView))]) })
    const wrapper = mount(InLayout, {
      global: { plugins: [router, [Quasar, { plugins: { Dialog } }], [VueQueryPlugin, { queryClient: new QueryClient() }]] as never },
      attachTo: document.body
    })
    await flushPromises()
    const sidebar = useRightSidebarStore()
    sidebar.activate('annotation-ai')
    await flushPromises()
    return { wrapper, sidebar, selection: useAnnotationSelectionStore() }
  }

  const panel = () => document.body.querySelector<HTMLElement>('[data-sidebar-panel="annotation-ai"]')!
  const find = (testid: string) => panel().querySelector<HTMLElement>(`[data-testid="${testid}"]`)
  const chooseScope = async (label: string) => {
    const button = Array.from(find('annotation-chat-scope')!.querySelectorAll('button')).find(b => b.textContent?.includes(label))!
    button.click()
    await flushPromises()
  }
  const ask = async (text: string) => {
    const input = panel().querySelector<HTMLTextAreaElement>('textarea')!
    input.value = text
    input.dispatchEvent(new Event('input'))
    await flushPromises()
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
    await flushPromises()
  }
  const send = (i: number, event: unknown) => chats[i].controller.enqueue(encoder.encode(JSON.stringify(event) + '\n'))
  const answer = (i: number, text: string, sources: Record<string, string>, coverage: Record<string, unknown>, dropped = 0) => {
    send(i, { coverage, sources: Object.entries(sources).map(([label, id]) => ({ label, annotation_id: id })) })
    send(i, { delta: text })
    send(i, { citations: { cited: Object.keys(sources), dropped } })
    send(i, { done: true })
    chats[i].controller.close()
  }

  it('asks about the checked annotations as a set fixed when the conversation starts', async () => {
    const { wrapper, selection } = await mountPage()
    selection.add([['r1', 0], ['r2', 0], ['elsewhere', 0]])
    await chooseScope('Selected')
    expect(find('annotation-set-label')?.textContent).toContain('About 3 selected annotations')

    await ask('Main themes?')
    expect(chats[0].body).toMatchObject({
      collection_id: 'c1',
      scope: 'selection',
      annotation_ids: ['r1', 'r2', 'elsewhere'],
      result: { kind: 'complete' },
      messages: [{ role: 'user', content: 'Main themes?' }]
    })
    const seed = chats[0].body.seed
    expect(typeof seed).toBe('number')
    answer(0, 'Reform [A1], invented [A7].', { A1: 'r1', A2: 'r2' }, { requested: 3, used: 2, method: 'all', missing: 1, unavailable: 0 }, 1)
    await flushPromises()
    expect(find('annotation-set-coverage')?.textContent).toContain('All 2 annotations were used. 1 annotation can no longer be read')
    const links = panel().querySelectorAll<HTMLElement>('.annotation-cite')
    expect(Array.from(links).map(l => l.dataset.annotationId)).toEqual(['r1'])
    expect(find('span-discussion-answer')?.textContent).toContain('[A7]')
    expect(find('span-discussion-dropped')?.textContent).toContain('1 citation')

    // The selection changes: the conversation keeps its set and offers a new one.
    selection.remove(['r2'])
    await flushPromises()
    expect(find('annotation-set-stale')?.textContent).toContain('The selection changed')
    expect(find('annotation-set-label')?.textContent).toContain('About 3 selected annotations')
    await ask('And more?')
    expect(chats[1].body).toMatchObject({ annotation_ids: ['r1', 'r2', 'elsewhere'], seed })
    expect((chats[1].body.messages as unknown[])).toHaveLength(3)

    find('annotation-set-new')!.click()
    await flushPromises()
    expect(find('annotation-set-stale')).toBeNull()
    await ask('Fresh?')
    expect(chats[2].body).toMatchObject({ annotation_ids: ['r1', 'elsewhere'], messages: [{ role: 'user', content: 'Fresh?' }] })
    wrapper.unmount()
  })

  it('does not widen an empty selection', async () => {
    const { wrapper } = await mountPage()
    await chooseScope('Selected')
    expect(find('annotation-set-empty')?.textContent).toContain('No annotations are selected')
    expect(panel().querySelector('textarea')).toBeNull()
    wrapper.unmount()
  })

  it('keeps the question in the input when its set cannot be resolved', async () => {
    const { wrapper } = await mountPage()
    resolveFails = true
    await ask('A long question about the filtered annotations')
    expect(find('annotation-set-error')?.textContent).toContain('narrow the filters')
    expect(panel().querySelector<HTMLTextAreaElement>('textarea')!.value).toBe('A long question about the filtered annotations')
    expect(chats).toHaveLength(0)
    resolveFails = false
    wrapper.unmount()
  })

  it('explains, before any question, that more matches than a set can hold cannot be asked about', async () => {
    const { wrapper } = await mountPage()
    const store = useConcordanceStore()
    store.page = { ...store.page!, total: 5001 }
    await flushPromises()
    expect(find('annotation-chat-scope')?.textContent).toContain('All filtered (5,001)')
    expect(find('annotation-set-empty')?.textContent).toContain('More than 5,000 annotations match')
    expect(panel().querySelector('textarea')).toBeNull()
    expect(resolved).toHaveLength(0)
    wrapper.unmount()
  })

  it('resolves every filtered annotation on the server and discloses a sample', async () => {
    const { wrapper } = await mountPage()
    expect(find('annotation-chat-scope')?.textContent).toContain('All filtered (2)')
    // Nothing is open or selected: the filtered annotations are the default scope.
    matches = ['r1', 'r2', 'r3']
    await ask('Summarize')
    expect(resolved).toHaveLength(1)
    expect(chats[0].body).toMatchObject({ scope: 'filters', annotation_ids: ['r1', 'r2', 'r3'] })
    answer(0, 'Sampled.', { A1: 'r3' }, { requested: 3000, used: 150, method: 'stratified', seed: 5 })
    await flushPromises()
    expect(find('annotation-set-label')?.textContent).toContain('About all 3 filtered annotations')
    expect(find('annotation-set-coverage')?.textContent).toContain('Used 150 of 3,000: a random sample across documents')

    // A later question keeps the set: nothing is resolved again.
    await ask('More')
    expect(resolved).toHaveLength(1)
    expect(chats[1].body).toMatchObject({ annotation_ids: ['r1', 'r2', 'r3'] })

    await useConcordanceStore().setFilters({ text: 'school' } as never)
    await flushPromises()
    expect(find('annotation-set-stale')?.textContent).toContain('The filters changed')
    wrapper.unmount()
  })

  it('opens a cited annotation in the Annotation panel and keeps the selection', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.add([['r2', 0], ['other', 0]])
    await chooseScope('Selected')
    await ask('Why?')
    answer(0, 'See [A1] and [A2].', { A1: 'r2', A2: 'other' }, { requested: 2, used: 2, method: 'all' })
    await flushPromises()

    const [onPage, offPage] = Array.from(panel().querySelectorAll<HTMLElement>('.annotation-cite'))
    offPage.click()
    await flushPromises()
    expect(rowReads).toEqual(['other'])
    expect(selection.focused?.id).toBe('other')
    expect(sidebar.activePanelId).toBe('annotation-context')
    expect([...selection.ids]).toEqual(['r2', 'other'])

    sidebar.activate('annotation-ai')
    await flushPromises()
    // The conversation stays on its scope after the open annotation changed.
    expect(find('annotation-set-label')?.textContent).toContain('About 2 selected annotations')
    panel().querySelectorAll<HTMLElement>('.annotation-cite')[0].click()
    await flushPromises()
    expect(rowReads).toEqual(['other']) // listed on this page: not read again
    expect(selection.focused?.id).toBe(onPage.dataset.annotationId)
    wrapper.unmount()
  })

  it('stays available while it holds a set conversation, also when nothing matches any more', async () => {
    const { wrapper, sidebar } = await mountPage()
    const aiPanel = () => sidebar.sortedPanels.find(p => p.id === 'annotation-ai')
    await ask('Summarize')
    answer(0, 'Done.', { A1: 'r1' }, { requested: 2, used: 2, method: 'all' })
    await flushPromises()
    // The filters now match nothing; no row is open and nothing is selected.
    const store = useConcordanceStore()
    store.page = { ...store.page!, rows: [], total: 0 }
    await flushPromises()
    expect(aiPanel()?.disabled).toBe(false)
    expect(sidebar.activePanelId).toBe('annotation-ai')
    expect(find('span-discussion-answer')?.textContent).toContain('Done.')
    // A new conversation ends it: with nothing to ask about, the panel is disabled again.
    find('annotation-set-new')!.click()
    await flushPromises()
    expect(aiPanel()?.disabled).toBe(true)
    wrapper.unmount()
  })

  it('shows a row opened from the list in Annotation while a set scope is shown', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.add([['r1', 0]])
    await chooseScope('Selected')
    await flushPromises()
    document.body.querySelectorAll<HTMLElement>('[data-testid="kwic-row"]')[1].click()
    await flushPromises()
    expect(selection.focused?.id).toBe('r2')
    expect(sidebar.activePanelId).toBe('annotation-context')
    wrapper.unmount()
  })

  it('says how many annotations were shortened', async () => {
    const { wrapper } = await mountPage()
    await ask('Summarize')
    answer(0, 'Done.', { A1: 'r1' }, { requested: 2, used: 2, method: 'all', clipped: 1 })
    await flushPromises()
    expect(find('annotation-set-coverage')?.textContent).toContain('All 2 annotations were used. 1 long annotation was shortened.')
    wrapper.unmount()
  })

  it('shows the counts an answer was given under it, over the whole set (#979)', async () => {
    const { wrapper } = await mountPage()
    await ask('How many are by a government speaker?')
    send(0, { coverage: { requested: 40, used: 2, method: 'stratified', seed: 1 }, sources: [{ label: 'A1', annotation_id: 'r1' }] })
    send(0, { delta: '12 of the 30 confirmed annotations [A1].' })
    send(0, {
      citations: { cited: ['A1'], dropped: 0 },
      facts: [
        { facet: 'type', name: 'Status', total: 40, values: [{ value: 'pos', label: 'confirmed', count: 30 }, { value: 'auto', label: 'proposal', count: 10 }] },
        { facet: 'document', name: 'Document', total: 40, distinct: 5, values: [{ value: 'd1', label: '"Almanach" (1912)', count: 39 }], omitted: 4, omitted_count: 1 },
        {
          facet: 'attribute:s',
          name: 'Speaker',
          total: 30,
          attribute: true,
          values: [
            { value: 'g', label: 'government', count: 12 }, { value: 'u', label: 'Unknown', count: 3 },
            { value: 'n', label: 'Not applicable', count: 0 }, { label: 'not assigned', count: 15, missing: true }
          ]
        }
      ]
    })
    send(0, { done: true })
    chats[0].controller.close()
    await flushPromises()

    const facts = find('annotation-set-facts')!
    expect(facts.textContent).toContain('Computed statistics: over all 40 annotations of the set')
    facts.querySelector<HTMLElement>('.q-item')!.click()
    await flushPromises()
    const shown = Array.from(panel().querySelectorAll<HTMLElement>('[data-testid="annotation-set-fact"]'))
      .map(f => Array.from(f.querySelectorAll('.set-facts__name, .set-facts__label, .set-facts__count')).map(e => e.textContent?.trim()).join(' '))
    expect(shown).toEqual([
      'Status confirmed 30 proposal 10',
      'Document (5 documents) "Almanach" (1912) 39 4 more documents 1',
      'Speaker (30 confirmed annotations it applies to) government 12 Unknown 3 Not applicable 0 not assigned 15'
    ])
    wrapper.unmount()
  })

  it('shows no counts under an answer that was given none', async () => {
    const { wrapper } = await mountPage()
    await ask('Summarize')
    answer(0, 'Done.', { A1: 'r1' }, { requested: 2, used: 2, method: 'all' })
    await flushPromises()
    expect(find('annotation-set-facts')).toBeNull()
    wrapper.unmount()
  })
})
