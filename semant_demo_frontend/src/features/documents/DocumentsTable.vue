<template>
  <q-table
    class="documents-table"
    :class="{ 'documents-table--selectable': rights.editMembership }"
    flat
    :columns="columns"
    :table-style="{ tableLayout: 'fixed', width: tableWidth }"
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
      <q-td :props="props" class="document-title-column">
        <div class="document-title-content">
          <!-- The only additional keyboard stop per row; the metadata is available on focus. -->
          <button
            type="button"
            class="document-title-action"
            :aria-label="`Open document: ${displayCellValue(props.value) === '-' ? 'Untitled document' : displayCellValue(props.value)}`"
            @click.stop="handleTagDocument(props.row.id)"
            @focus="showTitleDetails($event, props.row.id)"
            @blur="closeTooltip"
            @mouseenter="showOverflowTooltip($event, props.row.id, 'documentTitle')"
            @mouseleave="hideTooltipIfNotFocused"
          >
            <span class="document-cell-text document-cell-text--title">{{ displayCellValue(props.value) }}</span>
            <q-tooltip
              no-parent-event
              :model-value="tooltipKey === `${props.row.id}:documentTitle`"
              style="max-width: min(420px, 90vw); overflow-wrap: anywhere; white-space: normal;"
              @update:model-value="handleTooltipVisibilityChange"
            >
              <template v-if="focusedTitleId === props.row.id">
                <div><strong>Document Title:</strong> {{ displayCellValue(props.value) }}</div>
                <div v-for="detail in fullMetadataDetails(props.row)" :key="detail.name">
                  <strong>{{ detail.label }}:</strong> {{ detail.value }}
                </div>
              </template>
              <template v-else>{{ displayCellValue(props.value) }}</template>
            </q-tooltip>
          </button>
          <DocumentRightsBadge :value="props.row._public" class="document-rights-badge" />
        </div>
      </q-td>
    </template>
    <!-- Hover shows only truncated metadata; keyboard users read the full row from its title. -->
    <template
      v-for="columnName in truncatedMetadataColumns"
      :key="columnName"
      #[`body-cell-${columnName}`]="props"
    >
      <q-td :props="props">
        <span
          class="document-cell-text document-cell-text--metadata"
          @mouseenter="showOverflowTooltip($event, props.row.id, columnName)"
          @mouseleave="hideTooltipIfNotFocused"
        >
          {{ displayCellValue(props.value) }}
          <q-tooltip
            no-parent-event
            :model-value="tooltipKey === `${props.row.id}:${columnName}`"
            style="max-width: min(420px, 90vw); overflow-wrap: anywhere; white-space: normal;"
            @update:model-value="handleTooltipVisibilityChange"
          >
            {{ displayCellValue(props.value) }}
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

// A fixed-layout table and bounded inner text keep long values from changing column widths
// in Chromium, Firefox and Safari. The title is narrower when it is sticky on a phone.
const titleWidth = computed(() => $q.screen.lt.sm ? 200 : 320)
const titleColumnWidth = computed(() => `width: ${titleWidth.value}px; min-width: ${titleWidth.value}px; max-width: ${titleWidth.value}px;`)
const metadataColumnWidth = 'width: 180px; min-width: 180px; max-width: 180px;'
const compactColumnWidth = 'width: 96px; min-width: 96px; white-space: nowrap;'
const truncatedMetadataColumns = [
  'author', 'dateIssued', 'language', 'publisher',
  'placeOfPublication', 'documentType', 'keywords'
] as const

// QTable is allowed to be wider than its scroll container, but never than its explicit columns.
// This includes Quasar's auto-generated selection column when the owner can select rows.
const columnWidths: Record<string, number> = {
  actions: 88,
  documentTitle: 320,
  docStats: 180,
  yearIssued: 96,
  author: 180,
  dateIssued: 180,
  language: 180,
  publisher: 180,
  placeOfPublication: 180,
  documentType: 180,
  keywords: 180
}
const tableWidth = computed(() => {
  const width = visibleColumns.value.reduce((sum, name) =>
    sum + (name === 'documentTitle' ? titleWidth.value : columnWidths[name] ?? 180),
  rights.value.editMembership ? 48 : 0)
  return `max(100%, ${width}px)`
})

