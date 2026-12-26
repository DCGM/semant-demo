import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { documentLink, returnLink } from 'src/features/documents/workspace/documentLink'
import { parseMode, shownMode, targetKey, withMode, withScanPage } from 'src/features/documents/workspace/workspaceMode'
import { SECTION_OFFSET, forgetKeptLocations, keepScrollOfKeptPages, keptLocation, rememberKeptLocations } from 'src/router/keptPages'

// The paired document workspace (#545): its views, the links to the public document view and
// back, and the scroll position of the pages kept alive while a document is shown.

describe('workspace views', () => {
  it('show the chosen view, text alone without scans, and one view on a narrow screen', () => {
    expect(shownMode('split', { hasScan: true, narrow: false })).toBe('split')
    expect(shownMode('scan', { hasScan: true, narrow: false })).toBe('scan')
    expect(shownMode('split', { hasScan: true, narrow: true })).toBe('text')
    expect(shownMode('scan', { hasScan: true, narrow: true })).toBe('scan')
    expect(shownMode('scan', { hasScan: false, narrow: false })).toBe('text')
    expect(shownMode('split', { hasScan: false, narrow: true })).toBe('text')
  })

  it('are read from and written to `?view=`, the default left out', () => {
    expect(parseMode('scan')).toBe('scan')
    expect(parseMode('both')).toBeNull()
    expect(parseMode(['scan'])).toBeNull()
    expect(withMode({ page: 'p1', view: 'scan' }, 'split')).toEqual({ page: 'p1' })
    expect(withMode({ page: 'p1' }, 'text')).toEqual({ page: 'p1', view: 'text' })
  })
})

describe('the page the reader moved to in the URL (#545 review)', () => {
  it('replaces the link target and keeps the rest', () => {
    const query = { chunk: 'c1', start: '3', end: '9', view: 'scan', from: 'search', page: 'p1' }
    expect(withScanPage(query, 'p2', ['chunk', 'start', 'end'])).toEqual({ view: 'scan', from: 'search', page: 'p2' })
    expect(withScanPage({ annotation: 'a', chunk: 'c', order: '4' }, 'p3', ['annotation', 'chunk', 'order'])).toEqual({ page: 'p3' })
  })

  it('tells a new target from a change of other parameters', () => {
    const keys = ['chunk', 'page'] as const
    expect(targetKey({ chunk: 'c1', view: 'text' }, keys)).toBe(targetKey({ chunk: 'c1' }, keys))
    expect(targetKey({ chunk: 'c1' }, keys)).not.toBe(targetKey({ chunk: 'c2' }, keys))
    expect(targetKey({ page: 'p1' }, keys)).not.toBe(targetKey({ chunk: 'p1' }, keys))
  })
})

describe('document links', () => {
  it('name a passage, or else a page, and where the reader came from', () => {
    expect(documentLink('d1', { chunkId: 'c1', start: 0, end: 4, pageId: 'p1', from: 'search' })).toEqual({
      name: 'document', params: { documentId: 'd1' }, query: { chunk: 'c1', start: '0', end: '4', from: 'search' }
    })
    expect(documentLink('d1', { pageId: 'p1' })).toEqual({ name: 'document', params: { documentId: 'd1' }, query: { page: 'p1' } })
    expect(documentLink('d1')).toEqual({ name: 'document', params: { documentId: 'd1' }, query: {} })
  })

  it('lead back to the identity, at the tab and page the document was opened from (#948)', () => {
    const link = documentLink('d1', { chunkId: 'c1', start: 0, end: 4, from: 'entity', entity: { id: 'e1', tab: 'documents', page: 3 } })
    expect(link).toMatchObject({ query: { from: 'entity', entity: 'e1', entity_tab: 'documents', entity_page: '3' } })
    expect(returnLink((link as { query: Record<string, string> }).query)).toEqual({
      to: { name: 'entity', params: { entityId: 'e1' }, query: { tab: 'documents', page: '3' } },
      label: 'Identity',
      ariaLabel: 'Back to the identity'
    })
    expect(returnLink({ from: 'entity', entity: 'e1' })?.to).toEqual({ name: 'entity', params: { entityId: 'e1' }, query: {} })
    expect(returnLink({ from: 'entity' })).toBeNull()
  })

  it('lead back to Search or Chat, and nowhere for another or no origin', () => {
    forgetKeptLocations()
    expect(returnLink({ from: 'search' })).toMatchObject({ to: { name: 'search', query: {} }, ariaLabel: 'Back to search results' })
    expect(returnLink({ from: 'chat' })).toMatchObject({ to: { name: 'rag' }, ariaLabel: 'Back to the conversation' })
    expect(returnLink({ from: 'collections' })).toBeNull()
    expect(returnLink({})).toBeNull()
  })
})

