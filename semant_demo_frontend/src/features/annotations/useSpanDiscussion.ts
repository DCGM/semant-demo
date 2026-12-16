import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { captureSession, createContextGuard, isAbortError, postNdjson, quotaRefusalMessage, quotaRefusalOf, reportAiOperation } from 'src/shared/api'

/**
 * Streaming chat-with-AI helper for span discussion.
 *
 * Calls `POST /api/ai/discuss_span` with the full chat history and parses
 * the NDJSON response into incremental deltas appended to the assistant's
 * latest message. The backend is stateless w.r.t. conversation memory — the
 * frontend re-sends the entire history each turn.
 *
 * Each reply belongs to its turn and conversation: after `cancel()` its late deltas are
 * dropped, and after `reset()` (another span, dialog closed) it cannot touch the new
 * conversation's messages or streaming state, nor can a reply of an ended session (sign-out,
 * another account).
 *
 * A reply ends one of three ways: complete (the stream's `done` event), `stopped` (by the user or
 * the owner: what arrived so far), or `interrupted` (an `error` event, a failed request, or a
 * stream that closed without `done`): what arrived is marked incomplete and the error is shown.
 * A reply stopped or interrupted before any text stays, empty and marked, so its question does not
 * look answered; such an unanswered question is not sent to the model again.
 */

export type SpanChatRole = 'user' | 'assistant'

/** Which of an annotation set an answer was given (#978). Written here because stream events are not
 * in the OpenAPI schema: keep it in step with the backend's `schemas.AnnotationSetCoverage`. */
export interface AnnotationSetCoverage {
  requested: number
  used: number
  method: 'all' | 'stratified' | 'ranked'
  seed?: number | null
  missing?: number
  unavailable?: number
  /** Of those used, annotations whose text was shortened to fit. */
  clipped?: number
}

/** One line of a computed fact (#979): a value, or (`missing`) the annotations without one. */
export interface AnnotationSetFactValue {
  value?: string | null
  label: string
  count: number
  missing?: boolean
}

/** A distribution counted exactly over the whole readable set (#979). Keep it in step with the
 * backend's `schemas.AnnotationSetFact`. */
export interface AnnotationSetFact {
  facet: string
  name: string
  /** Annotations counted; for an attribute, the confirmed annotations of tags it applies to. */
  total: number
  values: AnnotationSetFactValue[]
  /** Values not listed, and their annotations together. */
  omitted?: number
  omitted_count?: number
  /** Document fact: documents with annotations of the set. */
  distinct?: number | null
  attribute?: boolean
  multi_valued?: boolean
}

export interface SpanChatMessage {
  role: SpanChatRole
  content: string
  /** An assistant reply stopped before its end (the user, another span): only what arrived. */
  stopped?: boolean
  /** An assistant reply that ended unexpectedly (failed, or the stream closed early): incomplete. */
  interrupted?: boolean
  /** An answer about an annotation set (#978): the labels it may cite (`A1` → annotation id). */
  sources?: Record<string, string>
  /** An answer about an annotation set: which of the set it was given. */
  coverage?: AnnotationSetCoverage
  /** An answer about an annotation set: citations of labels it was not given (not linked). */
  dropped?: number
  /** An answer about an annotation set: the counts it was given, over the whole set (#979). */
  facts?: AnnotationSetFact[]
}

export const INTERRUPTED = 'The answer was interrupted.'

/**
 * The turns sent to the model: a question left unanswered (its reply stopped or failed before any
 * text) is left out with its empty reply, so user and assistant turns alternate.
 */
export function answeredTurns (messages: readonly SpanChatMessage[]): { role: SpanChatRole, content: string }[] {
  return messages
    .filter((m, i) => m.role === 'user'
      ? !(messages[i + 1]?.role === 'assistant' && !messages[i + 1]?.content)
      : !!m.content)
    .map((m) => ({ role: m.role, content: m.content }))
}

export interface SpanChatStartArgs {
  /** The span's collection: the backend finds the span only within it. */
  collectionId: string
  spanId: string
}

interface ReplyLine {
  delta?: string
  done?: boolean
  error?: string
  /** Annotation-set discussions (#978): sent first, then `citations` before `done`. */
  coverage?: AnnotationSetCoverage
  sources?: { label: string, annotation_id: string }[]
  citations?: { cited?: string[], dropped?: number }
  /** Sent with `citations` (#979). */
  facts?: AnnotationSetFact[]
}

/** Where a conversation's turns go: the route and the request body of a turn. */
export interface DiscussionEndpoint<Context> {
  path: string
  body (context: Context, history: { role: SpanChatRole, content: string }[]): unknown
}

/** A conversation as the chat views use it; `Context` is what its turns are about. */
export interface Discussion<Context = unknown> {
  messages: Ref<SpanChatMessage[]>
  isStreaming: ComputedRef<boolean>
  error: ComputedRef<string | null>
  context: ComputedRef<Context | null>
  reset (ctx?: Context | null, history?: readonly SpanChatMessage[]): void
  cancel (): void
  send (text: string): Promise<void>
}

/** The open annotation's conversation (`POST /api/ai/discuss_span`, #679). */
export const SPAN_ENDPOINT: DiscussionEndpoint<SpanChatStartArgs> = {
  path: '/ai/discuss_span',
  body: (context, messages) => ({ collection_id: context.collectionId, span_id: context.spanId, messages })
}

