import { computed, onScopeDispose, ref, watch } from 'vue'
import { aiErrorMessage, createContextGuard, isAbortError, postNdjson, reportAiOperation } from 'src/shared/api'
import { tokenizeCitations, type TextToken } from 'src/shared/citationTokens'
import {
  CollectionChatRequestToJSON, DocumentChatRequestToJSON, SearchChatRequestToJSON, type ChatTurn, type DocumentChatRequestFocus, type SearchCriteria,
  type SummaryLength
} from 'src/generated/api'
import { summaryPrompt } from 'src/shared/summaryLength'
import { forgetConversation, loadConversation, saveConversation } from './chatStorage'

/**
 * Contextual chat in the right sidebar (ADR 0012). One composable for every scope; the
 * page owns the scope and passes it in: a document of a collection (#248) or a public
 * document (#1022), search results (#245) or a whole collection (#247).
 *
 * The conversation lives in memory, and with `storageKey` also in this browser
 * (`chatStorage.ts`; document chat, ADR 0012 decision 1): each finished answer saves it, and
 * the scope's saved conversation comes back when the chat starts empty on that scope.
 * A scope change stops a running answer. With
 * `keepOnScopeChange` (Search, ADR 0012 decision 1) the conversation stays with `scopeChanged`
 * set, so the panel can say what the next question is about, and that question starts an
 * empty conversation. Without it (another document is another page) the conversation starts
 * empty at once (or with that scope's saved conversation), as on unmount. *New conversation*
 * also forgets the saved one. A late event of an old request never reaches a newer
 * conversation.
 *
 * Each answer is streamed as NDJSON events (`delta`, `sources`, `end` or `error`, see
 * `features/chat/schemas.py`). Its `[docN]` citations are numbered per request; the
 * `sources` event maps them to chunks, which get conversation-wide labels S1, S2... The
 * earlier turns go back to the server with their cited chunk ids, never source text.
 * A summary (*Summarize briefly / in detail*) is the same route's answer to `summarize`
 * instead of a question (#651): the server summarizes the scope and streams it like an answer.
 */

/**
 * A document's passages in a collection (#248), or with `collectionId` null all passages of a
 * public document (the public document view, #1022; guests may ask too).
 */
export interface DocumentChatScope {
  kind: 'document'
  collectionId: string | null
  documentId: string
}

/**
 * Search results (#245, #931): `chunkIds` are the selected results, or the search's whole ranking
 * (its ranked ids, not only the loaded ones), in result order; `criteria`, `userCollectionId` and
 * `vector` are those of the search, under which the server reads them again. A question about more
 * than a few results searches only within them; a summary is of the first
 * `MAX_SEARCH_CHAT_RESULTS`.
 */
export interface SearchChatScope {
  kind: 'search'
  chunkIds: readonly string[]
  criteria: SearchCriteria
  userCollectionId: string | null
  vector: string | null
}

/**
 * A whole user collection (#247): its passages, searched for each question, and its facts
 * (statistics, tags, documents' metadata) when the server's plan asks for them. No summaries.
 */
export interface CollectionChatScope {
  kind: 'collection'
  collectionId: string
}

export type ChatScope = DocumentChatScope | SearchChatScope | CollectionChatScope

export interface ChatSource {
  /** The answer's `[docN]` number. */
  citation: number
  chunkId: string
  documentId: string
  order: number | null
  /** The stored page range; null for a text-only document (#785). */
  fromPage: number | null
  toPage: number | null
  /** Conversation-wide label: `S{label}`. */
  label: number
}

export type ChatRetrieval = 'search' | 'beginning' | 'middle' | 'end' | 'top'
export type ChatFocusKind = 'selection' | 'annotation'
/** Collection facts an answer was given (#247): `ChatFact` of `features/chat/schemas.py`. */
export type ChatFact = 'stats' | 'tags' | 'documents'

/**
 * What a document chat question is about besides the document (#843): the reader's text
 * selection or open annotation. `request` goes to the server (a position or a span id, never
 * text); the question keeps `kind` and the annotation's `tag` name to show it.
 */
export interface ChatFocus {
  request: DocumentChatRequestFocus
  kind: ChatFocusKind
  tag: string | null
}

/**
 * What an answer was based on: the whole scope (`all`), its first `usedChunks` (`part`), or
 * `usedChunks` passages the chat chose for the question (`retrieved`): by a search, at a position
 * of the document (#843) or the search's best-ranked results (`top`, #931) (`retrieval`). `focus`: the answer was given the user's
 * selection or annotation; retrieved without `retrieval`, it read only that and its surroundings.
 * `facts` (collection chat, #247): the collection facts it was given besides the passages; a
 * collection answer without `retrieval` searched no passages. `strategy` (#986): the Chat Assistant
 * configuration the user chose that answered; `standardInstead`: one was chosen, but the chat's own
 * strategy answered (a question about a selection or annotation).
 */
