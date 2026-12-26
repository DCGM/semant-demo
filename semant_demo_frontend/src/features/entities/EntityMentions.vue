<template>
  <PagedList
    :page="page" :total="data?.total ?? null" :shown="data?.items.length ?? 0" :loading="isFetching && isPlaceholderData"
    :error="message" missing-text="Some mentions of this page are not shown: their document is no longer public."
    @page="emit('page', $event)" @retry="refetch()"
  >
    <template #empty>
      {{ allMentions ? 'None of the mentions can be shown here: only those in public documents are.' : 'No mention of this identity is known in the corpus.' }}
    </template>
    <template #total>{{ counted(data?.total ?? 0, 'mention') }} in public documents, by the year of the document.</template>
    <ul class="mentions" data-testid="mentions">
      <li v-for="mention in data?.items" :key="mention.id">
        <router-link :to="link(mention)" class="mention" data-testid="mention">
          <span class="mention__context">
            <span class="mention__left"><bdi>{{ oneLine(mention.leftContext) }}</bdi></span>
            <mark class="mention__text">{{ oneLine(mention.text) }}</mark>
            <span class="mention__right">{{ oneLine(mention.rightContext) }}</span>
          </span>
          <span class="mention__source">
            {{ mention.document?.title || 'Untitled document' }}<template v-if="mention.yearIssued != null">, {{ mention.yearIssued }}</template>
          </span>
        </router-link>
      </li>
    </ul>
  </PagedList>
</template>

<script setup lang="ts">
import { computed, toRef } from 'vue'
import type { MentionItem } from 'src/generated/api'
import { documentLink } from 'src/features/documents/workspace/documentLink'
import PagedList from './PagedList.vue'
import { counted, oneLine } from './entityPresentation'
import { useEntityMentions } from './useEntities'

const props = defineProps<{
  entityId: string
  page: number
  /** The identity's mentions in all documents, also restricted ones. */
  allMentions: number
}>()
const emit = defineEmits<{ page: [page: number] }>()

const { data, error, isFetching, isPlaceholderData, refetch } = useEntityMentions(toRef(props, 'entityId'), toRef(props, 'page'))
const message = computed(() => error.value ? 'The mentions could not be loaded.' : '')

/** The reader at the exact mention. Of one that continues in the next chunk it marks the first part (#997). */
const link = (mention: MentionItem) => documentLink(mention.documentId, {
  chunkId: mention.chunkId,
  start: mention.start,
  end: mention.end,
  from: 'entity',
  entity: { id: props.entityId, tab: 'mentions', page: props.page }
})
</script>

<style scoped lang="scss">
.mentions {
  list-style: none;
  margin: 0;
  padding: 0;
}

.mention {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(140px, 22%);
  gap: 16px;
  padding: 8px;
  border-bottom: 1px solid rgba(0, 0, 0, 0.12);
  color: inherit;
  text-decoration: none;
}

.mention:hover,
.mention:focus-visible {
  background: rgba(0, 0, 0, 0.04);
}

/* Left context | mention | right context, the mentions below each other; each context is cut
   off at its far end. */
.mention__context {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: 0.35em;
  white-space: nowrap;
}

.mention__left,
.mention__right {
  overflow: hidden;
  text-overflow: ellipsis;
}

.mention__left {
  direction: rtl;
  text-align: right;
}

.mention__left bdi {
  direction: ltr;
  unicode-bidi: isolate;
}

.mention__text {
  background: #fff3bf;
  color: inherit;
  font-weight: 600;
  border-radius: 3px;
  padding: 0 2px;
}

.mention__source {
  color: #4a5568;
  overflow-wrap: anywhere;
}

@media (max-width: 1023px) {
  .mention {
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
  }
}
</style>
