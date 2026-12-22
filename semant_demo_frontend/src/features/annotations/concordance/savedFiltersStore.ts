import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { SavedSelectionKind, type SavedSelection } from 'src/generated/api'
import { apiErrorMessage, captureSession, createContextGuard, createScope, useApi } from 'src/shared/api'
import { useAnnotationSelectionStore } from '../annotationSelectionStore'
import { baseFilters, defaultFilters, useConcordanceStore } from './concordanceStore'
import { filtersOf, liveQueryOf, sameQuery } from './savedFilters'

const byName = (a: SavedSelection, b: SavedSelection) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })

/**
 * The saved selections of the open collection's annotation workspace: live filters (#824) and
 * fixed selections (#825). They live on the server, belong to the collection and are shared with
 * its members; the current, unsaved filters and selection stay in the workspace (`concordanceStore`,
 * `annotationSelectionStore`) for this session only. `activeId` is the saved selection the workspace
 * was last opened from or saved as; `modified` says whether a live filter's filters changed since.
 * Opening a live filter evaluates its query again; opening a fixed selection lists exactly its
 * annotations as they are now (`concordanceStore.openFixed`), and changing a filter leaves it.
 *
 * Writes throw an `Error` with the backend's message and change nothing locally when refused.
 * Another collection or a sign-out drops the list and late answers.
 */
