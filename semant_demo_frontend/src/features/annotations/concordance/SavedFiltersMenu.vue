<template>
  <q-btn
    outline
    dense
    color="primary"
    :icon="saved.active ? 'bookmark' : 'bookmark_border'"
    class="saved-filters"
    aria-label="Saved filters"
    data-testid="saved-filters-menu"
  >
    <q-tooltip v-if="!menuOpen">{{ tooltip }}</q-tooltip>
    <q-menu anchor="bottom right" self="top right" @before-show="onShow" @hide="menuOpen = false">
      <q-list class="saved-filters__list q-py-xs">
        <q-item-label header class="row items-center no-wrap">
          <span>Saved filters and selections of this collection</span>
          <q-icon name="info_outline" size="xs" class="q-ml-xs">
            <q-tooltip max-width="22rem">
              A live filter keeps the filters, order and attribute columns: opening it lists the annotations that
              match now. A fixed selection keeps which annotations were selected: opening it lists exactly those,
              as they are now (it is not a copy of their values), and marks those changed or deleted since.
              Everyone with access to the collection can open them; the creator and the collection owner can
              change them.
            </q-tooltip>
          </q-icon>
        </q-item-label>
        <q-item v-if="saved.error" data-testid="saved-filters-error">
          <q-item-section class="text-negative">{{ saved.error }}</q-item-section>
        </q-item>
        <q-item v-else-if="!saved.items.length && saved.loading" data-testid="saved-filters-loading">
          <q-item-section class="text-grey-7">Loading…</q-item-section>
        </q-item>
        <q-item v-else-if="!saved.items.length" data-testid="saved-filters-empty">
          <q-item-section class="text-grey-7">No saved filters or selections yet.</q-item-section>
        </q-item>
        <q-item
          v-for="item in saved.items"
          :key="item.id"
          v-close-popup
          :clickable="!item.unreadable"
          :active="item.id === saved.active?.id"
          :class="{ 'saved-filters__item--unreadable': item.unreadable }"
          data-testid="saved-filters-item"
          @click="toggle(item)"
        >
          <q-item-section side class="saved-filters__check">
            <q-icon v-if="item.id === saved.active?.id" name="check" color="primary" size="xs" />
          </q-item-section>
          <q-item-section>
            <q-item-label class="saved-filters__name">
              <q-icon :name="kindIcon(item)" size="xs" class="saved-filters__kind" />{{ item.name }}
            </q-item-label>
            <q-item-label caption data-testid="saved-filters-caption">
              {{ item.unreadable ? 'Cannot be opened by this version' : `${kindLabel(item)} · by ${creator(item)}` }}
            </q-item-label>
          </q-item-section>
          <q-item-section v-if="item.canEdit" side>
            <div class="row no-wrap q-gutter-x-xs">
              <q-btn flat round dense icon="edit" color="grey-8" :aria-label="`Rename ${item.name}`" data-testid="saved-filters-rename" @click.stop="dialogs.rename(item)" />
              <q-btn flat round dense icon="delete" color="grey-8" :aria-label="`Delete ${item.name}`" data-testid="saved-filters-delete" @click.stop="dialogs.remove(item)" />
            </div>
          </q-item-section>
        </q-item>
        <q-separator />
        <q-item v-close-popup clickable :disable="!saved.savable" data-testid="saved-filters-save" @click="dialogs.saveAs()">
          <q-item-section side class="saved-filters__check"><q-icon name="bookmark_add" color="primary" size="sm" /></q-item-section>
          <q-item-section class="text-primary">
            Save current filters…
            <q-item-label v-if="concordance.fixed" caption>Not while a fixed selection is open; close it first</q-item-label>
            <q-item-label v-else-if="!saved.savable" caption>Find similar ranks by one annotation and cannot be saved; go back to the previous view first</q-item-label>
            <q-item-label v-else caption>A live filter: lists what matches when opened</q-item-label>
          </q-item-section>
        </q-item>
        <q-item v-close-popup clickable :disable="!selection.size" data-testid="saved-filters-save-selection" @click="dialogs.saveSelection()">
          <q-item-section side class="saved-filters__check"><q-icon name="push_pin" color="primary" size="sm" /></q-item-section>
          <q-item-section class="text-primary">
            {{ selection.size ? `Save ${plural(selection.size, 'selected annotation')} as fixed…` : 'Save selected annotations as fixed…' }}
            <q-item-label caption>{{ selection.size ? 'A fixed selection: lists exactly these annotations when opened' : 'Select annotations first' }}</q-item-label>
          </q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ClosePopup, QBtn, QIcon, QItem, QItemLabel, QItemSection, QList, QMenu, QSeparator, QTooltip } from 'quasar'
