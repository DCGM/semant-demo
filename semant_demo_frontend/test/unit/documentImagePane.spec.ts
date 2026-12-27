import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { Quasar } from 'quasar'

import DocumentImagePane from 'src/features/documents/scan/DocumentImagePane.vue'
import ScanPageView from 'src/features/documents/scan/ScanPageView.vue'

// The scan pane in jsdom: which page, layout and state it shows, which requests it sends,
// and its keyboard contract. Geometry and the real pointer/zoom behavior are covered by
// scanGeometry.spec.ts and the browser test (test/e2e/scanViewer.spec.ts).

const DOC = 'doc-1'
const page = (n: number, extra: Record<string, unknown> = {}) => ({
  page_id: `p${n}`,
  order: n,
  label: String(n),
  page_type: 'NormalPage',
  width: 1000,
  height: 1400,
  image_url: `/api/documents/${DOC}/pages/p${n}/image`,
  layout_url: `/api/documents/${DOC}/pages/p${n}/layout`,
  thumbnail_url: `/api/documents/${DOC}/pages/p${n}/thumbnail`,
  ...extra
})
const MANIFEST = {
  document_id: DOC,
  available: true,
  pages: [page(0, { label: '[1]', page_type: 'FrontCover', layout_url: null }), page(1), page(2), page(3, { image_url: null, layout_url: null, thumbnail_url: null })]
}
const layoutFile = (pageId: string, lines = 3) => ({
  schema: 'semant.page-layout',
  version: 1,
  pageId,
  image: { width: 1000, height: 1400 },
  regions: [{
    id: 'r1',
    lines: Array.from({ length: lines }, (_, i) => ({
      id: `${pageId}-l${i + 1}`,
      text: `Line ${i + 1} of ${pageId}`,
      baseline: [[100, 200 + i * 60], [800, 200 + i * 60]],
      heights: [24, 8]
    }))
  }]
})

type Call = { url: URL, signal?: AbortSignal | null, answer: (body: unknown, status?: number) => void }

