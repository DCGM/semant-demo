import { readonly, shallowRef } from 'vue'

/**
 * What the user selected in the reader, for the document chat (#843): a text selection, or
 * the annotation open in the popover (`spanId`). `chunkId`/`start`/`end` are the reader's
 * selection (UTF-16 offsets from the start of `chunkId`, possibly running into later chunks).
 * `text` is the selected text as the reader shows it, for the chat's preview only: the
 * request carries the position and the server reads the text itself.
 */
export interface ReaderFocus {
  documentId: string
  collectionId: string
  chunkId: string
  start: number
  end: number
  spanId: string | null
  tagId: string | null
  text: string
}

// Module-scope singleton like `readerCitation.ts`: the reader (a child route) owns the selection,
// the chat panel lives in `DocumentViewLayout` with no prop/event path between them. A new value
// for every selection change, so a chat that left one out sees the next.
const current = shallowRef<ReaderFocus | null>(null)

/** The reader's current selection, or null when nothing is selected. */
export const readerFocus = readonly(current)

export function setReaderFocus (focus: ReaderFocus | null): void {
  current.value = focus
}

/** What a focus is about, independent of its preview text: the same key, the same selection. */
export function focusKey (focus: ReaderFocus | null): string {
  if (!focus) return ''
  return `${focus.documentId}:${focus.collectionId}:${focus.chunkId}:${focus.start}:${focus.end}:${focus.spanId ?? ''}`
}
