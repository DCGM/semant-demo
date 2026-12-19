import { computed, nextTick, ref, shallowRef, watch, type Ref } from 'vue'
import type { DocumentPage } from 'src/generated/api'
import { isAbortError } from 'src/shared/api'
import type { FocusRequest, ScanHighlight, ScanTarget } from '../scan/DocumentImagePane.vue'
import { layoutRevision, type LayoutCache } from '../scan/pageAssets'
import { pageName } from '../scan/pageNavigation'
import { coversPage } from './pageChunks'
import type { ChunkPageMarks } from '../viewer/documentTextPane'
import { rangeByChunk, type ChunkRange } from '../viewer/readerOffsets'
import {
  linesForRange, mapChunk, pageBreaks, rangeOnPage, textForLine,
  type ChunkLayoutMap, type LineTarget, type MappableChunk, type NoMapReason, type TextHit
} from './layoutMap'

// Bidirectional synchronization of the text and scan panes (#544). Only explicit interactions
// move the other pane: a click or selection in the text, a click or keyboard step on a scan
// line, page navigation in the scan viewer, a deep link. Scrolling, panning and zooming are
// never followed, and each pane moves only as far as needed (smart focus: the scan viewer's
// `focus`, the text pane's `revealRange`). A newer interaction cancels an older one still
// waiting for its data, so a slow response never moves a pane afterwards.
//
// Maps (layoutMap.ts) are built for the chunks an interaction needs and for the chunks near
// the page shown, from layouts read through the scan viewer's cache: never the layouts of
// all earlier pages, and never the whole document's text.

export interface SyncChunk extends MappableChunk {
  order: number
  /** The stored page range; absent for a text-only document (#785), which has no scans. */
  fromPage?: number | null
  toPage?: number | null
}

/** The active passage in the text and whether its place is approximate. */
export interface TextFocus {
  range: ChunkRange
  approximate: boolean
}

export interface TextScanSyncOptions<T extends SyncChunk> {
  /** The manifest's pages; empty for a text-only document. */
  pages: Ref<DocumentPage[]>
  /** The layouts' cache shared with the scan viewer. */
  layouts: () => LayoutCache
  /** The chunks the text shows, in document order. */
  chunks: Ref<T[]>
  /**
   * Reads (and adds to `chunks`) the chunks whose page range includes page `order`;
   * `complete` false when the page has more than could be read.
   */
  pageChunks: (order: number) => Promise<{ chunks: T[], complete: boolean }>
  /** The scan viewer's focus request (it opens the page and focuses the lines smartly). */
  focusScan: (request: FocusRequest) => Promise<boolean>
  /** Brings a place in the text into view smartly, once the chunk is shown. */
  revealText: (at: { chunkId: string, start: number }) => void
}

export const NOTICES = {
  partial: 'Only part of this text was found on the page scans.',
  noScanPlace: 'Corresponding text could not be located in the scan.',
  lineNotInText: 'This line was not found in the document text.',
  lineLookupIncomplete: 'This line was not found in the passages read for this page; the page has more than could be searched.',
  pageWithoutText: 'No document text is known on this page.',
  coarsePage: 'The text of this page has no line positions: it is shown from the passage that covers the page.',
  layoutFailed: 'The text lines of a page could not be loaded.'
} as const

/** The layout file (`layoutRevision`) of each page read, by page id (#595). */
type Revisions = Map<string, string>

/** A chunk's map and the layout files it was made from: valid only while they are still the pages' files. */
interface BuiltMap {
  map: ChunkLayoutMap | NoMapReason
  from: Revisions
}

/** What something shown was made from: the files of each map used (two may differ for a page). */
type MadeFrom = { from: Revisions }[]

