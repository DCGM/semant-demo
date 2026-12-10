import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, KeepAlive, nextTick, reactive, ref } from 'vue'

import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'

const panel = (id: string, order = 0) => ({ id, label: `Label ${id}`, icon: 'star', order })

describe('rightSidebarStore', () => {
  beforeEach(() => { setActivePinia(createPinia()) })

  it('shows the lowest order until a panel is chosen, and falls back when the active one goes', () => {
    const sidebar = useRightSidebarStore()
    expect(sidebar.hasPanels).toBe(false)

    // Panels register in Vue's mount order, not in `order` (Search's Chat mounts before Summary).
    const removeChat = sidebar.register(panel('chat', 0.5))
    const removeSummary = sidebar.register(panel('summary', 0))
    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['summary', 'chat'])
    expect(sidebar.activePanelId).toBe('summary')

    removeSummary()
    expect(sidebar.activePanelId).toBe('chat')
    removeChat()
    expect([sidebar.hasPanels, sidebar.activePanelId]).toEqual([false, null])
  })

  it('keeps a disabled panel on the rail but never shows or selects it', async () => {
    const sidebar = useRightSidebarStore()
    const first = reactive({ ...panel('first', 0), disabled: true })
    sidebar.register(first)
    sidebar.register(panel('second', 1))
    expect(sidebar.sortedPanels.map((p) => [p.id, p.disabled])).toEqual([['first', true], ['second', false]])
    expect(sidebar.activePanelId).toBe('second')
    sidebar.activate('first')
    expect([sidebar.activePanelId, sidebar.open]).toEqual(['second', false])

    first.disabled = false
    await nextTick()
    sidebar.activate('first')
    expect(sidebar.activePanelId).toBe('first')
    first.disabled = true // e.g. the open row was closed: the panel gives way
    await nextTick()
    expect(sidebar.activePanelId).toBe('second')
  })

  it('does not default to a notDefault panel while another one can be shown', async () => {
    const sidebar = useRightSidebarStore()
    const chat = reactive({ ...panel('chat', 0), notDefault: true })
    sidebar.register(chat)
    expect(sidebar.activePanelId).toBe('chat') // the only one
    const stats = reactive({ ...panel('stats', 1), disabled: false })
    sidebar.register(stats)
    expect(sidebar.activePanelId).toBe('stats')
    sidebar.select('chat')
    expect(sidebar.activePanelId).toBe('chat') // chosen, it is shown
    chat.notDefault = false
    stats.disabled = true
    await nextTick()
    expect(sidebar.activePanelId).toBe('chat')
  })

  it('shows no panel while every registered panel is disabled', async () => {
    const sidebar = useRightSidebarStore()
    const only = reactive({ ...panel('only', 0), disabled: true })
    sidebar.register(only)
    expect([sidebar.activePanelId, sidebar.activePanel]).toEqual([null, null])
    only.disabled = false
    await nextTick()
    expect(sidebar.activePanelId).toBe('only')
  })

  it('keeps a chosen panel when a lower-ordered one registers later', () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('a', 0))
    sidebar.register(panel('b', 1))

    sidebar.select('b') // the user, the page, or a kept-alive page restoring its active panel
    sidebar.register(panel('c', -1))

    expect([sidebar.activePanelId, sidebar.open]).toEqual(['b', false])
  })

  it('refuses a duplicate id without letting the duplicate remove the original', () => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('summary'))
    const removeDuplicate = sidebar.register(panel('summary'))
    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['summary'])

    removeDuplicate()

    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['summary'])
  })

  it('activate opens the sidebar on a registered panel only', () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('a'))
    sidebar.register(panel('b'))
    sidebar.miniState = true

    sidebar.activate('b')
    expect([sidebar.activePanelId, sidebar.open, sidebar.miniState]).toEqual(['b', true, false])
    sidebar.activate('missing')
    expect(sidebar.activePanelId).toBe('b')
  })

  it('marks no rail icon while collapsed with nothing chosen (#898)', async () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('stats', 0))
    sidebar.register(panel('export', 1))
    sidebar.open = true
    sidebar.miniState = true // e.g. the annotation workspace starts collapsed
    await nextTick()
    // the default is what an expanded sidebar would show, but it is not marked
    expect([sidebar.activePanelId, sidebar.markedPanelId]).toEqual(['stats', null])

    sidebar.activate('export') // a click on a rail icon
    expect([sidebar.miniState, sidebar.activePanelId, sidebar.markedPanelId]).toEqual([false, 'export', 'export'])
    sidebar.miniState = true
    expect(sidebar.markedPanelId).toBe('export')
  })

  it('marks the default panel once the expanded sidebar has shown it (#898)', async () => {
    const sidebar = useRightSidebarStore()
    const stats = reactive({ ...panel('stats', 0), busy: false })
    sidebar.register(stats)
    sidebar.register(panel('export', 1))
    sidebar.open = true
    sidebar.miniState = true
    await nextTick()
    sidebar.toggleMiniState() // the double chevron
    expect(sidebar.markedPanelId).toBe('stats')
    await nextTick()
    sidebar.toggleMiniState()
    stats.busy = true // other panel changes keep the mark
    await nextTick()
    expect([sidebar.activePanelId, sidebar.markedPanelId]).toEqual(['stats', 'stats'])
  })

  it('keeps the seen default marked when a later panel registers, also after the header toggle (#898)', () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('stats', 0))
    sidebar.toggleOpen() // the header's toggle (phones)
    expect(sidebar.markedPanelId).toBe('stats')
    sidebar.toggleOpen()
    sidebar.register(panel('export', 1)) // the default stays, so does its mark
    expect([sidebar.activePanelId, sidebar.markedPanelId]).toEqual(['stats', 'stats'])
    sidebar.register(panel('first', -1)) // a new default the user has not seen is not marked
    expect([sidebar.activePanelId, sidebar.markedPanelId]).toEqual(['first', null])
  })

  it('does not mark the default when the page collapses a sidebar that started expanded (#898)', async () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('stats', 0))
    sidebar.open = true // the shell opens it on a wide screen
    await nextTick()
    expect(sidebar.markedPanelId).toBe('stats') // shown, so marked
    sidebar.miniState = true // then the page starts it collapsed
    await nextTick()
    expect(sidebar.markedPanelId).toBe(null)
  })

  it('keeps the default marked when the user collapses a sidebar that started expanded (#898)', async () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('chat', 0))
    sidebar.register(panel('detail', 1))
    sidebar.open = true // Search, RAG: open and expanded from the start
    await nextTick()
    sidebar.toggleMiniState() // the user collapses it with the double chevron
    expect([sidebar.miniState, sidebar.markedPanelId]).toEqual([true, 'chat'])
  })

  it('unmarks when a chosen panel gives way to an unseen default while collapsed (#898)', async () => {
    const sidebar = useRightSidebarStore()
    sidebar.register(panel('stats', 0))
    const removeDetail = sidebar.register(panel('detail', 1))
    sidebar.activate('detail')
    sidebar.miniState = true
    await nextTick()
    removeDetail()
    expect([sidebar.activePanelId, sidebar.markedPanelId]).toEqual(['stats', null])
  })

  it('forgets the mini state when the last panel goes', () => {
    const sidebar = useRightSidebarStore()
    const remove = sidebar.register(panel('a'))
    sidebar.toggleMiniState()
    remove()
    expect(sidebar.miniState).toBe(false)
  })
})

