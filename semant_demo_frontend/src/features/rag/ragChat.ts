import { SearchResultChunkFromJSON, type ChatTurn, type SearchResultChunk } from 'src/generated/api'

/**
 * The Chat assistant's answer stream (`POST /api/rag/chat`, #932): the common chat events
 * (`features/chat/schemas.py` of the backend). Its sources carry the passage the server read,
 * which the page lists; the page never sends source text back (#554), only chunk ids.
 */

/** Earlier turns a request carries (`MAX_HISTORY_TURNS` of the backend). */
export const MAX_HISTORY_TURNS = 40

interface WireSource {
  citation: number
  chunk_id: string
  passage?: Record<string, unknown> | null
}

export type RagEvent =
  | { event: 'delta', text: string }
  | { event: 'sources', sources: WireSource[] }
  | { event: 'end', used_chunks: number, strategy?: string | null }
  | { event: 'error', code: string, message: string }

/** A message of the conversation as far as the history is concerned. */
export interface RagTurnMessage {
  sender: 'AI' | 'me'
  text: string
  /** An answer's sources, its `[docK]` citing `sources[K - 1]`; undefined for a message that is no answer. */
  sources?: SearchResultChunk[]
}

const CITATION = /\[doc([1-9][0-9]*)]/g

/**
 * The answer with its sources: every passage the pipeline answered from (cited or not), in the
 * stream's order, its citations renumbered to them (`[docK]` cites `sources[K - 1]`); a
 * citation without a source is removed. Sources without a passage are left out.
 */
export function citedAnswer (text: string, wire: WireSource[]): { text: string, sources: SearchResultChunk[] } {
  const sources: SearchResultChunk[] = []
  const numbers = new Map<number, number>()
  for (const source of wire) {
    if (!source.passage || numbers.has(source.citation)) continue
    sources.push(SearchResultChunkFromJSON(source.passage))
    numbers.set(source.citation, sources.length)
  }
  return {
    text: text.replace(CITATION, (_match, n: string) => {
      const k = numbers.get(Number(n))
      return k ? `[doc${k}]` : ''
    }),
    sources
  }
}

/**
 * The earlier turns as the server takes them: questions, and answers with the chunk ids
 * their citations refer to (never their text). Messages that are no answer (the greeting,
 * error messages) are left out.
 */
export function ragHistory (messages: readonly RagTurnMessage[]): ChatTurn[] {
  const turns: ChatTurn[] = []
  for (const message of messages) {
    if (message.sender === 'me') {
      turns.push({ role: 'user', text: message.text, chunkIds: [] })
    } else if (message.sources !== undefined) {
      turns.push({ role: 'assistant', text: message.text, chunkIds: message.sources.map(source => source.id) })
    }
  }
  return turns.slice(-MAX_HISTORY_TURNS)
}
