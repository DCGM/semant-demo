import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick, reactive, ref, shallowRef } from 'vue'

import type { DocumentPage } from 'src/generated/api'
import { createLayoutCache, replaceAssetUrls, type LayoutCache } from 'src/features/documents/scan/pageAssets'
import { parsePageLayout, type PageLayout } from 'src/features/documents/scan/pageLayout'
import { NOTICES, useTextScanSync, type SyncChunk } from 'src/features/documents/correspondence/useTextScanSync'
import DocumentTextPane from 'src/features/documents/viewer/DocumentTextPane.vue'
import { revealDelta } from 'src/features/documents/viewer/textReveal'
import { until } from './until'

// The synchronization of the text and scan panes (#544): explicit interactions only, the
// other pane moved through its smart focus, stale requests dropped, and reads bounded to
// what an interaction needs.

const page = (i: number, layout = true): DocumentPage => ({
  pageId: `p${i}`, order: i, label: String(i), imageUrl: `/img/${i}`, layoutUrl: layout ? `/layout/${i}` : null
})
const PAGES = [page(0), page(1), page(2, false), page(3)]

function layout (pageId: string, regions: string[][]): PageLayout {
  return parsePageLayout({
    schema: 'semant.page-layout',
    version: 1,
    pageId,
    regions: regions.map((lines, r) => ({
      id: `r${r}`, lines: lines.map((text, l) => ({ id: `r${r}-l${l}`, text, baseline: [[0, 10 * l], [100, 10 * l]] }))
    }))
  }, pageId)
}

const LAYOUTS: Record<string, PageLayout> = {
  p0: layout('p0', [['Nadpis'], ['První řádek', 'druhý řádek']]),
  p1: layout('p1', [['třetí řádek'], ['Na straně 1.']]),
  p3: layout('p3', [['Za stranou bez řádků.']])
}

/** c0 crosses from page 0 to page 1 (exact); c1 is on page 1 (approximate); c2 has no anchor. */
const CHUNKS: SyncChunk[] = [
  { id: 'c0', order: 0, fromPage: 0, toPage: 1, text: 'Nadpis\n\nPrvní řádek\ndruhý řádek\n\ntřetí řádek', layoutStart: { pageId: 'p0', lineId: 'r0-l0', offset: 0, match: 'exact' } },
  { id: 'c1', order: 1, fromPage: 1, toPage: 1, text: 'Na strane 1.', layoutStart: { pageId: 'p1', lineId: 'r1-l0', offset: 0, match: 'approximate' } },
  { id: 'c2', order: 2, fromPage: 3, toPage: 3, text: 'Bez kotvy.' }
]

function setup (options: { chunks?: SyncChunk[], pageChunks?: (order: number) => Promise<SyncChunk[]>, complete?: boolean, delay?: Record<string, Promise<void>> } = {}) {
  const reads: string[] = []
  const layouts = createLayoutCache(async (p, signal) => {
    reads.push(p.pageId)
    await options.delay?.[p.pageId]
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
    return LAYOUTS[p.pageId]
  })
  const chunks = shallowRef<SyncChunk[]>(options.chunks ?? CHUNKS)
  const pages = shallowRef<DocumentPage[]>(PAGES)
  const focusScan = vi.fn(() => Promise.resolve(true))
  const revealText = vi.fn()
  const read = options.pageChunks ?? (() => Promise.resolve([] as SyncChunk[]))
  const pageChunks = vi.fn(async (order: number) => ({ chunks: await read(order), complete: options.complete ?? true }))
  const sync = useTextScanSync({ pages, layouts: () => layouts, chunks, pageChunks, focusScan, revealText })
  return { sync, reads, focusScan, revealText, pageChunks, chunks, pages }
}

