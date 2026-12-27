import type { RouteLocationRaw } from 'vue-router'
import { emptyLocation, locationQuery, normalizeCriteria } from 'src/features/explore/criteria'

// The addresses of the identity pages (#948): the tab and the page of a list are in the URL.

/** Rows per page of an identity's mentions, its documents and the identity search. */
export const PAGE_SIZE = 20
/** The results the server pages through: mentions, documents and browsed identities ... */
export const MAX_ROWS = 10_000
/** ... and the identities found by words. */
export const MAX_FOUND = 1_000

/** The pages that can be opened of `total` rows, of which the server pages through `limit`. */
export function pageCount (total: number, limit = MAX_ROWS): number {
  return Math.max(1, Math.ceil(Math.min(total, limit) / PAGE_SIZE))
}

/** The page of a `?page=` value: a whole number from 1 to the last one the server can read. */
export function pageOf (value: unknown, limit = MAX_ROWS): number {
  const page = Number(value)
  return Number.isInteger(page) && page >= 1 ? Math.min(page, limit / PAGE_SIZE) : 1
}

export type EntityTab = 'mentions' | 'documents'

/** The tab of a `?tab=` value; the mentions unless it names the documents. */
export const entityTab = (value: unknown): EntityTab => value === 'documents' ? 'documents' : 'mentions'

/** Explore filtered by an identity: the documents that mention it, to which a query can be added. */
export function entitySearchLink (entityId: string): RouteLocationRaw {
  const criteria = normalizeCriteria({ chunkFilters: { entities: [entityId] } })
  return { name: 'search', query: locationQuery({ ...emptyLocation(), criteria }) }
}

/** The page of an identity at a tab and its page; the defaults are left out of the URL. */
export function entityLink (entityId: string, tab: EntityTab = 'mentions', page = 1): RouteLocationRaw {
  const query: Record<string, string> = {}
  if (tab !== 'mentions') query.tab = tab
  if (page > 1) query.page = String(page)
  return { name: 'entity', params: { entityId }, query }
}
