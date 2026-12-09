import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'

export type LanguageToolsView = 'translate' | 'listen'

/** A request to read the shown document aloud, for the page that knows its reading position. */
export interface ReadingRequest {
  id: number
  /** `here`: from the first passage the reader sees; `document`: the whole document. */
  scope: 'here' | 'document'
  documentId: string
  collectionId: string | null
}

/**
 * The Language tools of the right sidebar (#350): which of its views is shown (Translate or Read
 * aloud), so a selection action opens the right one, and the reader's "read from here / read the
 * document" requests, which the panel cannot serve itself: only the reading page knows what it
 * shows. Switching views neither forgets translations nor stops playback.
 */
export const useLanguageToolsStore = defineStore('languageTools', () => {
  const view = ref<LanguageToolsView>('translate')
  const readingRequest = shallowRef<ReadingRequest | null>(null)
  let nextId = 1

  function show (next: LanguageToolsView) {
    view.value = next
  }

  function requestReading (scope: ReadingRequest['scope'], documentId: string, collectionId: string | null) {
    readingRequest.value = { id: nextId++, scope, documentId, collectionId }
  }

  return { view, readingRequest, show, requestReading }
})