describe('useTextScanSync', () => {
  it('shows a text range on every line of every page it covers and focuses its beginning', async () => {
    const { sync, focusScan, reads } = setup()
    const text = CHUNKS[0].text
    await sync.showTextOnScan({ chunkId: 'c0', start: text.indexOf('řádek'), end: text.length })
    expect(sync.scanHighlights.value.map(h => `${h.pageId}/${h.lineId}`)).toEqual(['p0/r1-l0', 'p0/r1-l1', 'p1/r0-l0'])
    expect(sync.scanHighlights.value[0]).toMatchObject({ start: 6, end: 11, approximate: false })
    // The beginning only: the first page, its lines, the first line's part.
    expect(focusScan).toHaveBeenCalledTimes(1)
    expect(focusScan).toHaveBeenCalledWith({ pageId: 'p0', lineIds: ['r1-l0', 'r1-l1'], start: 6, end: undefined })
    expect(sync.notice.value).toBe('')
    // Only the pages of the chunk were read, never the page without a layout or later ones.
    expect(reads).toEqual(['p0', 'p1'])
  })

  it('keeps cited lines across scan/text interactions and page navigation, but clears on dismiss', async () => {
    const { sync, focusScan } = setup()
    await sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length })
    expect(sync.citationScanHighlights.value.map(h => `${h.pageId}/${h.lineId}`))
      .toEqual(['p0/r0-l0', 'p0/r1-l0', 'p0/r1-l1', 'p1/r0-l0'])
    expect(focusScan).toHaveBeenCalledTimes(1)
    await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
    expect(sync.scanHighlights.value).toHaveLength(1)
    expect(sync.citationScanHighlights.value).toHaveLength(4)
    await sync.showLineInText({ pageId: 'p1', lineId: 'r1-l0' })
    expect(sync.textFocus.value?.range.chunkId).toBe('c1')
    expect(sync.citationScanHighlights.value).toHaveLength(4)
    await sync.onScanPage(PAGES[1], 1)
    expect(sync.citationScanHighlights.value.some(h => h.pageId === 'p1')).toBe(true)
    sync.clearCitationScan()
    expect(sync.citationScanHighlights.value).toEqual([])
  })

  it('draws a citation still loading, but does not move the scan after a newer interaction or without focus (#891)', async () => {
    let release: () => void = () => undefined
    const slow = new Promise<void>(resolve => { release = resolve })
    const { sync, focusScan } = setup({ delay: { p0: slow } })
    const citation = sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length })
    await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: 3 })
    expect(focusScan).toHaveBeenCalledTimes(1)
    release()
    await citation
    expect(sync.citationScanHighlights.value).toHaveLength(4)
    expect(focusScan).toHaveBeenCalledTimes(1)
    expect(focusScan).toHaveBeenLastCalledWith(expect.objectContaining({ pageId: 'p1' }))

    // An owner that knows the reader acted meanwhile asks for the outline alone.
    const other = setup()
    await other.sync.showCitationOnScan({ chunkId: 'c2', start: 0, end: CHUNKS[2].text.length }, { focus: false })
    expect(other.sync.notice.value).toBe('')
    await other.sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length }, { focus: false })
    expect(other.sync.citationScanHighlights.value).toHaveLength(4)
    expect(other.focusScan).not.toHaveBeenCalled()
  })

  it('moves from approximate to exact citations without precision notices, and reports missing correspondence', async () => {
    const { sync, pages } = setup()
    await sync.showCitationOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
    expect(sync.citationScanHighlights.value).toEqual([
      { pageId: 'p1', lineId: 'r1-l0', start: undefined, end: undefined, approximate: true }
    ])
    expect(sync.notice.value).toBe('')
    await sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length })
    expect(sync.citationScanHighlights.value).toHaveLength(4)
    expect(sync.notice.value).toBe('')
    await sync.showCitationOnScan({ chunkId: 'c2', start: 0, end: CHUNKS[2].text.length })
    expect(sync.citationScanHighlights.value).toEqual([])
    expect(sync.notice.value).toBe(NOTICES.noScanPlace)
    sync.clearCitationScan()
    expect(sync.notice.value).toBe('')
    pages.value = []
    await nextTick()
    await sync.showCitationOnScan({ chunkId: 'c2', start: 0, end: CHUNKS[2].text.length })
    expect(sync.notice.value).toBe('')
  })

  it('highlights exact sub-lines and approximate whole lines without exposing precision', async () => {
    const { sync } = setup()
    const len = CHUNKS[0].text.length
    await sync.showTextOnScan({ chunkId: 'c0', start: len - 3, end: len + 4 })
    expect(sync.scanHighlights.value).toEqual([
      { pageId: 'p1', lineId: 'r0-l0', start: 8, end: 11, approximate: false },
      { pageId: 'p1', lineId: 'r1-l0', start: undefined, end: undefined, approximate: true }
    ])
    expect(sync.notice.value).toBe('')
    await sync.showTextOnScan({ chunkId: 'c0', start: 0, end: 4 })
    expect(sync.notice.value).toBe('')
  })

  it('marks the clicked line in the text, and degrades to text only without an anchor', async () => {
    const { sync, focusScan } = setup()
    await sync.showTextOnScan({ chunkId: 'c0', start: 10, end: 10 }, { markLine: true })
    expect(sync.textFocus.value).toEqual({ range: { chunkId: 'c0', start: 8, end: 19 }, approximate: false })
    await sync.showTextOnScan({ chunkId: 'c2', start: 2, end: 2 }, { markLine: true })
    expect(sync.textFocus.value).toBeNull()
    expect(sync.scanHighlights.value).toEqual([])
    expect(sync.notice.value).toBe(NOTICES.noScanPlace)
    expect(focusScan).toHaveBeenCalledTimes(1)
  })

  it('finds a clicked scan line in the text at the word clicked, from the chunks shown first', async () => {
    const { sync, revealText, pageChunks } = setup()
    await sync.showLineInText({ pageId: 'p0', lineId: 'r1-l1', offset: 6 })
    expect(sync.textFocus.value).toEqual({ range: { chunkId: 'c0', start: 20, end: 31 }, approximate: false })
    expect(revealText).toHaveBeenCalledWith({ chunkId: 'c0', start: 26 })
    expect(pageChunks).not.toHaveBeenCalled()
    // An approximate line still maps internally to the whole text range, without a warning.
    await sync.showLineInText({ pageId: 'p1', lineId: 'r1-l0', offset: 3 })
    expect(sync.textFocus.value).toEqual({ range: { chunkId: 'c1', start: 0, end: 12 }, approximate: true })
    expect(revealText).toHaveBeenLastCalledWith({ chunkId: 'c1', start: 0 })
    expect(sync.notice.value).toBe('')
    await sync.showLineInText({ pageId: 'p0', lineId: 'r1-l1', offset: 6 })
    expect(sync.notice.value).toBe('')
  })

  it('reads the page chunks when the line is not in the text shown, and says when no chunk has it', async () => {
    const { sync, revealText, pageChunks } = setup({ chunks: [CHUNKS[0]], pageChunks: (order) => Promise.resolve(order === 1 ? [CHUNKS[1]] : []) })
    await sync.showLineInText({ pageId: 'p1', lineId: 'r1-l0' })
    expect(pageChunks).toHaveBeenCalledWith(1)
    expect(revealText).toHaveBeenCalledWith({ chunkId: 'c1', start: 0 })
    await sync.showLineInText({ pageId: 'p3', lineId: 'r0-l0' })
    expect(sync.textFocus.value).toBeNull()
    expect(sync.notice.value).toBe(NOTICES.lineNotInText)
  })

  it('gives a click on a line shared by two chunks to the chunk holding the word clicked', async () => {
    // Page 1's first line "třetí řádek": chunk a ends after "třetí ", chunk b begins at "řádek".
    const a: SyncChunk = { id: 'a', order: 0, fromPage: 0, toPage: 1, text: 'druhý řádek\n\ntřetí ', layoutStart: { pageId: 'p0', lineId: 'r1-l1', offset: 0, match: 'exact' } }
    const b: SyncChunk = { id: 'b', order: 1, fromPage: 1, toPage: 1, text: 'řádek', layoutStart: { pageId: 'p1', lineId: 'r0-l0', offset: 6, match: 'exact' } }
    const { sync, revealText } = setup({ chunks: [a, b] })
    await sync.showLineInText({ pageId: 'p1', lineId: 'r0-l0', offset: 6 })
    expect(sync.textFocus.value).toEqual({ range: { chunkId: 'b', start: 0, end: 5 }, approximate: false })
    expect(revealText).toHaveBeenLastCalledWith({ chunkId: 'b', start: 0 })
    await sync.showLineInText({ pageId: 'p1', lineId: 'r0-l0', offset: 0 })
    expect(revealText).toHaveBeenLastCalledWith({ chunkId: 'a', start: a.text.indexOf('třetí') })
    // Without the word clicked, the whole line from its first chunk.
    await sync.showLineInText({ pageId: 'p1', lineId: 'r0-l0' })
    expect(sync.textFocus.value?.range.chunkId).toBe('a')
  })

  it('does not call a line missing when the page has more chunks than could be read', async () => {
    const { sync } = setup({ chunks: [], complete: false })
    await sync.showLineInText({ pageId: 'p3', lineId: 'r0-l0' })
    expect(sync.textFocus.value).toBeNull()
    expect(sync.notice.value).toBe(NOTICES.lineLookupIncomplete)
  })

  it('goes to the first text of a page even when only a later passage of it is shown', async () => {
    // Page 1 holds the end of c0, then c1; a deep link has shown only c1.
    const { sync, revealText, pageChunks } = setup({ chunks: [CHUNKS[1]], pageChunks: (order) => Promise.resolve(order === 1 ? CHUNKS.slice(0, 2) : []) })
    await sync.onScanPage(PAGES[1], 1)
    expect(pageChunks).toHaveBeenCalledWith(1)
    expect(revealText).toHaveBeenCalledWith({ chunkId: 'c0', start: CHUNKS[0].text.indexOf('třetí') })
  })

  it('drops an interaction overtaken by a newer one: a slow layout never moves a pane later', async () => {
    let release: () => void = () => undefined
    const slow = new Promise<void>(resolve => { release = resolve })
    const onPage3 = { ...CHUNKS[2], text: 'Za stranou bez řádků.', layoutStart: { pageId: 'p3', lineId: 'r0-l0', offset: 0, match: 'exact' as const } }
    const { sync, focusScan, revealText } = setup({ chunks: [...CHUNKS.slice(0, 2), onPage3], delay: { p3: slow } })
    const first = sync.showTextOnScan({ chunkId: 'c2', start: 0, end: 3 })
    await sync.showTextOnScan({ chunkId: 'c0', start: 0, end: 3 })
    release()
    await first
    expect(focusScan).toHaveBeenCalledTimes(1)
    expect(focusScan).toHaveBeenCalledWith(expect.objectContaining({ pageId: 'p0' }))
    expect(sync.scanHighlights.value.map(h => h.pageId)).toEqual(['p0'])
    // Cancelling (the reader scrolls the text) drops a pending one too.
    const pending = sync.showLineInText({ pageId: 'p1', lineId: 'r1-l0' })
    sync.cancel()
    await pending
    expect(revealText).not.toHaveBeenCalled()
  })

  it('follows page navigation in the scan viewer to the page text, but not its own focus requests', async () => {
    const { sync, revealText, focusScan } = setup()
    // The text asks the scan viewer to open page 1; the viewer reports the page change.
    focusScan.mockImplementation(async () => { await sync.onScanPage(PAGES[1], 1); return true })
    await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: 2 })
    expect(revealText).not.toHaveBeenCalled()
    expect(sync.currentPageId.value).toBe('p1')
    // The reader goes to page 0 in the scan viewer: the text follows to its first text.
    await sync.onScanPage(PAGES[0], 0)
    expect(revealText).toHaveBeenCalledWith({ chunkId: 'c0', start: 0 })
    // Initial pages (before a deep link is handled) are not followed.
    revealText.mockClear()
    await sync.onScanPage(PAGES[1], 1, { follow: false })
    expect(revealText).not.toHaveBeenCalled()
  })

  it('falls back to the stored page range for a page without line positions', async () => {
    const { sync, revealText } = setup()
    await sync.onScanPage(PAGES[3], 3)
    expect(revealText).toHaveBeenCalledWith({ chunkId: 'c2', start: 0 })
    expect(sync.notice.value).toBe(NOTICES.coarsePage)
    const empty = setup({ chunks: [] })
    await empty.sync.onScanPage(PAGES[3], 3)
    expect(empty.sync.notice.value).toBe(NOTICES.pageWithoutText)
  })

  it('marks page starts and the current page in the chunks near the page shown', async () => {
    const { sync, reads } = setup()
    await sync.onScanPage(PAGES[1], 1, { follow: false })
    await until(() => sync.pageMarks.value.c1)
    const c0 = CHUNKS[0].text
    expect(sync.pageMarks.value.c0).toEqual({
      range: { start: c0.indexOf('třetí'), end: c0.length },
      breaks: [
        { offset: 0, pageId: 'p0', label: 'Page 0', approximate: false },
        { offset: c0.indexOf('třetí'), pageId: 'p1', label: 'Page 1', approximate: false }
      ]
    })
    expect(sync.pageMarks.value.c1).toEqual({ range: { start: 0, end: 12 }, breaks: [] })
    // Pages 0 and 1 only, never page 3 two pages away.
    expect(reads.sort()).toEqual(['p0', 'p1'])
  })

  it('reports a layout that fails to load, and forgets everything with another document', async () => {
    const pages = ref<DocumentPage[]>(PAGES)
    const layouts = createLayoutCache(() => Promise.reject(new Error('offline')))
    const sync = useTextScanSync({
      pages,
      layouts: () => layouts,
      chunks: shallowRef(CHUNKS),
      pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
      focusScan: () => Promise.resolve(true),
      revealText: () => undefined
    })
    await sync.showTextOnScan({ chunkId: 'c0', start: 0, end: 2 })
    expect(sync.notice.value).toBe(NOTICES.layoutFailed)
    pages.value = []
    await nextTick()
    expect(sync.notice.value).toBe('')
    expect(sync.available.value).toBe(false)
  })

  describe('a manifest read again after a re-import (#595)', () => {
    // Page p1 re-imported: the line `r1-l0` is now split in two (`r1-l0`, `r1-l1`).
    const NEW_P1 = layout('p1', [['třetí řádek'], ['Na', 'straně 1.']])
    const revised = (v: string): DocumentPage[] => PAGES.map(p => ({
      ...p, layoutUrl: p.layoutUrl && `${p.layoutUrl}?v=${v}&access=t`
    }))

    function setupRevised (pages: { value: DocumentPage[] }) {
      const layouts = createLayoutCache(async p => p.layoutUrl?.includes('v=r2') && p.pageId === 'p1' ? NEW_P1 : LAYOUTS[p.pageId])
      return useTextScanSync({
        pages: pages as never,
        layouts: () => layouts,
        chunks: shallowRef(CHUNKS),
        pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
        focusScan: () => Promise.resolve(true),
        revealText: () => undefined
      })
    }
    const highlighted = (sync: ReturnType<typeof setupRevised>) => sync.scanHighlights.value.map(h => h.lineId)

    it('maps a text range on the new lines, not the old ones', async () => {
      const pages = shallowRef(revised('r1'))
      const sync = setupRevised(pages)
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(highlighted(sync)).toEqual(['r1-l0'])

      replaceAssetUrls(pages.value, revised('r2')) // the URLs change in place
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1'])
    })

    it('drops the old maps and lines at once when the shown pages are reactive', async () => {
      const pages = shallowRef(reactive(revised('r1'))) // as an owner holds the pane's pages
      const sync = setupRevised(pages)
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(sync.maps.value.has('c1')).toBe(true)

      replaceAssetUrls(pages.value, revised('r2'))
      await nextTick()
      expect(sync.maps.value.has('c1')).toBe(false)
      expect(highlighted(sync)).toEqual([])
    })

    it('maps onto a layout a re-import added to a page that had none', async () => {
      const pages = shallowRef(revised('r1').map(p => p.pageId === 'p1' ? { ...p, layoutUrl: null } : p))
      const sync = setupRevised(pages)
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(highlighted(sync)).toEqual([])
      expect(sync.maps.value.get('c1')).toBe('missing_layout')

      replaceAssetUrls(pages.value, revised('r2'))
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1'])
    })

    it('never applies a layout of the old file that arrives after the refresh', async () => {
      let release: () => void = () => undefined
      const slow = new Promise<void>(resolve => { release = resolve })
      const requested: string[] = []
      const layouts = createLayoutCache(async p => {
        const url = p.layoutUrl ?? ''
        requested.push(url)
        if (url.includes('v=r1') && p.pageId === 'p1') await slow
        return url.includes('v=r2') && p.pageId === 'p1' ? NEW_P1 : LAYOUTS[p.pageId]
      })
      const pages = shallowRef(reactive(revised('r1'))) // as an owner holds the pane's pages
      const focusScan = vi.fn((request: unknown) => Promise.resolve(request !== undefined))
      const sync = useTextScanSync({
        pages,
        layouts: () => layouts,
        chunks: shallowRef(CHUNKS),
        pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
        focusScan,
        revealText: () => undefined
      })
      const shown = sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      const cited = sync.showCitationOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      await until(() => requested.some(u => u.includes('/layout/1?v=r1'))) // both wait for p1's r1 layout
      expect(requested.some(u => u.includes('/layout/1?v=r1'))).toBe(true)
      replaceAssetUrls(pages.value, revised('r2'))
      await nextTick()
      release()
      await shown
      await cited

      // Both finish from the new file: nothing of the old one is shown or focused.
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1'])
      expect(sync.citationScanHighlights.value.map(h => h.lineId)).toEqual(['r1-l0', 'r1-l1'])
      expect(focusScan.mock.calls.map(([request]) => (request as { lineIds: string[] }).lineIds))
        .not.toContainEqual(['r1-l0'])
      expect(sync.maps.value.has('c1')).toBe(true)
      // The next interaction maps onto the new file.
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1'])
    })

    it('a mapping begun before the refresh is built again from the new file, without a reactive refresh', async () => {
      let release: () => void = () => undefined
      const slow = new Promise<void>(resolve => { release = resolve })
      const requested: string[] = []
      const layouts = createLayoutCache(async p => {
        const url = p.layoutUrl ?? ''
        requested.push(url)
        if (url.includes('v=r1') && p.pageId === 'p1') await slow
        return url.includes('v=r2') && p.pageId === 'p1' ? NEW_P1 : LAYOUTS[p.pageId]
      })
      const pages = shallowRef(revised('r1'))
      const sync = useTextScanSync({
        pages,
        layouts: () => layouts,
        chunks: shallowRef(CHUNKS),
        pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
        focusScan: () => Promise.resolve(true),
        revealText: () => undefined
      })
      const first = sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      await until(() => requested.some(u => u.includes('/layout/1?v=r1'))) // p1 (r1) waiting
      expect(requested.some(u => u.includes('/layout/1?v=r1'))).toBe(true)
      replaceAssetUrls(pages.value, revised('r2'))
      // A citation mapped meanwhile notices the new revision of p1 and drops the maps.
      await sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length }, { focus: false })
      release()
      await first
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1']) // the new split line, not the old one
      expect(sync.maps.value.has('c1')).toBe(true)
    })

    it('drops a citation\'s notice with its outline', async () => {
      const pages = shallowRef(reactive(revised('r1'))) // as an owner holds the pane's pages
      const sync = setupRevised(pages)
      await sync.showCitationOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length + 20 })
      expect(sync.notice.value).toBe(NOTICES.partial)
      expect(sync.citationScanHighlights.value).not.toEqual([])

      replaceAssetUrls(pages.value, revised('r2'))
      await nextTick()
      expect(sync.citationScanHighlights.value).toEqual([])
      expect(sync.notice.value).toBe('')
    })

    /** A sync whose p1 r1 layout waits for `release`; `requested` lists the layout URLs read. */
    function setupSlow (pages: { value: DocumentPage[] }, chunks = CHUNKS) {
      let release: () => void = () => undefined
      const slow = new Promise<void>(resolve => { release = resolve })
      const requested: string[] = []
      const layouts = createLayoutCache(async p => {
        const url = p.layoutUrl ?? ''
        requested.push(url)
        if (url.includes('v=r1') && p.pageId === 'p1') await slow
        return url.includes('v=r2') && p.pageId === 'p1' ? NEW_P1 : LAYOUTS[p.pageId]
      })
      const focusScan = vi.fn((request: unknown) => Promise.resolve(request !== undefined))
      const sync = useTextScanSync({
        pages: pages as never,
        layouts: () => layouts,
        chunks: shallowRef(chunks),
        pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
        focusScan,
        revealText: () => undefined
      })
      const waiting = async () => {
        await until(() => requested.some(u => u.includes('/layout/1?v=r1')))
        expect(requested.some(u => u.includes('/layout/1?v=r1'))).toBe(true)
      }
      return { sync, focusScan, release: () => release(), waiting }
    }
    const WHOLE_C1 = { chunkId: 'c1', start: 0, end: CHUNKS[1].text.length }
    /** c1 and the start of c2, which has no anchor: only part is found (a partial notice). */
    const BEYOND_C1 = { chunkId: 'c1', start: 0, end: CHUNKS[1].text.length + 5 }

    it('a map whose layout changed while it was read is built again, with nothing else running', async () => {
      const pages = shallowRef(revised('r1'))
      const { sync, release, waiting } = setupSlow(pages)
      const shown = sync.showTextOnScan(WHOLE_C1)
      await waiting()
      replaceAssetUrls(pages.value, revised('r2'))
      release()
      await shown
      expect(highlighted(sync)).toEqual(['r1-l0', 'r1-l1'])
    })

    it('never focuses the old lines, whenever the URLs change while the layout arrives', async () => {
      for (let ticks = 0; ticks <= 30; ticks++) {
        const pages = shallowRef(reactive(revised('r1')))
        const { sync, focusScan, release, waiting } = setupSlow(pages)
        const focused: { url: string, lineIds: string[] }[] = []
        focusScan.mockImplementation(request => {
          focused.push({ url: pages.value[1].layoutUrl ?? '', lineIds: (request as { lineIds: string[] }).lineIds })
          return Promise.resolve(true)
        })
        const shown = sync.showTextOnScan(WHOLE_C1)
        await waiting()
        release()
        for (let i = 0; i < ticks; i++) await Promise.resolve()
        replaceAssetUrls(pages.value, revised('r2'))
        await shown
        await nextTick()
        // Old lines focused after the URLs changed (focused before, they were the current ones).
        const stale = focused.filter(f => f.url.includes('v=r2') && f.lineIds.join() === 'r1-l0')
        expect(stale, `after ${ticks} ticks`).toEqual([])
        expect([[], ['r1-l0', 'r1-l1']], `after ${ticks} ticks`).toContainEqual(highlighted(sync))
      }
    })

    it('a line clicked on the new scan is found in the text while its old layout was being read', async () => {
      const pages = shallowRef(revised('r1'))
      const { sync, release, waiting } = setupSlow(pages, [CHUNKS[1]])
      // `r1-l1` exists only in the new layout of p1 (the old one has the line whole).
      const clicked = sync.showLineInText({ pageId: 'p1', lineId: 'r1-l1' })
      await waiting()
      replaceAssetUrls(pages.value, revised('r2'))
      release()
      await clicked
      expect(sync.notice.value).toBe('')
      expect(sync.textFocus.value?.range).toMatchObject({ chunkId: 'c1', start: 3 })
    })

    it('a citation shown after the refresh owns its notice, also before the watch runs', async () => {
      for (const reactivePages of [false, true]) {
        const pages = shallowRef(reactivePages ? reactive(revised('r1')) : revised('r1'))
        const sync = setupRevised(pages)
        await sync.showTextOnScan(WHOLE_C1)
        replaceAssetUrls(pages.value, revised('r2'))
        await sync.showCitationOnScan(BEYOND_C1)
        expect(sync.notice.value, `reactive: ${reactivePages}`).toBe(NOTICES.partial)
        sync.clearCitationScan()
        expect(sync.notice.value, `reactive: ${reactivePages}`).toBe('')
      }
    })

    it('drops the text focus and notice made from the old lines', async () => {
      const pages = shallowRef(reactive(revised('r1')))
      const sync = setupRevised(pages)
      await sync.showTextOnScan(BEYOND_C1, { markLine: true })
      expect(sync.notice.value).toBe(NOTICES.partial)
      expect(sync.textFocus.value).not.toBeNull()

      replaceAssetUrls(pages.value, revised('r2'))
      await nextTick()
      expect(sync.notice.value).toBe('')
      expect(sync.textFocus.value).toBeNull()
    })

    /** Layout reads that wait until their `page@revision` is opened. */
    function gatedLayouts (layoutFor: (pageId: string, revision: string) => PageLayout) {
      type Gate = { open: () => void, opened: Promise<void> }
      const gates = new Map<string, Gate>()
      const requested: string[] = []
      const keyOf = (p: DocumentPage) => `${p.pageId}@${/v=(r\d)/.exec(p.layoutUrl ?? '')?.[1] ?? ''}`
      const gate = (key: string) => {
        let open: () => void = () => undefined
        const opened = new Promise<void>(resolve => { open = resolve })
        gates.set(key, { open, opened })
      }
      const layouts = createLayoutCache(async p => {
        const key = keyOf(p)
        requested.push(key)
        await gates.get(key)?.opened
        return layoutFor(p.pageId, key.split('@')[1])
      })
      const open = (key: string) => gates.get(key)?.open()
      const asked = async (...keys: string[]) => {
        await until(() => keys.every(k => requested.includes(k)))
        expect(requested).toEqual(expect.arrayContaining(keys))
      }
      return { layouts, gate, open, asked }
    }
    const syncOn = (pages: { value: DocumentPage[] }, layouts: LayoutCache, chunks = CHUNKS) => useTextScanSync({
      pages: pages as never,
      layouts: () => layouts,
      chunks: shallowRef(chunks),
      pageChunks: () => Promise.resolve({ chunks: [], complete: true }),
      focusScan: () => Promise.resolve(true),
      revealText: () => undefined
    })
    /** Only p1 re-imported (r2); p0 and p3 keep their files. */
    const onlyP1 = (v: string) => revised('r1').map(p => p.pageId === 'p1' ? { ...p, layoutUrl: `/layout/1?v=${v}&access=t` } : p)
    const p1Revised = (pageId: string, revision: string) => pageId === 'p1' && revision === 'r2' ? NEW_P1 : LAYOUTS[pageId]

    it('a map read before a page\'s re-import is not taken as current when another map reads the new file', async () => {
      for (let ticks = 0; ticks <= 15; ticks++) {
        const pages = shallowRef(reactive(revised('r1')))
        const { layouts, gate, open, asked } = gatedLayouts(p1Revised)
        const sync = syncOn(pages, layouts)
        await sync.showTextOnScan(WHOLE_C1) // c1 mapped from p1 r1
        expect(highlighted(sync)).toEqual(['r1-l0'])
        gate('p0@r1')
        const cited = sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length }, { focus: false })
        await asked('p0@r1')
        open('p0@r1') // c0 goes on to read p1: r1 or, replaced meanwhile, r2
        for (let i = 0; i < ticks; i++) await Promise.resolve()
        replaceAssetUrls(pages.value, onlyP1('r2'))
        await cited
        await nextTick()
        expect(highlighted(sync), `after ${ticks} ticks`).toEqual([]) // drawn from p1 r1
        await sync.showTextOnScan(WHOLE_C1)
        expect(highlighted(sync), `after ${ticks} ticks`).toEqual(['r1-l0', 'r1-l1'])
      }
    })

    it('a map still reading a page\'s old file is built again when another map reads the new file', async () => {
      for (let ticks = 0; ticks <= 15; ticks++) {
        const pages = shallowRef(reactive(revised('r1')))
        const { layouts, gate, open, asked } = gatedLayouts(p1Revised)
        const sync = syncOn(pages, layouts)
        gate('p0@r1')
        gate('p1@r1')
        const shown = sync.showTextOnScan(WHOLE_C1)
        const cited = sync.showCitationOnScan({ chunkId: 'c0', start: 0, end: CHUNKS[0].text.length }, { focus: false })
        await asked('p0@r1', 'p1@r1')
        open('p0@r1')
        for (let i = 0; i < ticks; i++) await Promise.resolve()
        replaceAssetUrls(pages.value, onlyP1('r2'))
        open('p1@r1')
        await shown
        await cited
        await nextTick()
        expect(highlighted(sync), `after ${ticks} ticks`).toEqual(['r1-l0', 'r1-l1'])
        expect(sync.maps.value.get('c1'), `after ${ticks} ticks`).toMatchObject({ pieces: [{ lineId: 'r1-l0' }, { lineId: 'r1-l1' }] })
      }
    })

    describe('a line clicked while another chunk of its page is mapped', () => {
      // `Alpha beta` is one line of p1 shared by cA (`Alpha`) and cB (`beta` and p2); the click
      // is on `beta`, so cA's hit is only a fallback. The re-import (r2) shortens that line to
      // `Al`: cB no longer has it, and cA only approximately.
      const P1_R1 = layout('p1', [['Alpha beta']])
      const P1_R2 = layout('p1', [['Al']])
      const P2 = layout('p2', [['gamma delta']])
      const SHARED: SyncChunk[] = [
        { id: 'cA', order: 0, fromPage: 1, toPage: 1, text: 'Alpha', layoutStart: { pageId: 'p1', lineId: 'r0-l0', offset: 0, match: 'exact' } },
        { id: 'cB', order: 1, fromPage: 1, toPage: 2, text: 'beta\ngamma delta', layoutStart: { pageId: 'p1', lineId: 'r0-l0', offset: 6, match: 'exact' } }
      ]
      const sharedPages = (p1: string): DocumentPage[] => [0, 1, 2].map(i => ({
        pageId: `p${i}`,
        order: i,
        label: String(i),
        imageUrl: `/img/${i}`,
        layoutUrl: i === 0 ? null : `/layout/${i}?v=${i === 1 ? p1 : 'r1'}&access=t`
      }))
      const layoutFor = (pageId: string, revision: string) => pageId === 'p2' ? P2 : revision === 'r2' ? P1_R2 : P1_R1
      const CLICK = { pageId: 'p1', lineId: 'r0-l0', offset: 7 }

      async function clickOn (p1: string) {
        const { layouts } = gatedLayouts(layoutFor)
        const sync = syncOn(shallowRef(sharedPages(p1)), layouts, SHARED)
        await sync.showLineInText(CLICK)
        return { focus: sync.textFocus.value, notice: sync.notice.value }
      }

      it('never shows the fallback found in the old file', async () => {
        const expected = await clickOn('r2') // what the click finds on the new file
        expect(expected).not.toEqual(await clickOn('r1'))
        // Nor cA's fallback on the old file, which an old search kept.
        expect(expected.focus).not.toEqual({ range: { chunkId: 'cA', start: 0, end: 5 }, approximate: false })
        for (const reactivePages of [false, true]) {
          for (let ticks = 0; ticks <= 12; ticks++) {
            const pages = shallowRef(reactivePages ? reactive(sharedPages('r1')) : sharedPages('r1'))
            const { layouts, gate, open, asked } = gatedLayouts(layoutFor)
            const sync = syncOn(pages, layouts, SHARED)
            gate('p2@r1')
            const clicked = sync.showLineInText(CLICK)
            await asked('p2@r1') // cA mapped (its hit a fallback), cB waits for p2
            replaceAssetUrls(pages.value, sharedPages('r2'))
            for (let i = 0; i < ticks; i++) await Promise.resolve()
            open('p2@r1')
            await clicked
            await nextTick()
            expect({ focus: sync.textFocus.value, notice: sync.notice.value }, `reactive ${reactivePages}, ${ticks} ticks`).toEqual(expected)
          }
        }
      })
    })

    it('keeps the maps when the URLs are only signed again', async () => {
      const pages = shallowRef(reactive(revised('r1'))) // as an owner holds the pane's pages
      const sync = setupRevised(pages)
      await sync.showTextOnScan({ chunkId: 'c1', start: 0, end: CHUNKS[1].text.length })
      replaceAssetUrls(pages.value, PAGES.map(p => ({ ...p, layoutUrl: p.layoutUrl && `${p.layoutUrl}?v=r1&access=t2` })))
      await nextTick()
      expect(sync.maps.value.has('c1')).toBe(true)
      expect(highlighted(sync)).toEqual(['r1-l0'])
    })
  })
})

