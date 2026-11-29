import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Dialog, QLayout, QPageContainer, Quasar } from 'quasar'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

import CollectionAnnotationsPage from 'src/features/annotations/concordance/CollectionAnnotationsPage.vue'
import { useAnnotationSelectionStore } from 'src/features/annotations/annotationSelectionStore'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import type { AnnotationListRow } from 'src/generated/api'

// The AI panel of the annotation workspace sidebar (#679): a conversation about the open
// annotation only, sent with its collection and id; opening another annotation stops a running
// answer and starts a new conversation, and leaving the page stops it.

const encoder = new TextEncoder()

const row = (id: string, text: string) => ({
  id, text, tagId: 't1', type: 'auto', documentId: null, chunkId: null, start: null, end: null
}) as unknown as AnnotationListRow

describe('the AI panel of the annotations sidebar', () => {
  const originalFetch = globalThis.fetch
  let chats: { body: Record<string, unknown>, signal: AbortSignal | null | undefined, controller: ReadableStreamDefaultController<Uint8Array> }[]
  let quotaRefusal = false

  beforeEach(() => {
    setActivePinia(createPinia())
    chats = []
    quotaRefusal = false
    globalThis.fetch = vi.fn(async (input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const path = new URL(String(input)).pathname
      const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } })
      if (path.endsWith('/ai/discuss_span')) {
        if (quotaRefusal) {
          return json({
            detail: 'Insufficient remaining daily AI allowance.',
            code: 'llm_quota_exhausted',
            principal: 'user',
            reset_at: '2026-12-01T00:00:00Z',
            limit_usd: 1,
            used_usd: 1
          }, 429)
        }
        let controller!: ReadableStreamDefaultController<Uint8Array>
        const body = new ReadableStream<Uint8Array>({ start (c) { controller = c } })
        chats.push({ body: JSON.parse(String(init?.body)), signal: init?.signal, controller })
        return new Response(body)
      }
      if (path.endsWith('/c1/tags')) return json([{ id: 't1', name: 'Person', color: '#ff0000', examples: [] }])
      if (path.endsWith('/annotations/documents')) return json([])
      if (path.endsWith('/annotations')) return json({ rows: [], total: 0, offset: 0, limit: 50 })
      if (path.endsWith('/annotations/facets')) return json({ population: 'filtered', self_exclusion: true, facets: [] })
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
    return { wrapper, sidebar: useRightSidebarStore(), selection: useAnnotationSelectionStore() }
  }

  const panel = () => document.body.querySelector<HTMLElement>('[data-sidebar-panel="annotation-ai"]')
  const ask = async (text: string) => {
    const input = panel()!.querySelector<HTMLTextAreaElement>('textarea')!
    input.value = text
    input.dispatchEvent(new Event('input'))
    await flushPromises()
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
    await flushPromises()
  }
  const reply = (i: number, delta: string) => chats[i].controller.enqueue(encoder.encode(JSON.stringify({ delta }) + '\n'))

  it('is available once an annotation is open and asks about exactly that annotation', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')).toMatchObject({ label: 'AI', icon: 'smart_toy', order: 2, disabled: true })

    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')?.disabled).toBe(false)
    expect(panel()?.querySelector('[data-testid="span-discussion-subject"]')?.textContent).toContain('Person')
    expect(panel()?.textContent).toContain('Karel Čapek')

    await ask('Is this a person?')
    expect(chats[0].body).toEqual({ collection_id: 'c1', span_id: 'a1', messages: [{ role: 'user', content: 'Is this a person?' }] })
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')?.busy).toBe(true)
    reply(0, 'Yes.')
    chats[0].controller.close()
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-answer"]')?.textContent).toContain('Yes.')
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')?.busy).toBe(false)
    wrapper.unmount()
  })

  it('stops a running answer and starts a new conversation when another annotation is opened', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Partial')
    await flushPromises()

    selection.focus(row('a2', 'Praha'))
    await flushPromises()
    expect(chats[0].signal?.aborted).toBe(true)
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(0)
    expect(panel()?.textContent).toContain('Praha')

    await ask('About a2')
    expect(chats[1].body).toMatchObject({ span_id: 'a2', messages: [{ role: 'user', content: 'About a2' }] })
    wrapper.unmount()
    expect(chats[1].signal?.aborted).toBe(true) // leaving the page stops it
  })

  it('explains a quota refusal and that a deleted annotation cannot be discussed', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    quotaRefusal = true
    const errors = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    await ask('Why?')
    expect(panel()?.querySelector('[role="alert"]')?.textContent).toContain("Today's AI allowance has no room for this request")
    errors.mockRestore()

    selection.focusedGone = true
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-empty"]')?.textContent).toContain('This annotation was deleted')
    wrapper.unmount()
  })
})