import { SavedSelectionKind, type CollectionPerson, type SavedSelection } from 'src/generated/api'
import { plural } from 'src/shared/plural'
import { useAnnotationSelectionStore } from '../annotationSelectionStore'
import { defaultFilters, useConcordanceStore } from './concordanceStore'
import { liveQueryOf, sameQuery } from './savedFilters'
import { useSavedFilterDialogs } from './useSavedFilterDialogs'
import { useSavedFiltersStore } from './savedFiltersStore'
import { personName } from './provenance'

/** The saved filters and fixed selections of the workspace (#824, #825): an icon next to More
 * filters whose menu opens one (the open one clicked again closes it), saves the current filters
 * as a live filter or the selected annotations as a fixed selection, and renames or deletes saved
 * ones. The open one is shown above the toolbar (`SavedFilterHeader`). */
const props = defineProps<{
  collectionId: string
  people: CollectionPerson[]
  /** The signed-in user, named "you". */
  me: string | null
}>()

const vClosePopup = ClosePopup
const saved = reactive(useSavedFiltersStore())
const concordance = useConcordanceStore()
const selection = reactive(useAnnotationSelectionStore())
const dialogs = useSavedFilterDialogs()
const menuOpen = ref(false)

const DEFAULT_QUERY = liveQueryOf(defaultFilters(), [])
const tooltip = computed(() => {
  if (saved.active) return 'Saved filters'
  const unsaved = !sameQuery(liveQueryOf(concordance.filters, concordance.shownAttributeIds), DEFAULT_QUERY)
  return unsaved ? 'Saved filters · the current filters are not saved: they last for this session only' : 'Saved filters'
})

function onShow () {
  menuOpen.value = true
  void saved.load(props.collectionId)
}

const isFixed = (item: SavedSelection) => item.kind === SavedSelectionKind.fixed
const kindIcon = (item: SavedSelection) => isFixed(item) ? 'push_pin' : 'filter_alt'
const kindLabel = (item: SavedSelection) => isFixed(item) ? `Fixed · ${plural(item.memberCount ?? 0, 'annotation')}` : 'Live filter'

function creator (item: SavedSelection) {
  return personName(item.createdBy, props.people, props.me)
}

/** Opens the saved filter, or closes it when it is the open one. */
async function toggle (item: SavedSelection) {
  if (item.unreadable || concordance.collectionId !== props.collectionId) return
  if (item.id === saved.active?.id) await saved.close()
  else await saved.open(item)
}
</script>

<style scoped>
.saved-filters { min-height: 40px; }
/* The divider between More filters and this icon in their group. */
.saved-filters { border-left: 1px solid rgba(25, 118, 210, 0.35); }
.saved-filters__list { min-width: 340px; max-width: 440px; }
.saved-filters__check { min-width: 28px; padding-right: 8px; }
.saved-filters__name { overflow-wrap: anywhere; }
.saved-filters__kind { margin-right: 4px; vertical-align: -2px; color: rgba(0, 0, 0, 0.55); }
.saved-filters__item--unreadable .saved-filters__name { opacity: 0.6; }
</style>