export interface ChatCoverage {
  coverage: 'all' | 'part' | 'retrieved'
  usedChunks: number
  totalChunks: number
  retrieval?: ChatRetrieval | null
  focus?: ChatFocusKind | null
  facts?: ChatFact[]
  strategy?: string
  standardInstead?: boolean
}

export type ChatMessageStatus = 'streaming' | 'done' | 'stopped' | 'interrupted' | 'error'

export interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
  /** Assistant: the cited chunks, known when the answer ends. */
  sources: ChatSource[]
  status: ChatMessageStatus
  error?: string
  coverage?: ChatCoverage
  /** User: the selection or annotation the question was asked about (no text). */
  focus?: Pick<ChatFocus, 'kind' | 'tag'>
}

interface Turn<S extends ChatScope> {
  /** The question as shown and sent (trimmed). */
  prompt: string
  scope: S
  history: ChatTurn[]
  reply: ChatMessage
  isCurrent: () => boolean
  signal: AbortSignal
}

export type ChatCitationToken = { type: 'citation', source: ChatSource }
export type ChatToken = TextToken | ChatCitationToken

interface WireSource {
  citation: number
  chunk_id: string
  document_id: string
  order: number | null
  from_page: number | null
  to_page: number | null
}

type ChatEvent =
  | { event: 'delta', text: string }
  | { event: 'sources', sources: WireSource[] }
  | {
    event: 'end'
    coverage: ChatCoverage['coverage']
    used_chunks: number
    total_chunks: number
    retrieval?: ChatRetrieval | null
    focus?: ChatFocusKind | null
    facts?: ChatFact[]
    strategy?: string | null
  }
  | { event: 'error', code: string, message: string }

/** Earlier turns a request carries (`MAX_HISTORY_TURNS` of the backend). */
export const MAX_HISTORY_TURNS = 40
/** Longest question the backend takes (`MAX_QUESTION_CHARS`, `features/chat/schemas.py`). */
export const MAX_QUESTION_CHARS = 4000
/** Most search results a summary is of (`MAX_SEARCH_CHAT_RESULTS` of the backend); a question about more searches within them (#931). */
export const MAX_SEARCH_CHAT_RESULTS = 20
const CITATION = /\[doc([1-9][0-9]*)]/g
const FAILED = 'The assistant could not answer.'
const INTERRUPTED = 'The answer was interrupted.'

/** What a request asks: a question with the earlier turns, or a summary of the scope (no history). */
type ChatAsk = { question: string, history: ChatTurn[], strategy?: string } | { summarize: SummaryLength }

/** The route and body of a request about `scope` (generated request models, so a schema change breaks the type check here). */
function chatRequest (scope: ChatScope, ask: ChatAsk, focus: ChatFocus | null): { path: string, body: unknown } {
  if (scope.kind === 'collection') {
    if ('summarize' in ask) throw new Error('A collection chat has no summaries.') // refused by summarize()
    return {
      path: `/user_collections/${encodeURIComponent(scope.collectionId)}/chat`,
      body: CollectionChatRequestToJSON(ask)
    }
  }
  if (scope.kind === 'search') {
    return {
      path: '/search/chat',
      body: SearchChatRequestToJSON({
        ...ask,
        chunkIds: [...scope.chunkIds],
        criteria: scope.criteria,
        userCollectionId: scope.userCollectionId,
        vector: scope.vector
      })
    }
  }
  const document = `/documents/${encodeURIComponent(scope.documentId)}/chat`
  return {
    path: scope.collectionId === null ? document : `/user_collections/${encodeURIComponent(scope.collectionId)}${document}`,
    body: DocumentChatRequestToJSON({ ...ask, ...(focus ? { focus: focus.request } : {}) })
  }
}

/** What the conversation is about: the same key, the same scope. */
export function scopeKey (scope: ChatScope | null): string {
  if (!scope) return ''
  if (scope.kind === 'search') {
    return `search:${scope.userCollectionId ?? ''}:${scope.vector ?? ''}:${JSON.stringify(scope.criteria)}:${scope.chunkIds.join(',')}`
  }
  if (scope.kind === 'collection') return `collection:${scope.collectionId}`
  return `document:${scope.collectionId ?? ''}:${scope.documentId}`
}

/**
 * An answer's text and citations: citations with a source become citation tokens, the
 * others (still streaming, or not mappable by the server) are left out.
 */
export function chatTokens (message: ChatMessage): ChatToken[] {
  const byCitation = new Map(message.sources.map(source => [source.citation, source]))
  return tokenizeCitations(message.text, number => {
    const source = byCitation.get(number)
    return source ? { source } : null
  }).filter(token => token.type === 'citation' || !/^\[doc[1-9][0-9]*]$/.test(token.value)) as ChatToken[]
}

