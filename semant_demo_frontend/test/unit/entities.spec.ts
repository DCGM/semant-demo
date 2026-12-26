import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { Quasar } from 'quasar'
import { createMemoryHistory, createRouter } from 'vue-router'
import { VueQueryPlugin } from '@tanstack/vue-query'

import type { EntityDetail, EntityDocumentPage, EntityItem, MentionPage } from 'src/generated/api'
import { ResponseError } from 'src/generated/api'
import EntitiesPage from 'src/features/entities/EntitiesPage.vue'
import EntityCard from 'src/features/entities/EntityCard.vue'
import EntityPage from 'src/features/entities/EntityPage.vue'
import { MAX_FOUND, pageCount, pageOf } from 'src/features/entities/entityLink'
import { authorityLinks, lifeYears } from 'src/features/entities/entityPresentation'
import { createAppQueryClient } from 'src/shared/query'
import { until } from './until'

// The identity pages (#948): the shared card, the detail page with its lists, and the search.

const list = vi.fn()
const detail = vi.fn()
const mentions = vi.fn()
const documents = vi.fn()

vi.mock('src/shared/api', async () => ({
  ...(await vi.importActual<typeof import('src/shared/api')>('src/shared/api')),
  useApi: () => ({
    default: {
      listEntitiesApiEntitiesGet: list,
      readEntityApiEntitiesEntityIdGet: detail,
      entityMentionsApiEntitiesEntityIdMentionsGet: mentions,
      entityDocumentsApiEntitiesEntityIdDocumentsGet: documents
    }
  })
}))

const NOVAK: EntityItem = { id: 'e1', type: 'person', name: 'Jan Novák', aliases: ['J. Novák'], description: 'hejtman', birthYear: 1801, deathYear: 1875, wikidataId: 'Q1' }
const novak = (changes: Partial<EntityDetail> = {}): EntityDetail => ({
  ...NOVAK, mentionCount: 3, documentCount: 2, firstYear: 1851, lastYear: 1860, nameVariants: [{ text: 'Jan\nNovák', count: 3 }], topSources: [], complete: true, ...changes
})
const mentionPage = (total: number, shown = Math.min(total, 20)): MentionPage => ({
  items: Array.from({ length: shown }, (_, i) => ({
    id: `m${i}`, documentId: 'd1', chunkId: 'c1', start: 4, end: 13, text: 'Jan\nNovák', leftContext: 'přijel ', rightContext: ' ráno', yearIssued: 1851, document: { id: 'd1', title: 'Kronika' }
  })),
  total,
  offset: 0,
  limit: 20
})
const documentPage: EntityDocumentPage = {
  items: [{ documentId: 'd1', title: 'Kronika', library: 'mzk', yearIssued: 1851, mentionCount: 2, chunkId: 'c1', start: 4, end: 13 }], total: 1, offset: 0, limit: 20
}
const failure = (status: number, message: string) => new ResponseError(new Response(JSON.stringify({ detail: message }), { status }))

let page: VueWrapper | null = null

async function open (path: string) {
  const Other = { render: () => null }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { name: 'entities', path: '/entities', component: EntitiesPage },
      { name: 'entity', path: '/entities/:entityId', component: EntityPage, props: true },
      { name: 'document', path: '/documents/:documentId', component: Other }
    ]
  })
  await router.push(path)
  page = mount({ template: '<router-view />' }, {
    attachTo: document.body,
    global: { plugins: [router, Quasar, [VueQueryPlugin, { queryClient: createAppQueryClient() }]] }
  })
  await flushPromises()
  return { router, page }
}

const text = (id: string) => page!.get(`[data-testid="${id}"]`).text().replace(/\s+/g, ' ')
const shown = (id: string) => page!.find(`[data-testid="${id}"]`).exists()

beforeEach(() => {
  list.mockReset().mockResolvedValue({ items: [NOVAK], total: 1, offset: 0, limit: 20 })
  detail.mockReset().mockResolvedValue(novak())
  mentions.mockReset().mockResolvedValue(mentionPage(2))
  documents.mockReset().mockResolvedValue(documentPage)
})
afterEach(() => {
  page?.unmount()
  page = null
})

describe('identity presentation', () => {
  it('links only the public authority files and formats what is known of the life years', () => {
    expect(authorityLinks({ wikidataId: 'Q1', nkcrId: 'jk0 1' }).map(l => l.href)).toEqual([
      'https://www.wikidata.org/wiki/Q1', 'https://aleph.nkp.cz/F/?func=find-c&local_base=aut&ccl_term=ica=jk0%201'])
    expect(authorityLinks({})).toEqual([])
    expect([lifeYears({ birthYear: 1801, deathYear: 1875 }), lifeYears({ birthYear: 1801 }), lifeYears({ deathYear: 1875 }), lifeYears({})])
      .toEqual(['1801–1875', 'born 1801', 'died 1875', ''])
  })

  it('leaves missing fields out of the card, and never shows the PeopleGator id', () => {
    page = mount(EntityCard, { props: { entity: { id: 'e2', name: 'Božena', peoplegatorId: 'pg-7' } }, global: { plugins: [Quasar], stubs: { 'router-link': true } } })
    expect(page.text()).toBe('Božena')
  })

  it('opens only pages the server can read', () => {
    expect([pageOf('3'), pageOf('0'), pageOf('1.5'), pageOf('x'), pageOf(undefined), pageOf('999999')]).toEqual([3, 1, 1, 1, 1, 500])
    expect(pageOf('80', MAX_FOUND)).toBe(50)
    expect([pageCount(0), pageCount(20), pageCount(21), pageCount(30_000)]).toEqual([1, 1, 2, 500])
  })
})

