import { readStored, removeStored, storedKeys, writeStored } from 'src/shared/browserStorage'
import type {
  ChatCoverage, ChatFact, ChatFocusKind, ChatMessage, ChatMessageStatus, ChatRetrieval, ChatSource, DocumentChatScope
} from './useScopedChat'

/**
 * Document and collection chat conversations kept in this browser (ADR 0012 decision 1, maintainer
 * 2026-11-12; #247, #1022): one per document of a collection, public document, or collection, and
 * signed-in user, its latest. A user keeps
 * the `MAX_STORED_CONVERSATIONS` most recently used ones, each for `STORED_CONVERSATION_DAYS`
 * after its last answer (also another user's, removed on any save); signing out removes them
 * all. Only what the panel shows is kept
 * (messages and the chunks they cite), never source text. Storage can be unavailable or
 * full; then a conversation simply isn't kept.
 */

export const MAX_STORED_CONVERSATIONS = 20
export const STORED_CONVERSATION_DAYS = 30
const MAX_AGE_MS = STORED_CONVERSATION_DAYS * 24 * 60 * 60 * 1000
const PREFIX = 'semant.chat.v1.'
// A conversation is saved only once its last answer has ended, so never with `streaming`.
const STATUSES: readonly ChatMessageStatus[] = ['done', 'stopped', 'interrupted', 'error']
const RETRIEVALS: readonly ChatRetrieval[] = ['search', 'beginning', 'middle', 'end']
const FOCUS_KINDS: readonly ChatFocusKind[] = ['selection', 'annotation']
const FACTS: readonly ChatFact[] = ['stats', 'tags', 'documents']

interface StoredConversation {
  savedAt: number
  messages: readonly ChatMessage[]
}

function userPrefix (userId: string): string {
  return `${PREFIX}${userId}.`
}

/** The storage key of a user's conversation about a document of a collection, or about a public
 * document (#1022: `collectionId` null; a collection id is never `public`, so the keys stay apart). */
export function documentChatKey (userId: string, scope: DocumentChatScope): string {
  return `${userPrefix(userId)}${scope.collectionId ?? 'public'}.${scope.documentId}`
}

/** The storage key of a user's conversation about a whole collection (#247); a collection id is
 * never `collection`, so it is apart from the document keys. */
export function collectionChatKey (userId: string, collectionId: string): string {
  return `${userPrefix(userId)}collection.${collectionId}`
}

const isNumber = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const isString = (value: unknown): value is string => typeof value === 'string'

function isSource (value: unknown): value is ChatSource {
  const s = value as Partial<ChatSource> | null
  return !!s && typeof s === 'object' && isNumber(s.citation) && isString(s.chunkId) && isString(s.documentId) &&
    (s.order === null || isNumber(s.order)) && (s.fromPage === null || isNumber(s.fromPage)) &&
    (s.toPage === null || isNumber(s.toPage)) && isNumber(s.label)
}

function isCoverage (value: unknown): value is ChatCoverage {
  const c = value as Partial<ChatCoverage> | null
  return !!c && typeof c === 'object' && (c.coverage === 'all' || c.coverage === 'part' || c.coverage === 'retrieved') &&
    isNumber(c.usedChunks) && isNumber(c.totalChunks) &&
    (c.retrieval === undefined || c.retrieval === null || RETRIEVALS.includes(c.retrieval as ChatRetrieval)) &&
    (c.focus === undefined || c.focus === null || FOCUS_KINDS.includes(c.focus as ChatFocusKind)) &&
    (c.facts === undefined || (Array.isArray(c.facts) && c.facts.every(fact => FACTS.includes(fact)))) &&
    (c.strategy === undefined || isString(c.strategy)) &&
    (c.standardInstead === undefined || typeof c.standardInstead === 'boolean')
}

function isFocus (value: unknown): value is ChatMessage['focus'] {
  const f = value as Partial<NonNullable<ChatMessage['focus']>> | null
  return !!f && typeof f === 'object' && FOCUS_KINDS.includes(f.kind as ChatFocusKind) &&
    (f.tag === null || isString(f.tag))
}

