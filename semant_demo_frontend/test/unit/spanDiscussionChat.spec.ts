import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { computed, ref } from 'vue'

import SpanDiscussionChat from 'src/features/annotations/SpanDiscussionChat.vue'
import type useSpanDiscussion from 'src/features/annotations/useSpanDiscussion'
import type { SpanChatMessage } from 'src/features/annotations/useSpanDiscussion'

// Following the end of a conversation about a span (#679 review): a streaming answer is followed
// only while the conversation is at its end; scrolled up, an arrow returns there; a new message
// scrolls to the end anyway. jsdom has no layout, so the scroll metrics are stubbed; the clock is
// faked, so the component's render throttle is controlled, never waited out.

function fakeDiscussion () {
  const messages = ref<SpanChatMessage[]>([])
  const streaming = ref(false)
  const context = ref({ collectionId: 'c1', spanId: 's1' })
  return {
    messages,
    streaming,
    discussion: {
      messages,
      isStreaming: computed(() => streaming.value),
      error: computed(() => null),
      context: computed(() => context.value),
      reset: () => undefined,
      cancel: () => undefined,
      send: async () => undefined
    } as unknown as ReturnType<typeof useSpanDiscussion>
  }
}

/** A scroll container `clientHeight` tall whose content grows with its rendered text (as layout
 * would: only once the DOM is updated). */
function stubScroll (el: HTMLElement, clientHeight = 100) {
  let top = 0
  const height = () => clientHeight + 10 * (el.textContent ?? '').length
  Object.defineProperty(el, 'clientHeight', { configurable: true, get: () => clientHeight })
  Object.defineProperty(el, 'scrollHeight', { configurable: true, get: height })
  Object.defineProperty(el, 'scrollTop', {
    configurable: true,
    get: () => top,
    set: (v: number) => { top = Math.max(0, Math.min(v, height() - clientHeight)) }
  })
}

describe('SpanDiscussionChat scrolling', () => {
  // The clock stands still: Vue skips a handler attached at the same Date.now() as the event, so an
  // event that bubbles through several Vue listeners needs vi.advanceTimersByTime(1) before it.
  beforeEach(() => { vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] }) })
  // One hook, so the order is explicit: unmount (also after a failed check) on the fake clock, then
  // restore the real one, even if unmounting throws.
  enableAutoUnmount(unmountAll => afterEach(() => {
    try { unmountAll() } finally { vi.useRealTimers() }
  }))

  async function setup () {
    const { messages, streaming, discussion } = fakeDiscussion()
    const wrapper = mount(SpanDiscussionChat, { props: { discussion }, global: { plugins: [Quasar] }, attachTo: document.body })
    const list = wrapper.find('.conversation').element as HTMLElement
    stubScroll(list)
    messages.value = [{ role: 'user', content: 'Q' }, { role: 'assistant', content: 'Start' }]
    streaming.value = true
    await flushPromises()
    return { wrapper, list, messages }
  }
  /** SpanDiscussionChat's STREAM_RENDER_MS (a copy: change both): it renders a streamed answer at
   * most this often. Checked here, never waited out: the clock is fake. */
  const STREAM_RENDER_MS = 100
  /** The streamed `piece` is held back until the throttle window has passed, and rendered then.
   * The window counts from the answer's last render: the clock must not move between that render
   * and this call (no vi.advanceTimersByTime in between). */
  const rendered = async (list: HTMLElement, piece: string) => {
    await flushPromises()
    expect(list.textContent).not.toContain(piece)
    vi.advanceTimersByTime(STREAM_RENDER_MS - 1)
    await flushPromises()
    expect(list.textContent).not.toContain(piece) // still within the window
    vi.advanceTimersByTime(1)
    await flushPromises()
    expect(list.textContent).toContain(piece)
  }
  const end = (list: HTMLElement) => list.scrollHeight - list.clientHeight
  const toEnd = (wrapper: ReturnType<typeof mount>) => wrapper.find('[data-testid="span-discussion-to-end"]')

  it('follows a streaming answer while at the end', async () => {
    const { wrapper, list, messages } = await setup()
    expect(list.scrollTop).toBe(end(list)) // a new message scrolled to the end
    const before = list.scrollTop
    messages.value[1].content += ' and more'
    await rendered(list, 'and more')
    expect(list.scrollTop).toBeGreaterThan(before)
    expect(list.scrollTop).toBe(end(list))
    expect(toEnd(wrapper).exists()).toBe(false)
  })

  it('stops following when scrolled up, offers the way back, and a new message scrolls anyway', async () => {
    const { wrapper, list, messages } = await setup()
    list.scrollTop = 10
    await wrapper.find('.conversation').trigger('scroll')
    expect(toEnd(wrapper).exists()).toBe(true)

    messages.value[1].content += ' and more'
    // Held back (the clock has not moved since "Start"): render it, so the check below runs after
    // the conversation has grown, as it would for a user reading earlier messages.
    await rendered(list, 'and more')
    expect(list.scrollTop).toBe(10) // left where the user reads
    expect(toEnd(wrapper).exists()).toBe(true)

    await toEnd(wrapper).trigger('click')
    expect(list.scrollTop).toBe(end(list))
    expect(toEnd(wrapper).exists()).toBe(false)

    list.scrollTop = 0
    await wrapper.find('.conversation').trigger('scroll')
    messages.value.push({ role: 'user', content: 'Next?' })
    await flushPromises()
    expect(list.scrollTop).toBe(end(list))
  })
})
