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
 * The file an asset URL names: the URL without its signature (`access`), which changes with
 * every read of a restricted document's manifest while the file, named by its revision (`v`,
 * #595), stays the same.
 */
export function assetFile (url: string | null | undefined): string | null {
  if (!url) return null
  const at = url.indexOf('?')
  if (at < 0) return url
  const params = new URLSearchParams(url.slice(at + 1))
  params.delete('access')
  return `${url.slice(0, at)}?${params.toString()}`
}

const ASSET_URLS = ['imageUrl', 'layoutUrl', 'thumbnailUrl'] as const

/**
 * Renews the signed asset URLs of `pages` from `fresh` (the manifest read again) in place, so
 * every holder of those page objects (the scan viewer, the text/scan correspondence) uses them
 * without its state being reset. Only while every page names the same files: when a re-import
 * replaced any of them (#595), nothing changes and the result is false: the open document's
 * scans, lines and text anchors belong to the old files, and it must be reloaded.
 */
export function replaceAssetUrls (pages: DocumentPage[], fresh: DocumentPage[]): boolean {
  const byId = new Map(fresh.map(p => [p.pageId, p]))
  const same = pages.length === fresh.length && pages.every(page => {
    const next = byId.get(page.pageId)
    return !!next && ASSET_URLS.every(key => assetFile(page[key]) === assetFile(next[key]))
  })
  if (!same) return false
  for (const page of pages) {
    const next = byId.get(page.pageId)!
    for (const key of ASSET_URLS) page[key] = next[key]
  }
  return true
}

/** An asset request named a file a re-import has replaced since (410, #595): reload the document. */
export class AssetsChangedError extends Error {
  constructor () {
    super('The page files of this document were replaced; reload the document.')
    this.name = 'AssetsChangedError'
  }
}

export const isAssetsChanged = (e: unknown): e is AssetsChangedError => e instanceof AssetsChangedError

/** What the scan viewer and the text/scan correspondence say once the page files changed. */
export const ASSETS_CHANGED_MESSAGE = 'The page scans of this document were updated. Reload the document to see them.'

async function fetchLayout (page: DocumentPage, signal?: AbortSignal): Promise<PageLayout> {
  if (!page.layoutUrl) throw new Error('The page has no layout')
  // No token: a public document's URL needs none, another's is signed (#279); the backend
  // revalidates layout files (ETag).
  const response = await fetch(assetUrl(page.layoutUrl), { credentials: API_CREDENTIALS, signal })
  if (response.status === 410) throw new AssetsChangedError()
  if (!response.ok) throw await apiErrorFromResponse(response)
  return parsePageLayout(await response.json(), page.pageId)
}

/** Parsed layouts kept per document view; the least recently used go first. */
export const LAYOUT_CACHE_SIZE = 24

/**
 * A bounded cache of page layouts with one request per page at a time. A request whose
 * every caller has gone (signal aborted) is aborted itself, so paging quickly through a
 * document leaves no obsolete downloads running.
 */
export function createLayoutCache (load: typeof fetchLayout = fetchLayout, size = LAYOUT_CACHE_SIZE) {
  const done = new Map<string, PageLayout>()
  const pending = new Map<string, { promise: Promise<PageLayout>, controller: AbortController, waiting: number }>()

  function remember (pageId: string, layout: PageLayout) {
    done.delete(pageId)
    done.set(pageId, layout)
    while (done.size > size) done.delete(done.keys().next().value as string)
  }

  function get (page: DocumentPage, signal?: AbortSignal): Promise<PageLayout> {
    const cached = done.get(page.pageId)
    if (cached) {
      remember(page.pageId, cached)
      return Promise.resolve(cached)
    }
    let entry = pending.get(page.pageId)
    if (!entry) {
      const controller = new AbortController()
      const promise = load(page, controller.signal).then(layout => {
        remember(page.pageId, layout)
        return layout
      }).finally(() => {
        if (pending.get(page.pageId)?.controller === controller) pending.delete(page.pageId)
      })
      entry = { promise, controller, waiting: 0 }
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

  return { get, peek: (pageId: string) => done.get(pageId) ?? null, get size () { return done.size } }
}

export type LayoutCache = ReturnType<typeof createLayoutCache>
