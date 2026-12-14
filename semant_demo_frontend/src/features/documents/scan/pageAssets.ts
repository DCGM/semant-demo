// Reads of a document's pages (#541): the manifest through the generated client, layout
// files by the URLs it lists (they are JSON files, not API operations), and image URLs for
// <img>. Clients use only the manifest's URLs, so the storage can change behind them.

import type { DocumentPage, DocumentPages } from 'src/generated/api'
import { API_CREDENTIALS, BACKEND_URL, useApi } from 'src/shared/api'
import { apiErrorFromResponse } from 'src/shared/api/errors'
import { parsePageLayout, type PageLayout } from './pageLayout'

/** Absolute URL of an asset URL of the manifest (`/api/documents/...`). */
export function assetUrl (url: string): string {
  return /^[a-z][a-z0-9+.-]*:/i.test(url) ? url : `${BACKEND_URL}${url.startsWith('/') ? '' : '/'}${url}`
}

/** The page manifest; through `collectionId` for a document that is not public (#279), whose
 * asset URLs are then signed for this user and need no token. */
export function readDocumentPages (documentId: string, collectionId: string | null = null,
  signal?: AbortSignal): Promise<DocumentPages> {
  return useApi().default.readDocumentPagesApiDocumentsDocumentIdPagesGet({ documentId, collectionId }, { signal })
}

/** A signed manifest is read again this long before its URLs expire (#279, #789). */
export const URL_REFRESH_MARGIN_MS = 2 * 60 * 1000

/**
 * Puts the asset URLs of `fresh` (a manifest read again) into the matching `pages` in place, so
 * every holder of those page objects (the scan viewer, the text/scan correspondence) uses the new
 * signed URLs without its state being reset. Pages missing from `fresh` keep their URLs.
 */
export function replaceAssetUrls (pages: DocumentPage[], fresh: DocumentPage[]): void {
  // A re-import (#595) may have replaced a scan meanwhile: its new URL comes with its size.
  const byId = new Map(fresh.map(p => [p.pageId, p]))
  for (const page of pages) {
    const next = byId.get(page.pageId)
    if (!next) continue
    page.imageUrl = next.imageUrl
    page.layoutUrl = next.layoutUrl
    page.thumbnailUrl = next.thumbnailUrl
    page.width = next.width
    page.height = next.height
  }
}

async function fetchLayout (page: DocumentPage, signal?: AbortSignal): Promise<PageLayout> {
  if (!page.layoutUrl) throw new Error('The page has no layout')
  // No token: a public document's URL needs none, another's is signed (#279); the backend
  // revalidates layout files (ETag).
  const response = await fetch(assetUrl(page.layoutUrl), { credentials: API_CREDENTIALS, signal })
  if (!response.ok) throw await apiErrorFromResponse(response)
  return parsePageLayout(await response.json(), page.pageId)
}

/** Parsed layouts kept per document view; the least recently used go first. */
export const LAYOUT_CACHE_SIZE = 24

/**
 * The layout file a page's `layoutUrl` names: the URL without its signature, which changes
 * with every manifest read of a restricted document (#279) while the file stays the same. The
 * manifest gives a re-imported file a new URL (`v`, #595).
 */
export function layoutRevision (page: DocumentPage): string {
  const url = page.layoutUrl ?? ''
  const query = url.indexOf('?')
  if (query < 0) return url
  const params = new URLSearchParams(url.slice(query + 1))
  params.delete('access')
  return `${url.slice(0, query)}?${params.toString()}`
}

/**
 * A bounded cache of page layouts with one request per page at a time. A request whose
 * every caller has gone (signal aborted) is aborted itself, so paging quickly through a
 * document leaves no obsolete downloads running. A page whose layout URL names another file
 * (a manifest read again after a re-import, #595) is read again, never given the old layout.
 */
export function createLayoutCache (load: typeof fetchLayout = fetchLayout, size = LAYOUT_CACHE_SIZE) {
  const done = new Map<string, { revision: string, layout: PageLayout }>()
  const pending = new Map<string, {
    promise: Promise<PageLayout>, controller: AbortController, waiting: number, revision: string
  }>()

  function remember (pageId: string, revision: string, layout: PageLayout) {
    done.delete(pageId)
    done.set(pageId, { revision, layout })
    while (done.size > size) done.delete(done.keys().next().value as string)
  }

  function get (page: DocumentPage, signal?: AbortSignal): Promise<PageLayout> {
    const revision = layoutRevision(page)
    const cached = done.get(page.pageId)
    if (cached?.revision === revision) {
      remember(page.pageId, revision, cached.layout)
      return Promise.resolve(cached.layout)
    }
    let entry = pending.get(page.pageId)
    if (entry?.revision !== revision) entry = undefined
    if (!entry) {
      const controller = new AbortController()
      const promise = load(page, controller.signal).then(layout => {
        // A newer file of the page may have been read meanwhile: an older one never replaces it.
        if (pending.get(page.pageId)?.controller === controller || !done.has(page.pageId)) {
          remember(page.pageId, revision, layout)
        }
        return layout
      }).finally(() => {
        if (pending.get(page.pageId)?.controller === controller) pending.delete(page.pageId)
      })
      entry = { promise, controller, waiting: 0, revision }
      pending.set(page.pageId, entry)
    }
    const current = entry
    current.waiting++
    return new Promise<PageLayout>((resolve, reject) => {
      const leave = () => {
        current.waiting--
        if (current.waiting === 0) {
          current.controller.abort()
          if (pending.get(page.pageId) === current) pending.delete(page.pageId)
        }
        reject(new DOMException('Aborted', 'AbortError'))
      }
      if (signal?.aborted) {
        leave()
        return
      }
      signal?.addEventListener('abort', leave, { once: true })
      current.promise.then(
        layout => { signal?.removeEventListener('abort', leave); current.waiting--; resolve(layout) },
        error => { signal?.removeEventListener('abort', leave); current.waiting--; reject(error) }
      )
    })
  }

  return { get, peek: (pageId: string) => done.get(pageId)?.layout ?? null, get size () { return done.size } }
}

export type LayoutCache = ReturnType<typeof createLayoutCache>
