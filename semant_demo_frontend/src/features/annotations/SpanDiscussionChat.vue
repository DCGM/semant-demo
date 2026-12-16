<template>
  <div class="span-discussion-chat column no-wrap" data-testid="span-discussion">
    <!-- Conversation -->
    <div class="conversation-wrap col">
      <!-- Not a live region: a streamed answer would be read again with every piece. A finished
           answer is announced once, below. -->
      <div ref="scrollContainer" class="conversation q-pa-md" @scroll="measureEnd">
        <!-- Suggested questions, as the messages the user could send, while the conversation is
             empty, at the bottom next to the input. Pointing at one sets it apart; a click sends it. -->
        <div v-if="messages.length === 0 && !isStreaming" class="suggested" role="group" aria-label="Suggested questions">
          <div class="msg-role suggested__label" aria-hidden="true">Suggested</div>
          <button
            v-for="(prompt, i) in prompts"
            :key="i"
            type="button"
            class="suggested__item"
            data-testid="span-discussion-suggestion"
            @click="onSuggestionClick(prompt)"
          >{{ prompt }}</button>
        </div>
        <div
          v-for="(m, i) in messages"
          :key="i"
          class="msg-row"
          :class="m.role === 'user' ? 'msg-user' : 'msg-assistant'"
          :data-testid="m.role === 'user' ? 'span-discussion-question' : 'span-discussion-answer'"
        >
          <div class="msg-bubble">
            <div class="msg-role">{{ m.role === 'user' ? 'You' : 'Assistant' }}</div>
            <div v-if="m.role === 'user'" class="msg-content msg-content--plain">{{ m.content }}</div>
            <!-- Markdown rendered safely (src/shared/markdown.ts): no raw HTML, scripts or images. The
                 streamed answer ends with a cursor, drawn after its last text (CSS). -->
            <div
              v-else
              class="msg-content msg-content--markdown"
              @click="onAnswerClick"
              :class="{ 'msg-content--streaming': isStreaming && i === messages.length - 1 }"
              :aria-busy="isStreaming && i === messages.length - 1 ? 'true' : undefined"
              v-html="answerHtml(m, isStreaming && i === messages.length - 1)"
            />
            <!-- An answer about an annotation set: citations of labels it was not given stay text. -->
            <div v-if="m.dropped" class="text-caption text-grey-7 q-mt-xs" data-testid="span-discussion-dropped">
              {{ m.dropped === 1 ? '1 citation of an annotation that was not given is not linked.' : `${m.dropped} citations of annotations that were not given are not linked.` }}
            </div>
            <!-- An answer about an annotation set: the counts it was given, over the whole set (#979). -->
            <AnnotationSetFacts v-if="m.facts?.length" :facts="m.facts" />
            <!-- Stopped by the user or by opening another annotation: what arrived, not a whole answer. -->
            <div v-if="m.stopped" class="text-caption text-grey-7 q-mt-xs" data-testid="span-discussion-stopped">
              {{ m.content ? 'Stopped.' : 'Stopped before any answer.' }}
            </div>
            <!-- Failed or cut off before its end: what arrived is not a whole answer either. -->
            <div v-else-if="m.interrupted" class="text-caption text-negative q-mt-xs" data-testid="span-discussion-interrupted">
              {{ m.content ? 'Interrupted: the answer is incomplete.' : 'Interrupted before any answer.' }}
            </div>
          </div>
        </div>
        <q-banner v-if="error" dense class="bg-red-1 text-negative q-mt-sm" role="alert">
          {{ error }}
        </q-banner>
      </div>
      <!-- A finished answer, read once by screen readers. -->
      <div class="sr-only" role="status" aria-live="polite" data-testid="span-discussion-announcement">{{ announcement }}</div>
      <!-- Scrolled up from the end: back to the latest message. -->
      <q-btn
        v-if="awayFromEnd"
        round
        unelevated
        size="sm"
        color="primary"
        icon="arrow_downward"
        class="to-end"
        aria-label="Scroll to the latest message"
        data-testid="span-discussion-to-end"
        @click="scrollToEnd"
      >
        <q-tooltip>Latest message</q-tooltip>
      </q-btn>
    </div>

    <q-separator />

    <!-- Input -->
    <div class="q-pa-md">
      <q-input
        v-model="draft"
        outlined
        dense
        :autofocus="autofocus"
        autogrow
        :placeholder="placeholder"
        :aria-label="placeholder.replace(/\.+$/, '')"
        :disable="isStreaming"
        @keydown.enter.exact.prevent="onSubmit"
        @keydown.enter.shift.exact.stop
      >
        <template #after>
          <q-btn
            v-if="!isStreaming"
            unelevated
            color="primary"
            icon="send"
            aria-label="Send"
            :disable="!draft.trim()"
            @click="onSubmit"
          >
            <q-tooltip>Send (Enter)</q-tooltip>
          </q-btn>
          <q-btn
            v-else
            unelevated
            color="negative"
            icon="stop"
            aria-label="Stop generating"
            @click="discussion.cancel"
          >
            <q-tooltip>Stop generating</q-tooltip>
          </q-btn>
        </template>
      </q-input>
      <div class="text-caption text-grey-7 q-mt-xs">
        Enter to send · Shift+Enter for newline
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import { renderAnswerMarkdown } from 'src/shared/markdown'
import { linkAnnotationCitations } from './annotationCitations'
import AnnotationSetFacts from './AnnotationSetFacts.vue'
import type { Discussion, SpanChatMessage } from './useSpanDiscussion'

/**
 * The conversation about one span: messages, suggested prompts and the input. Its state is
 * the `discussion` its owner passes in (the dialog's own, or the annotation workspace's for
 * its open annotation, #679), so the owner decides when a conversation starts or ends.
 */
const props = withDefaults(defineProps<{
  discussion: Discussion
  autofocus?: boolean
  /** Suggested questions of an empty conversation; the span's by default. */
  suggestions?: readonly string[] | null
  placeholder?: string
}>(), { autofocus: false, suggestions: null, placeholder: 'Ask about this span...' })

const emit = defineEmits<{
  /** A cited annotation of an answer about an annotation set (#978) was clicked. */
  cite: [annotationId: string]
}>()

const messages = computed(() => props.discussion.messages.value)
const isStreaming = computed(() => props.discussion.isStreaming.value)
const error = computed(() => props.discussion.error.value)
const draft = ref('')
const scrollContainer = ref<HTMLElement | null>(null)

// Suggested questions, sent as written: the model receives the span, tag and document context
// anyway in its instructions.
const SUGGESTED_PROMPTS = [
  'Does this tag fit the highlighted text? Explain why or why not.',
  'Summarise the arguments for and against this tag, and recommend whether to keep it.',
  'Are the boundaries of the highlighted text right, or should it start or end elsewhere?',
  'Explain the wider context: what is the surrounding passage about, and how does the highlighted text relate to it?'
]

const prompts = computed(() => props.suggestions ?? SUGGESTED_PROMPTS)

function onAnswerClick (event: MouseEvent) {
  const button = (event.target as HTMLElement | null)?.closest?.('.annotation-cite') as HTMLElement | null
  const id = button?.dataset.annotationId
  if (id) emit('cite', id)
}

// Each answer's Markdown is rendered once per content, so a streamed piece does not render the
// earlier answers again; the streamed answer itself at most every STREAM_RENDER_MS, the pieces
// held back then rendered by a timer (`renderTick`), and whole when it ends.
const STREAM_RENDER_MS = 100
const rendered = new WeakMap<SpanChatMessage, { content: string, sources: SpanChatMessage['sources'], html: string, at: number }>()
const renderTick = ref(0)
let renderTimer: ReturnType<typeof setTimeout> | null = null
function answerHtml (m: SpanChatMessage, streaming: boolean): string {
  void renderTick.value // re-rendered when held-back pieces are due
  const cached = rendered.get(m)
  const now = Date.now()
  if (cached && cached.content === m.content && cached.sources === m.sources) return cached.html
  if (cached && streaming && now - cached.at < STREAM_RENDER_MS) {
    renderTimer ??= setTimeout(() => { renderTimer = null; renderTick.value++ }, STREAM_RENDER_MS - (now - cached.at))
    return cached.html
  }
  const html = linkAnnotationCitations(renderAnswerMarkdown(m.content), m.sources)
  rendered.set(m, { content: m.content, sources: m.sources, html, at: now })
  return html
}
onBeforeUnmount(() => { if (renderTimer) clearTimeout(renderTimer) })

/** The last finished answer, for screen readers (the conversation is not a live region). */
const announcement = ref('')
watch(isStreaming, (streaming, was) => {
  if (streaming || !was) return
  const last = messages.value[messages.value.length - 1]
  if (last?.role !== 'assistant') return
  const end = last.stopped ? ' (stopped)' : last.interrupted ? ' (interrupted)' : ''
  announcement.value = last.content ? `Answer${end}: ${last.content}` : ''
})
watch(() => props.discussion.context.value, () => { announcement.value = '' })

const NEAR_END_PX = 40
/** The conversation is scrolled up from its end (the user reads earlier messages). */
const awayFromEnd = ref(false)
const isAtEnd = (el: HTMLElement) => el.scrollHeight - el.scrollTop - el.clientHeight <= NEAR_END_PX
function measureEnd () {
  const el = scrollContainer.value
  awayFromEnd.value = !!el && !isAtEnd(el)
}
function scrollToEnd () {
  const el = scrollContainer.value
  if (el) el.scrollTop = el.scrollHeight
  awayFromEnd.value = false
}

// As the document's AI Chat (ScopedChatPanel): a new message or conversation scrolls to the end;
// a streaming answer is followed only while the conversation is at its end, so the user can
// scroll up and read. (Measured before the DOM update: the position the user left.)
watch(() => {
  const last = messages.value[messages.value.length - 1]
  return [props.discussion.context.value, messages.value.length, last?.content.length ?? 0, last?.stopped ?? false, last?.interrupted ?? false, renderTick.value] as const
}, async ([context, count], [previousContext, previousCount]) => {
  const el = scrollContainer.value
  const follow = !el || isAtEnd(el) || count !== previousCount || context !== previousContext
  await nextTick()
  if (follow) scrollToEnd()
  else measureEnd()
})

/** Another conversation (another span): the unsent draft belonged to the previous one. */
watch(() => props.discussion.context.value, () => { draft.value = '' })

const onSubmit = async () => {
  const text = draft.value.trim()
  if (!text || isStreaming.value) return
  draft.value = ''
  const before = props.discussion.messages.value.length
  await props.discussion.send(text)
  // Not sent (an annotation set that could not be resolved, or Stop while it was): the question
  // goes back into the input rather than being lost, unless the user typed something since.
  if (props.discussion.messages.value.length === before && !draft.value) draft.value = text
}

const onSuggestionClick = async (prompt: string) => {
  if (isStreaming.value) return
  await props.discussion.send(prompt)
}
</script>

<style scoped>
.span-discussion-chat {
  min-height: 0;
}

.conversation-wrap {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.to-end {
  position: absolute;
  right: 16px;
  bottom: 12px;
}

.conversation {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  min-height: 0;
  background: #fcfcfc;
}

.conversation > * {
  flex-shrink: 0;
}

/* At the bottom, next to the input the user looks at to write. */
.suggested {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
}

.suggested__label {
  align-self: flex-end;
  margin-bottom: 0;
}

.suggested__item {
  max-width: 85%;
  padding: 8px 12px;
  border: 1px dashed #64b5f6;
  border-radius: 10px;
  border-bottom-right-radius: 2px;
  background: #f5faff;
  color: #0d47a1;
  font: inherit;
  line-height: 1.45;
  text-align: left;
  cursor: pointer;
  transition: opacity 0.15s ease, background-color 0.15s ease;
}

/* The one pointed at (or focused) stands out: the others fade. */
.suggested:hover .suggested__item:not(:hover),
.suggested:has(.suggested__item:focus-visible) .suggested__item:not(:focus-visible) {
  opacity: 0.45;
}

.suggested__item:hover,
.suggested__item:focus-visible {
  background: #e3f2fd;
  outline: none;
  border-style: solid;
}

@media (prefers-reduced-motion: reduce) {
  .suggested__item {
    transition: none;
  }
}

.msg-row {
  display: flex;
  margin-bottom: 10px;
}

.msg-user {
  justify-content: flex-end;
}

.msg-assistant {
  justify-content: flex-start;
}

.msg-bubble {
  max-width: 85%;
  padding: 8px 12px;
  border-radius: 10px;
  word-break: break-word;
  line-height: 1.45;
}

.msg-content--plain {
  white-space: pre-wrap;
}

.msg-content--markdown :deep(p),
.msg-content--markdown :deep(ul),
.msg-content--markdown :deep(ol),
.msg-content--markdown :deep(pre),
.msg-content--markdown :deep(blockquote) {
  margin: 0 0 0.5em;
}

.msg-content--markdown :deep(> :last-child) {
  margin-bottom: 0;
}

.msg-content--markdown :deep(ul),
.msg-content--markdown :deep(ol) {
  padding-left: 1.3em;
}

.msg-content--markdown :deep(h1),
.msg-content--markdown :deep(h2),
.msg-content--markdown :deep(h3),
.msg-content--markdown :deep(h4) {
  font-size: 1em;
  font-weight: 600;
  line-height: 1.4;
  margin: 0.4em 0 0.3em;
}

.msg-content--markdown :deep(pre) {
  white-space: pre-wrap;
  background: rgba(0, 0, 0, 0.05);
  padding: 4px 6px;
  border-radius: 4px;
}

.msg-content--markdown :deep(code) {
  font-size: 0.9em;
}

.msg-content--markdown :deep(blockquote) {
  border-left: 3px solid #bdbdbd;
  padding-left: 8px;
  color: #555;
}

.msg-content--markdown :deep(.annotation-cite) {
  display: inline;
  padding: 0 2px;
  border: none;
  background: none;
  color: #1565c0;
  font: inherit;
  font-weight: 600;
  text-decoration: underline;
  cursor: pointer;
}

.msg-content--markdown :deep(.annotation-cite:focus-visible) {
  outline: 2px solid #1565c0;
  outline-offset: 1px;
  border-radius: 2px;
}

.msg-user .msg-bubble {
  background: #e3f2fd;
  color: #0d47a1;
  border-bottom-right-radius: 2px;
}

.msg-assistant .msg-bubble {
  background: #f1f3f4;
  color: #212121;
  border-bottom-left-radius: 2px;
}

.msg-role {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.4px;
  opacity: 0.6;
  text-transform: uppercase;
  margin-bottom: 2px;
}

/* The cursor after the streamed answer's last text: in its last paragraph (or list item). */
.msg-content--streaming:empty::after,
.msg-content--streaming :deep(> :not(ul):not(ol):last-child)::after,
.msg-content--streaming :deep(> :is(ul, ol):last-child > li:last-child)::after {
  content: '\258D';
  margin-left: 2px;
  animation: blink 1s steps(2, start) infinite;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

@media (prefers-reduced-motion: reduce) {
  .msg-content--streaming::after,
  .msg-content--streaming :deep(*)::after {
    animation: none;
  }
}

@keyframes blink {
  to { visibility: hidden; }
}
</style>