const copyMessage = (m: SpanChatMessage): SpanChatMessage => ({
  role: m.role,
  content: m.content,
  ...(m.stopped ? { stopped: true } : {}),
  ...(m.interrupted ? { interrupted: true } : {}),
  ...(m.sources ? { sources: { ...m.sources } } : {}),
  ...(m.coverage ? { coverage: { ...m.coverage } } : {}),
  ...(m.dropped ? { dropped: m.dropped } : {}),
  ...(m.facts ? { facts: m.facts.map(f => ({ ...f, values: f.values.map(v => ({ ...v })) })) } : {})
})

export { copyMessage }

/**
 * A conversation sent to `endpoint`: the open annotation's (the default) or, with another
 * endpoint and context, one about an annotation set (#978).
 */
export function useSpanDiscussion (): Discussion<SpanChatStartArgs> {
  return useDiscussion(SPAN_ENDPOINT)
}

/** A conversation whose turns go to `endpoint` (an annotation set's, #978). */
export function useDiscussion<Context> (endpoint: DiscussionEndpoint<Context>): Discussion<Context> {
  const messages = ref<SpanChatMessage[]>([])
  const isStreaming = ref(false)
  const error = ref<string | null>(null)
  const context = ref(null) as Ref<Context | null>
  const conversation = createContextGuard()
  const turn = createContextGuard()
  let activeAbort: AbortController | null = null
  let activeReply: SpanChatMessage | null = null

  /**
   * Starts another conversation (the dialog reopened, another span): a running reply stops and
   * cannot touch it. `history` continues an earlier conversation about that span (the annotation
   * workspace keeps them per annotation, #679); its messages are copied.
   */
  const reset = (ctx: Context | null = null, history: readonly SpanChatMessage[] = []) => {
    cancel()
    conversation.enter()
    messages.value = history.map(copyMessage)
    error.value = null
    context.value = ctx
  }

  /** Stops a running reply; what arrived stays, marked as stopped. */
  const cancel = () => {
    if (isStreaming.value && activeReply) activeReply.stopped = true
    activeReply = null
    if (activeAbort) {
      activeAbort.abort()
      activeAbort = null
    }
    turn.enter()
    isStreaming.value = false
  }

  /**
   * Send a user message and stream the assistant reply. Pushes the user
   * message + a fresh empty assistant message into `messages`, then appends
   * `delta` chunks into the assistant message as they arrive.
   */
  const send = async (text: string): Promise<void> => {
    const trimmed = text.trim()
    if (!trimmed) return
    if (!context.value) {
      error.value = 'No span context.'
      return
    }
    if (isStreaming.value) return

    messages.value.push({ role: 'user', content: trimmed })
    const history = answeredTurns(messages.value)
    messages.value.push({ role: 'assistant', content: '' })
    const reply = messages.value[messages.value.length - 1]
    activeReply = reply

    turn.enter()
    const inSession = captureSession()
    const turnCapture = turn.capture()
    const isCurrentTurn = () => turnCapture() && inSession()
    const isCurrentConversation = conversation.capture()
    let done = false
    let failed = false
    error.value = null
    isStreaming.value = true
    const abort = new AbortController()
    activeAbort = abort

    try {
      const body = endpoint.body(context.value, history)
      await postNdjson(endpoint.path, body, {
        signal: abort.signal,
        onValue: (value) => {
          if (!isCurrentTurn()) return
          const line = value as ReplyLine
          if (line.error) {
            failed = true
            error.value = line.error
            return
          }
          if (line.done) {
            done = true
            return
          }
          if (line.coverage) reply.coverage = line.coverage
          if (line.sources) reply.sources = Object.fromEntries(line.sources.map(s => [s.label, s.annotation_id]))
          if (line.citations?.dropped) reply.dropped = line.citations.dropped
          if (line.facts?.length) reply.facts = line.facts
          if (line.delta) reply.content += line.delta
        },
        onInvalid: (line, e) => console.warn('useSpanDiscussion: malformed NDJSON line', line, e)
      })
    } catch (e: unknown) {
      // A cancelled request is not an error; whatever was streamed so far stays.
      if (isCurrentTurn() && !isAbortError(e)) {
        console.error('Span discussion failed', e)
        // Refused for the daily AI allowance before the stream started: nothing is retried.
        const refusal = await quotaRefusalOf(e)
        if (isCurrentTurn()) {
          failed = true
          error.value = refusal
            ? quotaRefusalMessage(refusal)
            : (e as { message?: string })?.message || 'Span discussion request failed'
        }
      }
    } finally {
      reportAiOperation()
      if (isCurrentTurn()) {
        // Not stopped, so it should have ended with `done`: an incomplete answer is marked.
        if (!done && !reply.stopped) {
          failed = true
          if (!error.value) error.value = INTERRUPTED
        }
        if (failed) reply.interrupted = true
      }
      // The turn is over also when its session ended (its owner clears the conversation).
      if (turnCapture()) {
        activeAbort = null
        activeReply = null
        isStreaming.value = false
      }
      // Drop this turn's assistant message if nothing arrived and it is not marked (stopped or
      // interrupted: its question stays visibly unanswered). Not another conversation's.
      if (isCurrentConversation() && !reply.content && !reply.stopped && !reply.interrupted) {
        const index = messages.value.indexOf(reply)
        if (index !== -1) messages.value.splice(index, 1)
      }
    }
  }

  return {
    messages,
    isStreaming: computed(() => isStreaming.value),
    error: computed(() => error.value),
    context: computed(() => context.value),
    reset,
    cancel,
    send
  }
}

export default useSpanDiscussion
