import { computed, ref } from 'vue'
import { DiscussAnnotationsRequestToJSON, type AnnotationResultSet } from 'src/generated/api'
import { createContextGuard } from 'src/shared/api'
import useSpanDiscussion, { type Discussion, type DiscussionEndpoint } from './useSpanDiscussion'

/** Which annotations a set conversation of the workspace's *AI Chat* is about (#978). */
export type SetScope = 'selection' | 'filters'

/** How the set was resolved (#664): every match, or a ranked top `k`. */
export type SetResult = Pick<AnnotationResultSet, 'kind' | 'mode' | 'k'>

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
  // The generated request type and serializer, so the wire fields follow the backend schema.
  body: (set, messages) => DiscussAnnotationsRequestToJSON({
    collectionId: set.collectionId,
    scope: set.scope,
    annotationIds: set.ids,
    result: { kind: set.result.kind, mode: set.result.mode, k: set.result.k ?? null },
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
  /** Per scope: a newer resolution, Stop, a restart or `clear()` drops a pending one. */
  const pending: Record<SetScope, ReturnType<typeof createContextGuard>> = {
    selection: createContextGuard(),
    filters: createContextGuard()
  }
  /** The scopes whose set is being resolved. */
  const resolving = ref<Record<SetScope, boolean>>({ selection: false, filters: false })
  const resolveError = ref<Record<SetScope, string | null>>({ selection: null, filters: null })

  function drop (scope: SetScope) {
    pending[scope].enter()
    resolving.value[scope] = false
  }

  async function ask (scope: SetScope, text: string) {
    const discussion = discussions[scope]
    if (!text.trim() || resolving.value[scope] || discussion.isStreaming.value) return
    if (!discussion.context.value) {
      pending[scope].enter()
      const current = pending[scope].capture()
      resolving.value[scope] = true
      resolveError.value[scope] = null
      try {
        const set = await resolve(scope)
        if (!current()) return
        discussion.reset({ ...set, seed: set.seed || newSeed() })
      } catch (e) {
        if (current()) resolveError.value[scope] = (e as { message?: string })?.message || 'The annotations could not be resolved.'
        return
      } finally {
        if (current()) resolving.value[scope] = false
      }
    }
    await discussion.send(text)
  }

  /** The conversation as the chat view takes it: while its set is resolved it is busy (input
   * disabled, Stop drops the resolution), and its `send` resolves the set first. */
  const view = (scope: SetScope): Discussion => ({
    ...discussions[scope],
    isStreaming: computed(() => discussions[scope].isStreaming.value || resolving.value[scope]),
    cancel: () => {
      drop(scope)
      discussions[scope].cancel()
    },
    send: (text: string) => ask(scope, text)
  })
  const views: Record<SetScope, Discussion> = { selection: view('selection'), filters: view('filters') }

  /** A new conversation in `scope`: its set is resolved again with the next question. */
  function restart (scope: SetScope) {
    drop(scope)
    discussions[scope].reset(null)
    resolveError.value[scope] = null
  }

  /** Ends both conversations; a set still being resolved is dropped. */
  function clear () {
    restart('selection')
    restart('filters')
  }

  function cancel () {
    views.selection.cancel()
    views.filters.cancel()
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
