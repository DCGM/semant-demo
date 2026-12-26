import { beforeAll, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter, type RouteComponent, type RouteRecordRaw } from 'vue-router'

import routes from 'src/router/routes'
import { previewRoutes } from 'src/router/previewRoutes'

function makeRouter () {
  return createRouter({ history: createMemoryHistory(), routes })
}

function lazyComponents (records: RouteRecordRaw[]): (() => Promise<RouteComponent>)[] {
  return records.flatMap((record) => [
    ...('component' in record && typeof record.component === 'function'
      ? [record.component as () => Promise<RouteComponent>]
      : []),
    ...lazyComponents(record.children ?? [])
  ])
}

describe('routes', () => {
  // router.push waits for the lazy page components; their first (cold) import can take longer than
  // a test's timeout in a loaded worker (#501). These tests check resolution, not import speed.
  beforeAll(async () => {
    await Promise.all(lazyComponents(routes).map((load) => load()))
  }, 60_000)

  it.each([
    ['/search', 'search', false],
    ['/rag', 'rag', false],
    ['/corpus', 'corpus', false],
    ['/entities', 'entities', false],
    ['/entities/e1', 'entity', false],
    ['/documents/d1', 'document', false],
    ['/collections', 'collections', true],
    ['/collections/c1', 'collectionOverview', true],
    ['/collections/c1/overview', 'collectionOverview', true],
    ['/collections/c1/documents', 'collectionDocumentsTagging', true],
    ['/collections/c1/annotations', 'collectionAnnotations', true],
    ['/collections/c1/tags', 'collectionTags', true],
    ['/collections/c1/attributes', 'collectionAttributes', true],
    ['/collections/c1/members', 'collectionMembers', true],
    ['/collections/c1/documents/d1', 'documentDetailV1', true],
    ['/collections/c1/documents/d1/v1', 'documentDetailV1', true],
    ['/collections/c1/documents/d1/v2', 'documentDetailV1', true],
    ['/feedback', 'feedback', false],
    ['/about', 'about', false]
  ])('resolve the deep link %s', async (path, name, requiresAuth) => {
    const router = makeRouter()
    await router.push(path)

    const route = router.currentRoute.value
    expect(route.name).toBe(name)
    expect(Boolean(route.meta.requiresAuth)).toBe(requiresAuth)
    if (path.startsWith('/collections/')) expect(route.params.collectionId).toBe('c1')
    if (path.includes('/documents/d1')) expect(route.params.documentId).toBe('d1')
  })

  it('redirect the root to search and unknown paths to the not-found page', async () => {
    const router = makeRouter()
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('search')

    await router.push('/no/such/page')
    expect(router.currentRoute.value.matched).toHaveLength(1)
    expect(router.currentRoute.value.matched[0].path).toBe('/:catchAll(.*)*')
  })

  it('load every page component', async () => {
    const loaders = lazyComponents(routes)
    expect(loaders.length).toBeGreaterThan(10)
    for (const load of loaders) {
      const module = await load() as { default?: unknown }
      expect(module.default).toBeTruthy()
    }
  })
})

describe('preview routes', () => {
  it('exist only in builds that ask for them, and load their page', async () => {
    expect(previewRoutes(false)).toEqual([])
    // This test build does not set SEMANT_PREVIEW_ROUTES: no preview page in the routes.
    expect(routes[0].children?.some(r => String(r.path).startsWith('/preview'))).toBe(false)
    const [scan] = previewRoutes(true)
    expect(scan.path).toBe('/preview/scan/:documentId')
    const module = await (scan.component as () => Promise<{ default?: unknown }>)()
    expect(module.default).toBeTruthy()
  }, 60_000)
})
