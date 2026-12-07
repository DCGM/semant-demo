import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { nextTick } from 'vue'

import SelectionActionBar from 'src/shared/ui/SelectionActionBar.vue'

const unmount: Array<() => void> = []

function mountBar (count: number, withHint = false) {
  const wrapper = mount(SelectionActionBar, {
    props: { count },
    slots: {
      default: '<button data-testid="custom-action">Custom action</button>',
      ...(withHint ? { hint: 'Owner only' } : {})
    },
    global: { plugins: [[Quasar, {}]] }
  })
  unmount.push(() => wrapper.unmount())
  return wrapper
}

const bar = () => document.body.querySelector('[data-testid="selection-action-bar"]')

afterEach(() => {
  unmount.splice(0).forEach(cleanup => cleanup())
})

describe('SelectionActionBar', () => {
  it('only appears when there is a selection and reflects count changes', async () => {
    const wrapper = mountBar(0)
    expect(bar()).toBeNull()

    await wrapper.setProps({ count: 2 })
    expect(bar()?.textContent).toContain('2 selected')
    expect(bar()?.querySelector('[data-testid="custom-action"]')).not.toBeNull()

    await wrapper.setProps({ count: 3 })
    expect(bar()?.textContent).toContain('3 selected')

    await wrapper.setProps({ count: 0 })
    // Vue Test Utils stubs Transition, so the bar is removed without a leave animation.
    await nextTick()
    expect(bar()).toBeNull()
  })

  it('announces the first selection through a live region that is always mounted', async () => {
    const wrapper = mountBar(0)
    const live = document.body.querySelector('[data-testid="selection-action-announcement"]')
    expect(live?.getAttribute('aria-live')).toBe('polite')
    expect(live?.textContent).toBe('')

    await wrapper.setProps({ count: 1 })
    // The same element, now with text: a live region created together with its text is not read out.
    expect(document.body.querySelector('[data-testid="selection-action-announcement"]')).toBe(live)
    expect(live?.textContent).toBe('1 selected')
  })

  it('exposes a labelled clear button without clearing parent state itself', async () => {
    const wrapper = mountBar(1)
    const clear = document.body.querySelector<HTMLButtonElement>('[data-testid="selection-action-clear"]')
    expect(clear?.getAttribute('aria-label')).toBe('Clear selection')
    clear?.click()
    await nextTick()
    expect(wrapper.emitted('clear')).toHaveLength(1)
    // The parent clears the selection; until its count changes the bar stays.
    expect(bar()).not.toBeNull()
  })

  it('preserves supplied actions and an optional permission explanation', () => {
    mountBar(4, true)
    expect(bar()?.getAttribute('role')).toBe('group')
    expect(bar()?.textContent).toContain('Custom action')
    expect(bar()?.textContent).toContain('Owner only')
  })
})
