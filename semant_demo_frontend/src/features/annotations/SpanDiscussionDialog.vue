<template>
  <q-dialog ref="dialogRef" @hide="onDialogHide" persistent>
    <q-card class="span-discussion-card column">
      <!-- Header -->
      <q-card-section class="row items-start no-wrap q-gutter-sm">
        <q-icon name="smart_toy" size="md" color="info" class="q-mt-xs" />
        <div class="col">
          <div class="text-h6 q-mb-xs">Discuss with AI</div>
          <div v-if="props.tagName" class="row items-center q-gutter-xs">
            <span
              v-if="props.tagColor"
              class="tag-dot"
              :style="{ backgroundColor: props.tagColor }"
            />
            <span class="text-subtitle2 text-grey-8">{{ props.tagName }}</span>
          </div>
          <div v-if="props.spanText" class="span-quote text-body2 q-mt-xs">
            &ldquo;{{ props.spanText }}&rdquo;
          </div>
        </div>
        <q-btn flat round dense icon="close" @click="onDialogCancel" />
      </q-card-section>

      <q-separator />

      <SpanDiscussionChat :discussion="discussion" autofocus class="col" />
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { useDialogPluginComponent } from 'quasar'
import { onBeforeUnmount, onMounted } from 'vue'

import SpanDiscussionChat from './SpanDiscussionChat.vue'
import useSpanDiscussion from './useSpanDiscussion'
import type { SpanDiscussionDialogProps } from './SpanDiscussionDialogTypes'

const props = defineProps<SpanDiscussionDialogProps>()
const { dialogRef, onDialogHide, onDialogCancel } = useDialogPluginComponent()
defineEmits([...useDialogPluginComponent.emits])

const discussion = useSpanDiscussion()

onMounted(() => {
  discussion.reset({ collectionId: props.collectionId, spanId: props.spanId })
})

onBeforeUnmount(() => {
  discussion.cancel()
})
</script>

<style scoped>
.span-discussion-card {
  width: 720px;
  max-width: 95vw;
  height: 80vh;
  max-height: 80vh;
}

.tag-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.span-quote {
  font-style: italic;
  color: #555;
  background: #fafafa;
  padding: 6px 10px;
  border-radius: 6px;
  border-left: 3px solid #1976d2;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 8em;
  overflow-y: auto;
}
</style>
