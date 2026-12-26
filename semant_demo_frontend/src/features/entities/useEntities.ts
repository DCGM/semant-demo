import { computed, type Ref } from 'vue'
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { useApi } from 'src/shared/api'
import { SHARED_QUERY } from 'src/shared/query'
import { PAGE_SIZE } from './entityLink'

// Reads of the corpus identities (#944, #948). Identities, and the mentions and documents shown
// with them, are the same for everybody, signed in or not, so the answers are shared.

const offsetOf = (page: number) => (page - 1) * PAGE_SIZE

export function useEntitySearch (words: Ref<string>, page: Ref<number>) {
  const api = useApi().default
  return useQuery({
    queryKey: computed(() => ['entities', 'search', words.value, page.value] as const),
    queryFn: ({ queryKey, signal }) => api.listEntitiesApiEntitiesGet(
      { q: queryKey[2], limit: PAGE_SIZE, offset: offsetOf(queryKey[3]) }, { signal }),
    placeholderData: keepPreviousData,
    meta: SHARED_QUERY
  })
}

export function useEntityDetail (entityId: Ref<string>) {
  const api = useApi().default
  return useQuery({
    queryKey: computed(() => ['entities', 'detail', entityId.value] as const),
    queryFn: ({ queryKey, signal }) => api.readEntityApiEntitiesEntityIdGet({ entityId: queryKey[2] }, { signal }),
    meta: SHARED_QUERY
  })
}

// The rows of the page before stay shown while the next one loads. The lists are mounted anew for
// another identity (their key in EntityPage), so never those of another one.

export function useEntityMentions (entityId: Ref<string>, page: Ref<number>) {
  const api = useApi().default
  return useQuery({
    queryKey: computed(() => ['entities', 'mentions', entityId.value, page.value] as const),
    queryFn: ({ queryKey, signal }) => api.entityMentionsApiEntitiesEntityIdMentionsGet(
      { entityId: queryKey[2], limit: PAGE_SIZE, offset: offsetOf(queryKey[3]) }, { signal }),
    placeholderData: keepPreviousData,
    meta: SHARED_QUERY
  })
}

export function useEntityDocuments (entityId: Ref<string>, page: Ref<number>) {
  const api = useApi().default
  return useQuery({
    queryKey: computed(() => ['entities', 'documents', entityId.value, page.value] as const),
    queryFn: ({ queryKey, signal }) => api.entityDocumentsApiEntitiesEntityIdDocumentsGet(
      { entityId: queryKey[2], limit: PAGE_SIZE, offset: offsetOf(queryKey[3]) }, { signal }),
    placeholderData: keepPreviousData,
    meta: SHARED_QUERY
  })
}