describe('RightSidebarPanel', () => {
  beforeEach(() => { setActivePinia(createPinia()) })

  // Two "pages" with their own panels and their own context (a prop they pass to the tool).
  const Tool = defineComponent({
    props: { context: { type: String, required: true } },
    emits: ['act'],
    setup: (props, { emit }) => () => h('button', { onClick: () => emit('act', props.context) }, `tool for ${props.context}`)
  })

  function mountShell () {
    const target = document.createElement('div')
    document.body.appendChild(target)
    useRightSidebarStore().targetEl = target
    return target
  }

  it('renders the page\'s tool in the sidebar with the context the page passes', async () => {
    const target = mountShell()
    const acted: string[] = []
    const context = ref('search 1')
    const Page = defineComponent({
      setup: () => () => h(RightSidebarPanel, { id: 'summary', label: 'Summary', icon: 'star' }, {
        default: () => h(Tool, { context: context.value, onAct: (c: string) => acted.push(c) })
      })
    })
    const wrapper = mount(Page, { global: { plugins: [[Quasar, {}]] } })
    await nextTick()

    expect(useRightSidebarStore().sortedPanels.map((p) => p.id)).toEqual(['summary'])
    expect(target.textContent).toBe('tool for search 1')

    context.value = 'search 2'
    await nextTick()
    expect(target.textContent).toBe('tool for search 2')
    target.querySelector('button')!.click()
    expect(acted).toEqual(['search 2']) // the tool talks to its page, not to the sidebar

    wrapper.unmount()
    expect(useRightSidebarStore().hasPanels).toBe(false)
    expect(target.textContent).toBe('')
  })

  it('switches panels when the user moves to another page', async () => {
    const target = mountShell()
    const page = (id: string) => defineComponent({
      setup: () => () => h(RightSidebarPanel, { id, label: id, icon: 'star' }, {
        default: () => h(Tool, { context: id })
      })
    })
    const currentPage = ref<'search' | 'document'>('search')
    const SearchPage = page('search-summary')
    const DocumentPage = page('document-notes')
    const App = defineComponent({
      setup: () => () => h(currentPage.value === 'search' ? SearchPage : DocumentPage)
    })
    mount(App, { global: { plugins: [[Quasar, {}]] } })
    await nextTick()
    const sidebar = useRightSidebarStore()
    expect([sidebar.activePanelId, target.textContent]).toEqual(['search-summary', 'tool for search-summary'])

    currentPage.value = 'document'
    await nextTick()
    await nextTick()

    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['document-notes'])
    expect([sidebar.activePanelId, target.textContent]).toEqual(['document-notes', 'tool for document-notes'])
  })

  it('keeps an inactive panel mounted but hidden', async () => {
    const target = mountShell()
    const Page = defineComponent({
      setup: () => () => [
        h(RightSidebarPanel, { id: 'a', label: 'A', icon: 'star' }, { default: () => h(Tool, { context: 'a' }) }),
        h(RightSidebarPanel, { id: 'b', label: 'B', icon: 'star' }, { default: () => h(Tool, { context: 'b' }) })
      ]
    })
    mount(Page, { global: { plugins: [[Quasar, {}]] } })
    await nextTick()
    useRightSidebarStore().activate('b')
    await nextTick()

    const panels = Array.from(target.querySelectorAll<HTMLElement>('[data-sidebar-panel]'))
    expect(panels.map((p) => [p.dataset.sidebarPanel, p.style.display])).toEqual([['a', 'none'], ['b', '']])
  })

  it('follows the label and busy state of the page and lays out a fill panel', async () => {
    const target = mountShell()
    const busy = ref(false)
    const Page = defineComponent({
      setup: () => () => [
        h(RightSidebarPanel, { id: 'a', label: 'A', icon: 'star', busy: busy.value, fill: true }, { default: () => h(Tool, { context: 'a' }) }),
        h(RightSidebarPanel, { id: 'b', label: 'B', icon: 'star', order: 1 }, { default: () => h(Tool, { context: 'b' }) })
      ]
    })
    mount(Page, { global: { plugins: [[Quasar, {}]] } })
    await nextTick()
    const sidebar = useRightSidebarStore()
    expect(sidebar.sortedPanels.map((p) => p.busy)).toEqual([false, false])

    busy.value = true
    await nextTick()
    expect(sidebar.sortedPanels.map((p) => p.busy)).toEqual([true, false])

    const panels = Array.from(target.querySelectorAll<HTMLElement>('[data-sidebar-panel]'))
    expect(panels.map((p) => p.classList.contains('sidebar-panel--fill'))).toEqual([true, false])
  })

  it('leaves the sidebar while its page is kept alive but hidden, and returns as it was (#545)', async () => {
    const target = mountShell()
    const sidebar = useRightSidebarStore()
    const Search = defineComponent({
      name: 'SearchLike',
      setup: () => () => h('div', [
        h(RightSidebarPanel, { id: 'summary', label: 'Summary', icon: 'star', order: 0 }, { default: () => h(Tool, { context: 'summary' }) }),
        h(RightSidebarPanel, { id: 'context', label: 'Context', icon: 'star', order: 1 }, { default: () => h(Tool, { context: 'context' }) })
      ])
    })
    const Document = defineComponent({
      name: 'DocumentLike',
      setup: () => () => h(RightSidebarPanel, { id: 'metadata', label: 'Document', icon: 'star' }, { default: () => h(Tool, { context: 'metadata' }) })
    })
    const shownPage = ref<'search' | 'document'>('search')
    // As MainLayout: the kept page in KeepAlive, the other one beside it.
    const Layout = defineComponent({
      setup: () => () => [
        h(KeepAlive, null, [shownPage.value === 'search' ? h(Search, { key: 'search' }) : null]),
        shownPage.value === 'document' ? h(Document) : null
      ]
    })
    mount(Layout, { global: { plugins: [[Quasar, {}]] } })
    await nextTick()
    sidebar.activate('context')
    await nextTick()
    expect(target.textContent).toContain('tool for context')

    shownPage.value = 'document'
    await nextTick()
    await nextTick()
    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['metadata'])
    expect(sidebar.activePanelId).toBe('metadata')
    expect(target.textContent).toBe('tool for metadata')

    shownPage.value = 'search'
    await nextTick()
    await nextTick()
    expect(sidebar.sortedPanels.map((p) => p.id)).toEqual(['summary', 'context'])
    expect(sidebar.activePanelId).toBe('context')
    expect(target.textContent).toContain('tool for context')
    expect(target.textContent).not.toContain('metadata')
  })
})