function controlledFetch () {
  const calls: Call[] = []
  const fetchMock = vi.fn((input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => new Promise<Response>((resolve, reject) => {
    const abort = () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' }))
    if (init?.signal?.aborted) abort()
    init?.signal?.addEventListener('abort', abort)
    calls.push({
      url: new URL(String(input)),
      signal: init?.signal,
      answer: (body, status = 200) => resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
    })
  }))
  return { calls, fetchMock }
}

describe('DocumentImagePane', () => {
  const originalFetch = globalThis.fetch
  let calls: Call[]
  let wrapper: VueWrapper | null = null

  beforeEach(() => {
    const controlled = controlledFetch()
    calls = controlled.calls
    globalThis.fetch = controlled.fetchMock as typeof fetch
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    globalThis.fetch = originalFetch
  })

  /** The latest request to `path`. */
  const callTo = (path: string) => [...calls].reverse().find(c => c.url.pathname === path)

  async function open (props: Record<string, unknown> = {}) {
    wrapper = mount(DocumentImagePane, {
      props: { documentId: DOC, ...props },
      global: { plugins: [[Quasar, {}]] },
      attachTo: document.body
    })
    await flushPromises()
    callTo(`/api/documents/${DOC}/pages`)!.answer(MANIFEST)
    await flushPromises()
    return wrapper
  }

  async function answerLayout (pageId: string, lines = 3) {
    callTo(`/api/documents/${DOC}/pages/${pageId}/layout`)!.answer(layoutFile(pageId, lines))
    await flushPromises()
  }

  function loadImage (w: VueWrapper) {
    w.find('img.scan-view__image').element.dispatchEvent(new Event('load'))
  }

  const press = async (w: VueWrapper, key: string, target = '[data-testid="scan-viewport"]') => {
    await w.find(target).trigger('keydown', { key })
    await flushPromises()
  }

  it('opens the requested page and reads only its layout', async () => {
    const w = await open({ pageId: 'p2' })
    const emitted = w.emitted('pageChange')!
    expect(emitted[0][1]).toBe(2)
    expect(calls.map(c => c.url.pathname)).toEqual([`/api/documents/${DOC}/pages`, `/api/documents/${DOC}/pages/p2/layout`])
    expect(w.find('[data-testid="page-position"]').text()).toBe('3 / 4')
    expect(w.find('img.scan-view__image').attributes('src')).toMatch(/\/api\/documents\/doc-1\/pages\/p2\/image$/)
  })

  it('says when a document has no scans, and when a page has none or no lines', async () => {
    wrapper = mount(DocumentImagePane, { props: { documentId: DOC }, global: { plugins: [[Quasar, {}]] } })
    await flushPromises()
    calls[0].answer({ document_id: DOC, available: false, pages: [] })
    await flushPromises()
    expect(wrapper.find('[data-testid="image-pane-text-only"]').exists()).toBe(true)
    expect(wrapper.emitted('loaded')![0][0]).toEqual({ available: false, pageCount: 0, pages: [] })
    wrapper.unmount()

    const w = await open({ pageId: 'p0' })
    // The cover has a scan but no layout file: no layout request, a notice.
    expect(calls.filter(c => c.url.pathname.endsWith('/layout'))).toHaveLength(0)
    expect(w.find('[data-testid="layout-notice"]').text()).toContain('No text lines')
    await w.setProps({ pageId: 'p3' })
    await flushPromises()
    expect(w.find('[data-testid="no-scan"]').exists()).toBe(true)
    // A page given by the owner is not the user's navigation.
    expect(w.emitted('navigate')).toBeUndefined()
  })

  it('reports a manifest failure with a retry', async () => {
    wrapper = mount(DocumentImagePane, { props: { documentId: DOC }, global: { plugins: [[Quasar, {}]] } })
    await flushPromises()
    calls[0].answer({ detail: 'Document with id doc-1 not found' }, 404)
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('not found')
    await wrapper.find('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(calls).toHaveLength(2)
  })

  it('never shows the lines of a page left before its layout arrived', async () => {
    const w = await open({ pageId: 'p1' })
    const first = callTo(`/api/documents/${DOC}/pages/p1/layout`)!
    await w.find('[aria-label="Next page"]').trigger('click')
    await flushPromises()
    // The obsolete request was cancelled.
    expect(first.signal?.aborted).toBe(true)
    first.answer(layoutFile('p1'))
    await answerLayout('p2', 2)
    loadImage(w)
    await flushPromises()
    const ids = w.findAll('polygon.scan-line').map(p => p.attributes('data-line-id'))
    expect(ids).toEqual(['p2-l1', 'p2-l2'])
  })

  it('draws a citation outline separately from the temporary focus, on its own page only', async () => {
    const w = await open({
      pageId: 'p1',
      highlights: [{ pageId: 'p1', lineId: 'p1-l1', approximate: true }],
      citationHighlights: [{ pageId: 'p1', lineId: 'p1-l2', approximate: true }, { pageId: 'p2', lineId: 'p2-l1' }]
    })
    await answerLayout('p1')
    loadImage(w)
    await flushPromises()
    expect(w.findAll('.scan-citation-outline')).toHaveLength(1)
    expect(w.find('.scan-citation-outline').classes()).toEqual(['scan-citation-outline'])
    expect(w.find('.scan-highlight').classes()).toEqual(['scan-highlight'])
    expect(w.findAll('.scan-highlight')).toHaveLength(1)
    await w.setProps({ highlights: [] })
    expect(w.findAll('.scan-citation-outline')).toHaveLength(1)
    await w.find('[aria-label="Next page"]').trigger('click')
    await answerLayout('p2')
    loadImage(w)
    await flushPromises()
    expect(w.findAll('.scan-citation-outline')).toHaveLength(1)
    expect(w.find('.scan-citation-outline').attributes('data-citation-line-id')).toBe('p2-l1')
  })

  it('keeps the page keys: Up/Down lines, PageUp/PageDown pages, +/- and 0 zoom', async () => {
    const w = await open({ pageId: 'p1' })
    await answerLayout('p1')
    loadImage(w)
    await flushPromises()

    await press(w, 'ArrowDown')
    await press(w, 'ArrowDown')
    expect(w.emitted('lineFocus')!.map(e => e[0])).toEqual([
      { pageId: 'p1', lineId: 'p1-l1' }, { pageId: 'p1', lineId: 'p1-l2' }
    ])
    expect(w.find('polygon.scan-line--active').attributes('data-line-id')).toBe('p1-l2')
    expect(w.find('[data-testid="line-announcement"]').text()).toBe('Line 2 of 3: Line 2 of p1')
    await press(w, 'ArrowUp')
    expect(w.emitted('lineFocus')!.at(-1)![0]).toEqual({ pageId: 'p1', lineId: 'p1-l1' })

    const view = w.findComponent(ScanPageView)
    const zoom = () => Number(w.find('[data-testid="zoom-level"]').text().replace('%', ''))
    const before = zoom()
    await press(w, '+')
    expect(zoom()).toBeGreaterThan(before)
    await press(w, '-')
    await press(w, '-')
    expect(zoom()).toBeLessThan(before)
    await press(w, '0')
    expect((view.vm as unknown as { view: () => { fitted: boolean } }).view().fitted).toBe(true)

    await press(w, 'PageDown')
    expect(w.emitted('update:pageId')!.at(-1)![0]).toBe('p2')
    await press(w, 'PageUp')
    expect(w.emitted('update:pageId')!.at(-1)![0]).toBe('p1')
    // The user's own page changes, which the owner keeps in its URL (#545 review).
    expect(w.emitted('navigate')!.map(e => (e[0] as { pageId: string }).pageId)).toEqual(['p2', 'p1'])
  })

  it('leaves the keys of the page field and of modified shortcuts alone', async () => {
    const w = await open({ pageId: 'p1' })
    await answerLayout('p1')
    const changes = () => w.emitted('update:pageId')!.length
    const before = changes()
    await press(w, 'PageDown', '.image-pane__jump input')
    await press(w, '0', '.image-pane__jump input')
    await w.find('[data-testid="scan-viewport"]').trigger('keydown', { key: 'PageDown', ctrlKey: true })
    expect(changes()).toBe(before)
    expect(w.find('[data-testid="page-position"]').text()).toBe('2 / 4')
  })

  it('jumps to a printed label or position and explains an unknown page', async () => {
    const w = await open()
    const input = w.find('.image-pane__jump input')
    await input.setValue('9')
    await w.find('form').trigger('submit')
    expect(w.text()).toContain('No page "9"')
    await input.setValue('[1]')
    await w.find('form').trigger('submit')
    await input.setValue('2')
    await w.find('form').trigger('submit')
    await flushPromises()
    // The first page on opening, then the page labelled "2" ("[1]" is shown already).
    expect(w.emitted('update:pageId')!.map(e => e[0])).toEqual(['p0', 'p2'])
    // The first page is not the user's navigation; the jump is.
    expect(w.emitted('navigate')!.map(e => (e[0] as { pageId: string }).pageId)).toEqual(['p2'])
  })

  it('reports a clicked line by its source ids', async () => {
    const w = await open({ pageId: 'p1' })
    await answerLayout('p1')
    loadImage(w)
    await flushPromises()
    w.findComponent(ScanPageView).vm.$emit('lineClick', { lineId: 'p1-l3' })
    await flushPromises()
    expect(w.emitted('lineSelect')![0][0]).toEqual({ pageId: 'p1', lineId: 'p1-l3' })
    expect(w.find('polygon.scan-line--active').attributes('data-line-id')).toBe('p1-l3')
  })

  it('answers focus requests for other pages, and drops one that a newer request replaced', async () => {
    const w = await open({ pageId: 'p1' })
    await answerLayout('p1')
    const pane = w.vm as unknown as { focus: (r: object) => Promise<boolean> }
    const older = pane.focus({ pageId: 'p2', lineIds: ['p2-l1'] })
    await flushPromises()
    const newer = pane.focus({ pageId: 'p1', lineIds: ['p1-l2'] })
    await flushPromises()
    await answerLayout('p1')
    expect(await older).toBe(false)
    expect(await newer).toBe(true)
    expect(w.emitted('update:pageId')!.at(-1)![0]).toBe('p1')
    // A focus request opens pages for the text, not as the user's navigation.
    expect(w.emitted('navigate')).toBeUndefined()
    loadImage(w)
    await flushPromises()
    expect(w.find('polygon.scan-line--active').attributes('data-line-id')).toBe('p1-l2')
    expect(await pane.focus({ pageId: 'unknown', lineIds: ['x'] })).toBe(false)
  })

  it('answers a focus request sent while the layout of the page is still loading', async () => {
    const w = await open({ pageId: 'p1' })
    const pane = w.vm as unknown as { focus: (r: object) => Promise<boolean> }
    const request = pane.focus({ pageId: 'p1', lineIds: ['p1-l3'] })
    await flushPromises()
    await answerLayout('p1')
    expect(await request).toBe(true)
    expect(calls.filter(c => c.url.pathname.endsWith('/layout'))).toHaveLength(1)
    loadImage(w)
    await flushPromises()
    expect(w.find('polygon.scan-line--active').attributes('data-line-id')).toBe('p1-l3')
  })

  describe('signed URLs of a restricted document (#279, #789)', () => {
    const MINUTE = 60 * 1000
    const signed = (token: string, expiresIn: number) => ({
      ...MANIFEST,
      access_expires_at: new Date(Date.now() + expiresIn).toISOString(),
      pages: MANIFEST.pages.map(p => ({
        ...p,
        image_url: p.image_url && `${p.image_url}?access=${token}`,
        layout_url: p.layout_url && `${p.layout_url}?access=${token}`,
        thumbnail_url: p.thumbnail_url && `${p.thumbnail_url}?access=${token}`
      }))
    })
    const manifestReads = () => calls.filter(c => c.url.pathname === `/api/documents/${DOC}/pages`)

    beforeEach(() => { vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] }) })
    afterEach(() => { vi.useRealTimers() })

    async function openSigned () {
      wrapper = mount(DocumentImagePane, {
        props: { documentId: DOC, collectionId: 'col-1', pageId: 'p1' },
        global: { plugins: [[Quasar, {}]] },
        attachTo: document.body
      })
      await flushPromises()
      manifestReads()[0].answer(signed('t1', 30 * MINUTE))
      await flushPromises()
      return wrapper
    }

    const imageSrc = (w: VueWrapper) => w.find('img.scan-view__image').attributes('src')

    it('reads the manifest again before its URLs expire and keeps the page', async () => {
      const w = await openSigned()
      expect(manifestReads()[0].url.searchParams.get('collection_id')).toBe('col-1')
      expect(imageSrc(w)).toContain('access=t1')

      vi.advanceTimersByTime(27 * MINUTE)
      await flushPromises()
      expect(manifestReads()).toHaveLength(1)
      vi.advanceTimersByTime(1 * MINUTE + 1)
      await flushPromises()
      expect(manifestReads()).toHaveLength(2)
      expect(manifestReads()[1].url.searchParams.get('collection_id')).toBe('col-1')
      manifestReads()[1].answer(signed('t2', 30 * MINUTE))
      await flushPromises()

      expect(imageSrc(w)).toContain('p1/image?access=t2')
      expect(w.emitted('navigate')).toBeUndefined()
    })

    it('reads the URLs again when a signed scan fails near their expiry, and a failed file once otherwise', async () => {
      const w = await openSigned()
      w.find('img.scan-view__image').element.dispatchEvent(new Event('error'))
      await flushPromises()
      // A fresh URL that fails: one read tells a replaced file (#595) from an unavailable scan.
      expect(manifestReads()).toHaveLength(2)
      manifestReads()[1].answer(signed('t2', 30 * MINUTE))
      await flushPromises()
      w.find('img.scan-view__image').element.dispatchEvent(new Event('error'))
      await flushPromises()
      expect(manifestReads()).toHaveLength(2) // the same file failing again: no repeated reads

      vi.setSystemTime(Date.now() + 31 * MINUTE) // the computer slept past the timer
      w.find('img.scan-view__image').element.dispatchEvent(new Event('error'))
      await flushPromises()
      expect(manifestReads()).toHaveLength(3)
      expect(w.find('[data-testid="assets-changed"]').exists()).toBe(false)
    })

    it('needs no refresh for a public document', async () => {
      await open()
      vi.advanceTimersByTime(60 * MINUTE)
      await flushPromises()
      expect(manifestReads()).toHaveLength(1)
    })
  })

  describe('page files replaced by a re-import (#595)', () => {
    const MINUTE = 60 * 1000
    /** The manifest with each asset URL at revision `rev`, signed with `token` when given. */
    const revised = (rev: (pageId: string) => string, token?: string, expiresIn = 30 * MINUTE) => ({
      ...MANIFEST,
      access_expires_at: token ? new Date(Date.now() + expiresIn).toISOString() : null,
      pages: MANIFEST.pages.map(p => {
        const url = (u: string | null) => u && `${u}?v=${rev(p.page_id)}${token ? `&access=${token}` : ''}`
        return { ...p, image_url: url(p.image_url), layout_url: url(p.layout_url), thumbnail_url: url(p.thumbnail_url) }
      })
    })
    const manifestReads = () => calls.filter(c => c.url.pathname === `/api/documents/${DOC}/pages`)
    const r1 = () => 'r1'
    const lineCount = (w: VueWrapper) => w.findAll('polygon.scan-line').length

    beforeEach(() => { vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] }) })
    afterEach(() => { vi.useRealTimers() })

    async function openRevised (manifest: unknown, props: Record<string, unknown> = {}) {
      wrapper = mount(DocumentImagePane, {
        props: { documentId: DOC, pageId: 'p1', ...props },
        global: { plugins: [[Quasar, {}]] },
        attachTo: document.body
      })
      await flushPromises()
      manifestReads()[0].answer(manifest)
      await flushPromises()
      await answerLayout('p1')
      loadImage(wrapper)
      await flushPromises()
      return wrapper
    }

    it('renews signed URLs of unchanged files and keeps the page, its lines and its layout', async () => {
      const w = await openRevised(revised(r1, 't1'), { collectionId: 'col-1' })
      const before = lineCount(w)
      vi.advanceTimersByTime(28 * MINUTE + 1)
      await flushPromises()
      manifestReads()[1].answer(revised(r1, 't2'))
      await flushPromises()
      loadImage(w) // the same file by its renewed signature
      await flushPromises()

      expect(w.find('img.scan-view__image').attributes('src')).toMatch(/p1\/image\?v=r1&access=t2$/)
      expect(lineCount(w)).toBe(before)
      expect(before).toBeGreaterThan(0)
      expect(calls.filter(c => c.url.pathname.endsWith('/layout'))).toHaveLength(1) // not read again
      expect(w.emitted('assetsChanged')).toBeUndefined()
    })

    it('asks for a reload, and shows no scan or lines, when a signed refresh names replaced files', async () => {
      const w = await openRevised(revised(r1, 't1'), { collectionId: 'col-1' })
      vi.advanceTimersByTime(28 * MINUTE + 1)
      await flushPromises()
      // Only another page's layout was replaced: the open document is still stopped as a whole.
      manifestReads()[1].answer(revised(id => (id === 'p2' ? 'r2' : 'r1'), 't2'))
      await flushPromises()

      expect(w.emitted('assetsChanged')).toHaveLength(1)
      expect(w.find('[data-testid="assets-changed"]').text()).toContain('Reload the document')
      expect(w.find('img.scan-view__image').exists()).toBe(false)
      expect(lineCount(w)).toBe(0)
      expect(await (w.vm as unknown as { focus: (r: object) => Promise<boolean> }).focus({ pageId: 'p2', lineIds: ['p2-l1'] })).toBe(false)
      expect(calls.filter(c => c.url.pathname.endsWith('/p2/layout'))).toHaveLength(0)
      vi.advanceTimersByTime(60 * MINUTE)
      await flushPromises()
      expect(manifestReads()).toHaveLength(2) // no more refreshes
    })

    it('drops a focus request waiting for a layout that answers 410, and asks for a reload', async () => {
      const w = await openRevised(revised(r1))
      const pane = w.vm as unknown as { focus: (r: object) => Promise<boolean> }
      const waiting = pane.focus({ pageId: 'p2', lineIds: ['p2-l1'] })
      await flushPromises()
      callTo(`/api/documents/${DOC}/pages/p2/layout`)!.answer({ detail: 'replaced' }, 410)
      await flushPromises()

      expect(await waiting).toBe(false)
      expect(w.emitted('assetsChanged')).toHaveLength(1)
      expect(w.find('[data-testid="assets-changed"]').exists()).toBe(true)
    })

    it('finds a public document\'s replaced scan through the manifest when its image fails', async () => {
      const w = await openRevised(revised(r1))
      w.find('img.scan-view__image').element.dispatchEvent(new Event('error')) // the old URL: 410
      await flushPromises()
      expect(manifestReads()).toHaveLength(2)
      manifestReads()[1].answer(revised(id => (id === 'p1' ? 'r2' : 'r1')))
      await flushPromises()

      expect(w.emitted('assetsChanged')).toHaveLength(1)
      expect(w.find('img.scan-view__image').exists()).toBe(false)
    })

    it('reads everything anew when the document is opened again', async () => {
      const w = await openRevised(revised(r1), { collectionId: 'col-1' })
      ;(w.vm as unknown as { markAssetsChanged: () => void }).markAssetsChanged()
      await flushPromises()
      await w.setProps({ collectionId: null })
      await flushPromises()
      manifestReads()[1].answer(revised(() => 'r2'))
      await flushPromises()

      expect(w.find('[data-testid="assets-changed"]').exists()).toBe(false)
      expect(w.find('img.scan-view__image').attributes('src')).toMatch(/p1\/image\?v=r2$/)
    })
  })
})
