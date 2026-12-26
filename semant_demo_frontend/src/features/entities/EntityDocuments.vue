<template>
  <PagedList
    :page="page" :total="data?.total ?? null" :shown="data?.items.length ?? 0" :loading="isFetching && isPlaceholderData"
    :error="message" missing-text="Some documents of this page are not shown: no public mention was found in them."
    @page="emit('page', $event)" @retry="refetch()"
  >
    <template #empty>
      {{ allMentions ? 'None of the mentions is in a public document, so no document can be shown.' : 'No document mentioning this identity is known in the corpus.' }}
    </template>
    <template #total>{{ counted(data?.total ?? 0, 'public document') }}, by year and title. Each opens at its first mention.</template>
    <ul class="documents" data-testid="documents">
      <li v-for="document in data?.items" :key="document.documentId">
        <router-link :to="link(document)" class="document" data-testid="document">
          <span class="document__title">{{ document.title || 'Untitled document' }}</span>
          <span class="document__facts">{{ facts(document) }}</span>
        </router-link>
      </li>
    </ul>
  </PagedList>
</template>

<script setup lang="ts">
import { toRef, ref, watch } from 'vue'
import type { EntityDocument } from 'src/generated/api'
import { apiErrorMessage, errorStatus } from 'src/shared/api'
import { documentLink } from 'src/features/documents/workspace/documentLink'
import PagedList from './PagedList.vue'
import { counted } from './entityPresentation'
import { useEntityDocuments } from './useEntities'

const props = defineProps<{
  entityId: string
  page: number
  /** The identity's mentions in all documents, also restricted ones. */
  allMentions: number
}>()
const emit = defineEmits<{ page: [page: number] }>()

const { data, error, isFetching, isPlaceholderData, refetch } = useEntityDocuments(toRef(props, 'entityId'), toRef(props, 'page'))
const FAILED = 'The documents could not be loaded.'
const message = ref('')
watch(error, async (failure) => {
  message.value = failure ? FAILED : ''
  // A corpus database without identity lists says so (422); that is not an empty list.
  if (errorStatus(failure) !== 422) return
  const detail = await apiErrorMessage(failure, FAILED)
  if (error.value === failure) message.value = detail
}, { immediate: true })

const facts = (document: EntityDocument) => [
  document.yearIssued ?? 'Unknown year', document.library, counted(document.mentionCount, 'mention')
].filter(Boolean).join(' · ')

const link = (document: EntityDocument) => documentLink(document.documentId, {
  chunkId: document.chunkId,
  start: document.start,
  end: document.end,
  from: 'entity',
  entity: { id: props.entityId, tab: 'documents', page: props.page }
})
</script>

<style scoped lang="scss">
.documents {
  list-style: none;
  margin: 0;
  padding: 0;
}

.document {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 2px 16px;
  padding: 10px 8px;
  border-bottom: 1px solid rgba(0, 0, 0, 0.12);
  color: inherit;
  text-decoration: none;
}

.document:hover,
.document:focus-visible {
  background: rgba(0, 0, 0, 0.04);
}

.document__title {
  color: var(--q-primary);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.document__facts {
  color: #4a5568;
}
</style>
