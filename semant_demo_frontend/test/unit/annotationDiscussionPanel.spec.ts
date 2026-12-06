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
import { clearUserScopedState } from 'src/app/session'
import { useUserStore } from 'src/features/auth/userStore'
import ConcordanceFilterChips from 'src/features/annotations/concordance/ConcordanceFilterChips.vue'

// The AI panel of the annotation workspace sidebar (#679): a conversation about the open
// annotation only, sent with its collection and id; opening another annotation stops a running
// answer, and each annotation's conversation is kept while the page is open; leaving the page
// stops it. Answers are Markdown, rendered without raw HTML.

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
  /** A complete reply ends with `{"done": true}`. */
  const finish = (i: number) => { chats[i].controller.enqueue(encoder.encode('{"done": true}\n')); chats[i].controller.close() }
  const answers = () => Array.from(panel()!.querySelectorAll('[data-testid="span-discussion-answer"] .msg-content')).map(e => e.textContent?.trim())
  const edited = () => panel()?.querySelector('[data-testid="span-discussion-edited"]') ?? null

  it('is available once an annotation is open and asks about exactly that annotation', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')).toMatchObject({ label: 'AI Chat', icon: 'forum', order: 2, disabled: true })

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
    finish(0)
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-answer"]')?.textContent).toContain('Yes.')
    expect(sidebar.sortedPanels.find(p => p.id === 'annotation-ai')?.busy).toBe(false)
    wrapper.unmount()
  })

  it('stops a running answer when another annotation is opened and keeps a conversation per annotation', async () => {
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

    // Back to a1: its conversation, with what had arrived, continues.
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    expect(chats[1].signal?.aborted).toBe(true)
    expect(answers()).toEqual(['Partial'])
    // what arrived of an answer cut off by the switch is marked as such
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-stopped"]')).toHaveLength(1)
    await ask('And now?')
    expect(chats[2].body).toMatchObject({
      span_id: 'a1',
      messages: [{ role: 'user', content: 'About a1' }, { role: 'assistant', content: 'Partial' }, { role: 'user', content: 'And now?' }]
    })
    reply(2, 'Done.')
    finish(2)
    await flushPromises()

    // a2's question is kept too; a new conversation forgets a1's.
    selection.focus(row('a2', 'Praha'))
    await flushPromises()
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(1)
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    expect(answers()).toEqual(['Partial', 'Done.'])
    panel()!.querySelector<HTMLElement>('[data-testid="span-discussion-new"]')!.click()
    await flushPromises()
    selection.focus(row('a2', 'Praha'))
    await flushPromises()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    expect(answers()).toEqual([])
    wrapper.unmount()
  })

  it('stops a running answer when the page is left', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    wrapper.unmount()
    expect(chats[0].signal?.aborted).toBe(true)
  })

  it('offers suggested questions in an empty conversation only; one is sent as written', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    const suggestions = () => Array.from(panel()!.querySelectorAll<HTMLElement>('[data-testid="span-discussion-suggestion"]'))
    expect(suggestions()).toHaveLength(4)
    const prompt = suggestions()[2].textContent!.trim()
    expect(prompt).toMatch(/boundaries/)
    suggestions()[2].click()
    await flushPromises()
    expect(chats[0].body).toMatchObject({ messages: [{ role: 'user', content: prompt }] })
    expect(suggestions()).toHaveLength(0)
    reply(0, 'They are right.')
    finish(0)
    await flushPromises()
    expect(suggestions()).toHaveLength(0) // not after an answer either
    panel()!.querySelector<HTMLElement>('[data-testid="span-discussion-new"]')!.click()
    await flushPromises()
    expect(suggestions()).toHaveLength(4)
    wrapper.unmount()
  })

  it('renders the answer as Markdown without its raw HTML', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('Why?')
    reply(0, '**Yes**, a person.\n\n- name <img src=x onerror="alert(1)">')
    finish(0)
    await flushPromises()
    const answer = panel()!.querySelector('[data-testid="span-discussion-answer"]')!
    expect(answer.querySelector('strong')?.textContent).toBe('Yes')
    expect(answer.querySelector('li')?.textContent).toContain('<img src=x')
    expect(answer.querySelector('img')).toBeNull()
    wrapper.unmount()
  })

  it('explains a quota refusal', async () => {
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
    wrapper.unmount()
  })

  it('keeps the conversation of an annotation that left the page and continues it when it is back', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Partial')
    await flushPromises()

    // An edit took it out of the filters (or it was deleted): the answer stops, nothing to ask about.
    selection.focusedGone = true
    await flushPromises()
    expect(chats[0].signal?.aborted).toBe(true)
    expect(panel()?.querySelector('[data-testid="span-discussion-empty"]')?.textContent)
      .toContain('it was deleted, or an edit took it out of these filters or moved it to another page')

    // Read again (readFocused) or opened again: its conversation continues.
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    expect(answers()).toEqual(['Partial'])
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-stopped"]')).toHaveLength(1)
    wrapper.unmount()
  })

  it.each([
    ['retagged', { tagId: 't2' }],
    ['given other boundaries', { start: 0, end: 5 }]
  ])('starts a new conversation, with a notice, when the open annotation is %s', async (_, edit) => {
    const { wrapper, sidebar, selection } = await mountPage()
    const original = { ...row('a1', 'Karel Čapek'), chunkId: 'ch1', start: 0, end: 11 } as AnnotationListRow
    selection.focus(original)
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Partial')
    await flushPromises()

    selection.focused = { ...original, ...edit } as AnnotationListRow
    await flushPromises()
    expect(chats[0].signal?.aborted).toBe(true)
    // A late reply about the previous version is not shown either.
    reply(0, ' late')
    finish(0)
    await flushPromises()
    expect(answers()).toEqual([])
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(0)
    expect(edited()?.textContent).toContain('The annotation was edited')

    await ask('And now?')
    expect(chats[1].body).toMatchObject({ span_id: 'a1', messages: [{ role: 'user', content: 'And now?' }] })
    expect(edited()).toBeNull()
    // A review decision is not a new version: the conversation stays.
    selection.focused = { ...selection.focused!, type: 'pos' } as AnnotationListRow
    await flushPromises()
    expect(chats[1].signal?.aborted).toBe(false)
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(1)
    wrapper.unmount()
  })

  it('forgets the conversations and drops late replies when the session ends', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Private answer')
    await flushPromises()

    clearUserScopedState() // sign-out or another account
    await flushPromises()
    reply(0, ' late')
    finish(0)
    await flushPromises()

    // The same annotation opened under the next session: nothing of the old one.
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(0)
    expect(answers()).toEqual([])
    expect(edited()).toBeNull()
    wrapper.unmount()
  })

  it('marks an answer cut off without its end as interrupted', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('Why?')
    reply(0, 'Because')
    chats[0].controller.close()
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-interrupted"]')?.textContent).toContain('Interrupted')
    expect(panel()?.querySelector('[role="alert"]')?.textContent).toContain('The answer was interrupted.')
    wrapper.unmount()
  })
  it('does not offer a conversation about an annotation whose source left the collection', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Answer')
    finish(0)
    await flushPromises()

    // Its document was removed from the collection: the backend would refuse every question.
    selection.focused = { ...selection.focused!, documentAvailable: false } as AnnotationListRow
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-empty"]')?.textContent)
      .toContain('The source of this annotation is no longer available in this collection')
    expect(panel()?.querySelector('textarea')).toBeNull()
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-suggestion"]')).toHaveLength(0)

    // The source is back: its conversation continues.
    selection.focused = { ...selection.focused!, documentAvailable: true } as AnnotationListRow
    await flushPromises()
    expect(answers()).toEqual(['Answer'])
    wrapper.unmount()
  })

  it('forgets the conversations when the signed-in user changes on the same annotation', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    const user = useUserStore()
    user.user = { id: 'u1' } as typeof user.user
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('About a1')
    reply(0, 'Private answer')
    finish(0)
    await flushPromises()

    user.user = { id: 'u2' } as typeof user.user
    await flushPromises()
    expect(panel()?.querySelectorAll('[data-testid="span-discussion-question"]')).toHaveLength(0)
    await ask('Mine')
    expect(chats[1].body).toMatchObject({ messages: [{ role: 'user', content: 'Mine' }] })
    wrapper.unmount()
  })

  it.each([
    ['closed', { open: false, miniState: false }],
    ['a rail', { open: true, miniState: true }]
  ])('shows the opened row\'s Annotation, not the AI Chat, when the sidebar is %s', async (_, state) => {
    const { wrapper, sidebar, selection } = await mountPage()
    const open = (r: AnnotationListRow) => wrapper.findComponent(ConcordanceFilterChips).vm.$emit('open', r)
    open(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.open = true
    sidebar.miniState = false
    sidebar.activate('annotation-ai')
    await flushPromises()
    open(row('a2', 'Praha')) // the AI Chat in view stays
    await flushPromises()
    expect(sidebar.activePanelId).toBe('annotation-ai')

    Object.assign(sidebar, state)
    await flushPromises()
    open(row('a1', 'Karel Čapek'))
    await flushPromises()
    expect(selection.focused?.id).toBe('a1')
    expect(sidebar.activePanelId).toBe('annotation-context')
    wrapper.unmount()
  })

  it('announces a finished answer once instead of reading the conversation as it streams', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    const announcement = () => panel()!.querySelector('[data-testid="span-discussion-announcement"]')!
    expect(panel()!.querySelector('.conversation')?.getAttribute('aria-live')).toBeNull()

    await ask('Why?')
    reply(0, 'A person')
    await flushPromises()
    expect(announcement().textContent).toBe('')
    expect(panel()!.querySelector('[data-testid="span-discussion-answer"] .msg-content')?.getAttribute('aria-busy')).toBe('true')
    reply(0, ', a writer.')
    finish(0)
    await flushPromises()
    expect(announcement().textContent).toBe('Answer: A person, a writer.')
    expect(answers()).toEqual(['A person, a writer.']) // rendered whole once it ends
    wrapper.unmount()
  })

  it('marks a question whose answer was stopped before any text, and sends it no more', async () => {
    const { wrapper, sidebar, selection } = await mountPage()
    selection.focus(row('a1', 'Karel Čapek'))
    await flushPromises()
    sidebar.activate('annotation-ai')
    await flushPromises()
    await ask('First')
    panel()!.querySelector<HTMLElement>('[aria-label="Stop generating"]')!.click()
    chats[0].controller.close()
    await flushPromises()
    expect(panel()?.querySelector('[data-testid="span-discussion-stopped"]')?.textContent?.trim()).toBe('Stopped before any answer.')

    await ask('Second')
    expect(chats[1].body).toMatchObject({ messages: [{ role: 'user', content: 'Second' }] })
    wrapper.unmount()
  })
})