export function useTextScanSync<T extends SyncChunk> (o: TextScanSyncOptions<T>) {
  /**
   * Maps by chunk, each with the layout files it was made from. A manifest read again after a
   * re-import changes a page's layout URL in place (#595): every use checks `isCurrent`, so a
   * map of a replaced file is never used, whenever the change came; it is built again.
   */
  const built = shallowRef(new Map<string, BuiltMap>())
  /** The first line id of each page whose layout was read, for page breaks, with its file. */
  const firstLines = new Map<string, { revision: string, lineId: string | undefined }>()
  const scanHighlights = shallowRef<ScanHighlight[]>([])
  /** Evidence cited by AI, independent of the temporary text/scan navigation overlay. */
  const citationScanHighlights = shallowRef<ScanHighlight[]>([])
  const textFocus = shallowRef<TextFocus | null>(null)
  const notice = ref('')
  const currentPageId = ref<string | null>(null)
  /** The maps the navigation's highlights, text focus and notice were made from. */
  let shownFrom: MadeFrom = []
  /** The maps the citation's outline (and its notice) was made from. */
  let citedFrom: MadeFrom = []

  let interaction: AbortController | null = null
  /** How many interactions began (`interactionCount`). */
  let interactions = 0
  let citationRead: AbortController | null = null
  /** Only dismissing the citation may clear a notice produced by that citation. */
  let citationOwnsNotice = false
  let marking: AbortController | null = null
  /** The page a focus request of ours opens: the scan viewer's change to it is not followed. */
  let ownPage: string | null = null

  const pageIds = computed(() => o.pages.value.map(p => p.pageId))
  const pageIndex = computed(() => new Map(pageIds.value.map((id, i) => [id, i])))
  const available = computed(() => o.pages.value.length > 0)

  const revisionOf = (pageId: string): string | null => {
    const page = o.pages.value[pageIndex.value.get(pageId) ?? -1]
    return page ? layoutRevision(page) : null
  }
  /** Whether every layout file of `from` is still its page's file. */
  const isCurrent = (from: Revisions) => [...from].every(([pageId, revision]) => revisionOf(pageId) === revision)
  /** Whether every map of `made` is current. */
  const allCurrent = (made: MadeFrom) => made.every(m => isCurrent(m.from))
  const currentMap = (chunkId: string) => {
    const known = built.value.get(chunkId)
    return known && isCurrent(known.from) ? known : null
  }
  const firstLineOf = (pageId: string) => {
    const first = firstLines.get(pageId)
    return first && first.revision === revisionOf(pageId) ? first.lineId : undefined
  }

  /** The maps that are current, by chunk. */
  const maps = computed(() => {
    const out = new Map<string, ChunkLayoutMap | NoMapReason>()
    for (const [id, entry] of built.value) if (isCurrent(entry.from)) out.set(id, entry.map)
    return out
  })

  watch(o.pages, () => {
    cancel()
    clearCitationScan()
    marking?.abort()
    built.value = new Map()
    firstLines.clear()
    scanHighlights.value = []
    textFocus.value = null
    notice.value = ''
    shownFrom = []
  })

  // A page's layout replaced in place (#595): what was shown from the old file goes, and the
  // marks of the page shown are made again. Reads still running build from the new files.
  watch(() => o.pages.value.map(layoutRevision).join('\n'), () => {
    if (!allCurrent(shownFrom)) {
      scanHighlights.value = []
      textFocus.value = null
      if (!citationOwnsNotice) notice.value = ''
      shownFrom = []
    }
    if (!allCurrent(citedFrom)) {
      citationScanHighlights.value = []
      if (citationOwnsNotice) notice.value = ''
      citationOwnsNotice = false
      citedFrom = []
    }
    const index = currentPageId.value === null ? undefined : pageIndex.value.get(currentPageId.value)
    if (index !== undefined) void prepareMarks(index)
  })

  /** Starts an explicit interaction: the previous one, if still waiting, gives up. */
  function begin (): AbortSignal {
    interaction?.abort()
    interaction = new AbortController()
    interactions++
    return interaction.signal
  }

  /** Cancels a pending interaction (e.g. the reader started scrolling the text). */
  function cancel () {
    interaction?.abort()
    interaction = null
  }

  /** A citation is dismissed only on a new citation, document change or explicit close. */
  function clearCitationScan () {
    citationRead?.abort()
    citationRead = null
    citationScanHighlights.value = []
    citedFrom = []
    if (citationOwnsNotice) notice.value = ''
    citationOwnsNotice = false
  }

  /** Reads layouts for one map, noting the file of every page read (also one without a layout). */
  const layoutOf = (signal: AbortSignal, from: Revisions) => async (pageId: string) => {
    const page = o.pages.value[pageIndex.value.get(pageId) ?? -1]
    if (!page) return null
    const revision = layoutRevision(page)
    from.set(pageId, revision)
    if (!page.layoutUrl) return null
    const layout = await o.layouts().get(page, signal) // the file of `revision` (the cache's key)
    if (revisionOf(pageId) === revision) firstLines.set(pageId, { revision, lineId: layout.lines[0]?.id })
    return layout
  }

  /**
   * The chunk's current map, built once per set of layout files (a failed layout read rejects
   * and is tried again later). One whose files were replaced while it was built is built again.
   * Callers check `isCurrent` once more, synchronously, before they show anything: a file can be
   * replaced while they wait for this.
   */
  async function mapOf (chunk: T, signal: AbortSignal): Promise<BuiltMap> {
    for (;;) {
      const known = currentMap(chunk.id)
      if (known) return known
      const pages = o.pages.value
      const from: Revisions = new Map()
      const result = { map: await mapChunk(chunk, pageIds.value, layoutOf(signal, from)), from }
      if (signal.aborted || pages !== o.pages.value) return result
      if (isCurrent(from)) {
        built.value = new Map(built.value).set(chunk.id, result)
        return result
      }
    }
  }

  /** The parts of a range in each chunk it covers (a caret: its chunk alone). */
  function parts (range: ChunkRange): { chunk: T, start: number, end: number }[] {
    const chunks = o.chunks.value
    if (range.end <= range.start) {
      const chunk = chunks.find(c => c.id === range.chunkId)
      return chunk ? [{ chunk, start: range.start, end: range.start }] : []
    }
    const byChunk = rangeByChunk(range, chunks)
    return chunks.filter(c => byChunk[c.id]).map(c => ({ chunk: c, ...byChunk[c.id] }))
  }

  /**
   * The current maps of the chunks `range` covers, null when `signal` was aborted. Read again
   * until all are current at once, checked synchronously when the last one arrives: the caller
   * then shows them without another wait.
   */
  async function partMaps (range: ChunkRange, signal: AbortSignal) {
    for (;;) {
      const out: { part: { chunk: T, start: number, end: number }, map: ChunkLayoutMap | NoMapReason, from: Revisions }[] = []
      for (const part of parts(range)) {
        const result = await mapOf(part.chunk, signal)
        if (signal.aborted) return null
        out.push({ part, ...result })
      }
      if (allCurrent(out)) return out
    }
  }

  const failed = (signal: AbortSignal, e: unknown) => {
    if (signal.aborted || isAbortError(e)) return
    notice.value = NOTICES.layoutFailed
  }

  /**
   * Text to scan: highlights every line of `range` (on every page) and focuses the first;
   * with `markLine`, also marks the text of the line it begins in (a click in the text).
   */
  async function showTextOnScan (range: ChunkRange, { markLine = false } = {}): Promise<void> {
    if (!available.value) return
    const signal = begin()
    citationOwnsNotice = false
    try {
      let mapped
      do {
        mapped = await partMaps(range, signal)
        if (!mapped) return
      } while (!allCurrent(mapped)) // replaced while this function waited for them
      shownFrom = mapped
      const lines: (LineTarget & { approximate: boolean })[] = []
      let missing = false
      let firstMap: ChunkLayoutMap | null = null
      for (const { part, map } of mapped) {
        if (typeof map === 'string') {
          missing = true
          continue
        }
        firstMap ??= map
        const found = linesForRange(map, part.start, part.end)
        if (!found.length || part.end > map.covered) missing = true
        lines.push(...found.map(l => ({ ...l, approximate: map.precision !== 'exact' })))
      }
      if (!lines.length || !firstMap) {
        scanHighlights.value = []
        if (markLine) textFocus.value = null
        notice.value = NOTICES.noScanPlace
        return
      }
      const first = lines[0]
      scanHighlights.value = lines.map(l => ({ pageId: l.pageId, lineId: l.lineId, start: l.start, end: l.end, approximate: l.approximate }))
      if (markLine) {
        const hit = textForLine(firstMap, first.pageId, first.lineId)
        textFocus.value = hit ? { range: { chunkId: hit.chunkId, start: hit.start, end: hit.end }, approximate: hit.precision !== 'exact' } : null
      } else {
        textFocus.value = null
      }
      notice.value = missing ? NOTICES.partial : ''
      ownPage = first.pageId
      try {
        await o.focusScan({
          pageId: first.pageId,
          lineIds: lines.filter(l => l.pageId === first.pageId).map(l => l.lineId),
          start: first.start,
          end: lines.length === 1 ? first.end : undefined
        })
      } finally {
        ownPage = null
      }
    } catch (e) {
      failed(signal, e)
    }
  }

  /**
   * Maps the complete cited range independently of user interactions. Keeping every pageId
   * lets the same outlines appear again after scan page navigation, even when a chunk crosses
   * page boundaries. Internal mapping precision still determines line and sub-line coverage.
   * The outline is always drawn; the scan goes to it (and its notice is shown) only with
   * `focus` and while no interaction began after it: a newer click wins (#891).
   */
  async function showCitationOnScan (range: ChunkRange, { focus = true } = {}): Promise<void> {
    clearCitationScan()
    if (!available.value) return
    const since = interactions
    const leads = () => focus && interactions === since
    const citationNotice = (text: string) => {
      citationOwnsNotice = true
      notice.value = text
    }
    if (leads()) citationNotice('')
    const controller = new AbortController()
    citationRead = controller
    const signal = controller.signal
    try {
      let mapped
      do {
        mapped = await partMaps(range, signal)
        if (!mapped) return
      } while (!allCurrent(mapped)) // replaced while this function waited for them
      const lines: ScanHighlight[] = []
      let incomplete = false
      for (const { part, map } of mapped) {
        if (typeof map === 'string') {
          incomplete = true
          continue
        }
        const found = linesForRange(map, part.start, part.end)
        if (!found.length || part.end > map.covered) incomplete = true
        lines.push(...found.map(line => ({
          ...line, approximate: map.precision !== 'exact'
        })))
      }
      citationScanHighlights.value = lines
      citedFrom = mapped
      if (!leads()) return
      if (!lines.length) {
        citationNotice(NOTICES.noScanPlace)
        return
      }
      citationNotice(incomplete ? NOTICES.partial : '')
      const first = lines[0]
      ownPage = first.pageId
      try {
        await o.focusScan({
          pageId: first.pageId,
          lineIds: lines.filter(line => line.pageId === first.pageId).map(line => line.lineId),
          start: first.start,
          end: lines.length === 1 ? first.end : undefined
        })
      } finally {
        ownPage = null
      }
    } catch (e) {
      if (!signal.aborted && !isAbortError(e)) {
        citationScanHighlights.value = []
        if (leads()) citationNotice(NOTICES.layoutFailed)
      }
    }
  }

  const covering = (index: number) => (c: T) => coversPage(c, index)

  /**
   * The chunks that may hold page `index`'s text: those shown first, then those read for the
   * page. `lookup.complete` turns false when the page has more chunks than could be read.
   */
  async function * candidates (index: number, signal: AbortSignal, lookup: { complete: boolean }): AsyncGenerator<T> {
    const tried = new Set<string>()
    for (const c of o.chunks.value.filter(covering(index))) {
      tried.add(c.id)
      yield c
    }
    const read = await o.pageChunks(index)
    if (signal.aborted) return
    lookup.complete = read.complete
    for (const c of read.chunks.filter(covering(index))) {
      if (!tried.has(c.id)) yield c
    }
  }

  /**
   * Scan to text: marks the line's text and brings it into view. When a layout read for the
   * search is replaced before its result is shown (#595), the search starts again: a hit or a
   * fallback found in an old file is never shown.
   */
  async function showLineInText (target: ScanTarget): Promise<void> {
    const signal = begin()
    const index = pageIndex.value.get(target.pageId)
    if (index === undefined) return
    citationOwnsNotice = false
    const show = async (hit: TextHit) => {
      textFocus.value = { range: { chunkId: hit.chunkId, start: hit.start, end: hit.end }, approximate: hit.precision !== 'exact' }
      scanHighlights.value = []
      notice.value = ''
      await nextTick()
      if (!signal.aborted) o.revealText({ chunkId: hit.chunkId, start: hit.point })
    }
    try {
      let found = await findLine(target, index, signal)
      // Searched again while a layout it read was replaced, also while this waited for it.
      while (found && (found === 'stale' || !allCurrent(found.used))) found = await findLine(target, index, signal)
      if (!found) return
      shownFrom = found.used
      if (found.hit) {
        await show(found.hit)
        return
      }
      textFocus.value = null
      notice.value = found.complete ? NOTICES.lineNotInText : NOTICES.lineLookupIncomplete
    } catch (e) {
      failed(signal, e)
    }
  }

  /**
   * One search of the text of a line: the hit (or fallback), the maps read and whether every
   * chunk of the page could be searched; `'stale'` when a layout it read was replaced meanwhile,
   * null when aborted.
   */
  async function findLine (target: ScanTarget, index: number, signal: AbortSignal) {
    const lookup = { complete: true }
    const used: BuiltMap[] = []
    // A line shared by two chunks belongs, for a click, to the chunk holding the word
    // clicked; the first chunk with any of the line is kept in case none holds it.
    let fallback: TextHit | null = null
    for await (const chunk of candidates(index, signal, lookup)) {
      if (!chunk.layoutStart) continue
      const result = await mapOf(chunk, signal)
      if (signal.aborted) return null
      used.push(result)
      if (!allCurrent(used)) return 'stale' as const
      if (typeof result.map === 'string') continue
      const hit = textForLine(result.map, target.pageId, target.lineId, target.offset)
      if (!hit) continue
      if (hit.holdsOffset !== false) return { hit, used, complete: lookup.complete }
      fallback ??= hit
    }
    if (signal.aborted) return null
    return { hit: fallback, used, complete: lookup.complete }
  }

  /**
   * The scan viewer shows another page. With `follow` (the reader navigated in the scan
   * viewer) the text goes to the page's first text, unless the change is ours (a focus request
   * from the text). The first text is found among all the page's chunks in document order,
   * not only among those shown (a deep link may have shown a later passage of the page).
   */
  async function onScanPage (page: DocumentPage, index: number, { follow = true } = {}): Promise<void> {
    currentPageId.value = page.pageId
    void prepareMarks(index)
    if (!follow || ownPage === page.pageId) return
    const signal = begin()
    citationOwnsNotice = false
    try {
      const read = await o.pageChunks(index)
      if (signal.aborted) return
      const byId = new Map<string, T>()
      for (const c of [...o.chunks.value, ...read.chunks].filter(covering(index))) byId.set(c.id, c)
      const ordered = [...byId.values()].sort((a, b) => a.order - b.order)
      let found = await firstTextOn(page, ordered, signal)
      // Read again while a layout it read was replaced, also while this waited for it.
      while (found && (found === 'stale' || !allCurrent(found.used))) found = await firstTextOn(page, ordered, signal)
      if (!found) return
      if (found.chunk && found.on) {
        // Highlights stay: a selection spanning pages is still shown on the page it continues on.
        notice.value = ''
        const at = { chunkId: found.chunk.id, start: found.on.start }
        await nextTick()
        if (!signal.aborted) o.revealText(at)
        return
      }
      // No line positions for this page: its stored page range is all there is.
      shownFrom = [...shownFrom, ...found.used]
      const coarse = ordered.find(c => c.fromPage === index) ?? ordered[0] ?? null
      notice.value = coarse ? NOTICES.coarsePage : NOTICES.pageWithoutText
      if (coarse) {
        await nextTick()
        if (!signal.aborted) o.revealText({ chunkId: coarse.id, start: 0 })
      }
    } catch (e) {
      failed(signal, e)
    }
  }

  /**
   * The first of `ordered` with text on `page` and that text, the maps read; `'stale'` when a
   * layout it read was replaced meanwhile (#595), null when aborted.
   */
  async function firstTextOn (page: DocumentPage, ordered: T[], signal: AbortSignal) {
    const used: BuiltMap[] = []
    for (const chunk of ordered) {
      if (!chunk.layoutStart) continue
      const result = await mapOf(chunk, signal)
      if (signal.aborted) return null
      used.push(result)
      if (!allCurrent(used)) return 'stale' as const
      const on = typeof result.map === 'string' ? null : rangeOnPage(result.map, page.pageId)
      if (on) return { chunk, on, used }
    }
    return { chunk: null, on: null, used }
  }

  /** The scan viewer's change to this page comes from a focus request of ours (not the reader). */
  const isOwnPageChange = (pageId: string) => ownPage === pageId

  /**
   * How many interactions began so far: an owner that waits before it follows a page or a link
   * compares it, so that what the reader did meanwhile is not overridden (#790).
   */
  const interactionCount = () => interactions

  /** Builds the maps of the shown chunks near page `index`, for its marks in the text. */
  async function prepareMarks (index: number): Promise<void> {
    marking?.abort()
    const controller = new AbortController()
    marking = controller
    const near = o.chunks.value.filter(c => c.layoutStart && !currentMap(c.id) && c.fromPage != null && c.toPage != null &&
      c.toPage >= index - 1 && c.fromPage <= index + 1)
    for (const chunk of near) {
      try {
        await mapOf(chunk, controller.signal)
      } catch {
        return
      }
      if (controller.signal.aborted) return
    }
  }

  // Chunks read later (a page opened, more text) get their marks too.
  watch(o.chunks, () => {
    const index = currentPageId.value === null ? undefined : pageIndex.value.get(currentPageId.value)
    if (index !== undefined) void prepareMarks(index)
  })

  const pageLabel = (pageId: string) => {
    const index = pageIndex.value.get(pageId)
    return index === undefined ? 'Page' : pageName(o.pages.value[index], index)
  }

  /** Per chunk shown: its part on the current page and where pages begin in it. */
  const pageMarks = computed<Record<string, ChunkPageMarks>>(() => {
    const out: Record<string, ChunkPageMarks> = {}
    for (const chunk of o.chunks.value) {
      const map = maps.value.get(chunk.id)
      if (!map || typeof map === 'string') continue
      const breaks = pageBreaks(map, firstLineOf, chunk.text).map(b => ({
        offset: b.offset, pageId: b.pageId, label: pageLabel(b.pageId), approximate: b.precision !== 'exact'
      }))
      const range = currentPageId.value ? rangeOnPage(map, currentPageId.value) : null
      if (breaks.length || range) out[chunk.id] = { range, breaks }
    }
    return out
  })

  return {
    available,
    maps,
    pageMarks,
    scanHighlights,
    citationScanHighlights,
    clearCitationScan,
    showCitationOnScan,
    textFocus,
    notice,
    currentPageId,
    showTextOnScan,
    showLineInText,
    onScanPage,
    isOwnPageChange,
    interactionCount,
    cancel
  }
}

export type TextScanSync = ReturnType<typeof useTextScanSync>
