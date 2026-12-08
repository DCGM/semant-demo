import { computed, ref } from 'vue'
import { createContextGuard } from 'src/shared/api'
import useSpanDiscussion, { type Discussion, type DiscussionEndpoint } from './useSpanDiscussion'

/** Which annotations a set conversation of the workspace's *AI Chat* is about (#978). */
export type SetScope = 'selection' | 'filters'

/** How the set was resolved (#664): every match, or a ranked top `k`. */
export interface SetResult {
  kind: 'complete' | 'top_k'
  mode?: string
  k?: number | null
}

/** A conversation's fixed set: resolved when it starts and sent unchanged with every turn. */
export interface AnnotationSet {
  scope: SetScope
  collectionId: string
  ids: string[]
  result: SetResult
  /** The sample of an over-budget set; the same seed gives the same sample every turn. */
  seed: number
  /** What it was resolved from (the filters' key), to tell when they changed since. */
  source: string
}

export const SET_ENDPOINT: DiscussionEndpoint<AnnotationSet> = {
  path: '/ai/discuss_annotations',
  body: (set, messages) => ({
    collection_id: set.collectionId,
    scope: set.scope,
    annotation_ids: set.ids,
    result: { kind: set.result.kind, ...(set.result.mode ? { mode: set.result.mode } : {}), k: set.result.k ?? null },
    seed: set.seed,
    messages
  })
}

const newSeed = () => Math.floor(Math.random() * 2 ** 31)

/**
 * The workspace's conversations about annotation sets (#978): one per scope while the page is
 * open, nothing stored. A conversation's set is resolved by `resolve` when its first question is
 * sent and then kept: later changes of the selection or the filters never change it (the page
 * offers a new conversation instead). `clear()` ends both (another collection or account).
 *
 * `conversation(scope)` is the conversation as the chat view takes it: its `send` resolves the
 * set first when there is none yet.
 */
export function useAnnotationSetChat (resolve: (scope: SetScope) => Promise<AnnotationSet>) {
  const discussions: Record<SetScope, Discussion> = {
    selection: useSpanDiscussion(SET_ENDPOINT),
    filters: useSpanDiscussion(SET_ENDPOINT)
  }
  const sessions = createContextGuard()
  /** The scope whose set is being resolved. */
  const resolving = ref<SetScope | null>(null)
  const resolveError = ref<Record<SetScope, string | null>>({ selection: null, filters: null })

  async function ask (scope: SetScope, text: string) {
    const discussion = discussions[scope]
    if (!text.trim() || resolving.value || discussion.isStreaming.value) return
    if (!discussion.context.value) {
      const inSession = sessions.capture()
      resolving.value = scope
      resolveError.value[scope] = null
      try {
        const set = await resolve(scope)
        if (!inSession()) return
        discussion.reset({ ...set, seed: set.seed || newSeed() })
      } catch (e) {
        if (inSession()) resolveError.value[scope] = (e as { message?: string })?.message || 'The annotations could not be resolved.'
        return
      } finally {
        if (inSession()) resolving.value = null
      }
    }
    await discussion.send(text)
  }

  const views: Record<SetScope, Discussion> = {
    selection: { ...discussions.selection, send: (text: string) => ask('selection', text) },
    filters: { ...discussions.filters, send: (text: string) => ask('filters', text) }
  }

  /** A new conversation in `scope`: its set is resolved again with the next question. */
  function restart (scope: SetScope) {
    discussions[scope].reset(null)
    resolveError.value[scope] = null
  }

  /** Ends both conversations; a set still being resolved is dropped. */
  function clear () {
    sessions.enter()
    resolving.value = null
    restart('selection')
    restart('filters')
  }

  function cancel () {
    discussions.selection.cancel()
    discussions.filters.cancel()
  }

  return {
    conversation: (scope: SetScope) => views[scope],
    set: (scope: SetScope) => discussions[scope].context.value as AnnotationSet | null,
    resolving: computed(() => resolving.value),
    resolveError: computed(() => resolveError.value),
    isStreaming: computed(() => discussions.selection.isStreaming.value || discussions.filters.isStreaming.value),
    restart,
    clear,
    cancel
  }
}

export type AnnotationSetChat = ReturnType<typeof useAnnotationSetChat>
