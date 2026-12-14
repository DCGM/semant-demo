<template>
  <div class="annotation-chat-panel column no-wrap" data-testid="annotation-chat-panel">
    <div class="q-px-md q-pt-sm">
      <q-btn-toggle
        :model-value="scope"
        :options="scopeOptions"
        spread
        dense
        no-caps
        unelevated
        toggle-color="primary"
        color="grey-2"
        text-color="grey-9"
        class="scope-toggle"
        aria-label="Ask about"
        data-testid="annotation-chat-scope"
        @update:model-value="(value: ChatScope) => emit('update:scope', value)"
      />
    </div>

    <SpanDiscussionPanel
      v-if="scope === 'open'"
      class="col"
      :discussion="openDiscussion"
      :tag-name="tagName"
      :tag-color="tagColor"
      :span-text="spanText"
      :edited="edited"
      :empty-text="emptyText"
    />

    <template v-else>
      <div class="subject q-px-md q-pt-sm q-pb-sm" data-testid="annotation-set-subject">
        <div class="row items-center no-wrap">
          <div class="col text-subtitle2" data-testid="annotation-set-label">{{ setLabel }}</div>
          <q-btn
            v-if="conversation.messages.value.length || resolveError"
            flat
            dense
            no-caps
            size="sm"
            color="primary"
            icon="restart_alt"
            label="New conversation"
            data-testid="annotation-set-new"
            @click="setChat.restart(scope)"
          />
        </div>
        <div v-if="coverageText" class="text-caption text-grey-8 q-mt-xs" data-testid="annotation-set-coverage">
          {{ coverageText }}
        </div>
        <div v-else-if="setChat.resolving.value[scope]" class="text-caption text-grey-7 q-mt-xs" role="status" data-testid="annotation-set-resolving">
          Finding the annotations…
        </div>
        <div v-else-if="!set && available" class="text-caption text-grey-7 q-mt-xs">
          The set is fixed when you ask the first question; later changes do not change it.
        </div>
        <div v-if="set && stale[scope]" class="stale-notice text-caption q-mt-xs" role="status" data-testid="annotation-set-stale">
          <q-icon name="info" size="14px" class="q-mr-xs" aria-hidden="true" />
          {{ scope === 'selection' ? 'The selection' : 'The filters' }} changed since this conversation started; it is
          still about the annotations above.
          <a href="#" class="text-primary" @click.prevent="setChat.restart(scope)">Start a new conversation</a>
          about the current {{ scope === 'selection' ? 'selection' : 'results' }}.
        </div>
        <q-banner v-if="resolveError" dense class="bg-red-1 text-negative q-mt-sm" role="alert" data-testid="annotation-set-error">
          {{ resolveError }}
        </q-banner>
      </div>

      <q-separator />

      <SpanDiscussionChat
        v-if="available || set"
        class="col"
        :discussion="conversation"
        :suggestions="SET_PROMPTS"
        :placeholder="scope === 'selection' ? 'Ask about the selected annotations...' : 'Ask about the filtered annotations...'"
        @cite="(id: string) => emit('cite', id)"
      />
      <div v-else class="q-pa-md text-grey-7" data-testid="annotation-set-empty">{{ unavailableText }}</div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { MAX_SELECTION } from './annotationSelectionStore'
import SpanDiscussionChat from './SpanDiscussionChat.vue'
import SpanDiscussionPanel from './SpanDiscussionPanel.vue'
import type { AnnotationSetChat, SetScope } from './useAnnotationSetChat'
import type { Discussion } from './useSpanDiscussion'

export type ChatScope = 'open' | SetScope

/**
 * The annotation workspace's *AI Chat* panel (#679, #978): one panel with an explicit scope, the
 * open annotation (its own conversation per annotation), the checked annotations or every
 * annotation the current query matches (a ranked query: its top k). A set conversation keeps the
 * set it was started with; the panel shows its size and which part of it the model was given, and
 * says when the selection or filters changed since. An empty selection is never widened.
 */
const props = withDefaults(defineProps<{
  scope: ChatScope
  openDiscussion: Discussion
  setChat: AnnotationSetChat
  /** Checked annotations now. */
  selectionCount: number
  /** Annotations the current query matches now (a ranked query: how many it returned); null while unknown. */
  filteredCount: number | null
  /** The current query is ranked: its k and mode (#664). */
  topK?: { k: number, mode: string } | null
  /** The selection or filters changed since the scope's conversation started. */
  stale: Record<SetScope, boolean>
  tagName?: string | null
  tagColor?: string | null
  spanText?: string | null
  edited?: boolean
  emptyText?: string
}>(), { topK: null, tagName: null, tagColor: null, spanText: null, edited: false, emptyText: undefined })

