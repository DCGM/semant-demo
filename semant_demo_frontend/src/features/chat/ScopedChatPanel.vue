<template>
  <div class="column no-wrap scoped-chat-panel" data-testid="scoped-chat">
    <div class="row items-start no-wrap q-gutter-x-sm q-mb-sm">
      <div class="col text-caption text-grey-7">
        <div data-testid="chat-scope">{{ scopeLabel }}</div>
        <div v-if="strategyName" data-testid="chat-strategy">
          Strategy: {{ strategyName }} ·
          <a href="#" class="text-primary" data-testid="chat-strategy-change" @click.prevent="emit('change-strategy')">Change</a>
        </div>
      </div>
      <q-btn
        flat dense no-caps
        size="sm"
        class="new-conversation"
        icon="add_comment"
        label="New conversation"
        :disable="!messages.length"
        data-testid="chat-new-conversation"
        @click="emit('new-conversation')"
      />
    </div>

    <div
      v-if="scopeChanged && scopeChangedText"
      class="text-caption text-warning q-mb-sm"
      role="status"
      data-testid="chat-scope-changed"
    >
      <q-icon name="info" size="16px" class="q-mr-xs" />
      {{ scopeChangedText }}
    </div>

    <div ref="listRef" class="chat-messages col" role="log" aria-live="polite">
      <div v-if="!messages.length" class="text-caption text-grey-7">{{ emptyText }}</div>
      <template v-for="(message, index) in messages" :key="index">
        <div v-if="message.role === 'user'" class="chat-message chat-message--user q-mb-sm" data-testid="chat-question">
          <div v-if="message.focus" class="text-caption text-grey-8" data-testid="chat-question-focus">
            <q-icon :name="focusIcon(message.focus.kind)" size="14px" class="q-mr-xs" aria-hidden="true" />{{ focusName(message.focus) }}
          </div>
          <span>{{ message.text }}</span>
        </div>
        <div v-else class="chat-message chat-message--assistant q-mb-md" data-testid="chat-answer">
          <CitedSummaryText
            v-if="message.text"
            :tokens="chatTokens(message)"
            :label="(token) => `S${token.source.label}`"
            :title="citationTitle"
            @cite="(token) => emit('cite', token.source)"
          />
          <div v-if="message.status === 'streaming'" class="row items-center q-gutter-xs text-grey-7 q-mt-xs">
            <q-spinner-dots size="1.2em" color="primary" />
          </div>
          <div
            v-if="message.coverage && (message.coverage.coverage !== 'all' || message.coverage.standardInstead)"
            class="text-caption q-mt-xs"
            :class="message.coverage.coverage === 'part' ? 'text-warning' : 'text-grey-7'"
            role="status"
            data-testid="chat-coverage"
          >
            <q-icon :name="message.coverage.coverage === 'part' ? 'warning' : 'manage_search'" size="16px" class="q-mr-xs" />
            {{ note(message.coverage) }}
          </div>
          <div v-if="message.status === 'stopped'" class="text-caption text-grey-7 q-mt-xs">Stopped.</div>
          <div v-if="message.error" class="text-negative text-body2 q-mt-xs" role="alert">{{ message.error }}</div>
        </div>
      </template>
    </div>

    <!-- Suggested messages: the summaries always, the page's questions while nothing was asked. -->
    <div
      v-if="summaries || shownQuestions.length"
      class="row q-gutter-xs q-mt-sm suggested-messages"
      role="group"
      aria-label="Suggested messages"
      data-testid="chat-suggestions"
    >
      <template v-if="summaries">
        <q-chip
          v-for="length in SUMMARY_LENGTHS"
          :key="length"
          clickable
          outline
          dense
          color="secondary"
          icon="summarize"
          role="button"
          :aria-disabled="streaming || disabled"
          :disable="streaming || disabled"
          data-testid="chat-summarize"
          @click="emit('summarize', length)"
        >
          {{ summaryPrompt(length) }}
        </q-chip>
      </template>
      <q-chip
        v-for="question in shownQuestions"
        :key="question"
        clickable
        outline
        dense
        color="primary"
        role="button"
        :aria-disabled="streaming || disabled"
        :disable="streaming || disabled"
        data-testid="chat-suggested-question"
        @click="emit('ask', question, false)"
      >
        {{ question }}
      </q-chip>
    </div>

    <!-- The reader's selection or open annotation, asked about with the next question (#843). -->
    <div v-if="focus" class="row items-center no-wrap q-mt-sm chat-focus" data-testid="chat-focus">
      <q-icon :name="focusIcon(focus.kind)" size="16px" color="primary" class="q-mr-xs" aria-hidden="true" />
      <div class="col ellipsis text-caption" :title="focus.text">
        <span class="text-weight-medium">Asking about {{ focusName(focus, 'the') }}:</span>
        “{{ focus.text }}”
      </div>
      <q-btn
        flat round dense
        size="sm"
        icon="close"
        aria-label="Do not ask about the selection"
        data-testid="chat-focus-dismiss"
        @click="emit('dismiss-focus')"
      >
        <q-tooltip>Ask about the whole document instead</q-tooltip>
      </q-btn>
    </div>

    <div class="row items-end no-wrap q-gutter-x-sm q-mt-sm">
      <q-input
        v-model="draft"
        class="col"
        type="textarea"
        autogrow
        dense
        outlined
        :maxlength="MAX_QUESTION_CHARS"
        :label="inputLabel"
        :input-style="{ maxHeight: '8em' }"
        data-testid="chat-input"
        @keydown.enter.exact="onEnter"
      />
      <q-btn
        v-if="streaming"
        round dense flat
        color="negative"
        icon="stop"
        aria-label="Stop the answer"
        data-testid="chat-stop"
        @click="emit('stop')"
      />
      <q-btn
        v-else
        round dense
        color="primary"
        icon="send"
        aria-label="Send the question"
        :disable="disabled || !draft.trim()"
        data-testid="chat-send"
        @click="send"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import CitedSummaryText from 'src/shared/ui/CitedSummaryText.vue'
