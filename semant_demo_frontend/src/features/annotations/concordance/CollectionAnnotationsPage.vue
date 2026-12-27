<template>
  <q-page class="collection-annotations q-px-md q-pb-lg" data-testid="collection-annotations">
    <SavedFilterHeader :tags="tags" :attributes="attributesStore.attributes" :definitions-ready="definitionsReady" />

    <ConcordanceToolbar
      ref="toolbar"
      :filters="store.filters"
      :tags="tags"
      :documents="store.documents"
      :documents-error="store.documentsError"
      :facets="store.facets"
      :attributes="attributesStore.attributes"
      :shown-attribute-ids="store.shownAttributeIds"
      class="q-mb-sm"
      @change="store.setFilters"
      @show-attributes="ids => { store.shownAttributeIds = ids }"
    >
      <template #saved>
        <SavedFiltersMenu
          :collection-id="collectionId"
          :people="store.people"
          :me="userStore.getUserId ?? null"
        />
      </template>
    </ConcordanceToolbar>

    <ConcordanceFilterChips
      :filters="store.filters"
      :tags="tags"
      :documents="store.documents"
      :attributes="attributesStore.attributes"
      class="q-mb-sm"
      @change="store.setFilters"
      @reset="store.resetFilters"
      @open="openContext"
    />

    <SimilarSourceBar
      :filters="store.filters"
      :has-previous="!!store.previousView"
      @open="openContext"
      @change="store.setFilters"
      @back="store.returnFromSimilar"
    />

    <OnlyBar
      :filters="store.filters"
      @back="backToComparison"
      @restore="store.setFilters(withoutOnly(store.filters))"
    />

    <!-- In both views: the selection is the workspace's, and the view toggle below stays in place. -->
    <SelectionBar
      class="q-mb-xs"
      :selected-count="selection.size"
      :total="store.total"
      :ranked="ranked"
      :hidden-selected="store.hiddenSelected"
      :shown-error="store.shownError"
      :all-selected="allMatchesSelected"
      :resolving="store.resolving"
      :tags="tags"
      :running="review.running"
      :progress="review.progress"
      :running-target="review.target"
      :report="review.report"
      :undoable="review.undoable"
      :undo-note="review.undoNote"
      :assign-busy="assign.running || assign.pending.size > 0"
      :assign-report="assign.report"
      :assign-attribute="assignReportAttribute"
      :check-tags="checkTags"
      :check-tag-counts="checkTagCounts"
      :check-attributes="checkAttributes"
      :check-busy="qualityCheck.running.value || qualityCheck.planning.value"
      @select-all="selectAllMatches"
      @clear="clearSelection"
      @show-only="showOnlySelected"
      @deselect-hidden="store.deselectHidden"
      @reload-shown="store.loadShown"
      @review="(action, tagId) => reviewSelection(action, tagId)"
      @retry="retryReview"
      @show-changed="showChanged"
      @dismiss="review.dismiss"
      @undo="undoLast"
      @assign="assignSelection"
      @check="runCheck"
      @assign-retry="retryAssign"
      @assign-show-changed="showChangedAssign"
      @assign-dismiss="assign.dismiss"
    />

    <div class="collection-annotations__summary" aria-live="polite">
      <!-- First in the row, so it stays in place whatever each view puts after it. -->
      <q-btn-toggle
        :model-value="statisticsView ? 'statistics' : 'list'"
        dense
        no-caps
        unelevated
        rounded
        toggle-color="primary"
        color="white"
        text-color="primary"
        class="collection-annotations__view"
        aria-label="View"
        data-testid="annotations-view"
        :options="[
          { value: 'list', label: 'List', icon: 'view_list', attrs: { 'data-testid': 'annotations-view-list' } },
          { value: 'statistics', label: 'Statistics', icon: 'bar_chart', disable: !!store.fixed, attrs: { 'data-testid': 'annotations-view-statistics', title: store.fixed ? FIXED_NO_STATISTICS : undefined } }
        ]"
        @update:model-value="showView"
      />
      <template v-if="!statisticsView">
      <span data-testid="concordance-range">{{ rangeLabel }}</span>
      <span v-if="rankedText" class="collection-annotations__ranked text-grey-8" data-testid="concordance-ranked">{{ rankedText }}</span>
      <span v-if="unsortableText" class="collection-annotations__ranked text-grey-8" data-testid="concordance-unsortable">{{ unsortableText }}</span>
      <span v-if="proximityText" class="collection-annotations__ranked text-grey-8" data-testid="concordance-proximity">{{ proximityText }}</span>
      <q-spinner v-if="store.loading" color="primary" size="1.2em" aria-label="Loading annotations" />
      <!-- Reviewed rows stay in place until the list is read again (#690). -->
      <span v-if="store.unmatched.size" class="collection-annotations__unmatched text-grey-8" data-testid="concordance-unmatched">
        {{ plural(store.unmatched.size, 'reviewed row') }} no longer {{ store.unmatched.size === 1 ? 'matches' : 'match' }} the filters
        <q-btn flat dense no-caps color="primary" label="Refresh" :disable="store.loading" data-testid="concordance-refresh" @click="store.load">
          <q-tooltip>Read the list again: rows that no longer match leave it</q-tooltip>
        </q-btn>
      </span>
      </template>
      <span v-else-if="statisticsSummary && !comparing" data-testid="statistics-summary">
        <strong data-testid="statistics-total">{{ formatCount(statisticsSummary.total) }}</strong>
        {{ statisticsSummary.total === 1 ? 'annotation' : 'annotations' }}{{ statisticsSummary.topK ? ` in the top ${statisticsSummary.k} by similarity` : '' }}
        in <strong data-testid="statistics-documents">{{ statisticsSummary.documents == null ? '—' : formatCount(statisticsSummary.documents) }}</strong>
        {{ statisticsSummary.documents == null ? 'source documents (not available for this query)' : statisticsSummary.documents === 1 ? 'source document' : 'source documents' }}
        <span class="text-grey-8">· {{ statisticsStatuses }} · shares {{ statisticsSummary.denominator }}</span>
      </span>
      <q-spinner v-if="statisticsView && (comparing ? comparisonLoading : statisticsLoading)" color="primary" size="1.2em" aria-label="Loading statistics" />
      <q-space />
      <q-btn
        v-if="statisticsView && !comparing"
        flat
        dense
        no-caps
        color="primary"
        icon="compare_arrows"
        label="Compare subsets"
        data-testid="statistics-compare-open"
        @click="openCompare"
      >
        <q-tooltip>Compare two subsets: the current filters, the selection or saved filters, with their overlap</q-tooltip>
      </q-btn>
      <q-btn
        v-if="!statisticsView"
        flat
        dense
        no-caps
        color="primary"
        icon="file_download"
        label="Export"
        data-testid="export-open"
        @click="openExport"
      >
        <q-tooltip>Export the selected annotations, the filter matches or all annotations as CSV or JSON</q-tooltip>
      </q-btn>
      <PagerButtons v-if="store.total > PAGE_SIZE && !statisticsView" />
    </div>

    <CompareView
      v-if="statisticsView && comparing"
      class="q-mt-md"
      :choices="subsetChoiceList"
      :a="compareA"
      :b="compareB"
      :dimension="compareDimension"
      :comparison="comparison"
      :error="comparisonError"
      :unavailable="comparisonUnavailable"
      :stale="comparisonLoading"
      :tags="tags"
      :documents="store.documents"
      :attributes="attributesStore.attributes"
      :selection-changed="selectionChanged"
      :status-note="comparisonStatusNote"
      @subsets="chooseSubsets"
      :can-save="savedFilters.savable"
      @refresh-selection="takeSelection"
      @save="saveForComparison"
      @dimension="d => showCompare(compareA, compareB, d)"
      @drill="drillFromComparison"
      @retry="loadComparison"
      @close="closeCompare"
    />
    <AnnotationStatisticsPanel
      v-else-if="statisticsView"
      class="q-mt-md"
      :filters="store.filters"
      :statistics="statistics"
      :error="statisticsError"
      :stale="statisticsLoading"
      :tags="tags"
      :documents="store.documents"
      :attributes="attributesStore.attributes"
      :dimension="statisticsDimension"
      :by="statisticsBy"
      :crosstab="crosstab"
      :crosstab-error="crosstabError"
      :crosstab-stale="crosstabLoading"
      @drill="drillFromStatistics"
      @dimension="showDimension"
      @breakdown="showDimension"
      @retry="loadStatistics"
      @retry-crosstab="loadCrosstab"
    />
    <template v-else>

    <div v-if="store.error" class="collection-annotations__state text-negative" role="alert" data-testid="concordance-error">
      {{ store.error }}
      <q-btn flat dense no-caps color="primary" label="Retry" @click="store.load" />
    </div>
    <div
      v-else-if="!store.loading && store.page && !store.rows.length"
      class="collection-annotations__state text-grey-8"
      data-testid="concordance-empty"
    >
      {{ emptyText }}
    </div>
    <div v-else-if="!store.page" class="collection-annotations__state text-grey-7">Loading annotations…</div>

    <ConcordanceTable
      v-if="store.rows.length && !store.error"
      ref="table"
      :rows="store.rows"
      :tags="tags"
      :selected="selection.ids"
      :focused-id="selection.focused?.id ?? null"
      :loading="store.loading"
      :attributes="shownAttributes"
      :pending="assignWaiting"
      :saving="savingIds"
      :unmatched="store.unmatched"
      :changed="changedIds"
      :query="store.filters.text"
      :query-scope="store.filters.textScope"
      :rank-start="ranked ? store.offset + 1 : null"
      :filters="store.filters"
      similar
      :class="{ 'collection-annotations__stale': store.loading }"
      @open="openContext"
      @open-neighbor="openNeighbor"
      @similar="findSimilar"
      @toggle="toggleRow"
      @select-page="selectPage"
      @sort="(sort, descending, sortAttribute) => store.setFilters({ sort, descending, sortAttribute })"
      @filter="field => toolbar?.openFilter(field)"
      @refine="store.setFilters"
      @assign="(row, attribute, change, done) => assignRow(row, attribute, change).then(done)"
      @review="(row, action, done) => reviewRow(row, action).then(done)"
      @step="(direction, done) => stepPage(direction).then(done)"
    />

    <!-- Says what a review decision or a move did (#690), from the sidebar and from the list. -->
    <div class="sr-only" aria-live="polite" data-testid="annotation-announcement">{{ announcement }}</div>

    <div v-if="store.total > PAGE_SIZE && store.rows.length" class="collection-annotations__summary q-mt-sm">
      <q-space />
      <PagerButtons />
    </div>
    </template>

    <!-- On the rail from the start, available once a row is open. -->
    <RightSidebarPanel :id="CONTEXT_PANEL_ID" label="Annotation" icon="format_quote" :order="1" :disabled="!selection.focused" fill v-slot="{ visible }">
      <ChunkContextPanel
        v-if="selection.focused"
        :visible="visible"
        ref="panel"
        :target-chunk-id="chunkContext.target?.chunkId ?? null"
        :document="chunkContext.document"
        :chunks="chunkContext.chunks"
        :has-before="chunkContext.hasBefore"
        :has-after="chunkContext.hasAfter"
        :focus-request="chunkContext.focusRequest"
        :loading="chunkContext.loading"
        :extending="chunkContext.extending"
        :error="chunkContext.error"
        :highlight="highlight"
        target-name="Annotated passage"
        document-heading="In the document"
        scroll-text
        :open-link="selection.focused.documentId ? documentRoute : null"
        link-title
        back-label="Back to annotation"
        @extend="chunkContext.extend"
        @reload="chunkContext.load"
        @focus="chunkContext.focus"
      >
        <template #header>
          <!-- The open annotation (#659): what it is and what can be done with it first, then its
               attributes and origin (scrolled within a capped height), then its document. -->
          <div class="annotation-context" data-testid="annotation-context">
            <CheckFindingNotice
              v-if="!selection.focusedGone"
              :findings="focusedFindings"
              :changed="focusedFindings.some(f => qualityCheck.changed(f))"
              :has-next="!!nextToOpen"
              :attributes="attributesStore.attributes"
              @dismiss="qualityCheck.dismiss"
              @next="nextFinding"
              @back="showCheckPanel"
            />
            <section class="annotation-context__main" aria-label="Annotation">
              <!-- Its tag (choosing another one retags it) and its place in the result (#690). -->
              <div class="annotation-context__head">
                <TagChipMenu
                  :tag="focusedTag"
                  :tags="tags"
                  :disable="review.running || selection.focusedGone || editingBoundary"
                  @pick="tagId => reviewFocused(ReviewAction.retag, tagId)"
                />
                <nav class="annotation-context__nav" aria-label="Annotations in the list" data-testid="annotation-nav">
                  <q-btn
                    flat
                    round
                    dense
                    color="primary"
                    icon="chevron_left"
                    aria-label="Previous annotation"
                    aria-keyshortcuts="Alt+ArrowUp"
                    :disable="!canStep(-1)"
                    data-testid="row-prev"
                    @click="stepAndAnnounce(-1)"
                  >
                    <q-tooltip>Previous (Alt+↑)</q-tooltip>
                  </q-btn>
                  <span v-if="position" class="annotation-context__position text-caption" data-testid="annotation-position">{{ position }}</span>
                  <q-btn
                    flat
                    round
                    dense
                    color="primary"
                    icon="chevron_right"
                    aria-label="Next annotation"
                    aria-keyshortcuts="Alt+ArrowDown"
                    :disable="!canStep(1)"
                    data-testid="row-next"
                    @click="stepAndAnnounce(1)"
                  >
                    <q-tooltip>Next (Alt+↓)</q-tooltip>
                  </q-btn>
                </nav>
              </div>
              <BoundaryEditor
                v-if="editingBoundary && boundary"
                ref="boundaryEditor"
                v-model:unit="boundaryUnit"
                :text="boundaryText"
                :changed="boundaryChanged"
                :saving="savingBoundary"
                :note="boundaryNote"
                @step="stepEdited"
                @use-selection="useSelectedText"
                @save="saveBoundary"
                @cancel="cancelBoundary"
              />
              <!-- The review decision as a choice of state (#690): the current one is pressed and named
                   as the state (Confirmed / Rejected), an unpressed one as the action it takes (Confirm /
                   Reject); a proposal has neither pressed. The buttons share the row equally, so a label
                   change does not move them. After a decision the next row opens. -->
              <div
                v-else-if="!selection.focusedGone"
                class="annotation-context__review"
                role="group"
                :aria-label="`Review this annotation, now ${statusText.toLowerCase()}`"
                data-testid="annotation-review"
              >
                <q-btn
                  :unelevated="isConfirmed"
                  :outline="!isConfirmed"
                  no-caps
                  color="positive"
                  icon="check"
                  :label="isConfirmed ? 'Confirmed' : 'Confirm'"
                  class="annotation-context__decision"
                  :aria-pressed="isConfirmed ? 'true' : 'false'"
                  aria-keyshortcuts="Alt+C"
                  :loading="savingAction === ReviewAction.approve"
                  :disable="decisionDisabled"
                  data-testid="row-approve"
                  @click="decide(ReviewAction.approve)"
                >
                  <q-tooltip>{{ isConfirmed ? 'Confirmed (Alt+C)' : 'Confirm (Alt+C)' }}</q-tooltip>
                </q-btn>
                <q-btn
                  :unelevated="isRejected"
                  :outline="!isRejected"
                  no-caps
                  color="deep-orange-9"
                  icon="block"
                  :label="isRejected ? 'Rejected' : 'Reject'"
                  class="annotation-context__decision"
                  :aria-pressed="isRejected ? 'true' : 'false'"
                  aria-keyshortcuts="Alt+R"
                  :loading="savingAction === ReviewAction.reject"
                  :disable="decisionDisabled"
                  data-testid="row-reject"
                  @click="decide(ReviewAction.reject)"
                >
                  <q-tooltip>
                    {{ isRejected ? 'Rejected (Alt+R)' : 'Reject (Alt+R)' }}: kept as a rejected
                    annotation (negative feedback); to remove it for good, use Delete
                  </q-tooltip>
                </q-btn>
              </div>
              <div
                v-if="focusedConflict && !selection.focusedGone"
                class="annotation-context__conflict text-body2"
                role="alert"
                data-testid="annotation-conflict"
              >
                <div>{{ conflictText }}</div>
                <div class="annotation-context__conflict-actions">
                  <q-btn
                    dense
                    unelevated
                    no-caps
                    color="primary"
                    label="Apply to current version"
                    :disable="review.running || store.loading || savingBoundary"
                    data-testid="conflict-apply"
                    @click="applyToCurrent"
                  />
                  <q-btn dense flat no-caps color="primary" label="Keep" data-testid="conflict-keep" @click="keepCurrent" />
                </div>
              </div>
              <div
                v-if="selection.focusedGone"
                class="annotation-context__gone text-body2 text-grey-8"
                role="status"
                data-testid="annotation-context-gone"
              >
                This annotation is no longer on this page: it was deleted, or an edit took it out of
                these filters or moved it to another page.
              </div>
              <!-- A long text shows its first lines, ending in "…"; the text or the arrow
                   unfolds it (the whole span is also marked in the passage below). -->
              <div
                v-else
                class="annotation-context__quote"
                :class="{ 'annotation-context__quote--foldable': textClamped || textExpanded }"
                @click="toggleTextFromClick"
              >
                <blockquote
                  ref="focusedTextEl"
                  class="annotation-context__text text-body2"
                  :class="{ 'annotation-context__text--expanded': textExpanded }"
                  :style="textStyle"
                  data-testid="annotation-context-text"
                >{{ selection.focused.text ?? 'The annotated text is not available yet.' }}</blockquote>
                <span v-if="textClamped && !textExpanded" class="annotation-context__ellipsis" aria-hidden="true">…</span>
                <q-btn
                  v-if="textClamped || textExpanded"
                  flat
                  round
                  dense
                  size="sm"
                  color="primary"
                  icon="expand_more"
                  class="annotation-context__fold"
                  :class="{ 'annotation-context__fold--open': textExpanded }"
                  :aria-label="textExpanded ? 'Show less text' : 'Show all text'"
                  :aria-expanded="textExpanded"
                  data-testid="annotation-context-text-toggle"
                  @click.stop="textExpanded = !textExpanded"
                />
              </div>
              <!-- Corrections, and annotations like this one. -->
              <div
                v-if="!selection.focusedGone && !editingBoundary"
                class="annotation-context__actions"
                data-testid="annotation-secondary-actions"
              >
                <q-btn
                  ref="editBoundaryButton"
                  dense
                  flat
                  no-caps
                  color="primary"
                  icon="straighten"
                  label="Edit boundaries"
                  :disable="review.running || !canEditBoundary"
                  data-testid="row-edit-boundaries"
                  @click="editBoundary"
                >
                  <q-tooltip>{{ canEditBoundary ? 'Change where this annotation starts or ends' : 'Wait until its passage is loaded' }}</q-tooltip>
                </q-btn>
                <q-btn
                  dense
                  flat
                  no-caps
                  color="primary"
                  icon="join_inner"
                  label="Find similar"
                  :disable="selection.focused.textStatus !== TextStatus.ready"
                  data-testid="row-find-similar"
                  @click="findSimilar(selection.focused)"
                >
                  <q-tooltip>
                    {{ selection.focused.textStatus === TextStatus.ready
                      ? 'List the annotations closest in meaning to this one, within the current filters'
                      : 'Its text and vector are not derived yet' }}
                  </q-tooltip>
                </q-btn>
                <!-- Kept apart from the review decision and less prominent; it asks before deleting. -->
                <q-btn
                  dense
                  flat
                  round
                  color="grey-7"
                  icon="delete_outline"
                  aria-label="Delete…"
                  class="annotation-context__delete"
                  :disable="review.running"
                  data-testid="row-delete"
                  @click="reviewFocused(ReviewAction.delete)"
                >
                  <q-tooltip>Delete: remove the annotation permanently; it cannot be restored. To keep it as negative feedback, use Reject</q-tooltip>
                </q-btn>
              </div>
            </section>
            <div v-if="!selection.focusedGone" class="annotation-context__details" data-testid="annotation-context-details">
              <AnnotationAttributes
                :row="selection.focused"
                :attributes="attributesStore.attributes"
                :loading="attributesStore.loading"
                :error="attributesStore.error"
                :busy="assign.running || assign.pending.has(selection.focused.id)"
                :definitions-route="{ name: 'collectionAttributes', params: { collectionId } }"
                @assign="(attribute, change, done) => selection.focused && assignRow(selection.focused, attribute, change).then(done)"
              />
            </div>
            <section v-if="!selection.focusedGone && selection.focused.provenance" class="annotation-context__origin" aria-label="Origin">
              <div class="annotation-context__title text-caption">Origin</div>
              <ProvenanceSummary
                :provenance="selection.focused.provenance"
                :type="selection.focused.type"
                :people="store.people"
                :me="userStore.getUserId"
              />
            </section>
          </div>
        </template>
      </ChunkContextPanel>
    </RightSidebarPanel>

    <!-- Asking AI (#679, #978): about the open annotation (one conversation per annotation), the
         checked annotations or every filtered annotation. The workspace's only AI panel. -->
    <RightSidebarPanel :id="AI_PANEL_ID" label="AI Chat" icon="forum" :order="2"
      :disabled="!selection.focused && !selection.size && !store.total && !setChat.set('selection') && !setChat.set('filters')"
      :not-default="!selection.focused"
      :busy="discussion.isStreaming.value || setChat.isStreaming.value" fill>
      <AnnotationChatPanel
        v-model:scope="chatScope"
        :open-discussion="discussion"
        :set-chat="setChat"
        :selection-count="selection.size"
        :filtered-count="store.page ? store.total : null"
        :top-k="rankedTopK"
        :stale="setStale"
        :tag-name="focusedTag?.name ?? null"
        :tag-color="focusedTag?.color ?? null"
        :span-text="selection.focused?.text ?? null"
        :edited="discussionEdited"
        :empty-text="discussionEmptyText"
        @cite="openCited"
      />
    </RightSidebarPanel>

    <!-- The quality check (#980): registered while a check exists (started from the batch bar's
         *Check*). Its own panel, not a chat: plan, progress and outcome in one place, then the
         findings; picking one highlights its row and the panel stays. -->
    <RightSidebarPanel v-if="qualityCheck.set.value" :id="CHECK_PANEL_ID" label="Check" icon="fact_check" :order="2.5"
      :busy="qualityCheck.running.value || qualityCheck.planning.value" fill>
      <AnnotationCheckPanel
        :check="qualityCheck"
        :set-stale="checkStale"
        :tags="tags"
        :attributes="attributesStore.attributes"
        :active-key="activeFindingKey"
        @focus="focusFinding"
        @open="openFinding"
        @show-in-list="showFindingsInList"
        @again="repeatCheck"
        @close="closeCheck"
      />
    </RightSidebarPanel>

    <!-- Always registered (#680): the counts of the list beside it; read only while shown. -->
    <RightSidebarPanel :id="STATISTICS_PANEL_ID" label="Statistics" icon="bar_chart" :order="3" v-slot="{ visible }">
      <AnnotationStatisticsSidebar
        :collection-id="collectionId"
        :filters="store.filters"
        :active="visible && !sidebarSettling && !store.fixed"
        :unavailable="store.fixed ? FIXED_NO_STATISTICS : null"
        :refresh="statisticsRefresh"
        :tags="tags"
        :documents="store.documents"
        :attributes="attributesStore.attributes"
        @drill="drillFromSidebar"
        @open="openFromSidebar"
        @open-attribute="openAttributeFromSidebar"
      />
    </RightSidebarPanel>

    <!-- Export (#719, #826): stays in view while a file is being written, also when a row is opened. -->
    <RightSidebarPanel :id="EXPORT_PANEL_ID" label="Export" icon="file_download" :order="4" :busy="exportRun.running.value" v-slot="{ visible }">
      <AnnotationExportPanel
        :active="visible && !sidebarSettling"
        :collection-id="collectionId"
        :filters="store.filters"
        :selected-ids="selection.ids"
        :total="store.total"
        :ranked="ranked"
      />
    </RightSidebarPanel>
  </q-page>
</template>

<script setup lang="ts">
import { plural } from 'src/shared/plural'
import { computed, defineComponent, h, nextTick, onActivated, onBeforeUnmount, onMounted, provide, reactive, ref, watch } from 'vue'
import { QBtn, QBtnToggle, QPage, QSpace, QSpinner, QTooltip, useQuasar } from 'quasar'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import {
  CheckBound, MemberState, ResultKind, RetrievalMode, ReviewAction, SpanType, TextStatus, type AnnotationListRow, type ComparisonPart, type Attribute, type AttributeAssignResult
} from 'src/generated/api'
import { apiErrorMessage, captureSession, errorStatus } from 'src/shared/api'
import { spanWriteWarning } from 'src/shared/writeOutcome'
import { warningNotification } from 'src/shared/notification'
import { useTagSpansRepository } from 'src/features/annotations/useTagSpansRepository'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import ChunkContextPanel from 'src/features/documents/ChunkContextPanel.vue'
import AnnotationChatPanel, { type ChatScope } from 'src/features/annotations/AnnotationChatPanel.vue'
import AnnotationCheckPanel from 'src/features/annotations/AnnotationCheckPanel.vue'
import CheckFindingNotice from 'src/features/annotations/CheckFindingNotice.vue'
import { AUTO_START_BATCHES, useAnnotationCheck, type CheckChoice, type QueuedFinding } from 'src/features/annotations/useAnnotationCheck'
import { useAnnotationSetChat, type AnnotationSet, type SetScope } from 'src/features/annotations/useAnnotationSetChat'
import useSpanDiscussion from 'src/features/annotations/useSpanDiscussion'
import { useSpanConversations } from 'src/features/annotations/spanConversations'
import { useChunkContext } from 'src/features/documents/useChunkContext'
import { useTagsStore } from 'src/features/annotations/tagsStore'
import { MAX_SELECTION, useAnnotationSelectionStore } from 'src/features/annotations/annotationSelectionStore'
import ConcordanceFilterChips from './ConcordanceFilterChips.vue'
import AnnotationStatisticsPanel from '../statistics/AnnotationStatisticsPanel.vue'
import CompareView from '../statistics/CompareView.vue'
import {
  QUERY, SELECTION, defaultOther, firstSubset, isSubsetSpec, partLabel, sameSubsetReason, subsetLabel, statusNote, subsetChoices, subsetFilters, type ComparisonLine, type SubsetContext, type SubsetSpec
} from '../statistics/compare'
import { useAnnotationComparison } from '../statistics/useAnnotationComparison'
import AnnotationStatisticsSidebar from '../statistics/AnnotationStatisticsSidebar.vue'
import { STATUS_LABELS, STATUS_ORDER, attributeFacetName, countedAttributeIds, formatCount, summaryOf } from '../statistics/statistics'
import { useAnnotationStatistics } from '../statistics/useAnnotationStatistics'
import { dimensionLabel, isCrosstabDimension, type CrosstabDimension } from '../statistics/crosstab'
import { useAnnotationCrosstab } from '../statistics/useAnnotationCrosstab'
import type { ConcordanceFilters } from './concordanceStore'
import SimilarSourceBar from './SimilarSourceBar.vue'
import SavedFiltersMenu from './SavedFiltersMenu.vue'
import SavedFilterHeader from './SavedFilterHeader.vue'
import { useSavedFiltersStore } from './savedFiltersStore'
import ConcordanceTable, { type RowDecision } from './ConcordanceTable.vue'
import ConcordanceToolbar from './ConcordanceToolbar.vue'
import SelectionBar from './SelectionBar.vue'
import TagChipMenu from './TagChipMenu.vue'
import ProvenanceSummary from './ProvenanceSummary.vue'
import BoundaryEditor from './BoundaryEditor.vue'
import AnnotationAttributes from './AnnotationAttributes.vue'
import AnnotationExportPanel from './AnnotationExportPanel.vue'
import { ANNOTATION_EXPORT, useAnnotationExport } from './useAnnotationExport'
import { useAttributesStore } from 'src/features/attributes/attributesStore'
import { assignMayHaveChanged, useAttributeAssignStore } from 'src/features/attributes/attributeAssignStore'
import AssignAttributeDialog from 'src/features/attributes/AssignAttributeDialog.vue'
import type { AssignChange } from 'src/features/attributes/assignment'
import {
  rangeBetween, rangeText, sameRange, stepBoundary, type BoundaryHandle, type BoundaryRange, type BoundaryUnit
} from './boundaryEdit'
import { useAnnotationReviewStore, type ReviewReport } from './annotationReviewStore'
import { PAGE_SIZE, baseFilters, defaultFilters, onlyChange, useConcordanceStore, withoutOnly } from './concordanceStore'
import OnlyBar from './OnlyBar.vue'
import { useSavedFilterDialogs } from './useSavedFilterDialogs'
import { proximityLabel, rankedLabel, unsortableLabel } from './filterChips'
import { formatWhen, personName } from './provenance'
import { useUserStore } from 'src/features/auth/userStore'
import type { SelectionEntry } from 'src/features/annotations/annotationSelectionStore'

const CONTEXT_PANEL_ID = 'annotation-context'
const AI_PANEL_ID = 'annotation-ai'
const CHECK_PANEL_ID = 'annotation-check'
const STATISTICS_PANEL_ID = 'annotation-statistics'
const EXPORT_PANEL_ID = 'annotation-export'

const route = useRoute()
const $q = useQuasar()
const store = reactive(useConcordanceStore())
const selection = reactive(useAnnotationSelectionStore())
const review = reactive(useAnnotationReviewStore())
const assign = reactive(useAttributeAssignStore())
const attributesStore = reactive(useAttributesStore())
const savedFilters = useSavedFiltersStore()
/** The tags and attributes of this collection are loaded (the saved filter warns about deleted ones). */
const definitionsReady = ref(false)
const userStore = useUserStore()
const tagsStore = useTagsStore()
const { tags } = storeToRefs(tagsStore)
const rightSidebar = useRightSidebarStore()
const chunkContext = reactive(useChunkContext())
const table = ref<InstanceType<typeof ConcordanceTable> | null>(null)
const toolbar = ref<InstanceType<typeof ConcordanceToolbar> | null>(null)
const panel = ref<InstanceType<typeof ChunkContextPanel> | null>(null)
const spansRepo = useTagSpansRepository()

const collectionId = computed(() => typeof route.params.collectionId === 'string' ? route.params.collectionId : '')

// ── Statistics view (#818): the same query, counted instead of listed (`?view=statistics`, one
// distribution in full with `&dimension=`). ──
const router = useRouter()
/** Never while a fixed selection is open: statistics would count the whole collection (#825). */
const statisticsView = computed(() => route.query.view === 'statistics' && !store.fixed)
// ── Subset comparison (#821): `?view=statistics&compare=<dimension>&a=<subset>&b=<subset>`, a subset
// being `query` (the current filters), `selection` or `saved:<id>`. ──
const comparing = computed(() => statisticsView.value && typeof route.query.compare === 'string')
// The selection as compared: taken when it is chosen as a subset, so checking rows (in the list of a
// part, say) does not change the comparison unseen; `selectionChanged` says when it differs.
const comparedSelection = ref<string[] | null>(null)
function takeSelection () {
  comparedSelection.value = [...selection.ids]
}
// "Current filters" are the user's query: a part listed from the comparison does not change them.
const subsetContext = computed<SubsetContext>(() => ({
  filters: baseFilters(store.filters),
  selectedIds: comparing.value && comparedSelection.value ? comparedSelection.value : [...selection.ids],
  saved: savedFilters.items
}))
// A defaults to the current filters; `a=` (empty) is a cleared A. Both may name the same subset. A
// saved filter named by the link is kept while the saved filters load, and named when it is gone.
const compareA = computed<SubsetSpec | null>(() => {
  const a = route.query.a
  if (a === '') return null
  return isSubsetSpec(a) ? a : QUERY
})
const compareB = computed<SubsetSpec | null>(() => (isSubsetSpec(route.query.b) ? route.query.b : null))
/** The saved filters of this collection are not read yet: a saved subset cannot be told from a deleted one. */
const savedFiltersPending = computed(() => savedFilters.collectionId !== collectionId.value || savedFilters.loading)
const subsetChoiceList = computed(() => {
  const choices = subsetChoices(subsetContext.value)
  const named = [compareA.value, compareB.value].filter((s, i, all): s is SubsetSpec =>
    !!s && all.indexOf(s) === i && !choices.some(c => c.value === s))
  return [...choices, ...named.map(value => (savedFiltersPending.value
    ? { value, label: 'Saved filter (loading…)', disabled: 'The saved filters are loading' }
    : { value, label: 'Deleted saved filter', disabled: 'This saved filter no longer exists' }))]
})
const compareDimension = computed<CrosstabDimension>(() => {
  const d = route.query.compare
  return isCrosstabDimension(d, attributesStore.attributes) ? d : 'tag'
})
const comparedA = computed(() => (comparing.value && compareA.value ? subsetFilters(compareA.value, subsetContext.value) : null))
/** How the selection changed since it was taken for the comparison; null when it did not or is not compared. */
const selectionChanged = computed(() => {
  const then = comparedSelection.value
  if (!comparing.value || !then || (compareA.value !== SELECTION && compareB.value !== SELECTION)) return null
  const now = [...selection.ids]
  if (now.length === then.length && now.every(id => then.includes(id))) return null
  return `The selection changed since it was compared: ${plural(then.length, 'annotation')} then, ${formatCount(now.length)} now.`
})
// Taken on opening; an empty one (nothing to compare) is taken again once there is a selection.
watch([comparing, () => selection.size], ([on]) => {
  if (on && !comparedSelection.value?.length) takeSelection()
}, { immediate: true })
/** A note when A and B count different statuses. */
const comparisonStatusNote = computed(() => (compareA.value && compareB.value
  ? statusNote(compareA.value, compareB.value, subsetContext.value)
  : null))
/** Why A and B have nothing to compare (the same subset or the same filters); null when they differ. */
const sameSubsets = computed(() => (compareA.value && compareB.value
  ? sameSubsetReason(compareA.value, compareB.value, subsetContext.value)
  : null))
const comparedB = computed(() => (comparing.value && compareB.value && !sameSubsets.value
  ? subsetFilters(compareB.value, subsetContext.value)
  : null))
/** A chosen subset that cannot be compared now: the current filters rank, or the selection is empty;
 * or A and B are the same. */
const comparisonUnavailable = computed(() => {
  if (sameSubsets.value) return sameSubsets.value
  if (savedFiltersPending.value && [compareA.value, compareB.value].some(s => s?.startsWith('saved:'))) return 'Loading the saved filters…'
  for (const [name, spec] of [['A', compareA.value], ['B', compareB.value]] as const) {
    const reason = spec && subsetChoiceList.value.find(c => c.value === spec)?.disabled
    if (reason) return `Subset ${name} cannot be compared now: ${reason}.`
  }
  return null
})
const { comparison, loading: comparisonLoading, error: comparisonError, load: loadComparison, ids: comparisonIds } =
  useAnnotationComparison(computed(() => (comparing.value && collectionId.value) || null), comparedA, comparedB, compareDimension)
// Saving the current filters from the comparison: the new saved filter fills the empty subset, so the
// current filters can then be changed and compared with it.
const savedFilterDialogs = useSavedFilterDialogs()
function saveForComparison () {
  savedFilterDialogs.saveAs(id => {
    if (!comparing.value) return
    const spec = `saved:${id}`
    if (!compareB.value) showCompare(compareA.value, spec, compareDimension.value)
    else if (!compareA.value) showCompare(spec, compareB.value, compareDimension.value)
  })
}
/** New subsets: the selection is taken again only when it is newly chosen, so Swap or another subset
 * leaves the compared selection (and its change notice) as it was. */
function chooseSubsets (a: SubsetSpec | null, b: SubsetSpec | null) {
  const before = [compareA.value, compareB.value]
  if ([a, b].includes(SELECTION) && !before.includes(SELECTION)) takeSelection()
  showCompare(a, b, compareDimension.value)
}
/** Opens the comparison: A the first subset that can be compared, B the selection or a saved filter. */
function openCompare () {
  takeSelection()
  const a = firstSubset(subsetContext.value)
  showCompare(a, defaultOther(a, subsetContext.value), statisticsDimension.value ?? compareDimension.value)
}
function showCompare (a: SubsetSpec | null, b: SubsetSpec | null, dimension: CrosstabDimension) {
  void router.push({ query: { view: 'statistics', compare: dimension, a: a ?? '', ...(b ? { b } : {}), ...statisticsPlace() } })
}
/** The distribution the statistics showed (`dimension`, `by`): kept through a comparison to return to it. */
function statisticsPlace (): Record<string, string> {
  const dimension = statisticsDimension.value
  return dimension ? { dimension, ...(statisticsBy.value ? { by: statisticsBy.value } : {}) } : {}
}
/** Back from the comparison to the statistics as they were. */
function closeCompare () {
  void router.push({ query: { view: 'statistics', ...statisticsPlace() } })
}
/** Lists exactly the annotations of one part of the comparison (and value): their ids, then the list
 * restricted to them (the *Only* filter); the selection is left as it is. */
async function drillFromComparison (part: ComparisonPart, line: ComparisonLine | null) {
  try {
    const found = await comparisonIds(part, line ? line.value : undefined)
    const names = { a: subsetLabel(compareA.value!, subsetContext.value), b: subsetLabel(compareB.value!, subsetContext.value) }
    const label = partLabel(part, line, dimensionLabel(compareDimension.value, attributesStore.attributes), names)
    const returnTo = Object.fromEntries(Object.entries(route.query).filter((e): e is [string, string] => typeof e[1] === 'string'))
    void store.setFilters(onlyChange(found.ids, label, store.filters, { returnTo }))
    void router.push({ query: {} })
  } catch (e) {
    $q.notify({ type: 'warning', message: e instanceof Error ? e.message : 'The annotations could not be listed.' })
  }
}
const statisticsDimension = computed<CrosstabDimension | null>(() => {
  const d = route.query.dimension
  return isCrosstabDimension(d, attributesStore.attributes) ? d : null
})
/** The second dimension the shown distribution is broken down by (#820, `&by=`). */
const statisticsBy = computed<CrosstabDimension | null>(() => {
  const by = route.query.by
  return statisticsDimension.value && by !== statisticsDimension.value && isCrosstabDimension(by, attributesStore.attributes) ? by : null
})
// Read only while the view is shown (and again on every return to it).
const { statistics, loading: statisticsLoading, error: statisticsError, load: loadStatistics } = useAnnotationStatistics(
  computed(() => (statisticsView.value && !comparing.value && collectionId.value) || null), computed(() => store.filters),
  computed(() => countedAttributeIds(attributesStore.attributes)))
const statisticsSummary = computed(() => (statistics.value ? summaryOf(statistics.value) : null))
/** The statuses counted, named on the summary line with the denominator. */
const statisticsStatuses = computed(() => STATUS_ORDER.filter(t => store.filters.types.includes(t)).map(t => STATUS_LABELS[t].toLowerCase()).join(', '))
/** Bumped when annotations changed: the sidebar's statistics (#680) read again when shown. */
const statisticsRefresh = ref(0)
/** Annotations changed here (a review, undo, boundary edit or attribute assignment): the menus'
 * counts and, when shown, the statistics are read again. */
function countsChanged () {
  // What became of the open fixed selection's annotations, and their versions, changed too (#825).
  if (store.fixed) void store.loadFixedMembers()
  void store.loadFacets()
  statisticsRefresh.value++
  if (statisticsView.value) void loadStatistics()
  if (statisticsView.value && statisticsBy.value) void loadCrosstab()
  if (comparing.value) void loadComparison()
}
/** Statistics count the whole collection's filter matches, never a fixed selection (#825). */
const FIXED_NO_STATISTICS = 'Statistics count the whole collection, not a fixed selection; close it to see them'
// A fixed selection shows its list, also when Back or a link asks for the statistics view: replace
// the address, so that Back does not lead to the statistics again (#825 review).
watch(() => !!store.fixed && route.query.view === 'statistics', both => {
  if (both) void router.replace({ query: {} })
}, { immediate: true })
// The open fixed selection was deleted meanwhile: say so once (#825 review).
watch(() => store.fixedGone, message => {
  if (!message) return
  $q.notify({ type: 'warning', message })
  store.fixedGone = null
})
function showView (view: 'list' | 'statistics') {
  void router.push({ query: view === 'statistics' ? { view } : {} })
}
function showDimension (dimension: CrosstabDimension | null, by: CrosstabDimension | null = null) {
  void router.push({ query: dimension ? { view: 'statistics', dimension, ...(by ? { by } : {}) } : { view: 'statistics' } })
}
// A distribution broken down by a second dimension (#820): read only while shown.
const { crosstab, loading: crosstabLoading, error: crosstabError, load: loadCrosstab } = useAnnotationCrosstab(
  computed(() => (statisticsView.value && !comparing.value && statisticsBy.value && collectionId.value) || null), computed(() => store.filters),
  statisticsDimension, statisticsBy)
/** On a narrow screen the sidebar covers the page: an action of its statistics (#680) closes it, so
 * its result (the narrowed list, the full view) is seen. Beside the page it stays open. */
function closeCoveringSidebar () {
  if ($q.screen.lt.md) rightSidebar.open = false
}
/** A value of the sidebar's statistics narrows the list beside it; the main view stays. */
function drillFromSidebar (change: Partial<ConcordanceFilters>) {
  void store.setFilters(change)
  closeCoveringSidebar()
}
function openFromSidebar (dimension: CrosstabDimension | null) {
  showDimension(dimension)
  closeCoveringSidebar()
}
/** An attribute's *All N values* opens its distribution in full (#820 gave attributes a detail). */
function openAttributeFromSidebar (attributeId: string) {
  openFromSidebar(attributeFacetName(attributeId))
}
/** Lists exactly the selected annotations (#821), whatever the other filters were; the chip removes it. */
/** Back to the comparison a part was listed from, the filters as they were before it. */
function backToComparison () {
  const to = store.filters.only?.returnTo
  if (!to) return
  void store.setFilters(withoutOnly(store.filters))
  void router.push({ query: to })
}
function showOnlySelected () {
  void store.setFilters(onlyChange([...selection.ids], 'Selected', store.filters, { live: true }))
}
// Show only selected follows the selection: an unchecked row leaves the list, its count stays the bar's.
watch(() => [...selection.ids].join(), () => {
  const only = store.filters.only
  if (!only?.live) return
  const ids = [...selection.ids]
  if (ids.length !== only.ids.length || ids.some((id, i) => id !== only.ids[i])) void store.setOnlyIds(ids)
})
/** Lists exactly a category's annotations: the query narrowed to it, then the list. */
function drillFromStatistics (change: Partial<ConcordanceFilters>) {
  void store.setFilters(change)
  void router.push({ query: {} })
}

const ranked = computed(() => store.filters.mode !== RetrievalMode.lexical)

const rangeLabel = computed(() => {
  if (!store.page) return ''
  const kind = store.fixed ? 'existing' : ranked.value ? 'ranked' : 'matching'
  if (!store.total) return `No ${kind} annotations`
  const first = store.offset + 1
  const last = store.offset + store.rows.length
  return `Rows ${first}–${last} of ${store.total} ${kind} annotations`
})

// ── CSV export (#719) ──
/** The export, held here so a file being written survives the panel being hidden (#545, #826). */
const exportRun = useAnnotationExport()
provide(ANNOTATION_EXPORT, exportRun)
watch(collectionId, () => exportRun.reset())
onBeforeUnmount(() => exportRun.abort())

/** Shows the export panel (opening the sidebar, also the phone overlay). */
function openExport () {
  rightSidebar.open = true
  rightSidebar.miniState = false
  rightSidebar.activate(EXPORT_PANEL_ID)
}
/** A ranked page's description (#664): top k, truncation and vector coverage. */
const rankedText = computed(() => rankedLabel(store.page?.result, store.total))

/** Text and context sorts (#666): how many rows have no current sort key, and where they are. */
const unsortableText = computed(() => unsortableLabel(store.page?.unsortable, store.filters.descending))

/** Proximity (#333): what could not be compared for lack of current positions. */
const proximityText = computed(() => proximityLabel(store.page?.proximity))

/** Rows of the open fixed selection changed since they were selected (#825). */
const changedIds = computed(() => new Set(store.fixed
  ? (store.fixedMembers?.members ?? []).filter(m => m.state === MemberState.changed).map(m => m.id)
  : []))

const emptyText = computed(() => {
  if (store.fixed) return 'None of the annotations of this fixed selection exists any more.'
  if (ranked.value) return 'No annotation matching these filters has a current vector to rank by.'
  return JSON.stringify(store.filters) === JSON.stringify(defaultFilters())
    ? 'This collection has no confirmed or proposed annotations yet.'
    : 'No annotations match these filters.'
})

// Previous/next page; rendered above and below the rows.
const PagerButtons = defineComponent(() => () => h('div', { class: 'row no-wrap q-gutter-x-xs' }, [
  h(QBtn, {
    dense: true,
    outline: true,
    noCaps: true,
    color: 'primary',
    icon: 'chevron_left',
    label: 'Previous',
    disable: store.offset === 0 || store.loading,
    onClick: () => store.goTo(Math.max(0, store.offset - PAGE_SIZE))
  }),
  h(QBtn, {
    dense: true,
    outline: true,
    noCaps: true,
    color: 'primary',
    iconRight: 'chevron_right',
    label: 'Next',
    disable: !store.hasNextPage || store.loading,
    onClick: () => store.goTo(store.nextOffset)
  })
]))

// ── Source context (shared right sidebar) ──
const highlight = computed(() => {
  if (editingBoundary.value && boundary.value) return { ...boundary.value.range, pending: true }
  const row = selection.focusedGone ? null : selection.focused
  return row?.chunkId && row.start != null && row.end != null
    ? { chunkId: row.chunkId, start: row.start, end: row.end }
    : null
})

// The decision is a choice of state (#690): the state in effect is pressed, not disabled.
const isConfirmed = computed(() => selection.focused?.type === SpanType.pos)
const isRejected = computed(() => selection.focused?.type === SpanType.neg)
const decisionDisabled = computed(() => review.running || savingBoundary.value)
const focusedTag = computed(() => tags.value.find(t => t.id === selection.focused?.tagId) ?? null)

// The AI panel's conversation (#679) is about the open annotation only. Opening another one stops a
// running answer; its conversation (what arrived so far) is kept for this page, one per annotation,
// and continues when the annotation is opened again. An annotation no longer on the page
// (`focusedGone`: deleted, or an edit took it out of the filters or to another page) cannot be
// discussed, but its conversation is kept and continues if it comes back (`readFocused`); so is an
// annotation whose source left the collection (`documentAvailable`: the backend refuses it). Leaving
// the page stops the answer and forgets them all.
// A conversation is about one version of its annotation (`revision`: tag and boundaries; a review
// decision is not a new version). Editing them stops a running answer and starts a new conversation,
// with a notice; the earlier one, about the previous version, is dropped. Another account (the
// session ends, or the signed-in user changes) forgets every conversation, and the old session's
// late replies are dropped.
const discussion = useSpanDiscussion()
const conversations = useSpanConversations()
/** The open annotation's conversation replaced one about its previous version (edited). */
const discussionEdited = ref(false)
let discussionSession = captureSession()
const revisionOf = (row: { tagId?: string | null, chunkId?: string | null, start?: number | null, end?: number | null } | null) =>
  row ? [row.tagId, row.chunkId, row.start, row.end].join('|') : ''
/** The open annotation's source can be read: not when its document left the collection (#679 review). */
const sourceAvailable = computed(() => selection.focused?.documentAvailable !== false)
const discussionEmptyText = computed(() => {
  if (selection.focusedGone) return 'This annotation is no longer on this page: it was deleted, or an edit took it out of these filters or moved it to another page. Its conversation comes back if it returns.'
  if (selection.focused && !sourceAvailable.value) return 'The source of this annotation is no longer available in this collection, so AI cannot read it. Its conversation comes back if the source returns.'
  return undefined
})
watch(() => [userStore.getUserId ?? null, collectionId.value, selection.focused?.id ?? null,
  selection.focusedGone || !sourceAvailable.value, revisionOf(selection.focused)] as const,
([user, cid, id, gone, revision], old) => {
  const [oldUser, oldCid, oldId, oldGone, oldRevision] = old ?? [user, null, null, false, '']
  if (user === oldUser && cid === oldCid && id === oldId && gone === oldGone && revision === oldRevision) return
  discussion.cancel() // a running answer is kept as stopped
  if (!discussionSession() || user !== oldUser) {
    // Another account: nothing of the old one's conversations is kept or shown.
    conversations.clear()
    discussionSession = captureSession()
  } else if (oldCid && oldId && !oldGone) {
    // While gone, no conversation was shown: the one kept for it stays as it was.
    conversations.keep(oldCid, oldId, oldRevision, discussion.messages.value)
  }
  const open = cid && id && !gone ? { collectionId: cid, spanId: id } : null
  const kept = open ? conversations.get(open.collectionId, open.spanId, revision) : { messages: [], outdated: false }
  // Kept through further edits of the same annotation until its new conversation starts.
  const sameAnnotation = cid === oldCid && id === oldId && !gone
  discussionEdited.value = kept.outdated || (sameAnnotation && discussionEdited.value && !discussion.messages.value.length)
  discussion.reset(open, kept.messages)
}, { immediate: true })
onBeforeUnmount(() => discussion.cancel())

// Conversations about annotation sets (#978): the checked annotations or every annotation the
// query matches, resolved when the first question is sent and then fixed. A change of the selection
// or the filters offers a new conversation; another collection or account ends both.
const setChat = useAnnotationSetChat(resolveChatSet)
/** The scope the user chose (or whose conversation they started); until then it follows the
 * workspace: the open annotation, else the selection, else the filtered annotations. */
const chosenScope = ref<ChatScope | null>(null)
const chatScope = computed<ChatScope>({
  get: () => chosenScope.value ?? (selection.focused ? 'open' : selection.size ? 'selection' : 'filters'),
  set: (scope) => { chosenScope.value = scope }
})
watch(() => [!!setChat.set('selection'), !!setChat.set('filters')] as const, ([selected, filtered]) => {
  if (!chosenScope.value && (selected || filtered)) chosenScope.value = selected ? 'selection' : 'filters'
})
const rankedTopK = computed(() => {
  const result = store.page?.result
  return result?.kind === ResultKind.topK ? { k: result.k ?? store.total, mode: result.mode ?? 'ranked' } : null
})
const sameMembers = (ids: readonly string[], current: ReadonlySet<string>) =>
  ids.length === current.size && ids.every(id => current.has(id))
const setStale = computed<Record<SetScope, boolean>>(() => {
  const selected = setChat.set('selection')
  const filtered = setChat.set('filters')
  return {
    selection: !!selected && !sameMembers(selected.ids, selection.ids),
    filters: !!filtered && filtered.source !== store.queryKey
  }
})
async function resolveChatSet (scope: SetScope): Promise<AnnotationSet> {
  const cid = collectionId.value
  if (!cid) throw new Error('No collection is open.')
  if (scope === 'selection') {
    // The checked annotations, also those on other pages or hidden by the filters; never widened.
    if (!selection.size) throw new Error('No annotations are selected.')
    return { scope, collectionId: cid, ids: [...selection.ids], result: { kind: ResultKind.complete }, seed: 0, source: '' }
  }
  const resolved = await store.resolveMatches()
  if (!resolved.ids.length) throw new Error('No annotations match the current filters.')
  const result = resolved.result
  return {
    scope,
    collectionId: cid,
    ids: resolved.ids,
    result: result?.kind === ResultKind.topK ? { kind: ResultKind.topK, mode: result.mode, k: result.k ?? null } : { kind: ResultKind.complete },
    seed: 0,
    source: resolved.key
  }
}
watch(() => [userStore.getUserId ?? null, collectionId.value] as const, (now, old) => {
  if (old && (now[0] !== old[0] || now[1] !== old[1])) {
    setChat.clear()
    chosenScope.value = null
  }
})
onBeforeUnmount(() => setChat.cancel())

// The quality check (#980): session-only findings about a fixed set, reviewed with the existing
// controls. Opening a finding shows its annotation (with the finding above its controls); a finding
// whose annotation's versions moved since the check is marked changed. Another collection or account
// forgets it; leaving or reloading the page with unreviewed findings asks first.
const qualityCheck = useAnnotationCheck()
const activeFindingKey = ref<string | null>(null)
const focusedFindings = computed(() => qualityCheck.about(selection.focused?.id))
const checkStale = computed(() => {
  const set = qualityCheck.set.value
  if (!set) return false
  return set.scope === 'selection' ? !sameMembers(set.ids, selection.ids) : set.source !== store.queryKey
})
watch(() => [store.rows, selection.focused] as const, ([rows, focused]) => {
  qualityCheck.observe(focused ? [...rows, focused] : rows)
}, { deep: true })
watch(() => qualityCheck.findings.value.length, () => {
  const focused = selection.focused
  qualityCheck.observe(focused ? [...store.rows, focused] : store.rows)
})
watch(() => [userStore.getUserId ?? null, collectionId.value] as const, (now, old) => {
  if (old && (now[0] !== old[0] || now[1] !== old[1])) {
    qualityCheck.clear()
    activeFindingKey.value = null
  }
})
onBeforeUnmount(() => qualityCheck.cancel())

const selectedRows = computed(() => store.rows.filter(r => selection.ids.has(r.id)))
/** Per tag, the selected annotations listed here that a tag check reviews (rejected ones are not). */
const listedTagCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const r of selectedRows.value) if (r.tagId && r.type !== SpanType.neg) counts.set(r.tagId, (counts.get(r.tagId) ?? 0) + 1)
  return counts
})
/** Shown in the menu only when the whole selection is listed here, so that they are true. */
const checkTagCounts = computed(() => selectedRows.value.length === selection.size ? listedTagCounts.value : null)
/** The tags the batch bar offers to check, the selection's first; without those it surely lacks. */
const checkTags = computed(() => {
  const counts = listedTagCounts.value
  return tags.value.filter(t => !checkTagCounts.value || counts.has(t.id))
    .sort((a, b) => (counts.get(b.id) ?? 0) - (counts.get(a.id) ?? 0))
})
const checkAttributes = computed(() => attributesStore.attributes.filter(a => !a.retired))

/** Checks the selection (the batch bar's *Check with AI*): plans it, and starts at once when it is small;
 * a larger run, or one over the limit, waits in the panel for confirmation or a bounded choice.
 * Unreviewed findings of an earlier check are replaced only when the user agrees. */
async function runCheck (choice: CheckChoice) {
  if (qualityCheck.unreviewed.value && !await confirmReplaceCheck()) return
  activeFindingKey.value = null
  let set: AnnotationSet
  try {
    set = await resolveChatSet('selection')
  } catch (e) {
    $q.notify({ type: 'negative', message: await apiErrorMessage(e, 'The selected annotations could not be resolved.') })
    return
  }
  const planning = qualityCheck.prepare(set, {
    kind: choice.kind,
    tagId: 'tagId' in choice ? choice.tagId : null,
    attributeIds: 'attributeIds' in choice ? choice.attributeIds : [],
    bound: CheckBound.all,
    limit: null
  })
  void showCheckPanel()
  await planning
  const plan = qualityCheck.plan.value
  if (plan?.toCheck && !plan.needsBound && plan.batches <= AUTO_START_BATCHES) void qualityCheck.start()
}
/** Runs a check that did not complete once more; its unreviewed findings go only when the user agrees. */
async function repeatCheck () {
  if (qualityCheck.unreviewed.value && !await confirmReplaceCheck()) return
  activeFindingKey.value = null
  void qualityCheck.start()
}
function confirmDiscardCheck () {
  return new Promise<boolean>(resolve => {
    $q.dialog({
      title: 'Close the quality check',
      message: `The check has ${plural(qualityCheck.unreviewed.value, 'finding')} you have not reviewed; closing forgets them.`,
      cancel: true,
      ok: { label: 'Close', color: 'primary', flat: false }
    }).onOk(() => resolve(true)).onCancel(() => resolve(false)).onDismiss(() => resolve(false))
  })
}
function confirmReplaceCheck () {
  return new Promise<boolean>(resolve => {
    $q.dialog({
      title: 'Replace the quality check',
      message: `The current check has ${plural(qualityCheck.unreviewed.value, 'finding')} you have not reviewed; a new check replaces them.`,
      cancel: true,
      ok: { label: 'Check again', color: 'primary', flat: false }
    }).onOk(() => resolve(true)).onCancel(() => resolve(false)).onDismiss(() => resolve(false))
  })
}
async function closeCheck () {
  if (qualityCheck.unreviewed.value && !await confirmDiscardCheck()) return
  qualityCheck.clear()
  activeFindingKey.value = null
}
/** Shows the Check panel (registered once the check's set exists, so after a tick). */
async function showCheckPanel () {
  await nextTick()
  if (qualityCheck.set.value) rightSidebar.activate(CHECK_PANEL_ID)
}
/** Picks a finding in the Check panel: its annotation becomes the open row (highlighted and scrolled
 * to where the list shows it) and the Check panel stays, so going through findings moves nothing
 * else. On narrow screens the panel covers the list, so the annotation opens instead. */
async function focusFinding (finding: QueuedFinding) {
  if ($q.screen.lt.md) return openFinding(finding)
  activeFindingKey.value = finding.key
  await openById(finding.annotation_id, 'finding', store.rows.find(r => r.id === finding.annotation_id), { stay: true })
}
/** Opens a finding's annotation in *Annotation*, where the finding is shown above the controls. */
async function openFinding (finding: QueuedFinding) {
  activeFindingKey.value = finding.key
  await openById(finding.annotation_id, 'finding', store.rows.find(r => r.id === finding.annotation_id))
  if (selection.focused?.id === finding.annotation_id) rightSidebar.activate(CONTEXT_PANEL_ID)
}
/** The finding *Next* opens from the open annotation (all of whose findings are shown together). */
const nextToOpen = computed(() => {
  const shown = focusedFindings.value
  const from = shown.find(f => f.key === activeFindingKey.value) ?? shown[0]
  return qualityCheck.next(from?.key ?? null, { otherAnnotation: true })
})
function nextFinding () {
  if (nextToOpen.value) void openFinding(nextToOpen.value)
}
/** Lists the findings' annotations in the list, with the other filters kept for going back (#821).
 * On narrow screens the sidebar covering the list closes, so the result is seen. */
function showFindingsInList (ids: string[]) {
  if ($q.screen.lt.md) rightSidebar.open = false
  void store.setFilters(onlyChange(ids, 'Check findings', store.filters))
}
const LEAVE_WITH_FINDINGS = 'The quality check is running or has findings you have not reviewed; they are lost when you leave.'
/** Asks before another page or collection loses the check (a signed-out user has lost it already). */
function confirmLeaveCheck () {
  if (!userStore.getUserId || (!qualityCheck.unreviewed.value && !qualityCheck.running.value)) return true
  return new Promise<boolean>(resolve => {
    $q.dialog({
      title: 'Leave the quality check',
      message: LEAVE_WITH_FINDINGS,
      cancel: true,
      ok: { label: 'Leave', color: 'primary', flat: false }
    }).onOk(() => resolve(true)).onCancel(() => resolve(false)).onDismiss(() => resolve(false))
  })
}
function warnBeforeUnload (event: BeforeUnloadEvent) {
  if (!qualityCheck.unreviewed.value && !qualityCheck.running.value) return
  event.preventDefault()
  event.returnValue = LEAVE_WITH_FINDINGS
}
onMounted(() => window.addEventListener('beforeunload', warnBeforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', warnBeforeUnload))

/** Opens an annotation an answer cites in the Annotation panel (the chat shows a set scope, so
 * `openContext` shows Annotation), as listed on this page or read as it is now when the page or
 * the filters do not list it; the selection, filters, page and conversation stay (#978). */
function openCited (id: string) {
  return openById(id, 'cited', store.rows.find(r => r.id === id))
}

// A long annotated text shows its first lines; the whole span is also marked in the passage.
// Its height is animated between those lines and the whole text (capped, then scrolled).
const TEXT_LINES = 3
const focusedTextEl = ref<HTMLElement | null>(null)
const textExpanded = ref(false)
const textClamped = ref(false)
const textHeights = ref<{ folded: number, full: number } | null>(null)

/** Measures the text's folded and whole heights (again when the panel's width changes). */
function measureText () {
  const el = focusedTextEl.value
  if (!el) { textClamped.value = false; textHeights.value = null; return }
  const style = getComputedStyle(el)
  const line = parseFloat(style.lineHeight) || 20
  const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom)
  const folded = Math.ceil(line * TEXT_LINES + padding)
  textHeights.value = { folded, full: el.scrollHeight }
  textClamped.value = el.scrollHeight > folded + 1
}
const textObserver = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => measureText())
watch(focusedTextEl, (el, old) => {
  if (old) textObserver?.unobserve(old)
  if (el) textObserver?.observe(el)
})
onBeforeUnmount(() => textObserver?.disconnect())
watch(() => [selection.focused?.id, selection.focused?.text, selection.focusedGone] as const, async ([id], old) => {
  if (id !== old?.[0]) textExpanded.value = false
  await nextTick()
  measureText()
}, { immediate: true })
watch(textExpanded, measureText)
const textStyle = computed(() => {
  const h = textHeights.value
  if (!h || !textClamped.value) return undefined
  const full = Math.min(h.full, Math.round(window.innerHeight / 3))
  return { maxHeight: `${textExpanded.value ? full : h.folded}px` }
})

/** A click on a foldable text unfolds or folds it, unless it ended a text selection. */
function toggleTextFromClick () {
  if (!textClamped.value && !textExpanded.value) return
  if (window.getSelection()?.isCollapsed === false) return
  textExpanded.value = !textExpanded.value
}
const statusText = computed(() => ({
  [SpanType.pos]: 'Confirmed',
  [SpanType.auto]: 'Proposal',
  [SpanType.neg]: 'Rejected'
} as Record<string, string>)[selection.focused?.type ?? ''] ?? 'Unknown status')

const documentRoute = computed(() => {
  const row = selection.focused
  const order = chunkContext.chunks.find(c => c.id === row?.chunkId)?.order
  return {
    name: 'documentDetailV1',
    params: { collectionId: collectionId.value, documentId: row?.documentId ?? '' },
    query: {
      from: 'annotations',
      annotation: row?.id,
      chunk: row?.chunkId ?? undefined,
      order: order != null ? String(order) : undefined
    }
  }
})

function showContext (row: AnnotationListRow) {
  if (!row.documentId || !row.chunkId) return null
  // Through the collection: a private document (an uploaded text, #785) is readable only there (#279).
  return chunkContext.open({ documentId: row.documentId, chunkId: row.chunkId, collectionId: collectionId.value || null })
}

/** Opens the row in the sidebar; viewing context never changes the selection. */
async function openContext (row: AnnotationListRow, { stay = false }: { stay?: boolean } = {}) {
  if (row.id !== selection.focused?.id) {
    focusedConflict.value = null
    boundary.value = null
  }
  selection.focus(row)
  const opening = showContext(row)
  await nextTick() // the panel registers when the first row is opened
  // A file being written keeps the Export panel while it is in view, and the AI Chat stays while
  // the user has it in view (#679 review): browsing annotations goes on there. Otherwise (also when
  // the sidebar is a rail or a closed overlay) the row's context is shown, as the review shortcuts
  // need it.
  const inView = (id: string) => rightSidebar.activePanelId === id && rightSidebar.open && !rightSidebar.miniState
  // A set conversation (#978) is not about the opened row: Annotation shows it.
  const keepChat = inView(AI_PANEL_ID) && chatScope.value === 'open'
  // Going through the quality check's findings (#980) keeps its panel.
  if (!stay && !(exportRun.running.value && inView(EXPORT_PANEL_ID)) && !keepChat) rightSidebar.activate(CONTEXT_PANEL_ID)
  await opening
}

/** Opens a neighbor that made a row match the proximity filter (#333), read as it is now; it need
 * not be listed. */
function openNeighbor (id: string) {
  return openById(id, 'neighbor')
}

/** Opens the annotation `id` (`listed`, or read as it is now); says so when it no longer exists. */
async function openById (id: string, what: string, listed?: AnnotationListRow, options: { stay?: boolean } = {}) {
  try {
    const row = listed ?? await store.readRow(id)
    if (row) await openContext(row, options)
    else $q.notify({ type: 'warning', message: 'This annotation no longer exists.' })
  } catch (e) {
    console.error(`Reading the ${what} annotation failed`, e)
    $q.notify({ type: 'negative', message: 'The annotation could not be read.' })
  }
}

/** Lists the annotations most similar to `row` within the current filters (#664); the row stays
 * open. On narrow screens the sidebar covering the list closes, so the result is seen. */
function findSimilar (row: AnnotationListRow) {
  if ($q.screen.lt.md) rightSidebar.open = false
  void store.findSimilar(row)
}

/** Escape closes the sidebar where it covers the list (narrow screens) and gives the keyboard back
 * to the open row. Not while a menu or dialog is open (Escape closes that) or when something
 * else handled the key (e.g. the boundary editor's cancel). */
function closeSidebarOnEscape (event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented || !$q.screen.lt.md) return
  if (!rightSidebar.open || !rightSidebar.hasPanels || !selection.focused) return
  // A field, select or menu takes Escape for itself (closing its list).
  const target = event.target as HTMLElement | null
  if (target?.closest('input, textarea, select, [role="listbox"], [role="menu"], .q-field, .q-menu, .q-dialog')) return
  if (document.querySelector('.q-menu, .q-dialog')) return
  // Closing returns to the open row (watch below).
  rightSidebar.open = false
}
onMounted(() => window.addEventListener('keydown', closeSidebarOnEscape))

/** The panels are registered from the start (Annotation disabled until a row is open), so the shell
 * opens the sidebar on every visit. The list is the page's task, so the sidebar starts as the rail
 * of icons only (where it opens at all: not as the overlay of a narrow screen); choosing a panel or
 * opening a row expands it. */
async function startSidebarClosed () {
  sidebarSettling.value = true
  await nextTick() // after the shell's own open-on-first-panel
  if (!selection.focused && rightSidebar.open) rightSidebar.miniState = true
  sidebarSettling.value = false
}
/** The sidebar is still being reduced to its rail: its panels are not counted as shown (nothing is read). */
const sidebarSettling = ref(false)
onMounted(startSidebarClosed)
onActivated(startSidebarClosed)
onBeforeUnmount(() => window.removeEventListener('keydown', closeSidebarOnEscape))

// On a narrow screen the sidebar covers the list: closing it returns to the open row
// (focused and in view), or to the first row when it left this page (#669 review).
watch(() => rightSidebar.open, (open, was) => {
  if (open || !was || !$q.screen.lt.md || !selection.focused) return
  const id = selection.focused.id
  void nextTick(() => {
    const back = store.rows.some(r => r.id === id) ? id : store.rows[0]?.id
    if (back) table.value?.reveal(back)
  })
})

// ── Selection (#459) ──
const allMatchesSelected = computed(() =>
  store.hiddenSelected !== null && selection.size - store.hiddenSelected >= store.total)

function tooMany () {
  $q.notify({ type: 'warning', message: `The selection can hold at most ${MAX_SELECTION} annotations.` })
}

function toggleRow (id: string, value: boolean) {
  const row = store.rows.find(r => r.id === id)
  if (!selection.toggle(id, row?.editVersion ?? 0, value, row?.attributeVersion ?? 0)) tooMany()
}

function selectPage (value: boolean) {
  if (!store.setPageSelected(value)) tooMany()
}

function clearSelection () {
  selection.clearSelection()
  void store.loadShown()
}

async function selectAllMatches () {
  const problem = await store.selectAllMatches()
  if (problem) $q.notify({ type: 'warning', message: problem })
}

// ── Review (#459) ──
const VERB: Record<ReviewAction, string> = {
  [ReviewAction.approve]: 'Confirm',
  [ReviewAction.reject]: 'Reject',
  [ReviewAction.retag]: 'Change the tag of',
  [ReviewAction.delete]: 'Delete'
}

// ── Moving through the result in the sidebar (#690) ──
/** The open row's index on this page; -1 when it is not listed here. */
const focusedIndex = computed(() =>
  selection.focusedGone ? -1 : store.rows.findIndex(r => r.id === selection.focused?.id))
/** "3 / 50": its place in the result as read (the total changes only when the list is read again). */
const position = computed(() =>
  focusedIndex.value < 0 ? '' : `${store.offset + focusedIndex.value + 1} / ${store.total}`)

function canStep (direction: 1 | -1): boolean {
  const index = focusedIndex.value
  if (index < 0 || store.loading) return false
  if (store.rows[index + direction]) return true
  return direction > 0 ? store.hasNextPage : store.offset > 0
}

/** Opens the next or previous row of the result, reading the adjacent page at the end of this
 * one; the row opened, or null when there is none. Keyboard focus stays where it is. */
async function step (direction: 1 | -1): Promise<AnnotationListRow | null> {
  if (!canStep(direction)) return null
  let row = store.rows[focusedIndex.value + direction] ?? null
  if (!row) {
    await store.goTo(direction > 0 ? store.nextOffset : Math.max(0, store.offset - PAGE_SIZE))
    row = (direction > 0 ? store.rows[0] : store.rows[store.rows.length - 1]) ?? null
    if (!row) return null
  }
  void openContext(row)
  return row
}

/** What the polite live region says after a move or decision (#690). */
const announcement = ref('')
const ANNOUNCED_TEXT = 60

/** Says `prefix`, then the row's place in the result and its text, and whether it is the last one. */
function announce (prefix: string, row: AnnotationListRow | null) {
  const text = (row?.text ?? '').replace(/\s+/g, ' ').trim()
  const clipped = text.length > ANNOUNCED_TEXT ? `${text.slice(0, ANNOUNCED_TEXT - 1)}…` : text
  const index = row ? store.rows.findIndex(r => r.id === row.id) : -1
  const parts = [prefix]
  if (index >= 0) parts.push(`${store.offset + index + 1} / ${store.total}${clipped ? `: ${clipped}` : ''}.`)
  const last = index >= 0 ? !store.rows[index + 1] && !store.hasNextPage : !canStep(1)
  if (last) parts.push('Last annotation.')
  announcement.value = parts.filter(Boolean).join(' ')
}

async function stepAndAnnounce (direction: 1 | -1) {
  announce('', await step(direction))
}

/** Asks before deleting, and before a change to annotations not on this page. */
function confirmed (action: ReviewAction, ids: string[], tagId?: string): Promise<boolean> {
  const offPage = ids.filter(id => !store.rows.some(r => r.id === id)).length
  if (action !== ReviewAction.delete && !offPage) return Promise.resolve(true)
  const tag = tagId ? tags.value.find(t => t.id === tagId)?.name : null
  const lines = [`${VERB[action]} ${plural(ids.length, 'annotation')}${tag ? ` to "${tag}"` : ''}?`]
  if (offPage) lines.push(`${offPage} of them ${offPage === 1 ? 'is' : 'are'} not on this page.`)
  if (action === ReviewAction.delete) {
    lines.push('Deleted annotations cannot be restored. To keep a proposal as negative feedback, reject it instead.')
  }
  return new Promise(resolve => {
    $q.dialog({
      title: action === ReviewAction.delete ? 'Delete annotations' : 'Review annotations',
      message: lines.join(' '),
      cancel: true,
      persistent: true,
      ok: { label: `${VERB[action].split(' ')[0]} ${ids.length}`, color: action === ReviewAction.delete ? 'negative' : 'primary', flat: false }
    }).onOk(() => resolve(true)).onCancel(() => resolve(false)).onDismiss(() => resolve(false))
  })
}

/** Shows the review's effect: the listed rows it touched are read again where they are (#690),
 * at their current state, also those out of the filters now; deleted and missing ones leave the
 * page and the selection. Resolves when the rows have been read. */
function afterReview (report: ReviewReport) {
  const gone = report.action === ReviewAction.delete ? [...report.saved, ...report.missing] : report.missing
  if (gone.length) selection.remove(gone)
  const loading = store.refreshRows([
    ...report.saved, ...report.missing, ...report.failed.map(f => f.id), ...report.conflicts.map(c => c.id)
  ])
  void store.loadShown()
  if (report.action !== ReviewAction.approve) void store.loadDocuments()
  // The counts of the filter menus follow a review that changed (or may have changed) annotations,
  // once per review, whether or not they are on this page (#667).
  if (report.saved.length || report.missing.length || report.failed.length) countsChanged()
  return loading
}

/** Annotations whose review is being saved; their rows show a spinner (#690). */
const savingIds = ref<Set<string>>(new Set())

async function saving<T> (ids: Iterable<string>, write: () => Promise<T>): Promise<T> {
  savingIds.value = new Set(ids)
  try {
    return await write()
  } finally {
    savingIds.value = new Set()
  }
}

async function runReview (action: ReviewAction, items: SelectionEntry[], tagId?: string) {
  const id = collectionId.value
  if (!id || !items.length || !await confirmed(action, items.map(([i]) => i), tagId)) return null
  assign.dismiss()
  const report = await saving(items.map(([i]) => i), () => review.review(id, action, items, tagId ?? null))
  return report ? { report, loaded: afterReview(report) } : null
}

async function reviewSelection (action: ReviewAction, tagId?: string) {
  await runReview(action, [...selection.ids].map(i => [i, selection.versionOf(i)] as const), tagId)
}

/** Selects the annotations someone else changed meanwhile, at their current versions, to
 * look at them and review them again (#460). */
function showChanged () {
  const conflicts = review.report?.conflicts ?? []
  if (!conflicts.length) return
  selection.replace(conflicts.map(c => [c.id, c.version] as const))
  review.dismiss()
  void store.loadShown()
}

async function retryReview () {
  const id = collectionId.value
  if (!id) return
  const report = await saving(review.report?.failed.map(f => f.id) ?? [], () => review.retry(id))
  if (report) void afterReview(report)
}

/** A review or boundary edit of the open annotation refused because someone else changed it
 * meanwhile (#460). */
const focusedConflict = ref<{ id: string, action: ReviewAction | 'boundary', tagId?: string } | null>(null)

const conflictText = computed(() => {
  const row = selection.focused
  const conflict = focusedConflict.value
  if (!row || !conflict || row.id !== conflict.id) return ''
  const p = row.provenance
  const who = personName(p?.lastEditedBy, store.people, userStore.getUserId)
  const when = formatWhen(p?.lastEditedAt)
  const by = who === 'you' ? 'Changed in another window' : `Changed by ${who}`
  const now = `now ${statusText.value.toLowerCase()}, tag "${focusedTag.value?.name ?? 'unknown'}"`
  const away = !store.rows.some(r => r.id === row.id)
    ? ' It is no longer on this page.'
    : store.unmatched.has(row.id) ? ' It no longer matches the filters.' : ''
  const yours = conflict.action === 'boundary' ? 'boundary change' : VERB[conflict.action].toLowerCase()
  return `${by}${when ? ` at ${when}` : ''}: ${now}. Your ${yours} was not saved.${away}`
})

/** The sidebar control whose review is being saved; it shows a spinner (#690). */
const savingAction = ref<ReviewAction | null>(null)

/** Confirms or rejects the open annotation. Choosing the state it has writes nothing and only
 * goes on to the next row (#690). */
async function decide (action: typeof ReviewAction.approve | typeof ReviewAction.reject) {
  const row = selection.focused
  if (!row || selection.focusedGone || decisionDisabled.value || editingBoundary.value) return
  if (row.type === (action === ReviewAction.approve ? SpanType.pos : SpanType.neg)) {
    await advance(action === ReviewAction.approve ? 'Already confirmed.' : 'Already rejected.')
    return
  }
  savingAction.value = action
  try {
    await reviewFocused(action)
  } finally {
    savingAction.value = null
  }
}

/** Reviews the open annotation; approving or rejecting it moves on to the next row, also on
 * the next page. A conflict or failure does not move on. */
async function reviewFocused (action: ReviewAction, tagId?: string) {
  const row = selection.focused
  if (!row) return
  focusedConflict.value = null
  const reviewed = await runReview(action, [[row.id, row.editVersion ?? 0]], tagId)
  if (!reviewed) return
  const { report } = reviewed
  if (report.conflicts.length) {
    // The page is read again (afterReview): the sidebar shows the current annotation and
    // says what happened; the selection's result line has nothing to add.
    focusedConflict.value = { id: row.id, action, tagId }
    review.dismiss()
    await reviewed.loaded
    // A change that took it out of the filters must not hide the conflict: read it as it is now.
    if (selection.focusedGone && focusedConflict.value?.id === row.id && await store.readFocused()) {
      const current = selection.focused
      if (current && current.chunkId !== chunkContext.target?.chunkId) void showContext(current)
    }
    return
  }
  const ok = report.saved.length === 1
  if (!ok) {
    $q.notify({ type: 'warning', message: report.missing.length ? 'This annotation no longer exists.' : 'The change was not saved; see the result above the list.' })
    return
  }
  if ((action !== ReviewAction.approve && action !== ReviewAction.reject) || selection.focused?.id !== row.id) return
  // The next page starts after the rows that left the result: known once they are read again.
  if (!store.rows[focusedIndex.value + 1]) await reviewed.loaded
  if (selection.focused?.id !== row.id) return
  quietDecision()
  await advance(action === ReviewAction.approve ? 'Confirmed.' : 'Rejected.')
}

/**
 * A saved decision of one annotation (sidebar or row, #690) adds no lines above the list, which
 * would move it: the row shows its new state and the live region says it. It is changed back by
 * choosing the other state, so it leaves no Undo either. Batch reviews, failures and conflicts
 * still report there.
 */
function quietDecision () {
  review.dismiss()
  review.noteChange(null)
}

/**
 * After a decision: opens the next row when it is a proposal still to review (#690 review). A
 * next row already confirmed or rejected means the user is going back over decided ones: the
 * sidebar stays, instead of jumping to an annotation already settled. At the end of a page the
 * next page is read and its first row opened (its state is not known before).
 */
async function advance (said: string) {
  const next = store.rows[focusedIndex.value + 1]
  if (next && next.type !== SpanType.auto) {
    announcement.value = `${said} The next annotation is already reviewed; staying here.`
    return
  }
  announce(said, await step(1))
}

/**
 * A decision made in a row of the list (#690 phase B): its buttons or Alt+C / Alt+R on the
 * focused row. It acts on that row only, at the version the row shows, through the same review
 * as the sidebar; the sidebar does not move. Resolves whether the row is now in that state (the
 * state in effect writes nothing). A conflict opens the row in the sidebar with its conflict; a
 * failure shows the result line with Retry.
 */
async function reviewRow (row: AnnotationListRow, action: RowDecision): Promise<boolean> {
  if (review.running || savingBoundary.value || (editingBoundary.value && selection.focused?.id === row.id)) return false
  const reviewAction = action === 'approve' ? ReviewAction.approve : ReviewAction.reject
  const done = action === 'approve' ? 'Confirmed.' : 'Rejected.'
  if (row.type === (action === 'approve' ? SpanType.pos : SpanType.neg)) {
    announce(action === 'approve' ? 'Already confirmed.' : 'Already rejected.', row)
    return true
  }
  if (selection.focused?.id === row.id) focusedConflict.value = null
  const reviewed = await runReview(reviewAction, [[row.id, row.editVersion ?? 0]])
  if (!reviewed) return false
  const { report } = reviewed
  if (report.conflicts.length) {
    review.dismiss()
    await reviewed.loaded
    await openContext(store.rows.find(r => r.id === row.id) ?? row)
    focusedConflict.value = { id: row.id, action: reviewAction }
    return false
  }
  if (report.saved.length !== 1) return false
  quietDecision()
  await reviewed.loaded
  announce(done, store.rows.find(r => r.id === row.id) ?? row)
  return true
}

/** Opens the first row of the next page or the last one of the previous page, from the list's
 * keys at the page's end (#690); the row opened, or null. */
async function stepPage (direction: 1 | -1): Promise<AnnotationListRow | null> {
  if (store.loading || (direction > 0 ? !store.hasNextPage : store.offset <= 0)) {
    if (direction > 0) announcement.value = 'Last annotation.'
    return null
  }
  await store.goTo(direction > 0 ? store.nextOffset : Math.max(0, store.offset - PAGE_SIZE))
  const row = (direction > 0 ? store.rows[0] : store.rows[store.rows.length - 1]) ?? null
  if (row) void openContext(row)
  announce('', row)
  return row
}

/** Repeats the refused review or boundary edit against the version the sidebar shows now. */
async function applyToCurrent () {
  const conflict = focusedConflict.value
  if (!conflict || selection.focused?.id !== conflict.id) return
  if (conflict.action === 'boundary') await saveBoundary()
  else await reviewFocused(conflict.action, conflict.tagId)
}

/** Keeps the annotation as someone else changed it, dropping the refused change. */
function keepCurrent () {
  if (focusedConflict.value?.action === 'boundary') cancelBoundary()
  focusedConflict.value = null
}

// ── Boundary editing (#461) ──
/** The range being edited for the annotation `id`; `range` is not saved yet. */
const boundary = ref<{ id: string, range: BoundaryRange } | null>(null)
const boundaryUnit = ref<BoundaryUnit>('word')
const boundaryNote = ref<string | null>(null)
const savingBoundary = ref(false)
const boundaryEditor = ref<InstanceType<typeof BoundaryEditor> | null>(null)
const editBoundaryButton = ref<InstanceType<typeof QBtn> | null>(null)

/** The range of the open annotation as saved. */
const focusedRange = computed<BoundaryRange | null>(() => {
  const row = selection.focusedGone ? null : selection.focused
  return row?.chunkId && row.start != null && row.end != null
    ? { chunkId: row.chunkId, start: row.start, end: row.end }
    : null
})
const editingBoundary = computed(() => !!boundary.value && boundary.value.id === selection.focused?.id &&
  !selection.focusedGone)
// Its anchor chunk must be loaded, to edit it in the passage shown.
const canEditBoundary = computed(() => {
  const range = focusedRange.value
  return !!range && chunkContext.chunks.some(c => c.id === range.chunkId)
})
const boundaryText = computed(() => boundary.value ? rangeText(chunkContext.chunks, boundary.value.range) : '')
const boundaryChanged = computed(() => !!boundary.value && !!focusedRange.value &&
  !sameRange(boundary.value.range, focusedRange.value))

async function editBoundary () {
  const row = selection.focused
  const range = focusedRange.value
  if (!row || !range || !canEditBoundary.value) return
  boundary.value = { id: row.id, range }
  boundaryNote.value = null
  await nextTick()
  boundaryEditor.value?.$el?.querySelector?.('button')?.focus()
}

async function cancelBoundary () {
  boundary.value = null
  boundaryNote.value = null
  await nextTick()
  editBoundaryButton.value?.$el?.focus?.()
}

function stepEdited (handle: BoundaryHandle, direction: -1 | 1) {
  const b = boundary.value
  if (!b) return
  const next = stepBoundary(chunkContext.chunks, b.range, handle, direction, boundaryUnit.value)
  if (!next) {
    boundaryNote.value = `The ${handle} cannot move further: the start stays before the end, within the text ` +
      'shown (show earlier or later text to go further).'
    return
  }
  b.range = next
  boundaryNote.value = null
}

function useSelectedText () {
  const b = boundary.value
  if (!b) return
  const selected = panel.value?.textSelection() ?? null
  const range = selected ? rangeBetween(chunkContext.chunks, selected[0], selected[1]) : null
  if (!range) {
    boundaryNote.value = selected
      ? 'The selection must be within one continuous part of the document.'
      : 'Select the new text in the passage first.'
    return
  }
  b.range = range
  boundaryNote.value = null
}

/** The page read again after a change of the open annotation; it stays open, also when the
 * change took it out of the filters, and its passage follows it to another chunk. */
async function followFocused () {
  const loading = store.load()
  void store.loadShown()
  await loading
  if (selection.focusedGone) await store.readFocused()
  const current = selection.focusedGone ? null : selection.focused
  if (current?.chunkId && !chunkContext.chunks.some(c => c.id === current.chunkId)) void showContext(current)
}

/**
 * Saves the edited range of the open annotation at the version shown (#460): a start in
 * another chunk moves the annotation there (#436). The edit becomes the change to undo,
 * from the range the annotation had at that version. A conflict keeps the editor open
 * with the current annotation shown, to save against it or keep it.
 */
async function saveBoundary () {
  const row = selection.focused
  const b = boundary.value
  const saved = focusedRange.value
  const id = collectionId.value
  if (!row || !b || !saved || b.id !== row.id || !id || savingBoundary.value || sameRange(b.range, saved)) return
  const inScope = selection.captureScope()
  const inSession = captureSession()
  const applies = () => inScope() && inSession() && selection.focused?.id === row.id
  savingBoundary.value = true
  focusedConflict.value = null
  try {
    const result = await spansRepo.update(row.id, id, {
      start: b.range.start,
      end: b.range.end,
      ...(b.range.chunkId !== saved.chunkId ? { chunkId: b.range.chunkId } : {})
    }, row.editVersion ?? 0)
    const warning = spanWriteWarning(result, 'saved')
    if (warning) warningNotification(warning)
    if (!inScope() || !inSession()) return
    const version = result.editVersion ?? 0
    selection.noteVersions({ [row.id]: version })
    review.noteChange({
      kind: 'boundary',
      items: [{
        id: row.id,
        version,
        values: { start: saved.start, end: saved.end, ...(result.chunkId !== saved.chunkId ? { chunkId: saved.chunkId } : {}) }
      }]
    })
    countsChanged() // the text, and so the words filter's counts, may have changed
    if (boundary.value === b) boundary.value = null
    await followFocused()
    if (applies() && !boundary.value) await cancelBoundary()
  } catch (e) {
    if (!applies()) return
    const status = errorStatus(e)
    if (status === 409) {
      focusedConflict.value = { id: row.id, action: 'boundary' }
      await followFocused()
    } else if (status === 404) {
      boundary.value = null
      $q.notify({ type: 'warning', message: 'This annotation no longer exists.' })
      await followFocused()
    } else {
      $q.notify({ type: 'negative', message: await apiErrorMessage(e, 'The boundaries could not be saved.') })
    }
  } finally {
    savingBoundary.value = false
  }
}

// ── Undo (#461) ──
async function undoLast () {
  const id = collectionId.value
  if (!id) return
  focusedConflict.value = null
  const report = await saving(review.undoable?.items.map(i => i.id) ?? [], () => review.undo(id))
  if (!report) return
  await afterReview(report)
  const current = selection.focusedGone ? null : selection.focused
  if (current?.chunkId && !chunkContext.chunks.some(c => c.id === current.chunkId)) void showContext(current)
}

// ── Attribute assignment (#331) ──
/** The attributes shown in columns of their own, in the collection's order (#537). */
const shownAttributes = computed(() => {
  const ids = new Set(store.shownAttributeIds)
  return attributesStore.attributes.filter(a => ids.has(a.id))
})
const assignReportAttribute = computed(() =>
  attributesStore.attributes.find(a => a.id === assign.report?.attributeId) ?? null)
// While a selection's assignment runs, rows wait too: its later parts expect the versions the
// selection had when it started.
const assignWaiting = computed(() => assign.running ? new Set(store.rows.map(r => r.id)) : assign.pending)
const filtersByAttribute = computed(() =>
  store.filters.attributeValues.length > 0 || store.filters.attributeUnassigned.length > 0)

/** Rows and the open annotation take what the server answered, never their own copy. */
const answered = (attributeId: string) => (result: AttributeAssignResult) => store.applyAssignment(attributeId, result)

/** An assignment that changed something, or may have (a lost write), is the last change,
 * which cannot be undone (yet): the undo line no longer offers the change before it. One that
 * found every annotation already as asked changed nothing and keeps it (#569). */
function noteAssigned (changed: number) {
  if (changed && (review.undoable || review.undoNote)) review.noteChange(null, 'Attribute assignments cannot be undone.')
  // The attribute menu's counts follow an assignment that changed something, once per assignment (#667).
  if (changed) countsChanged()
}

/** Assigns values to one annotation (a row's column or the sidebar), at the attribute version
 * it shows; at most one at a time per annotation. True when it was saved (its picker may close). */
async function assignRow (row: AnnotationListRow, attribute: Attribute, change: AssignChange): Promise<boolean> {
  const id = collectionId.value
  if (!id) return false
  const report = await assign.assignOne(id, attribute.id, change, [row.id, row.attributeVersion ?? 0], answered(attribute.id))
  if (!report) return false
  noteAssigned(assignMayHaveChanged(report))
  if (report.missing.length) selection.remove(report.missing)
  const problem = report.conflicts.length
    ? 'Someone else changed this annotation\'s attributes meanwhile; it now shows them. Your change was not saved.'
    : report.refused[0]?.message ?? report.failed[0]?.message ??
      (report.missing.length ? 'This annotation no longer exists.' : null)
  if (problem) $q.notify({ type: 'warning', message: problem })
  else if (report.unrecorded.length) $q.notify({ type: 'warning', message: 'Saved, but the change history could not be recorded.' })
  // Its values decide whether it still matches attribute filters.
  if (filtersByAttribute.value || report.missing.length) await followFocused()
  return report.saved.includes(row.id)
}

/** Reads the page again after a selection's assignment; missing members leave the selection. */
function afterAssign (report: { missing: string[] }) {
  if (report.missing.length) selection.remove(report.missing)
  if (filtersByAttribute.value || report.missing.length) {
    void store.load()
    void store.loadShown()
  }
}

function assignSelection () {
  const id = collectionId.value
  if (!id || !selection.size) return
  const targets = [...selection.ids].map(i => [i, selection.attributeVersionOf(i)] as const)
  const offPage = targets.filter(([i]) => !store.rows.some(r => r.id === i)).length
  $q.dialog({
    component: AssignAttributeDialog,
    componentProps: {
      attributes: attributesStore.attributes.filter(a => !a.retired),
      tags: tags.value,
      count: targets.length,
      offPage,
      progress: () => assign.progress,
      save: async (attributeId: string, change: AssignChange) => {
        review.dismiss()
        const report = await assign.assign(id, attributeId, change, targets, answered(attributeId))
        if (report) {
          noteAssigned(assignMayHaveChanged(report))
          afterAssign(report)
        }
        return report
      }
    }
  })
}

async function retryAssign () {
  const id = collectionId.value
  const attributeId = assign.report?.attributeId
  if (!id || !attributeId) return
  const report = await assign.retry(id, answered(attributeId))
  if (report) {
    noteAssigned(assignMayHaveChanged(report))
    afterAssign(report)
  }
}

/** Selects the annotations someone else changed meanwhile, at their current attribute
 * versions, to look at them and assign again. */
function showChangedAssign () {
  const conflicts = assign.report?.conflicts ?? []
  if (!conflicts.length) return
  selection.replace(conflicts.map(([i]) => [i, selection.versionOf(i)] as const), Object.fromEntries(conflicts))
  assign.dismiss()
  void store.loadShown()
}

/**
 * Review shortcuts of the sidebar (#690): Alt+C confirms, Alt+R rejects the open annotation,
 * Alt+↓ / Alt+↑ open the next / previous one. Matched by `event.code` (macOS Option+C types
 * "ç"). Tab stays native. Ignored in fields, menus and dialogs, in the list's grid (which has
 * the same keys for its focused row), while a write is saved and while boundaries are edited.
 */
const SHORTCUTS: Record<string, 'approve' | 'reject' | 'next' | 'previous'> = {
  KeyC: 'approve', KeyR: 'reject', ArrowDown: 'next', ArrowUp: 'previous'
}

function onReviewShortcut (event: KeyboardEvent) {
  if (statisticsView.value) return
  if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented) return
  const shortcut = SHORTCUTS[event.code]
  if (!shortcut || !selection.focused || !rightSidebar.open || rightSidebar.activePanelId !== CONTEXT_PANEL_ID) return
  const target = event.target as HTMLElement | null
  if (target?.closest('input, textarea, select, [contenteditable="true"], [role="listbox"], [role="menu"], [role="grid"], .q-field, .q-menu, .q-dialog')) return
  if (document.querySelector('.q-menu, .q-dialog')) return
  event.preventDefault()
  if (event.repeat && (shortcut === 'approve' || shortcut === 'reject')) return
  if (review.running || savingBoundary.value || editingBoundary.value) return
  if (shortcut === 'approve') void decide(ReviewAction.approve)
  else if (shortcut === 'reject') void decide(ReviewAction.reject)
  else void stepAndAnnounce(shortcut === 'next' ? 1 : -1)
}
onMounted(() => window.addEventListener('keydown', onReviewShortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', onReviewShortcut))

// ── Workspace state across navigation ──
// Within the workspace (e.g. the query in the URL) nothing is lost; in another collection the check is.
onBeforeRouteUpdate((to, from) => to.params.collectionId === from.params.collectionId || confirmLeaveCheck())
onBeforeRouteLeave(async () => {
  const scrollY = window.scrollY // before a dialog, which holds the page still
  if (!await confirmLeaveCheck()) return false
  store.scrollY = scrollY
})

// The attribute facets follow the collection's attributes (#667); read again when they arrive.
watch(() => attributesStore.attributes.map(a => a.id).join(','), () => {
  store.facetAttributeIds = attributesStore.attributes.map(a => a.id)
  if (store.collectionId) void store.loadFacets()
})

watch(collectionId, async (id) => {
  if (!id) return
  chunkContext.clear()
  const returning = store.collectionId === id && !!store.page
  definitionsReady.value = false
  void Promise.all([tagsStore.fetchTagsByCollection(id), attributesStore.load(id)]).then(() => {
    if (collectionId.value === id && !tagsStore.error && !attributesStore.error) definitionsReady.value = true
  })
  const loading = store.open(id)
  // After open: another collection starts a new workspace, so no live filter is active then.
  void savedFilters.load(id)
  if (returning) {
    // Back from a document: the same place, then the rows as they are now.
    await nextTick()
    window.scrollTo(0, store.scrollY)
    if (selection.focused) void showContext(selection.focused)
  }
  await loading
  // A boundary edit may have moved the annotation to another chunk.
  const row = selection.focused
  if (returning && row && !selection.focusedGone && row.chunkId && row.chunkId !== chunkContext.target?.chunkId) {
    void showContext(row)
  }
}, { immediate: true })
</script>

<style scoped>
.collection-annotations__view {
  border: 1px solid var(--q-primary);
}

.collection-annotations__view :deep(.q-btn) {
  padding: 0 12px;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

.collection-annotations__summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
  min-height: 36px;
  font-size: 0.85rem;
  color: rgba(0, 0, 0, 0.72);
}

.collection-annotations__unmatched {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.collection-annotations__state {
  padding: 24px 0;
}

.collection-annotations__stale {
  opacity: 0.55;
  transition: opacity 0.2s;
}

.annotation-context {
  margin-bottom: 4px;
}

.annotation-context__main {
  padding-bottom: 6px;
}

.annotation-context__head {
  display: flex;
  align-items: center;
  gap: 4px 8px;
  margin-bottom: 8px;
}

.annotation-context__head > :first-child {
  min-width: 0;
}

.annotation-context__nav {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 2px;
  margin-left: auto;
}

.annotation-context__position {
  min-width: 4.5em;
  text-align: center;
  font-variant-numeric: tabular-nums;
  color: rgba(0, 0, 0, 0.72);
}

.annotation-context__delete {
  margin-left: auto;
}

.annotation-context__quote {
  position: relative;
  margin-top: 6px;
}

.annotation-context__quote--foldable {
  cursor: pointer;
}

.annotation-context__text {
  margin: 0;
  padding: 4px 28px 4px 8px;
  border-left: 3px solid #ffd54f;
  background: #fffbe6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  overflow: hidden;
  transition: max-height 0.2s ease;
}

/* Unfolded, a very long text scrolls (its height is capped in `textStyle`). */
.annotation-context__text--expanded {
  overflow-y: auto;
}

.annotation-context__ellipsis {
  position: absolute;
  right: 28px;
  bottom: 4px;
  padding-left: 24px;
  background: linear-gradient(to right, rgba(255, 251, 230, 0), #fffbe6 18px);
  color: var(--q-primary);
  font-weight: 700;
  line-height: 1.25rem;
}

.annotation-context__fold {
  position: absolute;
  top: 2px;
  right: 2px;
  transition: transform 0.2s ease;
}

.annotation-context__fold--open {
  transform: rotate(180deg);
}

@media (prefers-reduced-motion: reduce) {
  .annotation-context__text,
  .annotation-context__fold {
    transition: none;
  }
}

.annotation-context__gone {
  margin: 6px 0 0;
  padding: 4px 8px;
  border-left: 3px solid #bdbdbd;
}

.annotation-context__review {
  display: flex;
  gap: 6px;
  margin-bottom: 10px;
}

.annotation-context__decision {
  flex: 1 1 0;
  min-width: 0;
  min-height: 40px;
  padding: 0 6px;
}

.annotation-context__decision :deep(.q-btn__content) {
  flex-wrap: nowrap;
  white-space: nowrap;
}

.annotation-context__decision :deep(.q-icon.on-left) {
  margin-right: 6px;
}

.annotation-context__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 4px 0 0 -6px;
}

/* Attributes and origin can be long: capped, so the passage keeps room on short screens. */
.annotation-context__details {
  max-height: 18vh;
  overflow-y: auto;
  padding-top: 6px;
  border-top: 1px solid rgba(0, 0, 0, 0.08);
}

.annotation-context__origin {
  margin-top: 6px;
}

.annotation-context__title {
  font-weight: 600;
  color: rgba(0, 0, 0, 0.7);
  margin-bottom: 2px;
}

.annotation-context__conflict {
  margin: 6px 0;
  padding: 4px 8px;
  border-left: 3px solid var(--q-warning);
  background: rgba(242, 192, 55, 0.12);
}

.annotation-context__conflict-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 6px;
  margin-top: 4px;
}
</style>
