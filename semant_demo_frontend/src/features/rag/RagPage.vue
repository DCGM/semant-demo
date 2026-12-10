<template>
  <q-page padding>
    <div style="max-width: 900px; margin: 0 auto; width: 100%;">

      <div class="q-pa-md flex-1 overflow-auto" ref="chatArea">
        <q-chat-message
          v-for="(message, index) in messages"
          :key="message.id"
          :name="message.sender"
          :sent="message.sender === 'me'"
          :bg-color="message.sender === 'me' ? 'light-blue-2' : 'grey-2'"
          :text-color="message.sender === 'me' ? 'black' : 'black'"
          class="message-bubble"
        >
          <template v-slot:default>
            <div class="row items-center justify-between q-mt-sm q-pt-xs" style="border-top: 1px solid rgba(0,0,0,0.05)">
              <!-- message TEXT  -->
              <div
                v-html="replaceSourcesAndConvertToMarcdown(message)" class="markdown-body"
                @mouseup="handleMouseUp(index)"
                @click.capture="singleSourceClicks"
                @dblclick.capture="doubleSourceClicks"
              ></div>
              <!-- show sources - bottom button  -->
              <div v-if="message.sender === 'AI' && message.sources && message.sources.length > 0" class="row items-center justify-between q-mt-sm">
                <a href="#" class="source-link" @click.prevent="showSources(message)">Sources</a>
              </div>
              <!-- like and dislike -->
              <!-- Only answers are rated: an error or a stopped answer has no response to rate. -->
              <div v-if="message.sender === 'AI' && message.responseId" class="row items-center q-gutter-x-xs">
                <q-btn
                  flat round dense
                  size="sm"
                  icon="thumb_up"
                  :color="message.userRating === 1 ? 'green' : 'grey'"
                  :disable="message.userRating === 1"
                  @click="handleFeedback(index, 1)"
                />
                <q-btn
                  flat round dense
                  size="sm"
                  icon="thumb_down"
                  :color="message.userRating === -1 ? 'red' : 'grey'"
                  :disable="message.userRating === -1"
                  @click="handleFeedback(index, -1)"
                />
              </div>
            </div>
          </template>
        </q-chat-message>
      </div>

      <!-- bool while waiting for response --- 3 dots -->
      <q-chat-message v-if="isAiThinking" name="AI" bg-color="grey-2">
        <q-spinner-dots size="2em" />
      </q-chat-message>

      <!-- question input box -->
        <div class="q-pa-md bg-white input-area">
          <div class="row items-center no-wrap q-gutter-x-sm">
            <!-- reset chat button -->
            <q-btn
              icon="refresh"
              round
              flat
              @click="resetChat"
              class="q-mr-sm"
              title="Reset chat"
            />
              <q-select
                v-model="selectedRAG"
                :options="rags"
                option-label="name"
                label="RAG configuration"
                :loading="isLoadingRagConfigs"
                :disable="isLoadingRagConfigs || rags.length === 0"
                dense
                outlined
                style="min-width: 300px">
                <template v-slot:option="scope">
                  <q-item v-bind="scope.itemProps">
                    <q-item-section>
                      <q-item-label>{{scope.opt.name }}</q-item-label>
                      <q-item-label caption lines="2">
                        {{ scope.opt.description }}
                      </q-item-label>
                    </q-item-section>
                  </q-item>
                </template>
              </q-select>
              <div v-if="selectedRAG && !selectedRAG.history" class="text-caption text-grey-8" data-testid="rag-no-history">
                Answers each question on its own, without the earlier conversation.
              </div>
              <!-- Explain is offered only by configurations that explain. -->
              <div v-if="selectedRAG?.explain" class="text-caption text-grey-8" data-testid="rag-explain-tip">
                <b>Tip:</b> Označte část odpovědi a klikněte na <b>Explain</b> pro ověření tvrzení.
              </div>
          </div>
          <!-- input box with send button -->
          <div class="col">
            <q-input
              v-model="newMessage"
              placeholder="Vaše otázka?"
              outlined
              rounded
              dense
              class="q-px-md"
              :maxlength="MAX_QUESTION_CHARS"
              :readonly="isAiThinking"
              :disable="!selectedRAG"
              @keyup.enter="sendMessage"
            >
              <!-- Read-only, not disabled, while an answer comes: a disabled field takes no clicks,
                   also not on its Stop button. -->
              <template v-slot:append>
                <!-- Button call send directly - doesnt work with submit -->
                <q-btn
                  v-if="isAiThinking"
                  icon="stop"
                  round
                  dense
                  flat
                  color="primary"
                  aria-label="Stop the answer"
                  title="Stop the answer"
                  @click="stopAnswer"
                />
                <q-btn
                  v-else
                  icon="send"
                  round
                  dense
                  flat
                  color="primary"
                  aria-label="Send"
                  @click="sendMessage"
                />
              </template>
            </q-input>
          </div>
        </div>
    </div>
      <!-- dislike dialog  -->
      <q-dialog v-model="showFeedbackDialog">
        <q-card style="min-width: 400px">
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold">Why didn't you like the answer? / Proč se Vám odpověď nelíbila?</div>
          </q-card-section>
          <q-card-section class="q-pt-none">
            <div class="text-caption q-mb-sm text-grey-8">Please select the type of error: / Vyberte prosím typ chyby:</div>
            <q-option-group
              v-model="selectedErrorTypes"
              :options="feedbackOptions"
              type="checkbox"
              color="primary"
          />
            <q-input v-model="feedbackComment" autogrow outlined label="Your comment (optional) / Váš komentář (nepovinné)" />
          </q-card-section>
          <q-card-actions align="right">
            <q-btn flat label="Cancel / Zrušit" v-close-popup />
            <q-btn flat label="Send / Odeslat" color="primary" @click="submitFeedback" v-close-popup />
          </q-card-actions>
        </q-card>
      </q-dialog>

      <!-- explaination functionality -->
      <q-btn
      v-if="selectionData.show"
      ref="explainButttonnRef"
      label="Explain"
      color="primary"
      size="md"
      rounded
      dense
      unelevated
      class="absolute z-top shadow-10"
      :style="{ top: selectionData.y + 'px', left: selectionData.x + 'px', position: 'fixed' }"
      @click="explainSelection"
    />

    <q-dialog v-model="explanationDialog.show">
      <q-card style="width: 500px; max-width: 90vw;">
        <q-card-section class="row items-center q-pb-none">
          <div class="text-h6">Vysvětlení tvrzení</div>
          <q-space />
          <q-btn icon="close" flat round dense v-close-popup />
        </q-card-section>

        <q-card-section>
          <div class="text-italic q-mb-md">"{{ selectionData.text }}"</div>
          <q-separator q-mb-md />
          <div v-if="explanationDialog.loading" class="flex flex-center q-pa-lg">
            <q-spinner-dots size="2em" />
          </div>
          <div
            v-else
            ref="explanationEl"
            v-html="convertToMarkdown(convertLinks(explanationDialog.text, explanationDialog.cited))"
            class="markdown-body"
            @click.capture="singleSourceClicks"
            @dblclick.capture="doubleSourceClicks">
          </div>
        </q-card-section>
      </q-card>
    </q-dialog>

    <!-- All sources of the conversation, labelled as their citations (#246). -->
    <RightSidebarPanel v-if="chatSources.entries.value.length" :id="SOURCES_PANEL_ID" label="Sources" icon="format_quote">
      <ChatSourcesPanel
        :entries="chatSources.entries.value"
        :selected-id="chatSources.selectedId.value"
        :reveal="chatSources.reveal.value"
        @select="selectSource"
        @open="openSourceDocument"
      />
    </RightSidebarPanel>

    <!-- Registered once a source is opened in its document, so Sources stays the default panel. -->
    <RightSidebarPanel v-if="chatSources.documentSource.value" :id="CONTEXT_PANEL_ID" label="Document" icon="menu_book" :order="1" v-slot="{ visible }">
      <ChunkContextPanel
        :visible="visible"
        :target-chunk-id="sourceContext.target?.chunkId ?? null"
        :document="sourceContext.document"
        :chunks="sourceContext.chunks"
        :has-before="sourceContext.hasBefore"
        :has-after="sourceContext.hasAfter"
        :focus-request="sourceContext.focusRequest"
        :loading="sourceContext.loading"
        :extending="sourceContext.extending"
        :error="sourceContext.error"
        :open-link="sourceContext.target ? documentLink(sourceContext.target.documentId, { chunkId: sourceContext.target.chunkId, from: 'chat' }) : null"
        :target-label="chatSources.documentSource.value?.label ?? null"
        return-label="Return to cited passage"
        @extend="sourceContext.extend"
        @reload="sourceContext.load"
        @return="sourceContext.focus"
      />
    </RightSidebarPanel>
  </q-page>
</template>

<script setup lang="ts">
import { ref, nextTick, onMounted, onUpdated, watch } from 'vue'
import { marked } from 'marked'
import { uid, useQuasar } from 'quasar'
import { STANDARD, STANDARD_NAME, useChatStrategyStore } from 'src/features/chat/chatStrategyStore'
import { RagChatRequestToJSON, type FeedbackSource, type RagRouteConfig, type SearchResultChunk } from 'src/generated/api'
import { aiErrorMessage, createContextGuard, isAbortError, postNdjson, quotaRefusalMessage, quotaRefusalOf, reportAiOperation, useApi } from 'src/shared/api'
import { useUserStore } from 'src/features/auth/userStore'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import ChunkContextPanel from 'src/features/documents/ChunkContextPanel.vue'
import { whileShown } from 'src/shared/whileShown'
import { documentLink } from 'src/features/documents/workspace/documentLink'
import ChatSourcesPanel from './ChatSourcesPanel.vue'
import { citedChunkId, useChatSources, webPageUrl, type MessageWithSources } from './useChatSources'
import { citedAnswer, ragHistory, type RagEvent } from './ragChat'
import { MAX_QUESTION_CHARS } from 'src/features/chat/useScopedChat'
const $q = useQuasar() // notifications
const api = useApi().default
const chatStrategy = useChatStrategyStore()
// ---------------------------------------------------
type Source = SearchResultChunk

interface Message {
  /** Stays the same for the message's lifetime; citations and the shown sources refer to it. */
  id: number;
  sender: 'AI' | 'me';
  text: string;
  sources?: Source[];
  userRating?: number;
  responseId?: string;
}

let lastMessageId = 0
const nextMessageId = () => ++lastMessageId

// First message from AI
const greeting = (): Message => ({
  id: nextMessageId(),
  sender: 'AI',
  text: 'Ahoj, máte na mě nějakou otázku?'
})
const messages = ref<Message[]>([greeting()])

const newMessage = ref('')
const chatArea = ref<HTMLElement | null>(null)
const isAiThinking = ref(false)

// The conversation's sources, the selected one and one in its document, in the right sidebar
const SOURCES_PANEL_ID = 'chat-sources'
const CONTEXT_PANEL_ID = 'chat-source-context'
const rightSidebar = useRightSidebarStore()
const chatSources = useChatSources(messages)
const sourceContext = chatSources.context

// selected rags from config
const rags = ref<RagRouteConfig[]>([])
const isLoadingRagConfigs = ref(true)
const selectedRAG = ref<RagRouteConfig | null>(null)

const explainButttonnRef = ref<{ $el: HTMLElement } | null>(null)
const selectionData = ref({ show: false, x: 0, y: 0, text: '', msgIndex: -1 })
/** The explanation and the sources its `[docK]` cite (those of the explained answer that could still be read). */
const explanationDialog = ref<{ show: boolean, text: string, loading: boolean, cited: MessageWithSources }>(
  { show: false, text: '', loading: false, cited: {} })

// message feedback
const showFeedbackDialog = ref(false)
const feedbackComment = ref('')
const currentFeedbackIndex = ref(-1)
const currentRating = ref(0)

const feedbackOptions = [
  { label: 'Factually incorrect / Fakticky nesprávné', value: 'fact_error' },
  { label: 'Irrelevant / Neodpovídá na otázku', value: 'not_relevant' },
  { label: 'Citation issues / Chybějící nebo špatné zdroje', value: 'citation_error' },
  { label: 'Wrong language or formatting / Chybný jazyk nebo formátování', value: 'language_issue' }
]
const selectedErrorTypes = ref<string[]>([])

// ----------------------Load RAGs----------------------

/** Standard as the selector lists it; it uses the conversation and has no Explain. */
const STANDARD_CONFIG: RagRouteConfig = {
  id: STANDARD,
  name: STANDARD_NAME,
  description: 'One planning call chooses passages of the public documents, then the answer. The cheapest.',
  history: true,
  explain: false,
  webSearch: false
}

async function loadRagConfigs () {
  try {
    isLoadingRagConfigs.value = true
    // Standard (#991) first: the side chats' own strategy over the public documents, the default.
    rags.value = [STANDARD_CONFIG, ...await api.getAvalaibleRagConfigurationsApiRagConfigurationsGet()]
  } catch (error) {
    // Standard answers without the configurations.
    rags.value = [STANDARD_CONFIG]
  } finally {
    // The app-wide AI chat strategy (#986) when it is offered here, otherwise Standard.
    selectedRAG.value = rags.value.find(rag => rag.id === chatStrategy.selected) ?? STANDARD_CONFIG
    isLoadingRagConfigs.value = false
  }
}

onMounted(() => {
  loadRagConfigs()
})

// Kept alive while a cited document is shown: the listener only while shown.
whileShown(
  () => document.addEventListener('mousedown', handleClickOutside),
  () => document.removeEventListener('mousedown', handleClickOutside)
)
// ----------------------Main chat-----------------------------

// The conversation: resetting it starts a new one, and answers (RAG, explanations) still
// on their way for the old one are dropped.
const conversation = createContextGuard()

// reset chat when change RAG configuration
watch(() => selectedRAG.value?.id, (id, oldId) => {
  if (oldId) {
    resetChat()
    // Choosing here changes the app-wide AI chat strategy (#986); the first preselection does not.
    if (id) chatStrategy.selected = id
  }
})

// Changed in Settings while this page is kept alive: follow it when it is offered here.
watch(() => chatStrategy.selected, (id) => {
  const rag = rags.value.find(r => r.id === id)
  if (rag && rag.id !== selectedRAG.value?.id) selectedRAG.value = rag
})

// The questions and answers belong to whoever asked them: signing out, an expired session
// or another account (also from another tab) starts a new conversation. Signing in keeps
// a conversation started signed out.
const userStore = useUserStore()
watch(() => userStore.getUserId, (userId, previousUserId) => {
  if (previousUserId && userId !== previousUserId) resetChat()
})

const scrollToBottom = () => {
  nextTick(() => {
    if (chatArea.value) {
      chatArea.value.scrollTop = chatArea.value.scrollHeight
    }
  })
}

const NO_INFORMATION = 'Sorry we have no information about this topick.'
const FAILED = 'Sorry, error occurred while genereting response.'
const INTERRUPTED = 'The answer was interrupted.'
const STOPPED = 'Stopped.'

type SourceEvent = Extract<RagEvent, { event: 'sources' }>

// The answer being streamed; stopping it aborts the request.
let answerRequest: AbortController | null = null

const stopAnswer = () => answerRequest?.abort()

const sendMessage = async () => {
  const userQuery = newMessage.value.trim()
  if (userQuery === '' || isAiThinking.value || !selectedRAG.value) return

  const history = ragHistory(messages.value)
  const ragId = selectedRAG.value.id
  messages.value.push({ id: nextMessageId(), sender: 'me', text: userQuery })
  newMessage.value = ''
  scrollToBottom()

  // waiting
  isAiThinking.value = true
  const isCurrent = conversation.capture()
  const controller = new AbortController()
  answerRequest = controller
  // What the stream brought.
  const got: { text: string, sources: SourceEvent['sources'], usedChunks: number | null, failed: string | null } =
    { text: '', sources: [], usedChunks: null, failed: null }

  try {
    // The previous answers go back with the chunk ids they cite, never their text (#554).
    await postNdjson('/rag/chat', RagChatRequestToJSON({ ragId, question: userQuery, history }), {
      signal: controller.signal,
      onValue: (value) => {
        const event = value as RagEvent
        if (event.event === 'delta') got.text += event.text
        else if (event.event === 'sources') got.sources = event.sources
        else if (event.event === 'end') got.usedChunks = event.used_chunks
        else if (event.event === 'error') got.failed = event.message || FAILED
      },
      onInvalid: (line, e) => console.warn('RagPage: malformed NDJSON line', line, e)
    })
    if (!isCurrent()) return
    if (got.failed !== null || got.usedChunks === null) {
      messages.value.push({ id: nextMessageId(), sender: 'AI', text: got.failed ?? INTERRUPTED })
      return
    }
    const answer = citedAnswer(got.text, got.sources)
    // A pipeline that found nothing to answer from. Standard (#991) says so itself, or answers from
    // the conversation: its text is kept.
    const nothingFound = got.usedChunks === 0 && ragId !== STANDARD
    messages.value.push({
      id: nextMessageId(),
      sender: 'AI',
      text: nothingFound ? NO_INFORMATION : answer.text,
      sources: nothingFound ? [] : answer.sources,
      responseId: uid()
    })
  } catch (error) {
    if (!isCurrent()) return
    if (isAbortError(error)) {
      messages.value.push({ id: nextMessageId(), sender: 'AI', text: STOPPED })
      return
    }
    console.error('RAG error:', error)
    // Refused for the daily AI allowance (429) or an invalid request: nothing was generated.
    const message = await aiErrorMessage(error, FAILED)
    if (isCurrent()) messages.value.push({ id: nextMessageId(), sender: 'AI', text: message })
  } finally {
    reportAiOperation()
    if (answerRequest === controller) answerRequest = null
    if (isCurrent()) {
      isAiThinking.value = false
      scrollToBottom()
    }
  }
}

// ----------------------Other functions-----------------------------

// Markdown converter
const convertToMarkdown = (markdownText: string) => {
  if (!markdownText) return ''
  return marked(markdownText) as string
}

// convert links: an answer's own citations `[doc N]` (or those of an explanation of it) become
// links labelled with the conversation-wide source label (`[S3]`). The text itself (history,
// explanation input) is not changed; a citation without a source of that answer stays as
// written. The HTML does not depend on the selection (markSelectedCitations), so selecting
// does not replace the clicked link and a double click still reaches it.
const escapeAttribute = (value: string) => value.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

const convertLinks = (text: string, msg: MessageWithSources | undefined) => {
  return text.replace(/\[([^[\]]+)\]/g, (match, content: string) => {
    let linked = false
    const replaced = content.replace(/\b(?:doc|dokument)\s*(\d+)\b/gi, (docMatch: string, strIndex: string) => {
      const chunkId = citedChunkId(msg, parseInt(strIndex, 10))
      const label = chatSources.labelOf(chunkId)
      if (!chunkId || !label) return docMatch
      linked = true
      return `<a href="#" class="source-link" data-source-id="${escapeAttribute(chunkId)}">[${label}]</a>`
    })
    return linked ? replaced : match
  })
}

// Marks every citation of the selected source, in the conversation and the explanation.
const explanationEl = ref<HTMLElement | null>(null)
const markSelectedCitations = () => {
  const selected = chatSources.selectedId.value
  for (const root of [chatArea.value, explanationEl.value]) {
    root?.querySelectorAll<HTMLElement>('a.source-link[data-source-id]').forEach(link => {
      const isSelected = link.dataset.sourceId === selected
      link.classList.toggle('source-link--selected', isSelected)
      if (isSelected) link.setAttribute('aria-current', 'true')
      else link.removeAttribute('aria-current')
    })
  }
}
watch(() => chatSources.selectedId.value, markSelectedCitations, { flush: 'post' })
// Slot content (answers, the explanation) may re-render without the page.
watch([explanationEl, () => explanationDialog.value.text, () => messages.value.length], markSelectedCitations, { flush: 'post' })
onUpdated(markSelectedCitations)

// Process source and conver to MarcDown
const replaceSourcesAndConvertToMarcdown = (msg: Message) => {
  if (msg.sender !== 'AI' || !msg.sources) { // replace sources only for AI messages
    return convertToMarkdown(msg.text)
  }
  const result = convertLinks(msg.text, msg)
  return convertToMarkdown(result)
}

// Sources in the right sidebar. Selecting one never scrolls the conversation.
const selectSource = async (id: string) => {
  if (!chatSources.select(id)) return
  await nextTick() // the panel registers with the first answer's sources
  rightSidebar.activate(SOURCES_PANEL_ID)
}

// A source without a document (a web search result) is only selected.
const openSourceDocument = async (id: string) => {
  if (!chatSources.openDocument(id)) return selectSource(id)
  await nextTick() // the panel registers when a source is opened for the first time
  rightSidebar.activate(CONTEXT_PANEL_ID)
}

// An answer's Sources link shows the list at its first source, without selecting it.
const showSources = async (msg: Message) => {
  const first = msg.sources?.[0]
  if (!first) return
  chatSources.revealSource(first.id)
  await nextTick()
  rightSidebar.activate(SOURCES_PANEL_ID)
}

const citedSourceId = (event: Event): string | null => {
  const target = event.target as HTMLElement
  if (!target.classList.contains('source-link') || !target.dataset.sourceId) return null
  event.preventDefault()
  // The modal explanation would cover the sidebar.
  explanationDialog.value.show = false
  return target.dataset.sourceId
}

// One click on a citation selects its source, a double click opens it in its document.
const singleSourceClicks = (event: Event) => {
  const id = citedSourceId(event)
  if (id) selectSource(id)
}

const doubleSourceClicks = (event: Event) => {
  const id = citedSourceId(event)
  if (id) openSourceDocument(id)
}

// put chat into starting state: no messages, sources, explanation or feedback of the old
// conversation stay open, and its pending answers are ignored (and stopped)
const resetChat = () => {
  conversation.enter()
  answerRequest?.abort()
  answerRequest = null
  messages.value = [greeting()]
  newMessage.value = ''
  isAiThinking.value = false
  chatSources.clear()
  selectionData.value = { show: false, x: 0, y: 0, text: '', msgIndex: -1 }
  explanationDialog.value = { show: false, text: '', loading: false, cited: {} }
  showFeedbackDialog.value = false
  feedbackComment.value = ''
  selectedErrorTypes.value = []
  currentFeedbackIndex.value = -1
}

// hide explain button if clicked elsewhere
const handleClickOutside = (event: MouseEvent) => {
  if (selectionData.value.show) {
    const buttonEl = explainButttonnRef.value?.$el
    if (buttonEl && !buttonEl.contains(event.target as Node)) {
      selectionData.value.show = false
    }
  }
}

// selection explain window
const handleMouseUp = (index: number) => {
  const selection = window.getSelection()
  const selectedText = selection ? selection.toString().trim() : ''

  if (selectedText.length > 5 && messages.value[index].sender === 'AI' && selectedRAG.value?.explain) {
    if (!selection || selection.rangeCount === 0) return
    const range = selection!.getRangeAt(0)
    const rect = range.getClientRects()
    const lastRect = rect[rect.length - 1]

    // get button location
    selectionData.value = {
      show: true,
      x: lastRect.right + 8,
      y: lastRect.bottom + 4,
      text: selectedText,
      msgIndex: index
    }
  } else {
    setTimeout(() => { selectionData.value.show = false }, 100)
  }
}

// selection window call backend
const explainSelection = async () => {
  const msgIndex = selectionData.value.msgIndex
  const aiMsg = messages.value[msgIndex]
  if (!aiMsg) return

  explanationDialog.value = { show: true, loading: true, text: '', cited: {} }
  selectionData.value.show = false
  const isCurrent = conversation.capture()

  try {
    // The answer's sources go by id; the server reads them again (#554).
    const response = await api.explainSelectionApiRagExplainPost({
      explainSelectionRequest: {
        ragId: selectedRAG.value?.id ?? '',
        selectedText: selectionData.value.text,
        answer: aiMsg.text,
        // Up to and including the explained answer, so the question it replied to is kept.
        history: ragHistory(messages.value.slice(0, msgIndex + 1)),
        // Web results cannot be read again: an answer with only those has no sources to send,
        // and the server says so without an AI operation.
        chunkIds: (aiMsg.sources ?? []).every(source => source.origin === 'web') ? [] : (aiMsg.sources ?? []).map(source => source.id)
      }
    })
    if (!isCurrent()) return
    const byId = new Map((aiMsg.sources ?? []).map(source => [source.id, source]))
    explanationDialog.value.cited = {
      sources: (response.chunkIds ?? []).flatMap(id => byId.get(id) ?? [])
    }
    explanationDialog.value.text = response.explanation
  } catch (error) {
    if (!isCurrent()) return
    // Refused for the daily AI allowance: say why and when it resets; nothing is retried.
    const refusal = await quotaRefusalOf(error)
    if (!isCurrent()) return
    explanationDialog.value.text = refusal ? quotaRefusalMessage(refusal) : 'Sorry, this part can not be explained.'
  } finally {
    reportAiOperation()
    if (isCurrent()) explanationDialog.value.loading = false
  }
}

// messages feedback
const handleFeedback = (index: number, rating: number) => {
  currentFeedbackIndex.value = index
  currentRating.value = rating
  const msg = messages.value[index]

  if (msg.userRating === rating) return

  if (rating === -1) {
    feedbackComment.value = ''
    showFeedbackDialog.value = true
  } else {
    submitFeedback()
  }
}

// A rated answer's source: its chunk id, and a web result's address (never its text).
const feedbackSource = (source: Source): FeedbackSource => source.origin === 'web'
  ? { chunkId: source.id, origin: 'web', url: webPageUrl(source) }
  : { chunkId: source.id, origin: 'corpus' }

const submitFeedback = async () => {
  const index = currentFeedbackIndex.value
  const msg = messages.value[index]
  const question = messages.value[index - 1]?.text || ''

  try {
    msg.userRating = currentRating.value
    await api.saveFeedbackApiRagFeedbackPost({
      feedbackRequest: {
        ragId: selectedRAG.value?.id ?? '',
        responseId: msg.responseId ?? '',
        question,
        answer: msg.text,
        sources: (msg.sources ?? []).map(feedbackSource),
        rating: currentRating.value,
        comment: feedbackComment.value,
        errorTypes: selectedErrorTypes.value
      }
    })

    // popup/alert window
    $q.notify({ color: 'positive', message: 'Thank you for your feedback. / Děkujeme za zpětnou vazbu.', icon: 'check' })
  } catch (e) {
    $q.notify({ color: 'negative', message: 'Error sending. / Chyba při odesílání.' })
  }
}

// ----------------------Styles-----------------------------
</script>

<style scoped>
.chat-container {
  height: calc(100vh - 52px);
}

.q-pa-md.flex-1.overflow-auto {
  max-width: 900px;
  margin: 0 auto;
  width: 100%;
}

.message-bubble :deep(.q-chat-message-text) {
  padding: 8px 12px;
}

.input-area {
  border-top: 1px solid #e0e0e0;
}

.source-link {
  font-size: 0.8em;
  color: #027be3;
  text-decoration: none;
}

.source-link:hover {
  text-decoration: underline;
}

.markdown-body :deep(.source-link--selected) {
  font-weight: bold;
  background-color: #fff3b0;
  border-radius: 2px;
  outline: 1px solid var(--q-primary);
}

.markdown-body {
  word-wrap: break-word;
  font-size: 14px;
  line-height: 1.5;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 1.5rem !important;
  margin-top: 0.5rem;
  margin-bottom: 0.5rem;
  list-style-position: outside;
}

.markdown-body :deep(li) {
  margin-bottom: 4px;
}

.q-chat-message-text {
  max-width: 100%;
}
</style>
