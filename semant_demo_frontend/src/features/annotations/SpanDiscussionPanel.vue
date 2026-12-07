<template>
  <div class="span-discussion-panel column no-wrap" data-testid="span-discussion-panel">
    <div v-if="discussion.context.value" class="subject q-px-md q-pt-sm q-pb-sm" data-testid="span-discussion-subject">
      <div class="row items-center no-wrap">
        <div class="col text-caption text-grey-7">About the open annotation</div>
        <q-btn
          v-if="discussion.messages.value.length"
          flat
          dense
          no-caps
          size="sm"
          color="primary"
          icon="restart_alt"
          label="New conversation"
          data-testid="span-discussion-new"
          @click="discussion.reset(discussion.context.value)"
        />
      </div>
      <div class="row items-center no-wrap q-gutter-x-xs">
        <span class="tag-dot" :style="{ backgroundColor: tagColor || '#9e9e9e' }" aria-hidden="true" />
        <span class="text-subtitle2 ellipsis">{{ tagName || 'Unknown tag' }}</span>
      </div>
      <blockquote v-if="spanText" class="subject__quote text-body2 q-my-none q-mt-xs" :title="spanText">
        {{ spanText }}
      </blockquote>
      <div class="text-caption text-grey-7 q-mt-xs">
        Each annotation has its own conversation, kept while this page is open.
      </div>
      <div
        v-if="edited && !discussion.messages.value.length"
        class="edited-notice text-caption q-mt-xs"
        role="status"
        data-testid="span-discussion-edited"
      >
        <q-icon name="info" size="14px" class="q-mr-xs" aria-hidden="true" />
        The annotation was edited (tag or boundaries), so a new conversation starts about it as it is now.
      </div>
    </div>
    <div v-else class="q-pa-md text-grey-7" data-testid="span-discussion-empty">
      {{ emptyText }}
    </div>

    <q-separator />

    <SpanDiscussionChat v-if="discussion.context.value" :discussion="discussion" class="col" />
  </div>
</template>

<script setup lang="ts">
import SpanDiscussionChat from './SpanDiscussionChat.vue'
import type useSpanDiscussion from './useSpanDiscussion'

/**
 * The annotation workspace's *AI* sidebar panel (#679): a conversation about the open
 * annotation only. The page owns the discussion and switches it with the open annotation
 * (keeping one per annotation); this panel shows which annotation it is about.
 */
withDefaults(defineProps<{
  discussion: ReturnType<typeof useSpanDiscussion>
  tagName?: string | null
  tagColor?: string | null
  spanText?: string | null
  /** Shown while there is no annotation to discuss. */
  emptyText?: string
  /** The conversation about the annotation's previous version (tag or boundaries) was dropped. */
  edited?: boolean
}>(), { edited: false, tagName: null, tagColor: null, spanText: null, emptyText: 'Open an annotation to ask AI about it.' })
</script>

<style scoped>
.span-discussion-panel {
  height: 100%;
  min-height: 0;
}

.tag-dot {
  display: inline-block;
  flex: none;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.edited-notice {
  color: #8a6d00;
  background: #fff8e1;
  border-radius: 4px;
  padding: 4px 8px;
}

.subject__quote {
  font-style: italic;
  color: #555;
  padding: 4px 8px;
  border-left: 3px solid #1976d2;
  background: #fafafa;
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
