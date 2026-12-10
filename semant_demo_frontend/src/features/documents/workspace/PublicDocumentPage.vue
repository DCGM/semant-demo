<template>
  <!-- The view fills the window below the app header; only its panes scroll (#600). -->
  <q-page class="public-document" :style-fn="fillHeight">
    <DocumentHeader
      :title="documentData ? (documentData.title || 'Untitled document') : (documentError ? 'Document not available' : '…')"
      :detail="detail"
      :document="documentData"
      :page-id="sync.currentPageId.value"
      :back="back"
    />

    <div v-if="documentError" class="text-negative q-pa-md" role="alert" data-testid="document-error">{{ documentError }}</div>
    <WorkspaceControls
      v-else
      :mode="workspace.shown.value"
      :narrow="workspace.narrow.value"
      :has-scan="workspace.hasScan.value"
      :notice="sync.notice.value"
      @update:mode="chooseMode"
    >
      <WhitespaceToggle v-model="preserveWhitespace" />
    </WorkspaceControls>

    <DocumentWorkspace
      v-if="!documentError"
      ref="workspacePane"
      v-model:narrow="workspace.narrow.value"
      :document-id="documentId"
      :collection-id="collectionId"
      :mode="workspace.shown.value"
      :page-id="pageId"
      :document-title="documentData?.title ?? ''"
      :highlights="sync.scanHighlights.value"
      :citation-highlights="sync.citationScanHighlights.value"
      :layout-cache="layouts"
      @navigate="onNavigate"
      @page-change="onScanPage"
      @loaded="onLoaded"
      @line-select="onLine"
      @line-focus="onLine"
    >
      <section
        class="public-document__text"
        aria-label="Document text"
        data-testid="text-scroll"
        @wheel.passive="onTextScroll"
        @touchstart.passive="onTextScroll"
      >
        <div v-if="text.error.value" class="text-negative q-mb-md" role="alert">{{ text.error.value }}</div>
        <q-btn
          v-if="firstOrder > 0"
          flat dense no-caps color="primary" icon="expand_less" label="Earlier text"
          class="q-mb-sm" :loading="text.loading.value" data-testid="text-earlier"
          @click="text.extend('before')"
        />
        <DocumentTextPane
          ref="textPane"
          :chunks="text.chunks.value"
          :preserve-whitespace="preserveWhitespace"
          :cited-chunk-id="citedChunkId"
          :active-range="activeRange"
          :active-approximate="!!sync.textFocus.value?.approximate"
          :spoken-range="spokenRange"
          :page-marks="sync.pageMarks.value"
          @text-click="onTextClick"
          @select="onTextSelect"
        >
          <template #gap="{ paragraph }">
            <div class="public-document__gap text-grey-7">
              {{ missingChunksText(gapSize(paragraph)) }}
              <q-btn
                flat dense no-caps size="sm" color="primary" label="Show"
                :loading="text.loading.value" @click="text.fillGap(paragraph.gapAfter!)"
              />
            </div>
          </template>
        </DocumentTextPane>
        <div v-if="!text.chunks.value.length" class="text-grey-7" data-testid="text-empty" aria-live="polite">
          <template v-if="text.loading.value"><q-spinner size="1.2em" class="q-mr-sm" />Loading the text…</template>
          <template v-else>No text is shown yet.</template>
        </div>
        <q-btn
          v-if="text.chunks.value.length && text.hasAfter.value"
          flat dense no-caps color="primary" icon="expand_more" label="More text"
          class="q-mt-sm" :loading="text.loading.value" data-testid="text-later"
          @click="text.extend('after')"
        />
      </section>
    </DocumentWorkspace>

    <!-- Translate (#349) and Read aloud (#350): a text selection's actions, beside it while the
         selection is there and in view (they follow it as the text scrolls). -->
    <Teleport to="body">
      <div
        v-if="selected"
        class="public-document__translate row no-wrap q-gutter-x-xs"
        :style="{ left: `${selected.x}px`, top: `${selected.y}px` }"
      >
        <q-btn
          no-caps unelevated dense color="primary" icon="translate" label="Translate"
          data-testid="selection-translate"
          @mousedown.prevent
          @click="translateSelection"
        />
        <q-btn
          no-caps unelevated dense color="primary" icon="volume_up" label="Read aloud"
          data-testid="selection-read-aloud"
          @mousedown.prevent
          @click="readSelection"
        />
      </div>
    </Teleport>

    <!-- The general right sidebar; the public view is read-only and has no collection tools. The
         document's metadata stays the default panel (the lowest order); AI Chat and Language tools
         open on request. -->
    <!-- AI Chat (#1022): the document chat of the collection reader, about the whole public document
         (or, opened through a collection, its passages there). fill: the conversation scrolls. -->
    <RightSidebarPanel
      :id="DOCUMENT_SIDEBAR_PANELS.chat"
      label="AI Chat"
      icon="forum"
      :order="2.5"
      :busy="documentChat.streaming.value"
      fill
    >
      <!-- keyed: another document gets a fresh panel, so a typed question is not asked about it -->
      <ScopedChatPanel
        v-bind="chatStrategy.panel.value"
        :key="`${collectionId ?? ''}:${documentId}`"
        :messages="documentChat.messages.value"
        :streaming="documentChat.streaming.value"
        :scope-label="documentChatScopeLabel(collectionId)"
        :empty-text="DOCUMENT_CHAT_EMPTY_TEXT"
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
    <RightSidebarPanel
      :id="DOCUMENT_SIDEBAR_PANELS.languageTools"
      label="Language tools"
      icon="translate"
      :order="3"
      :busy="translation.loading || tts.status === 'loading'"
    >
      <LanguageToolsPanel
        :document-id="documentId"
        :collection-id="collectionId"
        :selection="selectionSource"
        :language-hint="documentData?.language ?? null"
        can-read-document
        translate-empty-text="Select text in the document, then choose Translate beside it. Only the selected text is translated."
        listen-empty-text="Select text and choose Read aloud beside it, read from the first passage you see, or listen to a translation from the Translate view."
      />
    </RightSidebarPanel>
    <RightSidebarPanel :id="DOCUMENT_SIDEBAR_PANELS.metadata" label="Document" icon="description" :order="2">
      <DocumentMetadataPanel v-if="documentData" :document="documentData" />
      <div v-else class="text-caption text-grey-7">{{ documentError || 'Loading the document…' }}</div>
    </RightSidebarPanel>
  </q-page>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, shallowRef, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { Document, DocumentPage } from 'src/generated/api'
import { errorStatus } from 'src/shared/api'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import LanguageToolsPanel from 'src/features/languageTools/LanguageToolsPanel.vue'
import { useLanguageToolsStore } from 'src/features/languageTools/languageToolsStore'
import { useTtsStore } from 'src/features/tts/ttsStore'
import { useTranslationStore, type TranslationSource } from 'src/features/translation/translationStore'
import { useDocumentsRepository } from 'src/features/documents/useDocumentsRepository'
import DocumentMetadataPanel from '../DocumentMetadataPanel.vue'
import { createLayoutCache } from '../scan/pageAssets'
import type { ScanTarget } from '../scan/DocumentImagePane.vue'
import { selectionRange } from '../correspondence/layoutMap'
import { useDocumentText } from '../correspondence/useDocumentText'
import { useTextScanSync } from '../correspondence/useTextScanSync'
import { citeInReader, clearReaderCitation, requestedCitation } from '../readerCitation'
import { useUserStore } from 'src/features/auth/userStore'
import ScopedChatPanel from 'src/features/chat/ScopedChatPanel.vue'
import { documentChatKey } from 'src/features/chat/chatStorage'
import { useChatStrategy } from 'src/features/chat/chatStrategyStore'
import { DOCUMENT_CHAT_EMPTY_TEXT, DOCUMENT_CHAT_QUESTIONS, documentChatScopeLabel } from 'src/features/chat/documentChat'
import useScopedChat, { type ChatSource, type DocumentChatScope } from 'src/features/chat/useScopedChat'
import { DOCUMENT_SIDEBAR_PANELS } from '../viewer/documentSidebar'
import DocumentTextPane from '../viewer/DocumentTextPane.vue'
import WhitespaceToggle from '../viewer/WhitespaceToggle.vue'
import type { DocumentTextPaneApi, TextSelection } from '../viewer/documentTextPane'
import { gapSize, missingChunksText, rangeByChunk, rangeOrders, type ChunkRange, type TextPoint } from '../viewer/readerOffsets'
import DocumentHeader from './DocumentHeader.vue'
import DocumentWorkspace from './DocumentWorkspace.vue'
import { fillHeight } from './fillHeight'
import { returnLink } from './documentLink'
import { useWorkspaceMode } from './useWorkspaceMode'
import { parseMode, targetKey, withMode, withScanPage, type WorkspaceMode } from './workspaceMode'
import WorkspaceControls from './WorkspaceControls.vue'

// The public document view (#545, `/documents/:documentId`): the document's canonical text
// and its page scans in the paired workspace, with the text/scan correspondence (#544) and the
// document's metadata, its AI Chat (#1022) and Language tools in the general right sidebar.
// Read-only: no annotation is read and no editing state exists. A public document needs no collection; a restricted or unknown one is
// read through the collection it was found in (`?collection=<id>`, #279). Deep links: `?page=<page id>` opens a page
// and its text, `?chunk=<chunk id>&start=&end=` a passage (UTF-16 offsets in the chunk) and its
// lines, `?view=split|text|scan` the view, `?from=search|chat` the back link. A change of these
// on the same document (another link to it) is followed without reading the document again. The
// reader's own page changes in the scan viewer replace the passage with the page in the URL;
// the first page and pages opened for the text leave the link as it was.

/** The link's targets: a passage, or a page. */
const TARGETS = ['chunk', 'start', 'end', 'page'] as const
/** The targets a page the reader moved to replaces. */
const PASSAGE = ['chunk', 'start', 'end'] as const

const props = defineProps<{ documentId: string }>()

const route = useRoute()
const router = useRouter()
const documentData = shallowRef<Document | null>(null)
const documentError = ref('')
const textPane = ref<DocumentTextPaneApi | null>(null)
const workspacePane = ref<InstanceType<typeof DocumentWorkspace> | null>(null)
const pages = shallowRef<DocumentPage[]>([])
/** The text keeps its original whitespace (as in the collection reader), or collapses it. */
const preserveWhitespace = ref(true)
const layouts = shallowRef(createLayoutCache())
/** Whole-chunk evidence from a citation or a chunk-only deep link; not a selection. */
const citedChunkId = ref<string | null>(null)
/** `linkedRange` is a cited range (a translation's source, #349): shown over the text focus, dismissed by Escape. */
const citedRange = ref(false)
let citationGeneration = 0
/** A passage opened by a deep link, until another interaction. */
const linkedRange = shallowRef<ChunkRange | null>(null)
/** The deep link has been handled: from then on, page changes in the scan viewer are followed. */
let following = false
/** Incremented by every link target: an older one still loading gives up. */
let targetGeneration = 0
/** The targets of the URL this page wrote itself (the reader's page change): not a new link. */
let ownTarget: string | null = null
let manifestReady: () => void = () => undefined
let manifest: Promise<void> = Promise.resolve()
/**
 * The reader's text clicks and selections (also those still waiting for the manifest) and scan
 * page changes so far (#891); a page change is counted here because one made while a link
 * opens is not followed, so it begins no interaction of `sync`.
 */
let readerInteractions = 0
/** The reader's last action while the link opened was a scan page change: its text is shown once the link has opened. */
let followPageOnceOpen = false
/**
 * Changes whenever the reader does something in either pane, also before the scan's pages are
 * known: a link or citation still opening then leaves both panes to what the reader did (#891).
 */
const interactionMark = () => readerInteractions + sync.interactionCount()

const workspace = useWorkspaceMode(parseMode(route.query.view))
/** The collection the document was opened through (`?collection=`, #279): a restricted or
 * unknown document is readable only through it; a public one also without. */
const collectionId = computed(() => typeof route.query.collection === 'string' ? route.query.collection : null)
const text = useDocumentText(() => props.documentId, () => collectionId.value)
const sync = useTextScanSync({
  pages,
  layouts: () => layouts.value,
  chunks: text.chunks,
  pageChunks: text.pageChunks,
  focusScan: (request) => workspacePane.value?.focus(request) ?? Promise.resolve(false),
  revealText: (at) => { textPane.value?.revealRange(at) }
})

const back = computed(() => returnLink(route.query.from))
const pageId = computed(() => typeof route.query.page === 'string' ? route.query.page : null)
const firstOrder = computed(() => text.chunks.value[0]?.order ?? 0)
const activeRange = computed(() =>
  citedRange.value && linkedRange.value ? linkedRange.value : sync.textFocus.value?.range ?? linkedRange.value)
/** The subtitle and byline, after the title in the header. */
const detail = computed(() => {
  const d = documentData.value
  if (!d) return ''
  const byline = [d.author?.join(', '), d.yearIssued].filter(Boolean).join(', ') || 'Author and year unknown'
  return [d.subtitle, byline].filter(Boolean).join(' · ')
})

const queryNumber = (name: string) => {
  const v = route.query[name]
  return typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : null
}

function chooseMode (mode: WorkspaceMode) {
  workspace.chosen.value = mode
  void router.replace({ query: withMode(route.query, mode) })
}

// The text shown again: the passage last focused from the scan comes into view.
watch(workspace.shown, async (mode, before) => {
  const at = sync.textFocus.value?.range ?? linkedRange.value
  if (before !== 'scan' || mode === 'scan' || !at) return
  await nextTick()
  textPane.value?.revealRange(at)
})

/** The reader moved to another page in the scan: its buttons, page number or PageUp/PageDown. */
function onNavigate (page: DocumentPage) {
  ++readerInteractions
  followPageOnceOpen = !following
  const query = withScanPage(route.query, page.pageId, PASSAGE)
  ownTarget = targetKey(query, TARGETS)
  void router.replace({ query })
}

function onLoaded (info: { available: boolean, pages: DocumentPage[] }) {
  workspace.hasScan.value = info.available
  pages.value = info.pages
  manifestReady()
}

function onScanPage (page: DocumentPage, index: number) {
  if (following && !sync.isOwnPageChange(page.pageId)) linkedRange.value = null
  // A cited chunk may span pages: navigation must not dismiss its evidence outline.
  void sync.onScanPage(page, index, { follow: following })
}

/** A text click or selection on the scan; one made before the scan's pages are known waits for them (#891). */
function showInteractionOnScan (range: ChunkRange, options?: { markLine: boolean }) {
  ++readerInteractions
  followPageOnceOpen = false
  linkedRange.value = null
  citedRange.value = false
  void manifest.then(() => sync.showTextOnScan(range, options))
}

/** A scan line clicked or stepped to: its text is shown. */
function onLine (target: ScanTarget) {
  followPageOnceOpen = false
  void sync.showLineInText(target)
}

function onTextClick (point: TextPoint | null) {
  selected.value = null
  selectionSource.value = null
  if (!point) return
  showInteractionOnScan({ chunkId: point.chunkId, start: point.charOffset, end: point.charOffset }, { markLine: true })
}

function onTextSelect ({ start, end }: TextSelection, e: MouseEvent) {
  const range = selectionRange(start, end, text.chunks.value)
  selected.value = null
  if (!range) return
  showInteractionOnScan(range)
  if (range.end > range.start) {
    const source = translationSource(range)
    selectionSource.value = source
    selected.value = { source, ...buttonPlace(e) }
  }
}

// ── Translate (#349) ──
// A selection can be translated, by anyone (the public document needs no sign-in; the anonymous
// daily AI allowance applies), as in the collection reader: the server reads the text itself.
const translation = useTranslationStore()
const rightSidebar = useRightSidebarStore()
/** The current text selection's actions: its source and where its buttons are (null: not shown). */
const selected = shallowRef<{ source: TranslationSource, x: number, y: number } | null>(null)
/** The last text selection, for the Language tools: kept when its buttons are used or scrolled away. */
const selectionSource = shallowRef<TranslationSource | null>(null)

function translationSource (range: ChunkRange): TranslationSource {
  const chunks = text.chunks.value
  const parts = rangeByChunk(range, chunks)
  const shown = chunks.filter(c => parts[c.id]).map(c => c.text.slice(parts[c.id]!.start, parts[c.id]!.end)).join('')
  const orders = rangeOrders(range, chunks)
  return {
    documentId: props.documentId,
    collectionId: collectionId.value,
    ...range,
    order: orders?.order ?? null,
    endOrder: orders?.endOrder ?? null,
    text: shown,
    languageHint: documentData.value?.language ?? null
  }
}

/** Below the pointer where the selection ended, kept inside the window. */
function buttonPlace (e: MouseEvent): { x: number, y: number } {
  return {
    x: Math.max(8, Math.min(e.clientX - 40, window.innerWidth - 120)),
    y: Math.max(8, Math.min(e.clientY + 14, window.innerHeight - 48))
  }
}

/** The browser's selection in the document text, if it is one (not collapsed). */
function textSelectionRange (): Range | null {
  const selection = window.getSelection()
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) return null
  const range = selection.getRangeAt(0)
  return textPane.value?.root?.contains(range.commonAncestorContainer) ? range : null
}

/**
 * The text scrolled: the selection's buttons follow its end, and hide while it is out of view
 * (the selection itself stays, also in the Language tools).
 */
function placeActions () {
  const source = selectionSource.value
  const range = source ? textSelectionRange() : null
  if (!source || !range) {
    selected.value = null
    return
  }
  const rects = range.getClientRects()
  const last = rects[rects.length - 1] ?? range.getBoundingClientRect()
  const view = textPane.value?.root?.closest('[data-testid="text-scroll"]')?.parentElement?.getBoundingClientRect()
  const visible = last.bottom > (view?.top ?? 0) && last.top < (view?.bottom ?? window.innerHeight)
  selected.value = visible
    ? {
        source,
        x: Math.max(8, Math.min(last.right - 40, window.innerWidth - 120)),
        y: Math.max(8, Math.min(last.bottom + 14, window.innerHeight - 48))
      }
    : null
}

let placing = 0
function onAnyScroll () {
  if (!selectionSource.value || placing) return
  placing = requestAnimationFrame(() => { placing = 0; placeActions() })
}

/** The selection went (another click, a cleared selection): its buttons go too. */
function onSelectionChange () {
  if (selected.value && !textSelectionRange()) selected.value = null
}

function translateSelection () {
  const source = selected.value?.source
  if (!source) return
  selected.value = null
  void translation.translate(source)
  languageTools.show('translate')
  rightSidebar.activate(DOCUMENT_SIDEBAR_PANELS.languageTools)
}

// ── AI Chat (#1022) ──
// The collection reader's document chat: about all of a public document, for anyone (the guest
// daily AI allowance applies); opened through a collection, about its passages there, as the same
// conversation the collection reader keeps. A signed-in user's conversation is kept in this browser
// (`chatStorage.ts`), a guest's only for the visit. A typed question is asked about the current text
// selection, unless the user left it out (×) until the selection ends; there are no annotations here.
const userStore = useUserStore()
const chatStrategy = useChatStrategy()
const documentChat = useScopedChat((): DocumentChatScope => ({
  kind: 'document', collectionId: collectionId.value, documentId: props.documentId
}), {
  storageKey: (scope) => userStore.getUserId ? documentChatKey(userStore.getUserId, scope) : null,
  strategy: chatStrategy.requestStrategy
})
const selectionKey = (source: TranslationSource | null) => source ? `${source.chunkId}:${source.start}:${source.end}` : ''
const dismissedSelection = ref('')
watch(selectionSource, (source) => { if (!source) dismissedSelection.value = '' })
const chatFocus = computed(() => {
  const source = selectionSource.value
  if (!source || selectionKey(source) === dismissedSelection.value) return null
  return { kind: 'selection' as const, tag: null, text: source.text }
})
function dismissFocus () {
  dismissedSelection.value = selectionKey(selectionSource.value)
}
// Suggested questions and summaries are about the whole document; only a typed question is asked
// about the selection.
function askDocument (question: string, typed: boolean) {
  const source = typed && chatFocus.value ? selectionSource.value : null
  if (!source) {
    void documentChat.ask(question)
    return
  }
  void documentChat.ask(question, {
    kind: 'selection',
    tag: null,
    request: { kind: 'selection', chunkId: source.chunkId, start: source.start, end: source.end }
  })
}
function clearChat () {
  documentChat.reset()
  clearReaderCitation()
}
function onCite (source: ChatSource) {
  // The document chat is not a cross-document navigation tool; ignore a mismatched source.
  if (source.documentId !== props.documentId) return
  citeInReader(source.chunkId, source.order, props.documentId, collectionId.value)
}

// ── Read aloud (#350) ──
// The selection read aloud by anyone (the anonymous allowance applies): the server reads the
// public document's text itself. The part being spoken is marked and, until the reader clicks,
// selects or scrolls, followed in the text and on the scan.
const tts = useTtsStore()
const languageTools = useLanguageToolsStore()
const spokenRange = shallowRef<ChunkRange | null>(null)
let spokenMark = -1

function readSelection () {
  const source = selected.value?.source
  if (!source) return
  selected.value = null
  spokenMark = interactionMark()
  void tts.start({
    kind: 'original',
    documentId: source.documentId,
    collectionId: source.collectionId,
    chunkId: source.chunkId,
    start: source.start,
    end: source.end,
    languageHint: source.languageHint ?? null,
    scope: 'Selection',
    characters: source.text.length
  })
  languageTools.show('listen')
  rightSidebar.activate(DOCUMENT_SIDEBAR_PANELS.languageTools)
}

/** The first passage the reader sees: in the text when it is shown, else the first on the scan page. */
function readingPosition (): string | null {
  if (workspace.shown.value !== 'scan') return textPane.value?.firstVisibleChunk() ?? null
  const page = sync.currentPageId.value ?? pageId.value
  const onPage = text.chunks.value.find(c => (c as { startPageId?: string | null }).startPageId === page)
  return onPage?.id ?? null
}

/** Reads from the reading position (`here`; never the whole document instead) or the whole document, after its estimate. */
function readAloud (scope: 'here' | 'document') {
  spokenMark = interactionMark()
  void tts.readDocument(
    { documentId: props.documentId, collectionId: collectionId.value, languageHint: documentData.value?.language ?? null },
    scope,
    scope === 'here' ? readingPosition() : null
  )
  languageTools.show('listen')
  rightSidebar.activate(DOCUMENT_SIDEBAR_PANELS.languageTools)
}

watch(() => languageTools.readingRequest, (request) => {
  if (request && request.documentId === props.documentId && request.collectionId === collectionId.value) {
    readAloud(request.scope)
  }
})

/** Leaving the document or its collection stops reading it aloud and forgets its kept replay. */
function stopReadingHere () {
  const item = tts.item
  if (item?.kind === 'original' && (item.documentId !== props.documentId || item.collectionId !== collectionId.value)) tts.leave()
  else tts.forgetReplay()
}
watch(() => [props.documentId, collectionId.value], stopReadingHere)

watch(() => tts.spokenRange, async (spoken) => {
  if (!spoken || spoken.documentId !== props.documentId || spoken.collectionId !== collectionId.value) {
    if (spokenRange.value && !citedChunkId.value && !citedRange.value) sync.clearCitationScan()
    spokenRange.value = null
    return
  }
  if (spokenMark < 0) spokenMark = interactionMark() // a playback started from the sidebar
  const chunk = await text.openChunk(spoken.chunkId)
  if (!chunk || tts.spokenRange !== spoken) return
  const range = { chunkId: spoken.chunkId, start: spoken.start, end: spoken.end }
  spokenRange.value = range
  const following = spokenMark === interactionMark()
  await nextTick()
  if (following) textPane.value?.revealRange(range)
  void sync.showCitationOnScan(range, { focus: following })
})
watch(() => tts.active, (active) => { if (!active) spokenMark = -1 })

/** The wheel or a touch scrolls the text: a focus still on its way is cancelled (the selection's buttons follow it). */
function onTextScroll () {
  sync.cancel()
}

/** Keys that scroll the page cancel a focus still on its way, like the wheel (not in the scan viewer or a field). */
function onKeydown (e: KeyboardEvent) {
  const target = e.target as HTMLElement | null
  if (e.key === 'Escape' && (selected.value || selectionSource.value)) {
    selected.value = null
    selectionSource.value = null
  }
  if (e.key === 'Escape' && (citedChunkId.value || citedRange.value) && !target?.closest?.('input, textarea, [contenteditable]')) {
    ++citationGeneration
    citedChunkId.value = null
    if (citedRange.value) linkedRange.value = null
    citedRange.value = false
    sync.clearCitationScan()
    clearReaderCitation()
    return
  }
  if (!['PageUp', 'PageDown', 'ArrowUp', 'ArrowDown', 'Home', 'End', ' '].includes(e.key)) return
  if (target?.closest?.('[data-testid="workspace-scan"], input, textarea, [contenteditable]')) return
  sync.cancel()
}

async function open (documentId: string) {
  ++citationGeneration
  selected.value = null
  selectionSource.value = null
  citedRange.value = false
  following = false
  followPageOnceOpen = false
  linkedRange.value = null
  citedChunkId.value = null
  sync.clearCitationScan()
  text.reset()
  layouts.value = createLayoutCache()
  manifest = new Promise(resolve => { manifestReady = resolve })
  ownTarget = null
  const generation = ++targetGeneration
  const chunkId = typeof route.query.chunk === 'string' ? route.query.chunk : null
  if (chunkId) {
    await showPassage(documentId, chunkId, generation)
    return
  }
  await manifest
  if (documentId !== props.documentId) return
  following = true
  const shown = workspacePane.value?.currentPage()
  const index = shown ? pages.value.findIndex(p => p.pageId === shown.pageId) : -1
  if (pageId.value && shown && index >= 0) await sync.onScanPage(shown, index)
  if (!text.chunks.value.length && documentId === props.documentId) await text.openStart()
}

/** A chunk-only link cites the complete passage; an explicit range keeps normal point/range focus. */
async function showPassage (documentId: string, chunkId: string, generation: number) {
  // A new link replaces what the previous one marked, also when the reader acts while it opens.
  linkedRange.value = null
  citedChunkId.value = null
  sync.clearCitationScan()
  const mark = interactionMark()
  const chunk = await text.openChunk(chunkId)
  await manifest
  if (documentId !== props.documentId || generation !== targetGeneration) return
  following = true
  if (!chunk) return
  const length = chunk.text.length
  const start = Math.min(queryNumber('start') ?? 0, length)
  const end = Math.min(length, Math.max(start, queryNumber('end') ?? start))
  const wholeChunk = route.query.start == null && route.query.end == null
  citedChunkId.value = wholeChunk ? chunkId : null
  // The reader clicked, selected or changed the scan page while the link opened: that wins, a
  // cited chunk keeps its outline.
  if (mark !== interactionMark()) {
    // A page change, not followed while the link opened, is followed now, as one made afterwards.
    const shown = workspacePane.value?.currentPage()
    const index = shown ? pages.value.findIndex(p => p.pageId === shown.pageId) : -1
    if (followPageOnceOpen && shown && index >= 0) void sync.onScanPage(shown, index)
    followPageOnceOpen = false
    if (wholeChunk) await sync.showCitationOnScan({ chunkId, start: 0, end: length }, { focus: false })
    return
  }
  linkedRange.value = end > start ? { chunkId, start, end } : null
  await nextTick()
  textPane.value?.revealRange({ chunkId, start })
  if (wholeChunk) await sync.showCitationOnScan({ chunkId, start: 0, end: length })
  else await sync.showTextOnScan({ chunkId, start, end }, { markLine: end === start })
}

/**
 * Another link to this document (a query change; the page is reused): its passage is shown
 * with the text read so far. A page alone is opened by the scan viewer (`pageId`) and its
 * text followed from there.
 */
function followLink () {
  const generation = ++targetGeneration
  const chunkId = typeof route.query.chunk === 'string' ? route.query.chunk : null
  if (chunkId) {
    void showPassage(props.documentId, chunkId, generation)
    return
  }
  citedChunkId.value = null
  sync.clearCitationScan()
  // The scan shows the linked page already: its text is shown as for a page change.
  const shown = workspacePane.value?.currentPage()
  const index = shown ? pages.value.findIndex(p => p.pageId === shown.pageId) : -1
  if (shown && index >= 0 && shown.pageId === pageId.value) {
    linkedRange.value = null
    void sync.onScanPage(shown, index)
  }
}

async function loadDocument (id: string) {
  documentData.value = null
  documentError.value = ''
  try {
    const doc = await useDocumentsRepository().getById(id, collectionId.value)
    if (id === props.documentId) documentData.value = doc
  } catch (e) {
    if (id !== props.documentId) return
    citedChunkId.value = null
    sync.clearCitationScan()
    documentError.value = errorStatus(e) === 404
      // Unknown and restricted documents are not told apart (#279).
      ? (collectionId.value
          ? 'This document is not in this collection, or the collection is not available to you.'
          : 'This document is not in the public corpus. A restricted document opens only from a collection that holds it.')
      : 'The document could not be loaded.'
  }
}

// External citation actions use the same presentation as chunk-only links. The document
// endpoint still enforces corpus/collection access; a missing chunk leaves no highlight.
watch(requestedCitation, async (citation) => {
  const generation = ++citationGeneration
  citedChunkId.value = null
  sync.clearCitationScan()
  if (!citation || citation.documentId !== props.documentId || citation.collectionId !== collectionId.value || documentError.value) return
  const mark = interactionMark()
  const chunk = await text.openChunk(citation.chunkId)
  await manifest
  if (generation !== citationGeneration || !chunk || citation.documentId !== props.documentId) return
  await nextTick()
  if (generation !== citationGeneration) return
  if (citation.range) {
    // An exact range (a translation's source, #349): marked as a linked passage is, outlined on the scan.
    const range = { chunkId: chunk.id, start: citation.range.start, end: citation.range.end }
    const untouched = mark === interactionMark()
    linkedRange.value = range
    citedRange.value = true
    if (untouched) textPane.value?.revealRange(range)
    void sync.showCitationOnScan(range, { focus: untouched })
    return
  }
  citedChunkId.value = chunk.id
  // As for a link: a click or selection made meanwhile wins, and the outline is still drawn.
  const untouched = mark === interactionMark()
  if (untouched) textPane.value?.scrollToChunk(chunk.id)
  void sync.showCitationOnScan({ chunkId: chunk.id, start: 0, end: chunk.text.length }, { focus: untouched })
})

// Another document is read anew; another link to this one (a query-only navigation: Vue
// Router reuses the page) shows its target with the document read so far.
watch(() => [props.documentId, targetKey(route.query, TARGETS), collectionId.value] as const, ([id, key, collection], before) => {
  if (!before || id !== before[0] || collection !== before[2]) {
    void loadDocument(id)
    void open(id)
    return
  }
  if (route.name !== 'document' || key === before[1] || key === ownTarget) return
  ownTarget = null
  followLink()
}, { immediate: true })
watch(() => route.query.view, (view) => {
  if (route.name !== 'document') return
  workspace.chosen.value = parseMode(view) ?? 'split'
})

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('scroll', onAnyScroll, { capture: true, passive: true })
  document.addEventListener('selectionchange', onSelectionChange)
})
onBeforeUnmount(() => {
  ++citationGeneration
  selected.value = null
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('scroll', onAnyScroll, { capture: true })
  document.removeEventListener('selectionchange', onSelectionChange)
  if (placing) cancelAnimationFrame(placing)
  const item = tts.item
  if (item?.kind === 'original' && item.documentId === props.documentId) tts.leave() // nothing to read again elsewhere
  else tts.forgetReplay()
  sync.cancel()
  sync.clearCitationScan()
})
</script>

<style scoped>
.public-document {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
}

.public-document__text {
  position: relative;
  min-height: 100%;
  padding: 16px 20px 24px;
}

.public-document__translate {
  position: fixed;
  z-index: 3000;
}

.public-document__gap {
  margin: 0 0 18px;
  font-size: 0.85rem;
}

@media (max-width: 599px) {
  .public-document__text {
    padding: 12px 12px 20px;
  }
}
</style>
