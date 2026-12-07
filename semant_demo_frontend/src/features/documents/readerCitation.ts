import { readonly, ref } from 'vue'

/** A cited range within the document (`RequestedCitation.range`). */
export interface CitedRange {
  start: number
  end: number
  /** The order of the chunk the range ends in, when known, so the reader can load it too. */
  endOrder: number | null
}

export interface RequestedCitation {
  /** The exact document and collection context in which the citation may be shown. */
  documentId: string
  collectionId: string | null
  chunkId: string
  /** The cited chunk's position in the document, when known; lets the reader load it into
   * the displayed window on demand (useChunkWindow.loadUntil) if it isn't shown yet. */
  order: number | null
  /**
   * An exact range instead of the whole chunk (a translation's source, #349): UTF-16 offsets from
   * the start of `chunkId`, half-open; `end` may run on into later chunks, up to `endOrder`.
   */
  range?: CitedRange | null
  /** Bumped on every request, so clicking the same citation again still re-triggers the scroll. */
  token: number
}

// Module-scope singleton: the sidebar panels that cite text (AI Chat with its summaries,
// #248/#249; Translate, #349) live in `DocumentViewLayout` or beside the public document view,
// with no prop/event path to the page showing the text. The collection reader and the public
// document view watch `requestedCitation`: they load the cited chunk, scroll to it and mark it on
// the text and the scan. A citation is a whole chunk or, with `range`, an exact range: any
// feature that points at exact text (a translation's source; later, the passage read aloud,
// #350) asks for it here.
const requested = ref<RequestedCitation | null>(null)
let token = 0

/** The reader's latest citation request, which it scrolls to and highlights. */
export const requestedCitation = readonly(requested)

/** Navigation is scoped to the document/collection: a citation cannot grant read access. */
export function citeInReader (
  chunkId: string, order: number | null, documentId: string, collectionId: string | null,
  range: CitedRange | null = null
): void {
  requested.value = { documentId, collectionId, chunkId, order, range, token: ++token }
}

/** Dismiss the highlighted citation without changing the conversation or annotations. */
export function clearReaderCitation (): void {
  requested.value = null
}
