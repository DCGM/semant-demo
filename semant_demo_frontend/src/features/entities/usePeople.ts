import { computed, shallowReactive, watch, type Ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import type { EntityItem } from 'src/generated/api'
import { useApi } from 'src/shared/api'
import { SHARED_QUERY } from 'src/shared/query'
import { nameWithYears } from './entityPresentation'

/** The most ids one request reads (`MAX_FILTER_VALUES` of the backend). */
export const MAX_IDS = 50

/**
 * The identities behind ids, for a filter that a link or a saved search holds by id only (#996):
 * read by id, several at once, and kept while the page lives. A known id whose identity no longer
 * exists differs from one that could not be read.
 */
export function usePeople (ids: Ref<readonly string[]>) {
  const api = useApi().default
  /** What is known of an id: its identity, or null when there is none. */
  const known = shallowReactive(new Map<string, EntityItem | null>())
  const unread = computed(() => [...new Set(ids.value)].filter(id => !known.has(id)).sort())

  const { data, isError, refetch } = useQuery({
    queryKey: computed(() => ['entities', 'named', unread.value] as const),
    queryFn: async ({ queryKey, signal }) => {
      const asked = queryKey[2]
      const batches = Array.from({ length: Math.ceil(asked.length / MAX_IDS) }, (_, i) => asked.slice(i * MAX_IDS, (i + 1) * MAX_IDS))
      const read = await Promise.all(batches.map(ids => api.listEntitiesApiEntitiesGet({ ids, limit: MAX_IDS }, { signal })))
      return { asked, found: read.flatMap(list => list.items) }
    },
    enabled: computed(() => unread.value.length > 0),
    meta: SHARED_QUERY
  })
  watch(data, (answer) => {
    if (!answer) return
    const found = new Map(answer.found.map(entity => [entity.id, entity]))
    for (const id of answer.asked) known.set(id, found.get(id) ?? null)
  }, { immediate: true })

  /** Reads again the names that could not be loaded; without a failure nothing. */
  const retry = () => { if (isError.value && unread.value.length) void refetch() }

  /** Keeps an identity read elsewhere (a chosen candidate), so its name is known at once. */
  const remember = (entity: EntityItem) => { known.set(entity.id, entity) }

  /** "Jan Novák (1801–1875)"; says so when there is no such identity, or its name is not known. */
  function nameOf (id: string): string {
    const entity = known.get(id)
    if (entity) return nameWithYears(entity)
    if (entity === null) return 'Unknown person'
    return isError.value ? 'Name could not be loaded' : 'Loading name…'
  }

  return { remember, retry, nameOf, personOf: (id: string) => known.get(id) ?? null }
}