/**
 * The earlier turns as the server takes them: an answer's citations renumbered to
 * `[docK]` citing its K-th source, citations without a source removed. Failed answers
 * and their questions are left out.
 */
export function historyTurns (messages: ChatMessage[]): ChatTurn[] {
  const turns: ChatTurn[] = []
  for (let i = 0; i < messages.length; i++) {
    const message = messages[i]
    if (message.role === 'user') {
      const answer = messages[i + 1]
      if (answer?.role === 'assistant' && answer.text && answer.status !== 'error') {
        turns.push({ role: 'user', text: message.text, chunkIds: [] })
      }
      continue
    }
    if (!message.text || message.status === 'error') continue
    const index = new Map(message.sources.map((source, k) => [source.citation, k + 1]))
    const text = message.text.replace(CITATION, (_match, n: string) => {
      const k = index.get(Number(n))
      return k ? `[doc${k}]` : ''
    })
    turns.push({ role: 'assistant', text, chunkIds: message.sources.map(source => source.chunkId) })
  }
  return turns.slice(-MAX_HISTORY_TURNS)
}

export interface ScopedChatOptions<S extends ChatScope = ChatScope> {
  /** Keep the conversation, marked `scopeChanged`, until the next question after a scope change. */
  keepOnScopeChange?: boolean
  /**
   * Where the scope's conversation is kept in this browser (`chatStorage.ts`), or null to
   * keep it in memory only (also when nobody is signed in).
   */
  storageKey?: (scope: S) => string | null
  /**
   * The strategy that answers a question (#986, `chatStrategyStore.requestStrategy`): a Chat
   * Assistant configuration's id, or undefined for the chat's own. Read when a question is sent.
   */
  strategy?: () => string | undefined
}

