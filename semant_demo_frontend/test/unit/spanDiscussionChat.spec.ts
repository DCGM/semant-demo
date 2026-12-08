import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { computed, ref } from 'vue'

import SpanDiscussionChat from 'src/features/annotations/SpanDiscussionChat.vue'
import type useSpanDiscussion from 'src/features/annotations/useSpanDiscussion'
import type { SpanChatMessage } from 'src/features/annotations/useSpanDiscussion'

// Following the end of a conversation about a span (#679 review): a streaming answer is followed
// only while the conversation is at its end; scrolled up, an arrow returns there; a new message
// scrolls to the end anyway. jsdom has no layout, so the scroll metrics are stubbed.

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
  /** A streamed answer is rendered at most every 100 ms (the pieces held back after that). */
  const rendered = async () => { await new Promise(resolve => setTimeout(resolve, 120)); await flushPromises() }
  const end = (list: HTMLElement) => list.scrollHeight - list.clientHeight
  const toEnd = (wrapper: ReturnType<typeof mount>) => wrapper.find('[data-testid="span-discussion-to-end"]')

  it('follows a streaming answer while at the end', async () => {
    const { wrapper, list, messages } = await setup()
    expect(list.scrollTop).toBe(end(list)) // a new message scrolled to the end
    const before = list.scrollTop
    messages.value[1].content += ' and more'
    await rendered()
    expect(list.scrollTop).toBeGreaterThan(before)
    expect(list.scrollTop).toBe(end(list))
    expect(toEnd(wrapper).exists()).toBe(false)
    wrapper.unmount()
  })

  it('stops following when scrolled up, offers the way back, and a new message scrolls anyway', async () => {
    const { wrapper, list, messages } = await setup()
    list.scrollTop = 10
    await wrapper.find('.conversation').trigger('scroll')
    expect(toEnd(wrapper).exists()).toBe(true)

    messages.value[1].content += ' and more'
    // The piece arrives within STREAM_RENDER_MS of "Start", so it is held back and rendered by a
    // timer: wait for it, or it lands (90 px taller) during a later step and races its check.
    await rendered()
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
    wrapper.unmount()
  })
})