function isMessage (value: unknown): value is ChatMessage {
  const m = value as Partial<ChatMessage> | null
  return !!m && typeof m === 'object' && (m.role === 'user' || m.role === 'assistant') && isString(m.text) &&
    Array.isArray(m.sources) && m.sources.every(isSource) && STATUSES.includes(m.status as ChatMessageStatus) &&
    (m.error === undefined || isString(m.error)) && (m.coverage === undefined || isCoverage(m.coverage)) &&
    (m.focus === undefined || isFocus(m.focus))
}

/** The stored value of `key`, or null when it is missing or not a conversation. */
function parse (raw: string | null): StoredConversation | null {
  if (raw === null) return null
  try {
    const value = JSON.parse(raw) as Partial<StoredConversation> | null
    if (!value || !isNumber(value.savedAt) || !Array.isArray(value.messages) || !value.messages.every(isMessage)) return null
    return { savedAt: value.savedAt, messages: value.messages }
  } catch {
    return null
  }
}

const expired = (conversation: StoredConversation) => Date.now() - conversation.savedAt > MAX_AGE_MS

/** The conversation kept under `key`, or null. A malformed or expired one is removed. */
export function loadConversation (key: string): ChatMessage[] | null {
  const raw = readStored(key)
  const stored = parse(raw)
  if (!stored || expired(stored)) {
    if (raw !== null) removeStored(key)
    return null
  }
  return [...stored.messages]
}

/** The prefix of the user a key belongs to (`documentChatKey`). */
function prefixOf (key: string): string {
  const end = key.indexOf('.', PREFIX.length)
  return key.slice(0, end + 1)
}

/**
 * When a stored value was saved, read from its start (`saveConversation` writes `savedAt`
 * first), so pruning never parses whole conversations; null when it cannot be read.
 */
function savedAtOf (raw: string | null): number | null {
  const match = raw === null ? null : /^\{"savedAt":(\d+)[,}]/.exec(raw)
  return match ? Number(match[1]) : null
}

/**
 * Removes every user's expired conversations (a user who never signs in again keeps none
 * past the limit) and those without a readable `savedAt`, and keeps the newest
 * `MAX_STORED_CONVERSATIONS` of the user `prefix` belongs to; `keep` is never removed.
 * Returns that user's others, oldest first. The messages are checked only on load.
 */
function prune (prefix: string, keep: string): string[] {
  const live: { key: string, savedAt: number }[] = []
  for (const key of storedKeys(PREFIX)) {
    if (key === keep) continue
    const savedAt = savedAtOf(readStored(key))
    if (savedAt === null || Date.now() - savedAt > MAX_AGE_MS) removeStored(key)
    else if (key.startsWith(prefix)) live.push({ key, savedAt })
  }
  live.sort((a, b) => b.savedAt - a.savedAt)
  for (const { key } of live.slice(MAX_STORED_CONVERSATIONS - 1)) removeStored(key)
  return live.slice(0, MAX_STORED_CONVERSATIONS - 1).reverse().map(entry => entry.key)
}

/**
 * Keeps `messages` under `key` as the latest conversation of that document; an empty
 * conversation removes it. When storage is full, the user's oldest other conversation
 * makes room once; if that is not enough, the conversation isn't kept, and neither is an
 * older copy of it (which would come back shorter than it was).
 */
export function saveConversation (key: string, messages: readonly ChatMessage[]): void {
  if (!messages.length) {
    removeStored(key)
    return
  }
  const stored: StoredConversation = { savedAt: Date.now(), messages }
  const value = JSON.stringify(stored)
  const others = prune(prefixOf(key), key)
  if (writeStored(key, value)) return
  const oldest = others[0]
  if (oldest !== undefined) {
    removeStored(oldest)
    if (writeStored(key, value)) return
  }
  removeStored(key)
}

/** Removes the conversation kept under `key`. */
export function forgetConversation (key: string): void {
  removeStored(key)
}

/** Removes every conversation kept for `userId` (on sign-out). */
export function forgetStoredConversations (userId: string | null | undefined): void {
  if (!userId) return
  for (const key of storedKeys(userPrefix(userId))) removeStored(key)
}
