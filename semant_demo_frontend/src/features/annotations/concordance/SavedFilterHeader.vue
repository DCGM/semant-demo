<template>
  <!-- Grows and shrinks smoothly (rows 0fr → 1fr), so the page below glides instead of jumping;
       while closing it keeps showing the saved filter that was open. -->
  <div class="saved-filter-header-wrap" :class="{ 'saved-filter-header-wrap--open': !!active }" :inert="!active || undefined" @transitionend.self="onCollapsed">
    <div class="saved-filter-header-clip">
    <div v-if="shown" class="saved-filter-header" role="region" :aria-label="fixed ? 'Open fixed selection' : 'Open saved filter'" data-testid="saved-filter-header">
      <!-- Right-aligned: the status and the buttons that come and go stand left of the name, so
           the name and what follows it stay above the saved filters icon. -->
      <template v-if="fixed">
        <!-- A fixed selection (#825): what became of its annotations, never unsaved changes. -->
        <span v-if="concordance.fixedMembersError" class="saved-filter-header__status text-negative" data-testid="fixed-selection-error">
          {{ concordance.fixedMembersError }}
          <q-btn flat dense no-caps color="primary" class="saved-filter-header__action" label="Retry" @click="concordance.loadFixedMembers()" />
        </span>
        <span v-else-if="members" class="saved-filter-header__status text-grey-8" aria-live="polite" data-testid="fixed-selection-summary">
          {{ summary }}
          <span v-if="members.changed" class="saved-filter-header__changed" data-testid="fixed-selection-changed">· {{ members.changed }} changed since selected</span>
        </span>
        <q-btn
          v-if="members?.deleted"
          flat dense no-caps color="negative" class="saved-filter-header__action" icon="delete_outline"
          :label="`${members.deleted} deleted`" data-testid="fixed-selection-deleted"
        >
          <q-menu anchor="bottom right" self="top right">
            <q-list dense class="saved-filter-header__deleted" data-testid="fixed-selection-deleted-list">
              <q-item-label header>Deleted since they were selected: they stay in the selection, but nothing of them can be shown</q-item-label>
              <q-item v-for="m in deletedMembers" :key="m.id" data-testid="fixed-selection-deleted-item">
                <q-item-section side><q-icon name="block" size="xs" color="negative" /></q-item-section>
                <q-item-section><q-item-label class="saved-filter-header__id">Annotation {{ m.id }}</q-item-label></q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </q-btn>
      </template>
      <template v-else>
      <span
        class="saved-filter-header__status"
        :class="saved.modified ? 'saved-filter-header__status--changed' : 'text-grey-7'"
        aria-live="polite"
        data-testid="saved-filter-status"
      >
        <template v-if="saved.modified"><span class="saved-filter-header__dot" aria-hidden="true" />Unsaved changes</template>
        <template v-else><q-icon name="check" size="xs" />Filters saved</template>
      </span>
      <span v-if="saved.modified" class="saved-filter-header__actions">
        <q-btn
          flat dense no-caps color="primary" class="saved-filter-header__action" label="Save"
          :disable="!shown.canEdit || !saved.savable || busy" data-testid="saved-filter-save"
          @click="save"
        >
          <q-tooltip v-if="!saved.savable">Find similar ranks by one annotation and cannot be saved; go back to the previous view first</q-tooltip>
          <q-tooltip v-else-if="!shown.canEdit">Only its creator and the collection owner can save it; save it as a new one instead</q-tooltip>
          <q-tooltip v-else>Save the current filters, order and columns into “{{ shown.name }}” for everyone</q-tooltip>
        </q-btn>
        <q-btn flat dense no-caps color="primary" class="saved-filter-header__action" label="Discard" :disable="busy" data-testid="saved-filter-discard" @click="saved.discard()">
          <q-tooltip>Go back to the filters as saved</q-tooltip>
        </q-btn>
      </span>
      </template>
      <span class="saved-filter-header__separator" aria-hidden="true" />
      <q-icon :name="fixed ? 'push_pin' : 'filter_alt'" color="primary" size="xs" />
      <span class="saved-filter-header__name text-weight-medium" data-testid="saved-filter-name">{{ shown.name }}</span>
      <span class="saved-filter-header__kind" :class="{ 'saved-filter-header__kind--fixed': fixed }" data-testid="saved-filter-kind">
        {{ fixed ? 'Fixed' : 'Live' }}
        <q-tooltip max-width="22rem">
          <template v-if="fixed">
            A fixed selection lists exactly the annotations that were saved, as they are now, and marks those changed
            or deleted since they were selected. It is not a snapshot of their values: only an exported file keeps the
            values as they were. Filters and statistics do not apply to it; changing a filter leaves it for the whole
            collection.
          </template>
          <template v-else>A live filter lists the annotations that match its filters now, also those added since it was saved.</template>
        </q-tooltip>
      </span>
      <q-icon v-if="warning" name="warning" color="warning" size="xs" data-testid="saved-filter-warning">
        <q-tooltip max-width="20rem">{{ warning }}</q-tooltip>
      </q-icon>
      <span class="saved-filter-header__actions">
        <q-btn v-if="!fixed" flat dense no-caps color="primary" class="saved-filter-header__action" label="Save as new…" :disable="!saved.savable" data-testid="saved-filter-save-as" @click="dialogs.saveAs()" />
        <q-btn flat round dense size="sm" icon="close" :aria-label="fixed ? 'Close fixed selection' : 'Close saved filter'" data-testid="saved-filter-close" @click="saved.close()">
          <q-tooltip>Close it and go back to the default filters</q-tooltip>
        </q-btn>
      </span>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { QBtn, QIcon, QItem, QItemLabel, QItemSection, QList, QMenu, QTooltip } from 'quasar'
import { MemberState, SavedSelectionKind, type Attribute, type Tag } from 'src/generated/api'
import { plural } from 'src/shared/plural'
import { useConcordanceStore } from './concordanceStore'
import { missingReferences, missingText } from './savedFilters'
import { useSavedFilterDialogs } from './useSavedFilterDialogs'
import { useSavedFiltersStore } from './savedFiltersStore'

/** The open saved filter (#824), above the toolbar: its name, whether the filters changed since it
 * was saved, and saving, discarding, saving as new and closing. For an open fixed selection (#825):
 * how many of its annotations exist, changed or were deleted since, and closing. Shown only while
 * one is open. */
const props = defineProps<{
  tags: Tag[]
  attributes: Attribute[]
  /** The collection's tags and attributes are loaded: before that every reference looks deleted. */
  definitionsReady: boolean
}>()

const saved = reactive(useSavedFiltersStore())
const concordance = reactive(useConcordanceStore())
const dialogs = useSavedFilterDialogs()
const busy = ref(false)

const active = computed(() => saved.active)
/** The open saved filter, or while the header closes the one that was open. */
const lastActive = ref(saved.active)
watch(active, value => { if (value) lastActive.value = value })
const shown = computed(() => active.value ?? lastActive.value)
const fixed = computed(() => shown.value?.kind === SavedSelectionKind.fixed)
const members = computed(() => fixed.value && active.value ? concordance.fixedMembers : null)
const deletedMembers = computed(() => members.value?.members.filter(m => m.state === MemberState.deleted) ?? [])
const summary = computed(() => {
  const m = members.value
  if (!m) return ''
  const total = m.members.length
  const existing = total - m.deleted
  return existing === total ? plural(total, 'annotation') : `${existing} of ${plural(total, 'annotation')}`
})
/** Once closed, the header's content leaves the page. */
function onCollapsed () {
  if (!active.value) lastActive.value = null
}
const warning = computed(() => {
  const query = active.value?.query
  if (!query || !props.definitionsReady) return null
  return missingText(missingReferences(query, props.tags, props.attributes))
})

async function save () {
  const item = active.value
  if (!item) return
  busy.value = true
  await dialogs.run(() => saved.update(item.id), `Saved “${item.name}”.`)
  busy.value = false
}
</script>

<style scoped>
.saved-filter-header-wrap {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.saved-filter-header-wrap--open { grid-template-rows: 1fr; }
.saved-filter-header-clip { overflow: hidden; min-height: 0; }
@media (prefers-reduced-motion: reduce) {
  /* A transition too short to see, so that transitionend still removes the closed content. */
  .saved-filter-header-wrap { transition-duration: 1ms; }
}
.saved-filter-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  /* Right-aligned, above the saved filters icon it belongs to. */
  justify-content: flex-end;
  gap: 2px 8px;
  min-height: 28px;
  margin-bottom: 4px;
}
.saved-filter-header__name { overflow-wrap: anywhere; }
.saved-filter-header__status {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 0.85rem;
}
.saved-filter-header__status--changed { color: #e65100; font-weight: 500; }
.saved-filter-header__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #f57c00;
}
.saved-filter-header__changed { color: #e65100; font-weight: 500; }
.saved-filter-header__kind {
  padding: 0 6px;
  border-radius: 8px;
  border: 1px solid rgba(25, 118, 210, 0.5);
  color: var(--q-primary);
  font-size: 0.72rem;
  font-weight: 500;
  line-height: 1.5;
  cursor: help;
}
.saved-filter-header__kind--fixed { background: var(--q-primary); color: #fff; border-color: var(--q-primary); }
.saved-filter-header__deleted { max-width: 420px; }
.saved-filter-header__id { font-family: monospace; font-size: 0.8rem; overflow-wrap: anywhere; }
.saved-filter-header__actions { display: inline-flex; align-items: center; gap: 2px; }
.saved-filter-header__separator { align-self: stretch; margin: 4px 2px; border-left: 1px solid rgba(0, 0, 0, 0.15); }
/* Readable labels without the button's vertical padding: the line stays low. */
.saved-filter-header__action {
  min-height: 26px;
  padding: 0 6px;
  font-size: 0.9rem;
}
.saved-filter-header__action :deep(.q-btn__content) { line-height: 1.2; }
</style>