export function useScopedChat<S extends ChatScope> (scope: () => S | null, options: ScopedChatOptions<S> = {}) {
  const messages = ref<ChatMessage[]>([])
  const streaming = ref(false)
  /** The scope changed since the shown conversation; the next question starts a new one. */
  const scopeChanged = ref(false)
  const conversation = createContextGuard()
  let labels = new Map<string, number>()
  let abort: AbortController | null = null

  function stopRequest () {
    abort?.abort()
    abort = null
    streaming.value = false
  }

  /** Where the current scope's conversation is kept, if anywhere. */
  function currentStorageKey (): string | null {
    const current = scope()
    return current && options.storageKey ? options.storageKey(current) : null
  }

  /** Stops a running answer and starts an empty conversation; a saved one stays saved. */
  function clear () {
    stopRequest()
    conversation.enter()
    messages.value = []
    labels = new Map()
    scopeChanged.value = false
  }

  /** The saved conversation of the current scope, when the shown one is empty. */
  function restore () {
    const key = currentStorageKey()
    if (!key || messages.value.length) return
    const saved = loadConversation(key)
    if (!saved) return
    messages.value = saved
    labels = new Map(saved.flatMap(message => message.sources.map(source => [source.chunkId, source.label] as const)))
  }

  /** *New conversation*: starts an empty conversation and forgets the saved one. */
  function reset () {
    clear()
    const key = currentStorageKey()
    if (key) forgetConversation(key)
  }

  /** ADR 0012 decision 1: with `keepOnScopeChange` the old conversation stays visible until the next question. */
  function changeScope () {
    if (!options.keepOnScopeChange || !messages.value.length) {
      clear()
      restore()
      return
    }
    stop()
    conversation.enter()
    scopeChanged.value = true
  }

  /** Stops the running answer; what arrived so far stays. */
  function stop () {
    const reply = messages.value[messages.value.length - 1]
    if (streaming.value && reply?.status === 'streaming') reply.status = 'stopped'
    stopRequest()
  }

  function label (chunkId: string): number {
    let value = labels.get(chunkId)
    if (value === undefined) {
      value = labels.size + 1
      labels.set(chunkId, value)
    }
    return value
  }

  /**
   * Adds a question and its answer to the conversation and runs `answer` to fill the reply:
   * one place for the scope-change reset, the abort, the guard against late events and the
   * error message.
   */
  async function runTurn (
    text: string, answer: (turn: Turn<S>) => Promise<void>, focus: ChatFocus | null = null
  ): Promise<void> {
    const prompt = text.trim()
    const current = scope()
    if (!prompt || !current || streaming.value) return
    if (scopeChanged.value) clear()

    const history = historyTurns(messages.value)
    messages.value.push({
      role: 'user',
      text: prompt,
      sources: [],
      status: 'done',
      ...(focus ? { focus: { kind: focus.kind, tag: focus.tag } } : {})
    })
    messages.value.push({ role: 'assistant', text: '', sources: [], status: 'streaming' })
    // The reactive proxy, so the stream's changes render.
    const reply = messages.value[messages.value.length - 1]
    const storageKey = options.storageKey?.(current) ?? null
    const isCurrent = conversation.capture()
    const controller = new AbortController()
    abort = controller
    streaming.value = true

    try {
      await answer({ prompt, scope: current, history, reply, isCurrent, signal: controller.signal })
      if (isCurrent() && reply.status === 'streaming') {
        reply.status = 'interrupted'
        reply.error = INTERRUPTED
      }
    } catch (e: unknown) {
      if (isCurrent() && !isAbortError(e)) {
        console.error('Chat request failed', e)
        // 401/404, 413 and a refusal for the daily AI allowance (429) come before the stream.
        const message = await aiErrorMessage(e, FAILED)
        if (isCurrent()) {
          reply.error = message
          reply.status = 'error'
        }
      }
    } finally {
      reportAiOperation()
      if (isCurrent() && abort === controller) {
        abort = null
        streaming.value = false
      }
      // Kept once the answer has ended (also stopped or failed); one cut off by another
      // scope or unmount is not, so the saved conversation keeps its earlier turns. Nor is
      // one that ends after sign-out or an account switch, before the watcher clears it.
      if (isCurrent() && storageKey && currentStorageKey() === storageKey) saveConversation(storageKey, messages.value)
    }
  }

  /**
   * Streams the answer to `ask` (a question, or a summary of the scope) into the turn's reply;
   * `focus` (document chat) is the reader's selection the question is about.
   */
  async function stream (ask: ChatAsk, focus: ChatFocus | null, turn: Turn<S>): Promise<void> {
    const { scope: current, reply, isCurrent, signal } = turn
    const request = chatRequest(current, ask, current.kind === 'document' ? focus : null)
    await postNdjson(request.path, request.body, {
      signal,
      onValue: (value) => {
        if (!isCurrent() || reply.status !== 'streaming') return
        const event = value as ChatEvent
        if (event.event === 'delta') {
          reply.text += event.text
        } else if (event.event === 'sources') {
          reply.sources = event.sources.map(source => ({
            citation: source.citation,
            chunkId: source.chunk_id,
            documentId: source.document_id,
            order: source.order,
            fromPage: source.from_page,
            toPage: source.to_page,
            label: label(source.chunk_id)
          }))
        } else if (event.event === 'end') {
          reply.coverage = {
            coverage: event.coverage,
            usedChunks: event.used_chunks,
            totalChunks: event.total_chunks,
            ...(event.retrieval ? { retrieval: event.retrieval } : {}),
            ...(event.focus ? { focus: event.focus } : {}),
            ...(event.facts?.length ? { facts: event.facts } : {}),
            ...(event.strategy ? { strategy: event.strategy } : {}),
            ...('strategy' in ask && ask.strategy && !event.strategy ? { standardInstead: true } : {})
          }
          reply.status = 'done'
        } else if (event.event === 'error') {
          reply.error = event.message || FAILED
          reply.status = 'error'
        }
      },
      onInvalid: (line, e) => console.warn('useScopedChat: malformed NDJSON line', line, e)
    })
  }

  /** Asks `text`; `focus` (document chat) is the reader's selection the question is about. */
  async function ask (text: string, focus: ChatFocus | null = null): Promise<void> {
    const shown = scope()?.kind === 'document' ? focus : null
    const strategy = options.strategy?.()
    await runTurn(text, turn => stream({
      question: turn.prompt, history: turn.history, ...(strategy ? { strategy } : {})
    }, shown, turn), shown)
  }

  /**
   * A summary of the current scope as the conversation's next answer, to the message
   * "Summarize briefly / in detail": the server summarizes the scope (not the conversation)
   * and streams it like an answer, so a follow-up question sends its citations back as the
   * turn's chunk ids.
   */
  async function summarize (length: SummaryLength): Promise<void> {
    // A collection is not summarized (#247): refused before the conversation is touched.
    if (scope()?.kind === 'collection') return
    await runTurn(summaryPrompt(length), turn => stream({ summarize: length }, null, turn))
  }

  // The storage key is watched too: the user may become known after the chat starts
  // (session restored), and then the saved conversation is shown.
  watch(() => `${scopeKey(scope())}\n${currentStorageKey() ?? ''}`, changeScope)
  restore()
  onScopeDispose(clear)

  return {
    messages: computed(() => messages.value),
    streaming: computed(() => streaming.value),
    scopeChanged: computed(() => scopeChanged.value),
    ask,
    summarize,
    stop,
    reset
  }
}

export default useScopedChat