import type { SummaryLength } from 'src/generated/api'
import { SUMMARY_LENGTHS, summaryPrompt } from 'src/shared/summaryLength'
import {
  chatTokens, MAX_QUESTION_CHARS, type ChatCoverage, type ChatFocus, type ChatFocusKind, type ChatMessage, type ChatSource
} from './useScopedChat'
import { documentCoverageText, STANDARD_INSTEAD_TEXT, strategyCoverageText } from './chatCoverage'

// Props-in/events-out only (docs/RIGHT_SIDEBAR.md section 3): the page owns
// useScopedChat() and its scope and passes the conversation here.
type CoverageText = (coverage: ChatCoverage) => string
type NameOf = (id: string) => string
type ShownFocus = Pick<ChatFocus, 'kind' | 'tag'> & { text: string }
/** What a citation's source is, besides its label. */
type SourceDetail = (source: ChatSource) => string | null

// The wording defaults to the document scope (#248); other scopes pass their own.

const props = withDefaults(defineProps<{
  messages: ChatMessage[]
  streaming: boolean
  /** What the next question is about, e.g. "Asking about this document". */
  scopeLabel: string
  /** Nothing to ask about yet (e.g. search results still loading): the question cannot be sent. */
  disabled?: boolean
  /** The scope changed since the shown conversation (`useScopedChat().scopeChanged`). */
  scopeChanged?: boolean
  /** Shown while `scopeChanged`: what the next question, in a new conversation, is about. */
  scopeChangedText?: string
  emptyText?: string
  inputLabel?: string
  /** The note under an answer based on only a part of the scope (`part` or `retrieved`). */
  coverageText?: CoverageText
  /** Offer *Summarize briefly / in detail*: a summary of the scope as the next answer. */
  summaries?: boolean
  /** Questions suggested while the conversation is empty (or its scope changed). */
  suggestedQuestions?: readonly string[]
  /** The selection or annotation the next question is about, with its text as the reader shows it (#843). */
  focus?: ShownFocus | null
  /** The AI chat strategy in effect (#986, app-wide setting), shown with a *Change* link; none: not shown. */
  strategyName?: string
  /** The name of a configuration an answer names as its `strategy`. */
  answeredBy?: NameOf
  /** What a citation's source is, shown with its label on hover (e.g. Search's `result 57`, #1021); null: none. */
  sourceDetail?: SourceDetail | null
}>(), {
  sourceDetail: null,
  strategyName: '',
  answeredBy: (id: string) => id,
  focus: null,
  summaries: false,
  suggestedQuestions: () => [],
  disabled: false,
  scopeChanged: false,
  scopeChangedText: '',
  emptyText: 'Ask a question about this document. Answers cite its passages as S1, S2…; click one to show it in the text.',
  inputLabel: 'Ask about this document',
  coverageText: documentCoverageText
})

