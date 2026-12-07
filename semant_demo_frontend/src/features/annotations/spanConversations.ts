import type { SpanChatMessage } from './useSpanDiscussion'

/** At most this many conversations are kept; the least recently left goes first. */
export const KEPT_CONVERSATIONS = 20

/** A kept conversation: empty, or about another version of the annotation (`outdated`). */
export interface KeptConversation {
  messages: SpanChatMessage[]
  /** A conversation was kept for an earlier version (tag or boundaries since edited): dropped. */
  outdated: boolean
}

const copyOf = (m: SpanChatMessage): SpanChatMessage => ({
  role: m.role,
  content: m.content,
  ...(m.stopped ? { stopped: true } : {}),
  ...(m.interrupted ? { interrupted: true } : {})
})

/**
 * Conversations about annotations kept in memory while their page is open (#679), one per
 * annotation of a collection, so returning to an annotation continues its conversation. Nothing
 * is stored in the browser or on the server. An empty conversation is not kept, and an empty
 * assistant message is left out unless it is marked stopped or interrupted (an unanswered question).
 *
 * Each conversation is about one version of its annotation (`revision`: its tag and boundaries);
 * asked for another version, it is dropped and reported as outdated. `clear()` forgets them all
 * (another account).
 */
export function useSpanConversations (limit = KEPT_CONVERSATIONS) {
  const kept = new Map<string, { revision: string, messages: SpanChatMessage[] }>()
  const key = (collectionId: string, spanId: string) => `${collectionId}\u0000${spanId}`

  function keep (collectionId: string, spanId: string, revision: string, messages: readonly SpanChatMessage[]) {
    const k = key(collectionId, spanId)
    kept.delete(k)
    const copy = messages.filter(m => m.role === 'user' || m.content || m.stopped || m.interrupted).map(copyOf)
    if (!copy.length) return
    kept.set(k, { revision, messages: copy })
    while (kept.size > limit) kept.delete(kept.keys().next().value as string)
  }

  function get (collectionId: string, spanId: string, revision: string): KeptConversation {
    const k = key(collectionId, spanId)
    const entry = kept.get(k)
    if (!entry) return { messages: [], outdated: false }
    if (entry.revision !== revision) {
      kept.delete(k)
      return { messages: [], outdated: true }
    }
    return { messages: entry.messages.map(copyOf), outdated: false }
  }

  function clear () {
    kept.clear()
  }

  return { keep, get, clear, get size () { return kept.size } }
}
