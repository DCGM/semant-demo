import type { RouteLocationRaw } from 'vue-router'
import { keptLocation } from 'src/router/keptPages'
import { entityLink, entityTab, pageOf, type EntityTab } from 'src/features/entities/entityLink'

// Links to the public document view (#545, `/documents/:documentId`) and back to the page a
// reader came from. The page that opens a document (Search, Chat) keeps its state while the
// document is open (MainLayout keeps it alive), so going back finds the results and the
// conversation as they were; the link to Search carries the search's URL (`keptLocation`,
// #605). After a reload of the document the link still leads there, to an empty page.

/** An identity's page (#948) is not kept: the link carries the identity, tab and page it was opened from. */
export type ReturnSource = 'search' | 'chat' | 'entity'

export interface DocumentTarget {
  /** A passage: the chunk, and optionally a range in it (UTF-16 offsets). */
  chunkId?: string | null
  start?: number | null
  end?: number | null
  /** A page (manifest page id); used when no chunk is given. */
  pageId?: string | null
  from?: ReturnSource | null
  /** With `from: 'entity'`: the identity, and the tab and page of its list. */
  entity?: { id: string, tab: EntityTab, page: number } | null
  /** The collection the document was found through (#279): a restricted or unknown document is
   * readable only through it, so the link keeps it (`?collection=`). */
  collectionId?: string | null
}

/** The public document view at a target. */
export function documentLink (documentId: string, target: DocumentTarget = {}): RouteLocationRaw {
  const query: Record<string, string> = {}
  if (target.chunkId) {
    query.chunk = target.chunkId
    if (target.start != null) query.start = String(target.start)
    if (target.end != null) query.end = String(target.end)
  } else if (target.pageId) {
    query.page = target.pageId
  }
  if (target.from) query.from = target.from
  if (target.from === 'entity' && target.entity) {
    query.entity = target.entity.id
    if (target.entity.tab !== 'mentions') query.entity_tab = target.entity.tab
    if (target.entity.page > 1) query.entity_page = String(target.entity.page)
  }
  if (target.collectionId) query.collection = target.collectionId
  return { name: 'document', params: { documentId }, query }
}

export interface ReturnLink {
  to: RouteLocationRaw
  label: string
  ariaLabel: string
}

/** Where the document view's back link leads, from its query (`?from=`); null without one. */
export function returnLink (query: Record<string, unknown>): ReturnLink | null {
  const { from, entity } = query
  if (from === 'search') return { to: keptLocation('search'), label: 'Search', ariaLabel: 'Back to search results' }
  if (from === 'chat') return { to: { name: 'rag' }, label: 'Chat', ariaLabel: 'Back to the conversation' }
  if (from === 'entity' && typeof entity === 'string' && entity) {
    return { to: entityLink(entity, entityTab(query.entity_tab), pageOf(query.entity_page)), label: 'Identity', ariaLabel: 'Back to the identity' }
  }
  return null
}
