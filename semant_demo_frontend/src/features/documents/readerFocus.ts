import { readonly, shallowRef } from 'vue'

/**
 * What the user selected in the reader, for the document chat (#843): a text selection, or
 * the annotation open in the popover (`spanId`). `chunkId`/`start`/`end` are the reader's
 * selection (UTF-16 offsets from the start of `chunkId`, possibly running into later chunks).
 * `text` is the selected text as the reader shows it, for the chat's preview only: the
 * request carries the position and the server reads the text itself. `order` and `endOrder`: the
 * orders of the chunks the selection starts and ends in (a translation's source label and its way
 * back to the text, #349).
 */
export interface ReaderFocus {
  documentId: string
  /** The collection the document is read in; null in the public document view (#1022). */
  collectionId: string | null
  chunkId: string
  start: number
  end: number
  spanId: string | null
  tagId: string | null
  text: string
  order?: number | null
  endOrder?: number | null
}

// Module-scope singleton like `readerCitation.ts`: the reader (a child route) owns the selection,
// the chat panel lives in `DocumentViewLayout` with no prop/event path between them. The public
// document view publishes its text selection here too, for the same chat panel (#1022). A new value
// for every selection change, so a chat that left one out sees the next.
const current = shallowRef<ReaderFocus | null>(null)

/** The reader's current selection, or null when nothing is selected. */
export const readerFocus = readonly(current)

export function setReaderFocus (focus: ReaderFocus | null): void {
  current.value = focus
}

// The focus the user left out of the chat (×), by `focusKey`, until the reader's selection ends:
// a selection made again afterwards, even of the same text, is offered again. Not cleared when
// the focus only goes null for a moment (its chunk leaving the loaded window while scrolling).
const dismissed = shallowRef('')

/** The key of the focus left out of the chat, or '' when none is. */
export const dismissedFocusKey = readonly(dismissed)

export function dismissReaderFocus (): void {
  dismissed.value = focusKey(current.value)
}

/** The reader's selection ended (cleared, or the reader left): nothing stays left out. */
export function forgetDismissedFocus (): void {
  dismissed.value = ''
}

/** What a focus is about, independent of its preview text: the same key, the same selection. */
export function focusKey (focus: ReaderFocus | null): string {
  if (!focus) return ''
  return `${focus.documentId}:${focus.collectionId}:${focus.chunkId}:${focus.start}:${focus.end}:${focus.spanId ?? ''}`
}
