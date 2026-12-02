import { onBeforeUnmount, ref, shallowRef, watch, type Ref } from 'vue'
import { RetrievalMode, type AnnotationCrosstab } from 'src/generated/api'
import { captureSession, createContextGuard, errorStatus, isAbortError, useApi } from 'src/shared/api'
import type { ConcordanceFilters } from '../concordance/concordanceStore'
import { crosstabRequest, type CrosstabDimension } from './crosstab'

/**
 * Reads the cross-tabulation (#820) of the workspace query by `rows` and `columns` whenever the
 * collection, the query or the dimensions change (not the sort order); nothing while `collectionId`
 * is null (the view is not shown) or the query is ranked (a top k is not cross-tabulated). A newer
 * query, another collection or a sign-out drops a late answer; a failed read is an error, never zeros.
 */
export function useAnnotationCrosstab (collectionId: Ref<string | null>, filters: Ref<ConcordanceFilters>,
  rows: Ref<CrosstabDimension | null>, columns: Ref<CrosstabDimension | null>) {
  const api = useApi().default
  const requests = createContextGuard()
  let abort: AbortController | null = null

  const crosstab = shallowRef<AnnotationCrosstab | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function load () {
    abort?.abort()
    requests.enter()
    const id = collectionId.value
    const r = rows.value
    const c = columns.value
    loading.value = false
    if (!id || !r || !c || r === c || filters.value.mode !== RetrievalMode.lexical) {
      crosstab.value = null
      error.value = null
      return
    }
    const isCurrent = requests.capture()
    const inSession = captureSession()
    const applies = () => isCurrent() && inSession()
    const controller = new AbortController()
    abort = controller
    loading.value = true
    error.value = null
    try {
      const result = await api.crosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPost({
        collectionId: id, annotationCrosstabRequest: crosstabRequest(filters.value, r, c)
      }, { signal: controller.signal })
      if (applies()) crosstab.value = result
    } catch (e) {
      if (!applies() || isAbortError(e)) return
      crosstab.value = null
      const status = errorStatus(e)
      if (status === 404) error.value = 'This collection or attribute is not available to you.'
      else if (status === 400) {
        error.value = 'The cross-tabulation could not be computed for this query. Narrow it (too many source documents), ' +
          'or clear the value filter of one of the two attributes.'
      } else {
        console.error('Loading the cross-tabulation failed', e)
        error.value = 'Failed to load the cross-tabulation.'
      }
    } finally {
      if (applies()) {
        loading.value = false
        abort = null
      }
    }
  }

  /** The query without its display settings: a sort change does not change the counts. */
  const queryKey = () => {
    const { sort, sortAttribute, descending, ...query } = filters.value
    void sort; void sortAttribute; void descending
    return JSON.stringify([collectionId.value, query, rows.value, columns.value])
  }
  watch(queryKey, () => { void load() }, { immediate: true })

  onBeforeUnmount(() => {
    abort?.abort()
    requests.enter()
  })

  return { crosstab, loading, error, load }
}
