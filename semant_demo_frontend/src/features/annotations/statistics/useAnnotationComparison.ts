import { onBeforeUnmount, ref, shallowRef, watch, type Ref } from 'vue'
import type { AnnotationComparison, AnnotationFilters, AnnotationIds, ComparisonPart } from 'src/generated/api'
import { apiErrorMessage, captureSession, createContextGuard, errorStatus, isAbortError, useApi } from 'src/shared/api'

async function failure (e: unknown, what: string): Promise<string> {
  const status = errorStatus(e)
  if (status === 404) return 'This collection or attribute is not available to you.'
  // The server says why: a ranked subset, too many source documents or annotations, ...
  if (status === 400) return await apiErrorMessage(e, `The ${what} could not be computed; narrow the subsets and try again.`)
  console.error(`Loading the ${what} failed`, e)
  return `Failed to load the ${what}.`
}

/**
 * Reads the comparison (#821) of subsets `a` and `b` by `facet` whenever the collection, a subset or the
 * dimension changes; nothing while `collectionId` is null (the view is not shown) or a subset is missing.
 * A newer request, another collection or a sign-out drops a late answer; a failed read is an error (the
 * server's reason for a refusal), never zeros. `ids` resolves the annotations of one part (and value).
 */
export function useAnnotationComparison (collectionId: Ref<string | null>, a: Ref<AnnotationFilters | null>,
  b: Ref<AnnotationFilters | null>, facet: Ref<string>) {
  const api = useApi().default
  const requests = createContextGuard()
  let abort: AbortController | null = null

  const comparison = shallowRef<AnnotationComparison | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function load () {
    abort?.abort()
    requests.enter()
    const id = collectionId.value
    const first = a.value
    const second = b.value
    loading.value = false
    if (!id || !first || !second) {
      comparison.value = null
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
      const result = await api.compareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePost({
        collectionId: id, annotationComparisonRequest: { a: first, b: second, facets: [facet.value] }
      }, { signal: controller.signal })
      if (applies()) comparison.value = result
    } catch (e) {
      if (!applies() || isAbortError(e)) return
      comparison.value = null
      const message = await failure(e, 'comparison')
      if (applies()) error.value = message
    } finally {
      if (applies()) {
        loading.value = false
        abort = null
      }
    }
  }

  /** The ids of one part (and value: `null` its Missing line) of the comparison shown; throws an `Error`
   * with a message to show (e.g. more than 5,000 annotations). */
  async function ids (part: ComparisonPart, value?: string | null): Promise<AnnotationIds> {
    const id = collectionId.value
    if (!id || !a.value || !b.value) throw new Error('Choose two subsets first.')
    try {
      return await api.comparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPost({
        collectionId: id,
        annotationComparisonIdsRequest: {
          a: a.value, b: b.value, part, ...(value !== undefined ? { facet: facet.value, value } : {})
        }
      })
    } catch (e) {
      throw new Error(await failure(e, 'list of annotations'))
    }
  }

  const key = () => JSON.stringify([collectionId.value, a.value, b.value, facet.value])
  watch(key, () => { void load() }, { immediate: true })

  onBeforeUnmount(() => {
    abort?.abort()
    requests.enter()
  })

  return { comparison, loading, error, load, ids }
}
