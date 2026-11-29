<template>
  <div class="span-discussion-chat column no-wrap" data-testid="span-discussion">
    <!-- Conversation -->
    <div ref="scrollContainer" class="conversation col q-pa-md" aria-live="polite">
      <div v-if="messages.length === 0 && !isStreaming" class="text-grey-7 q-py-sm text-center">
        Ask the assistant whether this span fits the tag, or pick one of the suggestions below.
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
          <!-- Markdown rendered safely (src/shared/markdown.ts): no raw HTML, scripts or images. -->
          <div v-else class="msg-content msg-content--markdown" v-html="renderAnswerMarkdown(m.content)" />
          <span v-if="isStreaming && i === messages.length - 1 && m.role === 'assistant'" class="cursor" aria-hidden="true">▍</span>
        </div>
      </div>
      <q-banner v-if="error" dense class="bg-red-1 text-negative q-mt-sm" role="alert">
        {{ error }}
      </q-banner>
    </div>

    <q-separator />

    <!-- Suggested prompts, while the conversation is idle (empty or after an answer). -->
    <div v-if="showSuggestions" class="suggestions q-px-md q-pt-sm q-pb-xs">
      <q-btn
        v-for="(s, i) in SUGGESTED_PROMPTS"
        :key="i"
        no-caps
        outline
        color="primary"
        class="suggestion-btn"
        :class="{ 'suggestion-btn--compact': compact }"
        :icon="s.icon"
        :label="s.label"
        @click="onSuggestionClick(s.prompt)"
      />
    </div>

    <!-- Input -->
    <div class="q-pa-md">
      <q-input
        v-model="draft"
        outlined
        dense
        :autofocus="autofocus"
        autogrow
        placeholder="Ask about this span..."
        aria-label="Ask about this span"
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
import { computed, nextTick, ref, watch } from 'vue'

import { renderAnswerMarkdown } from 'src/shared/markdown'
import type useSpanDiscussion from './useSpanDiscussion'

/**
 * The conversation about one span: messages, suggested prompts and the input. Its state is
 * the `discussion` its owner passes in (the dialog's own, or the annotation workspace's for
 * its open annotation, #679), so the owner decides when a conversation starts or ends.
 */
const props = withDefaults(defineProps<{
  discussion: ReturnType<typeof useSpanDiscussion>
  autofocus?: boolean
  /** Suggestions in a narrow column (the sidebar): one per line, smaller. */
  compact?: boolean
}>(), { autofocus: false, compact: false })

const messages = computed(() => props.discussion.messages.value)
const isStreaming = computed(() => props.discussion.isStreaming.value)
const error = computed(() => props.discussion.error.value)
const draft = ref('')
const scrollContainer = ref<HTMLElement | null>(null)

// Quick-start prompts. They are sent verbatim as user messages: the model receives the span,
// tag and document context anyway in its instructions.
const SUGGESTED_PROMPTS: { icon: string; label: string; prompt: string }[] = [
  {
    icon: 'help_outline',
    label: 'Does this tag fit the highlighted text?',
    prompt: 'Does this tag fit the highlighted text? Explain why or why not.'
  },
  {
    icon: 'thumb_up',
    label: 'Arguments FOR this tagging',
    prompt: 'Give arguments for why this span SHOULD be labelled with this tag.'
  },
  {
    icon: 'thumb_down',
    label: 'Arguments AGAINST this tagging',
    prompt: 'Give arguments for why this span SHOULD NOT be labelled with this tag.'
  },
  {
    icon: 'balance',
    label: 'Summarise pros and cons',
    prompt: 'In a single answer, summarise the arguments for and against tagging this span and recommend whether to keep or remove it.'
  },
  {
    icon: 'travel_explore',
    label: 'Explain the wider context',
    prompt: 'Explain the wider context around the highlighted text — what is happening in the surrounding passage and how it relates to this span.'
  },
  {
    icon: 'menu_book',
    label: 'What is this text about?',
    prompt: 'Explain what the surrounding text is actually about. I do not understand it.'
  }
]

const scrollToBottom = () => {
  void nextTick(() => {
    const el = scrollContainer.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

watch(messages, scrollToBottom, { deep: true })

/** Another conversation (another span): the unsent draft belonged to the previous one. */
watch(() => props.discussion.context.value, () => { draft.value = '' })

const onSubmit = async () => {
  const text = draft.value.trim()
  if (!text || isStreaming.value) return
  draft.value = ''
  await props.discussion.send(text)
}

const onSuggestionClick = async (prompt: string) => {
  if (isStreaming.value) return
  await props.discussion.send(prompt)
}

const showSuggestions = computed(() => {
  if (isStreaming.value) return false
  if (messages.value.length === 0) return true
  return messages.value[messages.value.length - 1]?.role === 'assistant'
})
</script>

<style scoped>
.span-discussion-chat {
  min-height: 0;
}

.conversation {
  overflow-y: auto;
  min-height: 0;
  background: #fcfcfc;
}

.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  background: #fafafa;
}

.suggestion-btn {
  white-space: normal;
  line-height: 1.25;
  text-transform: none;
  font-size: 13px;
  padding: 6px 12px;
}

.suggestion-btn--compact {
  width: 100%;
  font-size: 12px;
  padding: 4px 10px;
}

.suggestion-btn :deep(.q-btn__content) {
  justify-content: flex-start;
  text-align: left;
  flex-wrap: nowrap;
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

.cursor {
  display: inline-block;
  margin-left: 2px;
  animation: blink 1s steps(2, start) infinite;
}

@keyframes blink {
  to { visibility: hidden; }
}
</style>
