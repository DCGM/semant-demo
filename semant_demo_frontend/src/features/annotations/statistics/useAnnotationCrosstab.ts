import { onBeforeUnmount, ref, shallowRef, watch, type Ref } from 'vue'
import { RetrievalMode, type AnnotationCrosstab } from 'src/generated/api'
import { apiErrorMessage, captureSession, createContextGuard, errorStatus, isAbortError, useApi } from 'src/shared/api'
import type { ConcordanceFilters } from '../concordance/concordanceStore'
import { crosstabRequest, transposed, type CrosstabDimension } from './crosstab'

/**
 * Reads the cross-tabulation (#820) of the workspace query by `rows` and `columns` whenever the
 * collection, the query or the dimensions change (not the sort order); nothing while `collectionId`
 * is null (the view is not shown) or the query is ranked (a top k is not cross-tabulated). A newer
 * query, another collection or a sign-out drops a late answer; a failed read is an error (the server's
 * reason for a refusal), never zeros. Swapping rows and columns transposes the last answer, without a read,
 * only while it is current: leaving the view (a review there changes the counts unseen) or starting a read
 * (a refresh after a review, another query) drops it, so a pending or failed read is never covered by it.
 */
export function useAnnotationCrosstab (collectionId: Ref<string | null>, filters: Ref<ConcordanceFilters>,
  rows: Ref<CrosstabDimension | null>, columns: Ref<CrosstabDimension | null>) {
  const api = useApi().default
  const requests = createContextGuard()
  let abort: AbortController | null = null

  const crosstab = shallowRef<AnnotationCrosstab | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  /** The current answer and its query without the dimensions: swapping them transposes it, no read. */
  let last: { query: string, result: AnnotationCrosstab } | null = null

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
      last = null
      return
    }
    const query = JSON.stringify([id, queryOf()])
    if (last && last.query === query && last.result.rows.facet === c && last.result.columns.facet === r) {
      crosstab.value = transposed(last.result)
      last = { query, result: crosstab.value }
      error.value = null
      return
    }
    last = null // the counts are being read again: an answer of before is not transposed meanwhile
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
      if (applies()) {
        crosstab.value = result
        last = { query, result }
      }
    } catch (e) {
      if (!applies() || isAbortError(e)) return
      crosstab.value = null
      const status = errorStatus(e)
      if (status === 404) error.value = 'This collection or attribute is not available to you.'
      else if (status === 400) {
        // The server says why (too many source documents, two attributes both filtered by their values, ...).
        const message = await apiErrorMessage(e, 'The cross-tabulation could not be computed for this query; narrow it and try again.')
        if (applies()) error.value = message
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
  function queryOf () {
    const { sort, sortAttribute, descending, ...query } = filters.value
    void sort; void sortAttribute; void descending
    return query
  }
  const queryKey = () => JSON.stringify([collectionId.value, queryOf(), rows.value, columns.value])
  watch(queryKey, () => { void load() }, { immediate: true })

  onBeforeUnmount(() => {
    abort?.abort()
    requests.enter()
  })

  return { crosstab, loading, error, load }
}