describe('identity page', () => {
  it('shows the card, the summary with its population, and mentions that open the reader at the span', async () => {
    await open('/entities/e1')
    expect(text('entity-card')).toContain('Jan NovákPerson · 1801–1875')
    expect(text('entity-summary')).toContain('3 mentions in 2 documents, published 1851–1860.')
    expect(text('entity-summary')).toContain('also documents that are not public')
    expect(text('entity-variants')).toContain('Jan Novák (3)')
    expect(text('list-total')).toContain('2 mentions in public documents')
    expect(shown('list-missing')).toBe(false)
    const href = page!.get('[data-testid="mention"]').attributes('href')
    expect(href).toBe('/documents/d1?chunk=c1&start=4&end=13&from=entity&entity=e1')
  })

  it('counts incomplete documents as a lower bound', async () => {
    detail.mockResolvedValue(novak({ complete: false, documentCount: 10_000 }))
    await open('/entities/e1')
    expect(text('entity-summary')).toContain('in at least 10,000 documents')
  })

  it('keeps the tab and page in the URL and gives them to the reader link', async () => {
    documents.mockResolvedValue({ ...documentPage, total: 45 })
    const { router } = await open('/entities/e1')
    await page!.findAll('[role="tab"]')[1].trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/entities/e1?tab=documents')
    expect(text('document')).toBe('Kronika1851 · mzk · 2 mentions')
    await page!.get('[data-testid="list-pages"] [aria-label="2"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/entities/e1?tab=documents&page=2')
    expect(documents.mock.lastCall?.[0]).toEqual({ entityId: 'e1', limit: 20, offset: 20 })
    expect(page!.get('[data-testid="document"]').attributes('href')).toContain('entity_tab=documents&entity_page=2')
  })

  it('tells an identity without mentions from one mentioned only in restricted documents', async () => {
    mentions.mockResolvedValue(mentionPage(0))
    await open('/entities/e1')
    expect(text('list-empty')).toBe('None of the mentions can be shown here: only those in public documents are.')
    page!.unmount()
    detail.mockResolvedValue(novak({ mentionCount: 0, documentCount: 0, nameVariants: [] }))
    await open('/entities/e1')
    expect(text('list-empty')).toBe('No mention of this identity is known in the corpus.')
  })

  it('says when rows of a page are missing, there is no such page, or not all can be opened', async () => {
    mentions.mockResolvedValue(mentionPage(30, 18))
    await open('/entities/e1')
    expect(text('list-missing')).toContain('no longer public')
    page!.unmount()
    mentions.mockResolvedValue(mentionPage(30, 0))
    await open('/entities/e1?page=9')
    expect(text('list-missing')).toBe('There is no such page.')
    page!.unmount()
    mentions.mockResolvedValue(mentionPage(12_000, 20))
    await open('/entities/e1')
    expect(text('list-total')).toContain('12,000 mentions')
    expect(text('list-total')).toContain('Only the first 10,000 can be opened here.')
  })

  it('tells an unknown identity from a failed request, which can be repeated', async () => {
    detail.mockRejectedValue(failure(404, 'not found'))
    await open('/entities/e9')
    expect(text('entity-not-found')).toContain('Identity not available')
    page!.unmount()
    detail.mockReset().mockRejectedValueOnce(failure(500, 'x')).mockResolvedValue(novak())
    await open('/entities/e1')
    await page!.get('[data-testid="entity-error"] button').trigger('click')
    await flushPromises()
    expect(shown('entity-card')).toBe(true)
  })

  it('reports a corpus without identity lists as unavailable, not as no documents', async () => {
    documents.mockRejectedValue(failure(422, 'Documents cannot be filtered by entityIds'))
    await open('/entities/e1?tab=documents')
    await until(() => text('list-error').includes('Documents cannot be filtered by entityIds'))
    expect(text('list-error')).toContain('Documents cannot be filtered by entityIds')
    expect(shown('list-empty')).toBe(false)
  })
})

describe('identity search', () => {
  it('searches for the submitted words, from the first page, and keeps them in the URL', async () => {
    const { router } = await open('/entities?page=2')
    expect(list.mock.lastCall?.[0]).toEqual({ q: '', limit: 20, offset: 20 })
    await page!.get('input').setValue(' novak ')
    await page!.get('button[type="submit"]').trigger('click') // through the button: Quasar can cancel its click
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/entities?q=novak')
    expect(list.mock.lastCall?.[0]).toEqual({ q: 'novak', limit: 20, offset: 0 })
    expect(text('list-total')).toBe('1 identity, best match first.')
    expect(page!.get('[data-testid="entities"] a').attributes('href')).toBe('/entities/e1')
  })

  it('does not answer a new search with the result of the one before', async () => {
    list.mockResolvedValue({ items: [], total: 0, offset: 0, limit: 20 })
    await open('/entities?q=nikdo')
    list.mockReturnValue(new Promise(() => undefined)) // the next one is still under way
    await page!.get('input').setValue('novak')
    await page!.get('button[type="submit"]').trigger('click')
    await flushPromises()
    expect(shown('list-empty')).toBe(false)
    expect(page!.get('[role="status"]').text()).toContain('Loading')
  })

  it('says when nothing matches, and why a search is refused', async () => {
    list.mockResolvedValue({ items: [], total: 0, offset: 0, limit: 20 })
    await open('/entities?q=nikdo')
    expect(text('list-empty')).toBe('No identity matches “nikdo”.')
    page!.unmount()
    list.mockRejectedValue(failure(400, 'The search text must contain a letter or a digit'))
    await open('/entities?q=...')
    await until(() => text('list-error').includes('must contain a letter'))
    expect(text('list-error')).toContain('must contain a letter')
  })
})
