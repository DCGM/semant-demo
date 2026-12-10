<template>
  <!-- AI Chat: summaries and questions about the document in one conversation (#248, #245, #1022).
       fill: the conversation scrolls; the controls and the question input stay in view -->
  <RightSidebarPanel
    :id="DOCUMENT_SIDEBAR_PANELS.chat"
    label="AI Chat"
    icon="forum"
    :order="order"
    :busy="chat.streaming.value"
    fill
  >
    <!-- keyed: another document gets a fresh panel, so a typed question is not asked about it -->
    <ScopedChatPanel
      v-bind="strategy.panel.value"
      :key="`${collectionId ?? ''}:${documentId}`"
      :messages="chat.messages.value"
      :streaming="chat.streaming.value"
      :scope-label="collectionId === null ? 'Asking about this document' : 'Asking about this document\'s passages in the collection'"
      empty-text="Summarize this document or ask a question about it. Answers cite its passages as S1, S2…; click one to show it in the text."
      summaries
      :suggested-questions="QUESTIONS"
      :focus="focus"
      @summarize="chat.summarize"
      @ask="ask"
      @dismiss-focus="dismissReaderFocus"
      @stop="chat.stop"
      @new-conversation="clear"
      @cite="cite"
    />
  </RightSidebarPanel>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useTagsStore } from 'src/features/annotations/tagsStore'
import { useUserStore } from 'src/features/auth/userStore'
import ScopedChatPanel from 'src/features/chat/ScopedChatPanel.vue'
import { documentChatKey } from 'src/features/chat/chatStorage'
import { useChatStrategy } from 'src/features/chat/chatStrategyStore'
import useScopedChat, { type ChatFocus, type ChatSource, type DocumentChatScope } from 'src/features/chat/useScopedChat'
import { citeInReader, clearReaderCitation } from '../readerCitation'
import { dismissReaderFocus, dismissedFocusKey, focusKey, readerFocus, type ReaderFocus } from '../readerFocus'
import { DOCUMENT_SIDEBAR_PANELS } from './documentSidebar'

// The document chat's sidebar panel, shared by the collection reader (#248) and the public
// document view (#1022): one conversation per document of a collection, or per public document
// (`collectionId` null; guests may ask too), kept in this browser for the signed-in user (ADR 0012
// decision 1), so it comes back after a reload or on returning to the document; *New
// conversation* forgets it. The page's selection or open annotation (`readerFocus.ts`) is asked
// about with the next typed question, unless the user left it out (×) until the selection ends.
// Citations are shown by the page through `readerCitation.ts`.

const props = withDefaults(defineProps<{
  collectionId: string | null
  documentId: string
  /** The panel's place in the sidebar (`RightSidebarPanel`'s `order`). */
  order?: number
}>(), { order: 1.5 })

// Summaries are the chat's answers (#245, #651): the server summarizes the chat's scope, and a long
// document's summary of its first passages says so as partial coverage. Suggested questions are
// about the whole document.
const QUESTIONS = [
  'Who are the people and places mentioned, and what is their role?',
  'When and where does this take place?'
]

const userStore = useUserStore()
const tagsStore = useTagsStore()
const strategy = useChatStrategy()
const chat = useScopedChat((): DocumentChatScope => ({
  kind: 'document', collectionId: props.collectionId, documentId: props.documentId
}), {
  storageKey: (scope) => userStore.getUserId ? documentChatKey(userStore.getUserId, scope) : null,
  strategy: strategy.requestStrategy
})

// Compared by position, as the reader publishes the same selection again when its preview text changes.
const focus = computed((): (Pick<ChatFocus, 'kind' | 'tag'> & { text: string, focus: ReaderFocus }) | null => {
  const current = readerFocus.value
  if (!current || focusKey(current) === dismissedFocusKey.value) return null
  if (current.documentId !== props.documentId || current.collectionId !== props.collectionId) return null
  const tag = current.tagId ? tagsStore.tags.find(t => t.id === current.tagId)?.name ?? null : null
  return { kind: current.spanId ? 'annotation' : 'selection', tag: current.spanId ? tag : null, text: current.text, focus: current }
})

// Suggested questions and summaries are about the whole document; only a typed question is
// asked about the selection.
function ask (question: string, typed: boolean) {
  const shown = typed ? focus.value : null
  if (!shown) {
    void chat.ask(question)
    return
  }
  const current = shown.focus
  void chat.ask(question, {
    kind: shown.kind,
    tag: shown.tag,
    request: current.spanId
      ? { kind: 'annotation', spanId: current.spanId }
      : { kind: 'selection', chunkId: current.chunkId, start: current.start, end: current.end }
  })
}

function clear () {
  chat.reset()
  clearReaderCitation()
}

function cite (source: ChatSource) {
  // The document chat is not a cross-document navigation tool; ignore a mismatched source.
  if (source.documentId !== props.documentId) return
  citeInReader(source.chunkId, source.order, props.documentId, props.collectionId)
}
</script>
