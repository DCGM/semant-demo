import type { SpanChatMessage } from './useSpanDiscussion'

/** At most this many conversations are kept; the least recently left goes first. */
export const KEPT_CONVERSATIONS = 20

/**
 * Conversations about annotations kept in memory while their page is open (#679), one per
 * annotation of a collection, so returning to an annotation continues its conversation. Nothing
 * is stored in the browser or on the server. An empty conversation is not kept, and an empty
 * assistant message (a reply stopped before anything arrived) is left out.
 */
export function useSpanConversations (limit = KEPT_CONVERSATIONS) {
  const kept = new Map<string, SpanChatMessage[]>()
  const key = (collectionId: string, spanId: string) => `${collectionId}\u0000${spanId}`

  function keep (collectionId: string, spanId: string, messages: readonly SpanChatMessage[]) {
    const k = key(collectionId, spanId)
    kept.delete(k)
    const copy = messages.filter(m => m.role === 'user' || m.content).map(m => ({ role: m.role, content: m.content, ...(m.stopped ? { stopped: true } : {}) }))
    if (!copy.length) return
    kept.set(k, copy)
    while (kept.size > limit) kept.delete(kept.keys().next().value as string)
  }

  function get (collectionId: string, spanId: string): SpanChatMessage[] {
    return kept.get(key(collectionId, spanId)) ?? []
  }

  return { keep, get, get size () { return kept.size } }
}
