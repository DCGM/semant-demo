<template>
  <q-table
    class="documents-table"
    flat
    :columns="columns"
    :rows="documents"
    row-key="id"
    :selection="rights.editMembership ? 'multiple' : 'none'"
    v-model:selected="selected"
    :filter="filter"
    :pagination="initialPagination"
    :visible-columns="visibleColumns"
    square
    table-header-style="background-color: rgba(0, 0, 0, 0.04)"
    style="border-bottom: 1px solid rgba(0, 0, 0, 0.25)"
    :row-class="() => 'cursor-pointer'"
    @row-click="(_evt: Event, row: Document) => handleTagDocument(row.id)"
    :loading="loading"
  >
    <template #top>
      <div class="text-h5 text-weight-medium">Documents ({{ documents.length }} {{ documents.length === 1 ? 'item' : 'items' }})</div>
      <div style="width: 100%" class="row items-center q-my-sm">
        <BaseButton
          v-if="rights.editMembership"
          icon="library_add"
          label="Add from Library"
          color="primary"
          @click="handleBrowseLibrary"
        />
        <BaseButton
          v-if="rights.editMembership"
          icon="upload_file"
          label="Upload text documents"
          color="primary"
          outline
          data-testid="upload-text-documents"
          @click="handleUploadText"
        />
        <q-input
          :class="{ 'q-ml-md': rights.editMembership }"
          v-model="filter"
          placeholder="Search"
          dense
          debounce="300"
          outlined
          clearable
        >
          <template #prepend>
            <q-icon name="search" />
          </template>
        </q-input>
        <q-space />
        <ColumnPicker v-model="visibleColumns" :columns="columns" />
      </div>
    </template>
    <template #body-cell-actions="props">
      <q-td :props="props" class="q-pa-xs">
        <div class="row no-wrap items-center q-gutter-xs" @click.stop>
          <q-btn
            dense
            flat
            round
            color="primary"
            icon="border_color"
            aria-label="Tag document"
            @click="handleTagDocument(props.row.id)"
          >
            <q-tooltip>Tag document</q-tooltip>
          </q-btn>
          <q-btn
            v-if="rights.editMembership"
            dense
            flat
            round
            color="negative"
            icon="cancel"
            aria-label="Remove document from collection"
            @click="handleRemoveFromCollection(props.row)"
          >
            <q-tooltip>Remove from collection</q-tooltip>
          </q-btn>
        </div>
      </q-td>
    </template>
    <template #body-cell-documentTitle="props">
      <q-td :props="props">
        <div class="document-title-content">
          <span
            class="document-cell-text document-cell-text--title"
            tabindex="0"
            :aria-label="props.value || 'Untitled document'"
            @keydown.enter.stop="handleTagDocument(props.row.id)"
          >
            {{ props.value || '-' }}
            <q-tooltip v-if="props.value" style="max-width: min(420px, 90vw); overflow-wrap: anywhere; white-space: normal;">
              {{ props.value }}
            </q-tooltip>
          </span>
          <DocumentRightsBadge :value="props.row._public" class="document-rights-badge" />
        </div>
      </q-td>
    </template>
    <!-- These optional columns contain unbounded metadata; preserve their normal
         values for searching and sorting, but constrain only their presentation. -->
    <template
      v-for="columnName in truncatedMetadataColumns"
      :key="columnName"
      #[`body-cell-${columnName}`]="props"
    >
      <q-td :props="props">
        <span
          class="document-cell-text"
          tabindex="0"
          :aria-label="props.value || '-'"
          @keydown.enter.stop="handleTagDocument(props.row.id)"
        >
          {{ props.value || '-' }}
          <q-tooltip v-if="props.value && props.value !== '-'" style="max-width: min(420px, 90vw); overflow-wrap: anywhere; white-space: normal;">
            {{ props.value }}
          </q-tooltip>
        </span>
      </q-td>
    </template>
    <template #body-cell-docStats="props">
      <q-td :props="props" @click.stop>
        <div v-if="statsLoading" class="doc-stats-cell doc-stats-cell--loading">
          <q-spinner size="14px" color="grey-5" />
        </div>
        <div v-else-if="documentStatsMap[props.row.id]" class="doc-stats-cell">
          <span class="doc-stat">
            <q-icon name="view_list" size="13px" />
            {{ documentStatsMap[props.row.id].chunksInCollection }}&thinsp;/&thinsp;{{ documentStatsMap[props.row.id].totalChunks }}
            <q-tooltip>
              <div class="doc-stat-tooltip">
                <strong>Chunks in collection</strong><br />
                {{ documentStatsMap[props.row.id].chunksInCollection }} out of {{ documentStatsMap[props.row.id].totalChunks }} total chunks of this document are added to the collection.
              </div>
            </q-tooltip>
          </span>
          <span class="doc-stat">
            <q-icon name="format_quote" size="13px" />
            {{ documentStatsMap[props.row.id].annotationsCount }}
            <q-tooltip>
              <div class="doc-stat-tooltip">
                <strong>Annotations</strong><br />
                {{ documentStatsMap[props.row.id].annotationsCount }} tag span{{ documentStatsMap[props.row.id].annotationsCount === 1 ? '' : 's' }} annotated in this document within this collection.
              </div>
            </q-tooltip>
          </span>
          <span class="doc-stat">
            <q-icon name="label" size="13px" />
            {{ documentStatsMap[props.row.id].distinctTagsCount }}
            <q-tooltip>
              <div class="doc-stat-tooltip">
                <strong>Distinct tags</strong><br />
                {{ documentStatsMap[props.row.id].distinctTagsCount }} unique tag{{ documentStatsMap[props.row.id].distinctTagsCount === 1 ? '' : 's' }} used in annotations across this document.
              </div>
            </q-tooltip>
          </span>
          <!-- Only when there are some, as on the Collections page (#770). -->
          <span
            v-if="documentStatsMap[props.row.id].suggestionsCount"
            class="doc-stat doc-stat--suggestions"
            data-testid="document-pending-suggestions"
          >
            <q-icon name="auto_awesome" size="13px" />
            {{ documentStatsMap[props.row.id].suggestionsCount }}
            <q-tooltip>
              <div class="doc-stat-tooltip">
                <strong>Unresolved AI suggestions</strong><br />
                {{ plural(documentStatsMap[props.row.id].suggestionsCount ?? 0, 'AI suggestion') }} in this document within this collection not yet confirmed or rejected.
              </div>
            </q-tooltip>
          </span>
        </div>
        <span v-else class="text-grey-4">—</span>
      </q-td>
    </template>
  </q-table>

  <Teleport to="body">
    <transition name="fade-slide-up">
      <div v-if="selected.length > 0 && rights.editMembership" class="bulk-action-bar">
        <span class="bulk-count">{{ selected.length }} selected</span>
        <q-btn
          flat dense no-caps
          icon="delete_sweep"
          label="Remove selected"
          color="negative"
          size="md"
          @click="handleBulkRemoveFromCollection"
        />
        <q-btn
          flat dense round
          icon="close"
          size="md"
          color="grey-4"
          title="Clear selection"
          @click="selected = []"
        />
      </div>
    </transition>
  </Teleport>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { Document, DocumentStats } from 'src/generated/api'
import { useDocumentsStore } from './documentsStore'
import useBrowseLibraryDialog from './useBrowseLibraryDialog'
import { bulkRemovalConfirmation, singleRemovalConfirmation } from './removalConfirmation'
import TextUploadDialog from './upload/TextUploadDialog.vue'
import { computed, onMounted, ref, watch } from 'vue'
import BaseButton from 'src/shared/ui/BaseButton.vue'
import ColumnPicker from 'src/shared/ui/ColumnPicker.vue'
import DocumentRightsBadge from './DocumentRightsBadge.vue'
import { plural } from 'src/shared/plural'
import { QTableColumn, useQuasar } from 'quasar'
import { useRoute, useRouter } from 'vue-router'
import { useDocumentsRepository } from './useDocumentsRepository'
import { useUserCollectionsStore } from 'src/features/user_collections/userCollectionsStore'
import { collectionRights } from 'src/features/user_collections/permissions'

const documentsStore = useDocumentsStore()
const { documents, loading } = storeToRefs(documentsStore)
const { fetchDocumentsByCollection, removeFromCollection, removeManyFromCollection } = documentsStore
const { openBrowseLibraryDialog } = useBrowseLibraryDialog()
const documentsRepository = useDocumentsRepository()

const documentStatsMap = ref<Record<string, DocumentStats>>({})
const statsLoading = ref(false)

const $q = useQuasar()
const $route = useRoute()
const $router = useRouter()
const collectionId = computed<string>(() => {
  const value = $route.params.collectionId
  if (typeof value !== 'string') {
    throw new Error('Missing required route param: collectionId')
  }
  return value
})

// Adding and removing documents is the owner's (ADR 0007); shared users tag documents.
// The collection is loaded by the enclosing CollectionDetailLayout.
const { activeCollection } = storeToRefs(useUserCollectionsStore())
const rights = computed(() =>
  collectionRights(activeCollection.value?.id === collectionId.value ? activeCollection.value : null)
)

onMounted(async () => {
  await fetchDocumentsByCollection(collectionId.value)
})

// Every fetch replaces the list (on mount, after adding from the library, after removing),
// so the stats are reloaded with it; only the latest load is kept.
watch(documents, () => { void loadAllDocumentStats() })
let statsLoad = 0

const loadAllDocumentStats = async () => {
  const load = ++statsLoad
  if (!documents.value.length) return
  statsLoading.value = true
  try {
    const results = await Promise.all(
      documents.value.map(doc =>
        documentsRepository.getStats(collectionId.value, doc.id).catch(() => null)
      )
    )
    if (load !== statsLoad) return
    const map: Record<string, DocumentStats> = {}
    for (const stats of results) {
      if (stats) map[stats.documentId] = stats
    }
    documentStatsMap.value = map
  } finally {
    if (load === statsLoad) statsLoading.value = false
  }
}

const handleBrowseLibrary = () => {
  openBrowseLibraryDialog({ collectionId: collectionId.value })
}

// Private .txt documents (#785); the list is reloaded when the dialog added any.
const handleUploadText = () => {
  const id = collectionId.value
  $q.dialog({ component: TextUploadDialog, componentProps: { collectionId: id } })
    .onOk(() => { if (id === collectionId.value) void fetchDocumentsByCollection(id) })
}

const handleTagDocument = (documentId: string) => {
  $router.push({
    name: 'documentDetailV1',
    params: {
      collectionId: collectionId.value,
      documentId
    }
  })
}

// The confirmations name the document's annotations in the collection (#765). Stats are
// used only when loaded for this collection and no reload is under way (the map keeps the
// previous load until the next one finishes); otherwise the count is described as unknown,
// never as none.
const removalTarget = (document: Document) => {
  const stats = documentStatsMap.value[document.id]
  return {
    title: document.title?.trim() || 'Untitled document',
    stats: !statsLoading.value && stats?.collectionId === collectionId.value ? stats : null,
    loading: statsLoading.value
  }
}

const handleRemoveFromCollection = (document: Document) => {
  // The title as text, not HTML (#479).
  const { title, message, okLabel } = singleRemovalConfirmation(removalTarget(document))
  $q.dialog({
    title,
    message,
    cancel: true,
    ok: { label: okLabel, color: 'negative' },
    persistent: true
  }).onOk(async () => {
    await removeFromCollection(document.id, collectionId.value)
  })
}

const handleBulkRemoveFromCollection = () => {
  if (selected.value.length === 0) {
    return
  }

  const selectedIds = selected.value.map((doc) => doc.id)
  const { title, message, okLabel } = bulkRemovalConfirmation(selected.value.map(removalTarget))

  $q.dialog({
    title,
    message,
    cancel: true,
    ok: { label: okLabel, color: 'negative' },
    persistent: true
  }).onOk(async () => {
    await removeManyFromCollection(selectedIds, collectionId.value)
    selected.value = []
  })
}

const selected = ref<Document[]>([])
const filter = ref<string>('')
const initialPagination = {
  sortBy: 'documentTitle',
  descending: false,
  page: 1,
  rowsPerPage: 12
}
const visibleColumns = ref<string[]>([
  'actions',
  'documentTitle',
  'docStats',
  'author',
  'yearIssued',
  'language',
  'publisher',
  'placeOfPublication'
])

// QTable uses these widths for its header AND body cells. Keeping text cells
// bounded prevents a single long field from expanding the whole table.
const titleColumnWidth = 'width: 320px; min-width: 200px; max-width: 360px;'
const metadataColumnWidth = 'width: 180px; min-width: 120px; max-width: 240px;'
const compactColumnWidth = 'width: 1%; white-space: nowrap;'
const truncatedMetadataColumns = [
  'author', 'dateIssued', 'language', 'publisher',
  'placeOfPublication', 'documentType', 'keywords'
] as const

const columns: QTableColumn<Document>[] = [
  {
    name: 'actions',
    label: 'Actions',
    field: () => '',
    align: 'center' as const,
    required: true,
    headerStyle: 'width: 1%; min-width: 88px; white-space: nowrap;',
    style: 'width: 1%; min-width: 88px; white-space: nowrap;'
  },
  {
    name: 'documentTitle',
    label: 'Document Title',
    field: (doc) => doc.title,
    align: 'left' as const,
    sortable: true,
    required: true,
    headerStyle: titleColumnWidth,
    style: titleColumnWidth
  },
  {
    name: 'author',
    label: 'Author',
    field: (doc) => doc.author?.join(', ') ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'docStats',
    label: 'Usage in collection',
    field: () => '',
    align: 'center' as const,
    headerStyle: compactColumnWidth,
    style: compactColumnWidth
  },
  {
    name: 'dateIssued',
    label: 'Date Issued',
    field: (doc) => doc.dateIssued ?? '-',
    align: 'center' as const,
    sortable: true,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'yearIssued',
    label: 'Year Issued',
    field: (doc) => doc.yearIssued ?? '-',
    align: 'center' as const,
    sortable: true,
    headerStyle: compactColumnWidth,
    style: compactColumnWidth
  },
  {
    name: 'language',
    label: 'Language',
    field: (doc) => doc.language ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'publisher',
    label: 'Publisher',
    field: (doc) => doc.publisher ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'placeOfPublication',
    label: 'Place of Publication',
    field: (doc) => doc.placeOfPublication ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'documentType',
    label: 'Document Type',
    field: (doc) => doc.documentType ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  },
  {
    name: 'keywords',
    label: 'Keywords',
    field: (doc) => doc.keywords?.join(', ') ?? '-',
    align: 'center' as const,
    headerStyle: metadataColumnWidth,
    style: metadataColumnWidth
  }
]

</script>

<style scoped>
/* Quasar keeps horizontal scrolling available when many optional columns are shown. */
.documents-table :deep(.q-table__middle) {
  max-width: 100%;
  overflow-x: auto;
}

/* The width is capped on the QTableColumn as well as its rendered text. */
.document-cell-text {
  display: block;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.document-title-content {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}

.document-title-content .document-cell-text {
  flex: 1 1 auto;
}

.document-title-content .document-rights-badge {
  flex: 0 0 auto;
  margin-top: 2px;
}

/* Keep useful title context visible, even for titles without spaces. */
.document-cell-text--title {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  white-space: normal;
  overflow-wrap: anywhere;
}

.bulk-action-bar {
  position: fixed;
  bottom: 28px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 16px;
  background: #1c2636;
  border-radius: 16px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.28);
  z-index: 9000;
  white-space: nowrap;
}

.bulk-count {
  font-size: 0.92rem;
  font-weight: 600;
  padding: 0 10px;
  color: #f1f5f9;
}

.fade-slide-up-enter-active,
.fade-slide-up-leave-active {
  transition: all 0.2s ease;
}

.fade-slide-up-enter-from,
.fade-slide-up-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(10px);
}

.doc-stats-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  justify-content: center;
  white-space: nowrap;
}

.doc-stats-cell--loading {
  justify-content: center;
}

.doc-stat {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 0.78rem;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 2px 7px;
}

.doc-stat--suggestions {
  color: #4527a0;
  background: #ede7f6;
  border-color: rgba(94, 53, 177, 0.3);
}

.doc-stat-tooltip {
  max-width: 220px;
  line-height: 1.5;
}
</style>