const displayCellValue = (value: unknown) => String(value ?? '').trim() || '-'
const fullMetadataDetails = (doc: Document) => [
  { name: 'author', label: 'Author', value: displayCellValue(doc.author?.join(', ')) },
  { name: 'dateIssued', label: 'Date Issued', value: doc.dateIssued?.toISOString().slice(0, 10) ?? '-' },
  { name: 'language', label: 'Language', value: displayCellValue(doc.language) },
  { name: 'publisher', label: 'Publisher', value: displayCellValue(doc.publisher) },
  { name: 'placeOfPublication', label: 'Place of Publication', value: displayCellValue(doc.placeOfPublication) },
  { name: 'documentType', label: 'Document Type', value: displayCellValue(doc.documentType) },
  { name: 'keywords', label: 'Keywords', value: displayCellValue(doc.keywords?.join(', ')) }
].filter(detail => visibleColumns.value.includes(detail.name))

const tooltipKey = ref<string | null>(null)
const focusedTitleId = ref<string | null>(null)
const closeTooltip = () => { tooltipKey.value = null; focusedTitleId.value = null }
const handleTooltipVisibilityChange = (visible: boolean) => {
  if (!visible) closeTooltip()
}
const isTextClipped = (element: HTMLElement) =>
  element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1
const showTitleDetails = (event: FocusEvent, id: string) => {
  const row = (event.currentTarget as HTMLElement).closest('tr')
  const clipped = row && Array.from(row.querySelectorAll<HTMLElement>('.document-cell-text')).some(isTextClipped)
  if (clipped) {
    focusedTitleId.value = id
    tooltipKey.value = `${id}:documentTitle`
  }
}
const hideTooltipIfNotFocused = () => {
  tooltipKey.value = focusedTitleId.value ? `${focusedTitleId.value}:documentTitle` : null
}
const showOverflowTooltip = (event: MouseEvent, id: string, column: string) => {
  const target = event.currentTarget as HTMLElement
  const text = target.classList.contains('document-cell-text')
    ? target : target.querySelector<HTMLElement>('.document-cell-text')
  if (text && displayCellValue(text.textContent) !== '-' &&
      isTextClipped(text)) {
    tooltipKey.value = `${id}:${column}`
  }
}

const columns = computed<QTableColumn<Document>[]>(() => [
  {
    name: 'actions',
    label: 'Actions',
    field: () => '',
    align: 'center' as const,
    required: true,
    headerStyle: 'width: 88px; min-width: 88px; white-space: nowrap;',
    style: 'width: 88px; min-width: 88px; white-space: nowrap;'
  },
  {
    name: 'documentTitle',
    label: 'Document Title',
    field: (doc) => doc.title,
    align: 'left' as const,
    sortable: true,
    required: true,
    headerClasses: 'document-title-column',
    headerStyle: titleColumnWidth.value,
    style: titleColumnWidth.value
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
    headerStyle: 'width: 180px; min-width: 180px; white-space: nowrap;',
    style: 'width: 180px; min-width: 180px; white-space: nowrap;'
  },
  {
    name: 'dateIssued',
    label: 'Date Issued',
    field: (doc) => doc.dateIssued?.toISOString().slice(0, 10) ?? '-',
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
])

</script>

<style scoped>
/* Quasar keeps scrolling inside the table instead of the page. */
.documents-table :deep(.q-table__middle) {
  max-width: 100%;
  overflow-x: auto;
}

/* The key identifying cells stay in view when users scroll sideways. */
.documents-table--selectable :deep(.q-table thead th:first-child),
.documents-table--selectable :deep(.q-table tbody td:first-child) {
  position: sticky;
  left: 0;
  z-index: 3;
  width: 48px;
  min-width: 48px;
  max-width: 48px;
  background: #fff;
}
.documents-table :deep(.document-title-column) {
  position: sticky;
  left: 0;
  z-index: 2;
  background: #fff;
}
.documents-table--selectable :deep(.document-title-column) {
  left: 48px;
}
.documents-table :deep(.q-table thead th.document-title-column),
.documents-table--selectable :deep(.q-table thead th:first-child) {
  z-index: 4;
  background: #f5f5f5;
}
.documents-table :deep(.q-table tbody tr:hover td.document-title-column),
.documents-table--selectable :deep(.q-table tbody tr:hover td:first-child) {
  background: #f5f5f5;
}

/* The explicit text cap also works with intrinsic table sizing in other browsers. */
.document-cell-text {
  display: block;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.document-cell-text--metadata {
  max-width: 180px;
}
.document-title-content {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}
.document-title-action {
  display: block;
  flex: 1 1 auto;
  min-width: 0;
  max-width: 320px;
  width: 100%;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  text-align: left;
  font: inherit;
  color: inherit;
  cursor: pointer;
}
.document-title-action:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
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
  max-width: 320px;
  white-space: normal;
  overflow-wrap: anywhere;
}
@media (max-width: 599px) {
  .document-title-action,
  .document-cell-text--title {
    max-width: 200px;
  }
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
