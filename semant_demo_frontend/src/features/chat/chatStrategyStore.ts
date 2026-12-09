import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { useApi } from 'src/shared/api'
import { readStored, removeStored, writeStored } from 'src/shared/browserStorage'
import type { RagRouteConfig } from 'src/generated/api'

/**
 * The app-wide AI chat strategy (#986): which strategy answers a question in the side-panel
 * chats (Search, document, collection), preselected on the Chat Assistant page.
 *
 * *Standard* (`STANDARD`, the default) is each chat's own strategy (one planning call, then the
 * answer). The others are the Chat Assistant's configurations (`GET /api/rag/configurations`),
 * which the server runs within the chat's scope, without web search. Summaries and a question
 * about a selection or annotation always use Standard (the server decides; the answer says so).
 *
 * The choice is remembered per browser; a remembered id the server no longer offers falls back
 * to Standard once the list is read. Until then requests name the remembered id, which the
 * server checks (an unknown one is refused).
 */

export const STANDARD = 'standard'
export const STANDARD_NAME = 'Standard'
export const STANDARD_DESCRIPTION = 'One planning call chooses the passages, then the answer. The cheapest; ' +
  'uses your text selection or open annotation.'
const STORAGE_KEY = 'semant.chat.strategy'
/** Age after which `load()` reads the list again. */
export const MAX_AGE_MS = 5 * 60_000

export const useChatStrategyStore = defineStore('chatStrategy', () => {
  const configs = ref<RagRouteConfig[]>([])
  const loaded = ref(false)
  const failed = ref(false)
  const stored = ref<string>(readStored(STORAGE_KEY) ?? STANDARD)
  /** The Settings dialog is open (opened from the drawer or a chat panel). */
  const settingsOpen = ref(false)
  let loadedAt = 0
  let loading: Promise<void> | null = null

  /** The strategy in effect: the remembered one when offered (or before the list is read), else Standard. */
  const selected = computed<string>({
    get: () => stored.value === STANDARD || !loaded.value || configs.value.some(c => c.id === stored.value)
      ? stored.value
      : STANDARD,
    set: (id) => {
      stored.value = id
      if (id === STANDARD) removeStored(STORAGE_KEY)
      else writeStored(STORAGE_KEY, id)
    }
  })

  const selectedConfig = computed<RagRouteConfig | null>(() =>
    configs.value.find(c => c.id === selected.value) ?? null)

  /** The name shown for `id` (an answer's `strategy`, or the selection); the id until the list is read. */
  function nameOf (id: string | null | undefined): string {
    if (!id || id === STANDARD) return STANDARD_NAME
    return configs.value.find(c => c.id === id)?.name ?? id
  }

  async function read (): Promise<void> {
    try {
      configs.value = await useApi().default.getAvalaibleRagConfigurationsApiRagConfigurationsGet()
      loaded.value = true
      failed.value = false
      loadedAt = Date.now()
    } catch (e) {
      console.warn('Could not load the chat strategies', e)
      failed.value = true
    } finally {
      loading = null
    }
  }

  /** Read the list unless it was read in the last `MAX_AGE_MS`; concurrent calls share one request. */
  async function load (): Promise<void> {
    if (loaded.value && Date.now() - loadedAt < MAX_AGE_MS) return
    await (loading ??= read())
  }

  /** The `strategy` to send with a side-panel chat question: undefined for Standard. */
  function requestStrategy (): string | undefined {
    return selected.value === STANDARD ? undefined : selected.value
  }

  return { configs, loaded, failed, selected, selectedConfig, settingsOpen, nameOf, load, requestStrategy }
})

/**
 * What a page with an AI Chat panel needs of the setting: the props of `ScopedChatPanel`
 * (`strategy-name`, `answered-by`, `@change-strategy`) and the `strategy` option of `useScopedChat`.
 * Reads the strategies once the page is set up.
 */
export function useChatStrategy () {
  const store = useChatStrategyStore()
  void store.load()
  return {
    panel: computed(() => ({
      strategyName: store.nameOf(store.selected),
      answeredBy: store.nameOf,
      onChangeStrategy: () => { store.settingsOpen = true }
    })),
    requestStrategy: () => store.requestStrategy()
  }
}