const citationTitle = (token: { source: ChatSource }): string | undefined => {
  const detail = props.sourceDetail?.(token.source)
  return detail ? `S${token.source.label} · ${detail}` : undefined
}

const emit = defineEmits<{
  /** `typed`: written by the user, not a suggested question; only that one is about the `focus`. */
  ask: [question: string, typed: boolean]
  stop: []
  cite: [source: ChatSource]
  'new-conversation': []
  summarize: [length: SummaryLength]
  'dismiss-focus': []
  /** *Change* next to the strategy: open the Settings dialog. */
  'change-strategy': []
}>()

/** The note under an answer: the chosen configuration's, or the page's wording, and that Standard answered instead. */
function note (coverage: ChatCoverage): string {
  if (coverage.strategy) return strategyCoverageText(coverage, props.answeredBy(coverage.strategy))
  const text = coverage.coverage === 'all' ? '' : props.coverageText(coverage)
  return coverage.standardInstead ? `${text} ${STANDARD_INSTEAD_TEXT}`.trim() : text
}

function focusIcon (kind: ChatFocusKind): string {
  return kind === 'annotation' ? 'sell' : 'format_quote'
}

/** "The selection", or "The annotation “Person”" with its tag. */
function focusName (focus: Pick<ChatFocus, 'kind' | 'tag'>, article = 'The'): string {
  if (focus.kind === 'selection') return `${article} selection`
  return focus.tag ? `${article} annotation “${focus.tag}”` : `${article} annotation`
}

const draft = ref('')
const shownQuestions = computed(() =>
  (!props.messages.length || props.scopeChanged) ? props.suggestedQuestions : [])
const listRef = ref<HTMLElement | null>(null)

function send () {
  const question = draft.value.trim()
  if (!question || props.streaming || props.disabled) return
  emit('ask', question, true)
  draft.value = ''
}

// Enter sends, Shift+Enter is a new line; Enter that confirms an IME composition only
// confirms it.
function onEnter (event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send()
}

const NEAR_BOTTOM_PX = 40

// A new question scrolls to the end; a streaming answer is followed only while the list is
// at its end, so the user can scroll up and read earlier messages. (Runs before the DOM
// update, so the position measured is the one the user left.)
watch(() => {
  const last = props.messages[props.messages.length - 1]
  return [props.messages.length, last?.text.length ?? 0, last?.status ?? ''] as const
}, async ([count], [previousCount]) => {
  const list = listRef.value
  if (!list) return
  const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight <= NEAR_BOTTOM_PX
  await nextTick()
  if (count !== previousCount || atEnd) list.scrollTop = list.scrollHeight
})
</script>

<style scoped>
.scoped-chat-panel {
  height: 100%;
  min-height: 0;
}

.new-conversation {
  flex: none;
}

.chat-messages {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow-y: auto;
}

.chat-message {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.chat-message--user {
  align-self: flex-end;
  margin-left: 2em;
  padding: 6px 10px;
  border-radius: 8px;
  background: #e3ecf7;
}

.chat-message--assistant {
  padding: 2px 0;
}

.chat-focus {
  padding: 2px 4px 2px 8px;
  border-left: 3px solid var(--q-primary);
  background: #f3f6fa;
}

/* A long suggested question wraps inside the panel instead of running past its edge. */
.suggested-messages .q-chip {
  max-width: 100%;
  height: auto;
  min-height: 24px;
}

.suggested-messages :deep(.q-chip__content) {
  white-space: normal;
  padding: 2px 0;
}
</style>