describe('pages kept alive', () => {
  it('open at their last scroll position, other pages at the top; browser history wins', async () => {
    const Page = { render: () => null }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { name: 'search', path: '/search', component: Page, meta: { keepAlive: true } },
        { name: 'document', path: '/documents/:documentId', component: Page },
        { name: 'about', path: '/about', component: Page }
      ]
    })
    let y = 0
    const scroll = keepScrollOfKeptPages(router, () => y)
    await router.push('/search')
    y = 640
    await router.push('/documents/d1')
    const route = (path: string) => router.resolve(path)
    expect(await scroll(route('/search'), route('/documents/d1'), null)).toEqual({ left: 0, top: 640 })
    expect(await scroll(route('/about'), route('/documents/d1'), null)).toEqual({ left: 0, top: 0 })
    expect(await scroll(route('/search'), route('/documents/d1'), { left: 0, top: 12 })).toEqual({ left: 0, top: 12 })
  })

  it('stay where they are when only the query of a page of lists changes (#948)', async () => {
    const Page = { render: () => null }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ name: 'entity', path: '/entities/:id', component: Page, meta: { keepScroll: true } }]
    })
    const scroll = keepScrollOfKeptPages(router, () => 0)
    const route = (path: string) => router.resolve(path)
    expect(await scroll(route('/entities/e1?page=2'), route('/entities/e1'), null)).toBe(false)
    expect(await scroll(route('/entities/e2'), route('/entities/e1'), null)).toEqual({ left: 0, top: 0 })
  })

  it('arrive at a linked section under the header, unless it is missing or history has a position (#875)', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/about', component: { render: () => null } }] })
    const scroll = keepScrollOfKeptPages(router, () => 0)
    const section = document.createElement('h2')
    section.id = 'filter-the-results'
    document.body.append(section)
    try {
      const route = (path: string) => router.resolve(path)
      expect(await scroll(route('/about#filter-the-results'), route('/about'), null)).toEqual({ el: '#filter-the-results', top: SECTION_OFFSET })
      expect(await scroll(route('/about#missing'), route('/about'), null)).toEqual({ left: 0, top: 0 })
      expect(await scroll(route('/about#filter-the-results'), route('/about'), { left: 0, top: 12 })).toEqual({ left: 0, top: 12 })
    } finally {
      section.remove()
    }
  })

  it('are linked back to with the query they were left with, so Search returns to the same search', async () => {
    forgetKeptLocations()
    const Page = { render: () => null }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { name: 'search', path: '/search', component: Page, meta: { keepAlive: true } },
        { name: 'document', path: '/documents/:documentId', component: Page }
      ]
    })
    rememberKeptLocations(router)
    await router.push({ name: 'search', query: { q: 'Lhota', chunk_languages: ['ces', 'deu'] } })
    await router.push({ name: 'document', params: { documentId: 'd1' }, query: { from: 'search' } })

    expect(keptLocation('search')).toEqual({ name: 'search', query: { q: 'Lhota', chunk_languages: ['ces', 'deu'] } })
    expect(returnLink({ from: 'search' })?.to).toEqual(keptLocation('search'))
    await router.push(returnLink({ from: 'search' })!.to)
    expect(router.currentRoute.value.fullPath).toBe('/search?q=Lhota&chunk_languages=ces&chunk_languages=deu')
    expect(keptLocation('rag')).toEqual({ name: 'rag', query: {} }) // never shown
  })
})
