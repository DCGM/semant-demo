import { defineStore } from 'pinia'
import { computed, ref, shallowRef, watch } from 'vue'

export interface RightSidebarPanelInfo {
  id: string
  label: string
  icon: string
  order: number
  // work of the panel is under way (shown on its rail icon)
  busy?: boolean
  // the panel stays on the rail but cannot be shown now (it has nothing to show yet)
  disabled?: boolean
  // enabled, but the default panel only when no other enabled panel can be
  notDefault?: boolean
}

interface RegisteredPanel {
  // kept by reference: a reactive object passed by the panel updates its label, icon,
  // order and busy state
  panel: RightSidebarPanelInfo
  owner: symbol
}

/**
 * App-shell state of the right sidebar (RightSidebar.vue): which panels are registered,
 * which one is shown, open/mini state and the element panels are rendered into. Pages
 * contribute panels through RightSidebarPanel.vue. Feature/business state (search
 * results, summaries, documents...) does not belong here: panels get it from their page
 * through props.
 */
export const useRightSidebarStore = defineStore('rightSidebar', () => {
  const panels = ref<RegisteredPanel[]>([])
  const activePanelId = ref<string | null>(null)
  // Until a panel is chosen (`select`/`activate`: the user, the page or a kept-alive page
  // restoring its panel), the active panel is the default one: the lowest `order` among the
  // enabled panels, whatever order they registered in (Vue mounts panels in its own order).
  let activeIsDefault = true
  // The rail may mark the active panel even while collapsed (#898): it was chosen, or (the
  // default one) the user saw it expanded and toggled the sidebar. Not when the sidebar
  // started expanded and the page collapsed it (the annotation workspace, collection pages).
  const markable = ref(false)
  const open = ref(false)
  const miniState = ref(false)
  // the panel area is visible (not only the rail)
  const expanded = computed(() => open.value && !miniState.value)
  // element the panels teleport their content into; set by the shell once mounted
  const targetEl = shallowRef<HTMLElement | null>(null)

  const sortedPanels = computed<RightSidebarPanelInfo[]>(() =>
    panels.value
      .map(({ panel: { id, label, icon, order, busy, disabled, notDefault } }) =>
        ({ id, label, icon, order, busy: busy ?? false, disabled: disabled ?? false, notDefault: notDefault ?? false }))
      .sort((a, b) => a.order - b.order)
  )
  // the panel shown when none is chosen, or when the chosen one cannot be shown
  // (none when every panel is disabled: a disabled panel is never active)
  const fallbackId = () => (sortedPanels.value.find(p => !p.disabled && !p.notDefault) ??
    sortedPanels.value.find(p => !p.disabled))?.id ?? null
  const hasPanels = computed(() => panels.value.length > 0)
  const activePanel = computed(() => sortedPanels.value.find(p => p.id === activePanelId.value) ?? null)
  // The panel the rail marks as active (#898): none while the sidebar is collapsed and no
  // panel was chosen, so the rail does not look as if the default panel had been picked.
  // Once the user expanded or collapsed the sidebar on the default panel, it is marked.
  const markedPanelId = computed(() => expanded.value || markable.value ? activePanelId.value : null)

  // a default panel the user already saw expanded stays marked
  function useDefault () {
    const id = fallbackId()
    const seen = activeIsDefault && markable.value && activePanelId.value === id
    activePanelId.value = id
    activeIsDefault = true
    markable.value = seen
  }

  // The user toggled the sidebar: if it was expanded before or after, they saw its panel,
  // which is from then on marked on the rail.
  function userToggled (wasExpanded: boolean) {
    if ((wasExpanded || expanded.value) && activePanelId.value !== null) markable.value = true
  }

  /**
   * Adds a panel; returns the function that removes it again. A second panel with an id
   * that is already shown is refused (with a warning), and its unregister does nothing,
   * so it cannot remove the first one.
   */
  function register (panel: RightSidebarPanelInfo): () => void {
    if (panels.value.some(p => p.panel.id === panel.id)) {
      console.warn(`Right sidebar panel "${panel.id}" is already registered.`)
      return () => undefined
    }
    const owner = Symbol(panel.id)
    panels.value.push({ panel, owner })
    if (activePanelId.value === null || activeIsDefault) {
      useDefault()
    }
    return () => unregister(owner)
  }

  function unregister (owner: symbol) {
    const removed = panels.value.find(p => p.owner === owner)
    if (!removed) return
    panels.value = panels.value.filter(p => p.owner !== owner)
    if (activePanelId.value === removed.panel.id) {
      useDefault()
    }
    if (!hasPanels.value) {
      // the state is not remembered between pages
      miniState.value = false
    }
  }

  // shows the panel without opening the sidebar; a panel registered later no longer replaces it
  function select (id: string) {
    if (!panels.value.some(p => p.panel.id === id && !p.panel.disabled)) return
    activePanelId.value = id
    activeIsDefault = false
    markable.value = true
  }

  // brings the panel to front and makes sure it is visible
  function activate (id: string) {
    if (!panels.value.some(p => p.panel.id === id && !p.panel.disabled)) return
    select(id)
    open.value = true
    miniState.value = false
  }

  // a panel that becomes disabled while shown gives way; one that is enabled while no panel
  // was chosen becomes the default if it is the first
  watch(sortedPanels, () => {
    const active = sortedPanels.value.find(p => p.id === activePanelId.value)
    if (!active || active.disabled || activeIsDefault) {
      useDefault()
    }
  })

  function toggleOpen () {
    const wasExpanded = expanded.value
    open.value = !open.value
    userToggled(wasExpanded)
  }

  function toggleMiniState () {
    const wasExpanded = expanded.value
    miniState.value = !miniState.value
    userToggled(wasExpanded)
  }

  return {
    sortedPanels,
    hasPanels,
    activePanelId,
    activePanel,
    markedPanelId,
    open,
    miniState,
    targetEl,
    register,
    select,
    activate,
    toggleOpen,
    toggleMiniState
  }
})