export const useSavedFiltersStore = defineStore('savedFilters', () => {
  const api = useApi().default
  const scope = createScope()
  const listRequests = createContextGuard()
  const concordance = useConcordanceStore()
  const selection = useAnnotationSelectionStore()

  const collectionId = ref<string | null>(null)
  const items = shallowRef<SavedSelection[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const activeId = ref<string | null>(null)

  /** A fixed selection is active only while the workspace lists it (a filter change leaves it). */
  const active = computed(() => {
    const item = items.value.find(s => s.id === activeId.value) ?? null
    return item?.kind === SavedSelectionKind.fixed && concordance.fixed !== item.id ? null : item
  })
  /** The user's query: a fixed set of annotations listed on top of it (#821) leaves it as it was. */
  const current = computed(() => liveQueryOf(baseFilters(concordance.filters), concordance.shownAttributeIds))
  /** The workspace no longer shows the active live filter as saved. Find similar is never saved (its
   * source is one annotation), so it always counts as a change. */
  const modified = computed(() => !!active.value?.query &&
    (!!concordance.filters.similarTo || !sameQuery(current.value, active.value.query)))
  /** The current filters can be saved: not while Find similar ranks by a source annotation, nor while
   * a fixed selection (#825) or a fixed set of annotations (#821) is listed: not what a live filter
   * evaluates again. */
  const savable = computed(() => !concordance.filters.similarTo && !concordance.fixed && !concordance.filters.only)
  /** Why the current filters cannot be saved; null when they can. */
  const unsavableReason = computed(() => concordance.fixed
    ? 'Not while a fixed selection is open; close it first'
    : concordance.filters.similarTo
      ? 'Find similar ranks by one annotation and cannot be saved; go back to the previous view first'
      : concordance.filters.only
        ? 'A fixed set of annotations is not a live filter and cannot be saved; remove the "Only" filter to return to your filters first'
        : null)

  function keep (selection: SavedSelection) {
    items.value = [...items.value.filter(s => s.id !== selection.id), selection].sort(byName)
  }

  async function load (id: string) {
    if (scope.enter(id)) {
      collectionId.value = id
      items.value = []
      activeId.value = null
    }
    listRequests.enter()
    const isCurrent = listRequests.capture()
    const inScope = scope.capture()
    const inSession = captureSession()
    const applies = () => isCurrent() && inScope() && inSession()
    loading.value = true
    error.value = null
    try {
      const list = await api.listSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGet({ collectionId: id })
      if (!applies()) return
      items.value = [...list].sort(byName)
      if (activeId.value && !list.some(s => s.id === activeId.value)) {
        // Deleted by someone else: a fixed selection it lists can no longer be read.
        if (concordance.fixed === activeId.value) void close()
        activeId.value = null
      }
    } catch (e) {
      if (applies()) error.value = await apiErrorMessage(e, 'Failed to load the saved filters.')
    } finally {
      if (applies()) loading.value = false
    }
  }

  /** Runs a write for the current collection; its answer is dropped after a switch or sign-out. */
  async function write<T> (run: (id: string) => Promise<T>, failure: string): Promise<T | null> {
    const id = collectionId.value
    if (!id) return null
    const inScope = scope.capture()
    const inSession = captureSession()
    try {
      const result = await run(id)
      return inScope() && inSession() ? result : null
    } catch (e) {
      throw new Error(await apiErrorMessage(e, failure))
    }
  }

  /** Saves the workspace selection as a new fixed selection (#825): its annotations at the versions
   * they were selected at, so a change made before saving still counts as a change since selected.
   * The workspace stays as it is. */
  async function saveSelection (name: string) {
    const members = [...selection.ids].map(id => ({
      id, editVersion: selection.versionOf(id), attributeVersion: selection.attributeVersionOf(id)
    }))
    if (!members.length) return
    const created = await write(collectionId => api.createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost({
      collectionId, postSavedSelection: { name, members }
    }), 'The selection could not be saved.')
    if (created) keep(created)
  }

  /** Saves the current filters as a new live filter, which becomes the active one. */
  async function saveAs (name: string) {
    if (!savable.value) return
    const created = await write(collectionId => api.createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost({
      collectionId, postSavedSelection: { name, query: current.value }
    }), 'The filters could not be saved.')
    if (!created) return
    keep(created)
    activeId.value = created.id
  }

  /** Replaces the live filter's query with the current filters. */
  async function update (id: string) {
    const updated = await write(collectionId => api.updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch({
      collectionId, selectionId: id, patchSavedSelection: { query: current.value }
    }), 'The saved filter could not be updated.')
    if (!updated) return
    keep(updated)
    activeId.value = updated.id
  }

  async function rename (id: string, name: string) {
    const updated = await write(collectionId => api.updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch({
      collectionId, selectionId: id, patchSavedSelection: { name }
    }), 'The saved filter could not be renamed.')
    if (updated) keep(updated)
  }

  async function remove (id: string) {
    const done = await write(collectionId => api.deleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDelete({
      collectionId, selectionId: id
    }).then(() => true), 'The saved filter could not be deleted.')
    if (!done) return
    items.value = items.value.filter(s => s.id !== id)
    if (activeId.value === id) {
      // A deleted fixed selection can no longer be listed: back to the default filters.
      if (concordance.fixed === id) await close()
      activeId.value = null
    }
  }

  /** Shows the saved selection in the workspace: a live filter's query evaluated now with its order
   * and columns, or exactly a fixed selection's annotations as they are now. */
  async function open (item: SavedSelection) {
    if (item.unreadable) return
    activeId.value = item.id
    if (item.kind === SavedSelectionKind.fixed) {
      await concordance.openFixed(item.id)
      return
    }
    if (!item.query) return
    concordance.shownAttributeIds = [...(item.query.shownAttributeIds ?? [])]
    await concordance.setFilters(filtersOf(item.query))
  }

  /** Shows the open saved filter as saved again, dropping the changes made since. */
  async function discard () {
    const selection = active.value
    if (selection) await open(selection)
  }

  /** Closes the open saved selection: the workspace returns to the default filters and columns. */
  async function close () {
    activeId.value = null
    concordance.leaveFixed()
    concordance.shownAttributeIds = []
    await concordance.setFilters(defaultFilters())
  }

  function clear () {
    scope.reset()
    listRequests.enter()
    collectionId.value = null
    items.value = []
    loading.value = false
    error.value = null
    activeId.value = null
  }

  return { collectionId, items, loading, error, activeId, active, modified, savable, unsavableReason, load, saveAs, saveSelection, update, rename, remove, open, discard, close, clear }
})