describe('revealDelta (smart focus in the text)', () => {
  const view = { top: 100, bottom: 700 }
  it('does not move a target visible with its margin', () => {
    expect(revealDelta({ top: 300, bottom: 320 }, view)).toBe(0)
    expect(revealDelta({ top: 148, bottom: 168 }, view)).toBe(0)
  })
  it('moves a target near an edge by the least distance, and an unseen one to the middle', () => {
    expect(revealDelta({ top: 120, bottom: 140 }, view)).toBe(-28)
    expect(revealDelta({ top: 660, bottom: 680 }, view)).toBe(28)
    expect(revealDelta({ top: 2000, bottom: 2020 }, view)).toBe(1610)
    expect(revealDelta({ top: -500, bottom: -480 }, view)).toBe(-890)
  })
  it('keeps a tall target\'s top in view', () => {
    expect(revealDelta({ top: 400, bottom: 1200 }, view)).toBe(252)
  })
})

describe('DocumentTextPane page marks', () => {
  afterEach(() => { document.body.innerHTML = '' })

  it('shows page starts and text focus without displaying OCR precision labels', async () => {
    const wrapper = mount(DocumentTextPane, {
      props: {
        chunks: [{ id: 'c', order: 0, text: 'Konec strany.\n\nNová strana.' }],
        pageMarks: { c: { range: { start: 15, end: 27 }, breaks: [{ offset: 15, pageId: 'p2', label: 'Page 2' }, { offset: 0, pageId: 'p1', label: 'Page 1', approximate: true }] } },
        activeRange: { chunkId: 'c', start: 0, end: 5 },
        activeApproximate: true
      },
      attachTo: document.body
    })
    const breaks = wrapper.findAll('.page-break')
    expect(breaks.map(b => b.attributes('aria-label'))).toEqual(['Page 1', 'Page 2'])
    expect(breaks.map(b => b.attributes('role'))).toEqual(['separator', 'separator'])
    // The labels are not text: the chunk's text content is unchanged.
    expect(wrapper.find('[data-chunk-id="c"]').text()).toBe('Konec strany.\n\nNová strana.')
    expect(wrapper.find('.page-break + .text-segment').attributes('data-start')).toBe('0')
    expect(wrapper.findAll('.is-current-page').map(s => s.text())).toEqual(['Nová strana.'])
    expect(wrapper.find('.is-active-passage').text()).toBe('Konec')
    expect(wrapper.find('.has-approximate-passage').exists()).toBe(false)
    wrapper.unmount()
  })
})