const emit = defineEmits<{
  'update:scope': [scope: ChatScope]
  /** A cited annotation was clicked. */
  cite: [annotationId: string]
}>()

const SET_PROMPTS = [
  'Summarize the main themes of these annotations.',
  'Compare how these annotations use the tag: what do they have in common, and where do they differ?',
  'Which annotations stand out from the others, and why?'
]

const n = (count: number) => count.toLocaleString('en')
const plural = (count: number, word: string) => `${n(count)} ${word}${count === 1 ? '' : 's'}`

const scopeOptions = computed(() => [
  { label: 'Open annotation', value: 'open' },
  { label: `Selected (${n(props.selectionCount)})`, value: 'selection' },
  {
    label: props.topK ? `Top ${n(props.filteredCount ?? props.topK.k)}` : `All filtered${props.filteredCount != null ? ` (${n(props.filteredCount)})` : ''}`,
    value: 'filters'
  }
])

const conversation = computed(() => props.setChat.conversation(props.scope as SetScope))
const set = computed(() => props.scope === 'open' ? null : props.setChat.set(props.scope))
const resolveError = computed(() => props.scope === 'open' ? null : props.setChat.resolveError.value[props.scope])

/** More matches than a set can hold (`MAX_SELECTION`, as the server's id limit). */
const tooMany = computed(() => props.scope === 'filters' && (props.filteredCount ?? 0) > MAX_SELECTION)

const available = computed(() => props.scope === 'selection'
  ? props.selectionCount > 0
  : (props.filteredCount ?? 1) > 0 && !tooMany.value)

const unavailableText = computed(() => props.scope === 'selection'
  ? 'No annotations are selected. Check annotations in the list (also on other pages) to ask about them.'
  : tooMany.value
    ? `More than ${n(MAX_SELECTION)} annotations match. Narrow the filters to ask about them, or ask about selected annotations.`
    : 'No annotations match the current filters.')

/** The set the conversation is about: as fixed, or as it would be resolved now. */
const setLabel = computed(() => {
  const s = set.value
  if (s) {
    if (s.result.kind === 'top_k') return `About the top ${plural(s.ids.length, 'annotation')} by relevance (${s.result.mode ?? 'ranked'}, k = ${s.result.k ?? s.ids.length})`
    return s.scope === 'selection'
      ? `About ${plural(s.ids.length, 'selected annotation')}`
      : `About all ${plural(s.ids.length, 'filtered annotation')}`
  }
  if (props.scope === 'selection') return `About ${plural(props.selectionCount, 'selected annotation')}`
  if (props.topK) return `About the top ${props.filteredCount != null ? n(props.filteredCount) : props.topK.k} annotations by relevance (${props.topK.mode}, k = ${props.topK.k})`
  return props.filteredCount != null ? `About all ${plural(props.filteredCount, 'filtered annotation')}` : 'About all filtered annotations'
})

/** Which part of the set the latest answer was given. */
const coverageText = computed(() => {
  const latest = [...conversation.value.messages.value].reverse().find(m => m.coverage)?.coverage
  if (!latest) return ''
  const unread = (latest.missing ?? 0) + (latest.unavailable ?? 0)
  const readable = latest.requested - unread
  const used = latest.method === 'all'
    ? `All ${plural(latest.used, 'annotation')} ${latest.used === 1 ? 'was' : 'were'} used.`
    : latest.method === 'ranked'
      ? `Used ${n(latest.used)} of ${n(readable)}: the most relevant (the input limit).`
      : `Used ${n(latest.used)} of ${n(readable)}: a random sample across documents (the input limit).`
  const clipped = latest.clipped
    ? ` ${plural(latest.clipped, 'long annotation')} ${latest.clipped === 1 ? 'was' : 'were'} shortened.`
    : ''
  return (unread
    ? `${used} ${plural(unread, 'annotation')} can no longer be read (deleted, or the source left the collection) and ${unread === 1 ? 'was' : 'were'} left out.`
    : used) + clipped
})
</script>

<style scoped>
.annotation-chat-panel {
  height: 100%;
  min-height: 0;
}

.scope-toggle :deep(.q-btn) {
  font-size: 12px;
  padding: 2px 6px;
}

.stale-notice {
  color: #8a6d00;
  background: #fff8e1;
  border-radius: 4px;
  padding: 4px 8px;
}
</style>
