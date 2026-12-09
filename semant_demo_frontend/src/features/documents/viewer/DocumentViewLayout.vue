<template>
  <q-layout
    ref="layoutRef"
    view="hHh LpR lff"
    container
    class="document-detail-layout"
    :style="layoutStyle"
  >
    <q-header class="doc-header">
      <DocumentHeader
        :title="documentData ? (documentData.title || 'Untitled document') : '…'"
        :detail="documentData?.subtitle ?? ''"
        :document="documentData"
        :back="{ to: backRoute, label: backText, ariaLabel: backLabel }"
      >
        <div class="collection-context ellipsis" :title="`Collection: ${activeCollectionName}`" data-testid="document-collection">
          <q-icon name="collections_bookmark" size="16px" class="q-mr-xs" aria-hidden="true" />
          <span class="sr-only">Collection: </span><span>{{ activeCollectionName }}</span>
        </div>
      </DocumentHeader>
    </q-header>

    <!-- The tools are panels of the app's right sidebar; they get the document's context through props. -->
    <RightSidebarPanel :id="DOCUMENT_SIDEBAR_PANELS.tags" label="Tags" icon="sell" :order="0">
      <DocumentTagsPanel ref="tagsPanelRef" :collection-id="collectionId" :document-id="documentId" />
    </RightSidebarPanel>
    <!-- The AI panel grows naturally and scrolls with the right sidebar. -->
    <RightSidebarPanel
      :id="DOCUMENT_SIDEBAR_PANELS.ai"
      label="AI Tagging"
      icon="auto_awesome"
      :order="1"
      :busy="aiAssist.isRunning.value || aiAssist.isSelectionRunning.value"
    >
      <AiAssistPanel :collection-id="collectionId" :document-id="documentId" />
    </RightSidebarPanel>
    <!-- AI Chat: summaries and questions about the document in one conversation (#248, #245).
         fill: the conversation scrolls; the controls and the question input stay in view -->
    <RightSidebarPanel
      :id="DOCUMENT_SIDEBAR_PANELS.chat"
      label="AI Chat"
      icon="forum"
      :order="1.5"
      :busy="documentChat.streaming.value"
      fill
    >
      <!-- keyed: another document gets a fresh panel, so a typed question is not asked about it -->
      <ScopedChatPanel
        v-bind="chatStrategy.panel.value"
        :key="`${collectionId}:${documentId}`"
        :messages="documentChat.messages.value"
        :streaming="documentChat.streaming.value"
        scope-label="Asking about this document's passages in the collection"
        empty-text="Summarize this document or ask a question about it. Answers cite its passages as S1, S2…; click one to show it in the text."
        summaries
        :suggested-questions="DOCUMENT_CHAT_QUESTIONS"
        :focus="chatFocus"
        @summarize="documentChat.summarize"
        @ask="askDocument"
        @dismiss-focus="dismissFocus"
        @stop="documentChat.stop"
        @new-conversation="clearChat"
        @cite="onCite"
      />
    </RightSidebarPanel>
    <!-- Language tools (#349, #350): the reader's selection translated or read aloud, on request -->
    <RightSidebarPanel
      :id="DOCUMENT_SIDEBAR_PANELS.languageTools"
      label="Language tools"
      icon="translate"
      :order="1.7"
      :busy="translation.loading || tts.status === 'loading'"
    >
      <LanguageToolsPanel
        :document-id="documentId"
        :collection-id="collectionId"
        :selection="translationSelection"
        :language-hint="documentData?.language ?? null"
        can-read-document
        translate-empty-text="Select text in the document, then choose Translate in the menu that opens. Only the selected text is translated."
      />
    </RightSidebarPanel>
    <RightSidebarPanel :id="DOCUMENT_SIDEBAR_PANELS.metadata" label="Document" icon="description" :order="2">
      <DocumentMetadataPanel v-if="documentData" :document="documentData" />
    </RightSidebarPanel>

    <q-page-container>
      <!-- No access to the collection (or it is gone): a public document is still readable without it (#279). -->
      <q-banner v-if="collectionUnavailable" class="bg-amber-1 text-grey-9 q-ma-md" rounded role="alert" data-testid="collection-unavailable">
        <template #avatar><q-icon name="lock" color="amber-9" /></template>
        This collection cannot be opened: it does not exist or is not shared with you. Its
        annotations are not shown.
        <template #action>
          <q-btn flat no-caps color="primary" label="Open the public document" :to="documentLink(documentId)" />
        </template>
      </q-banner>
      <router-view />
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import { Document } from 'src/generated/api'
import { useDocumentsStore } from 'src/features/documents/documentsStore'
import DocumentMetadataPanel from 'src/features/documents/DocumentMetadataPanel.vue'
import { useUserCollectionsStore } from 'src/features/user_collections/userCollectionsStore'
import AiAssistPanel from 'src/features/annotations/AiAssistPanel.vue'
import DocumentTagsPanel from 'src/features/annotations/DocumentTagsPanel.vue'
import { useTagsStore } from 'src/features/annotations/tagsStore'
import useAiAssistance from 'src/features/annotations/useAiAssistance'
import useTagSpans from 'src/features/annotations/useTagSpans'
import { citeInReader, clearReaderCitation } from 'src/features/documents/readerCitation'
import ScopedChatPanel from 'src/features/chat/ScopedChatPanel.vue'
import { useChatStrategy } from 'src/features/chat/chatStrategyStore'
import useScopedChat, { type ChatFocus, type ChatSource, type DocumentChatScope } from 'src/features/chat/useScopedChat'
import {
  dismissReaderFocus, dismissedFocusKey, focusKey, readerFocus, type ReaderFocus
} from 'src/features/documents/readerFocus'
import { documentChatKey } from 'src/features/chat/chatStorage'
import { useUserStore } from 'src/features/auth/userStore'
import { DOCUMENT_SIDEBAR_PANELS } from './documentSidebar'
import DocumentHeader from 'src/features/documents/workspace/DocumentHeader.vue'
import LanguageToolsPanel from 'src/features/languageTools/LanguageToolsPanel.vue'
import { useTtsStore } from 'src/features/tts/ttsStore'
import { useTranslationStore, type TranslationSource } from 'src/features/translation/translationStore'
import { documentLink } from 'src/features/documents/workspace/documentLink'

// The document view: header, the tags, AI tagging and document tools as panels of the
// app's right sidebar, and the reader (child route). It loads the document, collection and tags and
// clears the annotation and AI state when the document or collection changes.
interface Props {
  collectionId: string
  documentId: string
}

const props = defineProps<Props>()
const route = useRoute()
const sidebar = useRightSidebarStore()
const layoutRef = ref<unknown>(null)
const layoutHeight = ref<string>('auto')
const documentsStore = useDocumentsStore()
const { activeDocument } = storeToRefs(documentsStore)
const { fetchDocument } = documentsStore
const collectionsStore = useUserCollectionsStore()
const { activeCollection } = storeToRefs(collectionsStore)
const { fetchCollection } = collectionsStore
const tagsStore = useTagsStore()
const { fetchTagsByCollection } = tagsStore
const aiAssist = useAiAssistance()
const tagSpans = useTagSpans()
// Document chat (#248): one conversation per document of a collection, kept in this browser
// for the signed-in user (ADR 0012 decision 1), so it comes back after a reload or on
// returning to the document; *New conversation* forgets it.
const userStore = useUserStore()
const chatStrategy = useChatStrategy()
const documentChat = useScopedChat((): DocumentChatScope => ({
  kind: 'document', collectionId: props.collectionId, documentId: props.documentId
}), {
  storageKey: (scope) => userStore.getUserId ? documentChatKey(userStore.getUserId, scope) : null,
  strategy: chatStrategy.requestStrategy
})
function clearChat () {
  documentChat.reset()
  clearReaderCitation()
}
// The reader's selection or open annotation is asked about with the next question (#843),
// unless the user left it out (×) until the selection ends (`readerFocus.ts`). Compared by
// position, as the reader publishes the same selection again when its preview text changes.
function dismissFocus () {
  dismissReaderFocus()
}
const chatFocus = computed((): (Pick<ChatFocus, 'kind' | 'tag'> & { text: string, focus: ReaderFocus }) | null => {
  const focus = readerFocus.value
  if (!focus || focusKey(focus) === dismissedFocusKey.value) return null
  if (focus.documentId !== props.documentId || focus.collectionId !== props.collectionId) return null
  const tag = focus.tagId ? tagsStore.tags.find(t => t.id === focus.tagId)?.name ?? null : null
  return { kind: focus.spanId ? 'annotation' : 'selection', tag: focus.spanId ? tag : null, text: focus.text, focus }
})
// Suggested questions and summaries are about the whole document; only a typed question is
// asked about the selection.
function askDocument (question: string, typed: boolean) {
  const shown = typed ? chatFocus.value : null
  if (!shown) {
    void documentChat.ask(question)
    return
  }
  const { focus } = shown
  void documentChat.ask(question, {
    kind: shown.kind,
    tag: shown.tag,
    request: focus.spanId
      ? { kind: 'annotation', spanId: focus.spanId }
      : { kind: 'selection', chunkId: focus.chunkId, start: focus.start, end: focus.end }
  })
}
// Translation (#349): the reader's selection (the one the chat may ask about) can be translated
// from the panel too. The panel lists this document's translations of the reading session; the
// store keeps them while the tab is open and forgets them when the account changes.
const translation = useTranslationStore()
const tts = useTtsStore()
const translationSelection = computed((): TranslationSource | null => {
  const focus = readerFocus.value
  if (!focus || focus.documentId !== props.documentId || focus.collectionId !== props.collectionId) return null
  const { documentId, collectionId, chunkId, start, end, text } = focus
  return {
    documentId,
    collectionId,
    chunkId,
    start,
    end,
    text,
    order: focus.order ?? null,
    endOrder: focus.endOrder ?? null,
    languageHint: documentData.value?.language ?? null
  }
})
function onCite (source: ChatSource) {
  // Document chat is not a cross-document navigation tool; ignore a mismatched source.
  if (source.documentId !== props.documentId) return
  citeInReader(source.chunkId, source.order, props.documentId, props.collectionId)
}
const tagsPanelRef = ref<InstanceType<typeof DocumentTagsPanel> | null>(null)
/** The collection could not be read (no access, or it does not exist). */
const collectionUnavailable = ref(false)

// Summaries are the chat's answers (#245, #651): the server summarizes the document's chunks in
// the collection, the chat's scope; a long document's summary of its first chunks says so as
// partial coverage.
const DOCUMENT_CHAT_QUESTIONS = [
  'Who are the people and places mentioned, and what is their role?',
  'When and where does this take place?'
]

// Ctrl+F searches the tags while the Tags panel is the sidebar's active panel (also when
// the sidebar is closed or mini); otherwise the browser's own find is left alone.
function onCtrlF(e: KeyboardEvent) {
  if (!e.ctrlKey) return
  if (e.key.toLowerCase() !== 'f') return
  if (sidebar.activePanelId !== DOCUMENT_SIDEBAR_PANELS.tags) return
  e.preventDefault()
  sidebar.activate(DOCUMENT_SIDEBAR_PANELS.tags)
  void nextTick(() => tagsPanelRef.value?.focusSearch())
}

// The document page shows auto spans only while the AI Tagging panel is the active one.
watch(() => sidebar.activePanelId === DOCUMENT_SIDEBAR_PANELS.ai, (active) => {
  aiAssist.aiPanelActive.value = active
  if (!active) aiAssist.highlightedAutoSpanId.value = null
}, { immediate: true })

onBeforeUnmount(() => {
  // Leaving the document view aborts document-wide and selection runs; their late
  // events are ignored. Suggestions already saved stay saved.
  clearReaderCitation()
  aiAssist.reset()
  aiAssist.aiPanelActive.value = false
  aiAssist.highlightedAutoSpanId.value = null
})

const documentData = computed<Document | null>(() => activeDocument.value ?? null)

const activeCollectionName = computed(() => {
  if (activeCollection.value?.id === props.collectionId) {
    return activeCollection.value.name
  }
  return 'Unknown collection'
})

const layoutStyle = computed(() => ({
  '--document-layout-height': layoutHeight.value
}))

// Opened from the collection's annotation workspace (#329), it leads back there. (No route
// when the layout is mounted without a router, as in component tests.)
const fromAnnotations = computed(() => route?.query.from === 'annotations')
const backLabel = computed(() => fromAnnotations.value ? 'Back to annotations' : 'Back to collection documents')
const backText = computed(() => fromAnnotations.value ? 'Annotations' : 'Documents')
const backRoute = computed(() => ({
  name: fromAnnotations.value ? 'collectionAnnotations' : 'collectionDocumentsTagging',
  params: {
    collectionId:
      props.collectionId ||
      (typeof route.params.collectionId === 'string' ? route.params.collectionId : '')
  }
}))

const getLayoutElement = (): HTMLElement | null => {
  const target = layoutRef.value as { $el?: Element } | HTMLElement | null

  if (!target) {
    return null
  }

  if (target instanceof HTMLElement) {
    return target
  }

  if (target.$el instanceof HTMLElement) {
    return target.$el
  }

  return null
}

const updateLayoutHeight = () => {
  const layoutElement = getLayoutElement()
  if (!layoutElement) {
    return
  }

  const { top } = layoutElement.getBoundingClientRect()
  const normalizedTop = Math.max(top, 0)
  const computedHeight = Math.max(window.innerHeight - normalizedTop, 320)

  layoutHeight.value = `${Math.round(computedHeight)}px`
}

watch(
  () => [props.documentId, props.collectionId] as const,
  async ([documentId, collectionId]) => {
    clearReaderCitation()
    // Reset shared AI assistance state so stale "Processed N chunks" / pending
    // suggestions from the previous document don't leak into the new one.
    aiAssist.reset()
    tagSpans.clearAll()
    // Read through the collection: a restricted or unknown document is readable only so (#279).
    await fetchDocument(documentId, collectionId)
  },
  { immediate: true }
)

watch(
  () => props.collectionId,
  async (collectionId) => {
    // A run of the previous collection must not add suggestions to the new one, and its
    // annotations (the same chunk can be in both) must not stay on screen.
    aiAssist.reset()
    tagSpans.clearAll()
    collectionUnavailable.value = false
    await fetchCollection(collectionId)
    if (collectionId !== props.collectionId) return
    collectionUnavailable.value = activeCollection.value?.id !== collectionId
    await fetchTagsByCollection(collectionId)
  },
  { immediate: true }
)

onMounted(async () => {
  await nextTick()
  updateLayoutHeight()

  window.addEventListener('resize', updateLayoutHeight, { passive: true })
  window.addEventListener('scroll', updateLayoutHeight, { passive: true })
  window.addEventListener('keydown', onCtrlF)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateLayoutHeight)
  window.removeEventListener('scroll', updateLayoutHeight)
  window.removeEventListener('keydown', onCtrlF)
})
</script>

<style scoped>
.document-detail-layout {
  height: var(--document-layout-height, auto);
  min-height: 0;
  background: #fff;
}

.doc-header {
  background: #ffffff;
  color: #1f2a37;
}

.collection-context {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 280px;
  font-size: 0.85rem;
  font-weight: 500;
  color: #475569;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
}
</style>
