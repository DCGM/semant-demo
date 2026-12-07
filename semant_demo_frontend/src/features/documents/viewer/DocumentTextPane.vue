<template>
  <div
    ref="root"
    class="document-text"
    :class="{ 'document-text--preserve-whitespace': preserveWhitespace }"
    @mouseup="onMouseUp"
  >
    <template v-for="(group, gIndex) in paragraphs" :key="gIndex">
      <p>
        <template v-for="chunk in group.chunks" :key="chunk.id">
          <!-- Inline content before a chunk, e.g. a page-boundary marker. -->
          <span v-if="$slots['before-chunk']" class="text-pane-slot" data-text-pane-slot>
            <slot name="before-chunk" :chunk="chunk" />
          </span>
          <ChunkAnnotator
            :chunk-id="chunk.id"
            :text="chunk.text"
            :spans="annotation?.spansFor(chunk.id) ?? NO_SPANS"
            :selection="annotation?.selectionFor(chunk.id) ?? null"
            :available-tags="annotation?.tags ?? NO_TAGS"
            :highlight-span-id="annotation?.highlightSpanId ?? null"
            :focus-tag-id="annotation?.focusTagId ?? null"
            :active-range="activeByChunk[chunk.id] ?? null"
            :active-approximate="activeApproximate && !!activeByChunk[chunk.id]"
            :page-range="pageMarks?.[chunk.id]?.range ?? null"
            :page-breaks="pageMarks?.[chunk.id]?.breaks ?? NO_BREAKS"
            :class="[chunkClass?.(chunk), { 'is-cited-chunk': citedChunkId === chunk.id }]"
            @boundary-drag="emit('boundaryDrag', $event)"
          />
        </template>
      </p>
      <!-- Between paragraphs where chunks are missing from the text, e.g. load controls. -->
      <div v-if="group.gapAfter !== null" class="text-pane-slot" data-text-pane-slot>
        <slot name="gap" :paragraph="group" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts" generic="T extends TextChunk">
import { computed, ref } from 'vue'
import type { Tag } from 'src/generated/api'
import ChunkAnnotator from 'src/features/annotations/ChunkAnnotator.vue'
import type { ProjectedSpan } from 'src/features/annotations/useAnnotations'
// TextChunk is the bound of the `generic` attribute, which the linter does not see.
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import type { ChunkClass, ChunkPageMarks, TextChunk, TextPaneAnnotation, TextSelection } from './documentTextPane'
import type { PageBreakMark } from 'src/features/annotations/ChunkAnnotator.vue'
import { groupParagraphs, rangeByChunk, resolveSelectionEndpoint, type ChunkRange, type TextPoint } from './readerOffsets'
import { navigationScrollBehavior, revealDelta, scrollContainer } from './textReveal'

// The continuous canonical text of a document's chunks, in the given order: chunks
// grouped into paragraphs, their stored text unchanged, with the original whitespace
// by default. Positions in it are (chunk id, UTF-16 offset in the chunk's text), as
// annotation offsets are. The pane uses no store and makes no request: its owner loads
// the chunks, decides which are shown, and, for a collection, passes `annotation` and
// handles the selection.
const props = withDefaults(defineProps<{
  /** The chunks shown, in document order; a gap in `order` ends a paragraph. */
  chunks: T[]
  preserveWhitespace?: boolean
  annotation?: TextPaneAnnotation | null
  /** Read-only citation highlight: the entire cited chunk, independently of selections and scan focus. */
  citedChunkId?: string | null
  /** A passage focused from outside the text, highlighted; may continue into later chunks. */
  activeRange?: ChunkRange | null
  /** The active passage is placed approximately; it is marked so. */
  activeApproximate?: boolean
  /** Per chunk: its part on the page shown next to the text and where pages begin in it. */
  pageMarks?: Record<string, ChunkPageMarks> | null
  chunkClass?: ChunkClass<T>
  /** The top of the scroller covered by fixed or sticky content (a header): `revealRange` reveals below it. */
  revealInset?: number
}>(), {
  revealInset: 0,
  preserveWhitespace: true,
  annotation: null,
  citedChunkId: null,
  activeRange: null,
  activeApproximate: false,
  pageMarks: null,
  chunkClass: undefined
})

const emit = defineEmits<{
  /** Text was selected; the browser selection is left for the owner to keep or clear. */
  select: [selection: TextSelection, event: MouseEvent]
  /** A click without a selection; `point` is where the caret went, if in the text. */
  textClick: [point: TextPoint | null, event: MouseEvent]
  boundaryDrag: [payload: { chunkId: string; handle: 'start' | 'end'; charOffset: number }]
}>()

const NO_SPANS: ProjectedSpan[] = []
const NO_TAGS: Tag[] = []
const NO_BREAKS: PageBreakMark[] = []

const root = ref<HTMLElement | null>(null)
const paragraphs = computed(() => groupParagraphs(props.chunks))
const activeByChunk = computed(() => props.activeRange ? rangeByChunk(props.activeRange, props.chunks) : {})

/** A DOM position as a canonical text position, when it is in this pane's text. */
function pointAt (node: Node | null, offset: number): TextPoint | null {
  if (!node || !root.value?.contains(node)) return null
  return resolveSelectionEndpoint(node, offset)
}

function onMouseUp (e: MouseEvent) {
  // A click on the owner's content in a slot (e.g. a load button) is not a text interaction,
  // even while an earlier selection or caret is still in the text.
  if ((e.target as Element | null)?.closest?.('[data-text-pane-slot]')) return
  const selection = window.getSelection()
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) {
    emit('textClick', selection?.rangeCount ? pointAt(selection.anchorNode, selection.anchorOffset) : null, e)
    return
  }
  const range = selection.getRangeAt(0)
  const start = pointAt(range.startContainer, range.startOffset)
  const end = pointAt(range.endContainer, range.endOffset)
  if (start && end) emit('select', { start, end }, e)
}

/** `value` as the content of a double-quoted CSS string (CSS.escape is not available everywhere). */
const cssString = (value: string) => value.replace(/["\\]/g, '\\$&').replace(/\n/g, '\\a ')

const chunkElement = (chunkId: string) =>
  root.value?.querySelector<HTMLElement>(`[data-chunk-id="${cssString(chunkId)}"]`) ?? null

function scrollToChunk (chunkId: string) {
  chunkElement(chunkId)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function scrollToRange ({ chunkId, start, end }: ChunkRange, { adaptive = false } = {}) {
  const chunkEl = chunkElement(chunkId)
  if (!chunkEl) return
  for (const seg of Array.from(chunkEl.querySelectorAll<HTMLElement>('.text-segment'))) {
    const segStart = Number(seg.dataset.start)
    const segEnd = Number(seg.dataset.end)
    // The first segment the range reaches into.
    if (segEnd > start && segStart < Math.max(end, start + 1)) {
      let behavior: ScrollBehavior = 'smooth'
      if (adaptive && root.value) {
        const scroller = scrollContainer(root.value)
        const page = scroller === document.scrollingElement
        const view = page ? { top: 0, bottom: window.innerHeight } : scroller?.getBoundingClientRect()
        if (view) behavior = navigationScrollBehavior(seg.getBoundingClientRect(), view)
      }
      seg.scrollIntoView({ behavior, block: 'center' })
      return
    }
  }
}

/** The screen rectangle of the character at `offset` of a chunk (the last one at its end). */
function pointRect (chunkId: string, offset: number): DOMRect | null {
  const chunkEl = chunkElement(chunkId)
  if (!chunkEl) return null
  const segments = Array.from(chunkEl.querySelectorAll<HTMLElement>('.text-segment'))
  const seg = segments.find(s => Number(s.dataset.end) > offset) ?? segments[segments.length - 1]
  if (!seg) return chunkEl.getBoundingClientRect()
  const node = Array.from(seg.childNodes).find(n => n.nodeType === Node.TEXT_NODE)
  if (!node || typeof document.createRange !== 'function') return seg.getBoundingClientRect()
  const local = Math.max(0, Math.min(offset - Number(seg.dataset.start), (node.textContent ?? '').length - 1))
  const range = document.createRange()
  range.setStart(node, local)
  range.setEnd(node, Math.min(local + 1, (node.textContent ?? '').length))
  return range.getClientRects()[0] ?? seg.getBoundingClientRect()
}

/**
 * Smart focus: scrolls the text only when the beginning of `range` is not visible with a
 * margin, by the least distance when it is near the edge, to the middle when it is out of
 * view. Returns whether it scrolled.
 */
function revealRange ({ chunkId, start }: Pick<ChunkRange, 'chunkId' | 'start'>, { margin = 48 } = {}): boolean {
  const rect = pointRect(chunkId, start)
  const container = root.value ? scrollContainer(root.value) : null
  if (!rect || !container) return false
  const page = container === document.scrollingElement
  const view = page ? { top: 0, bottom: window.innerHeight } : container.getBoundingClientRect()
  const delta = revealDelta({ top: rect.top, bottom: rect.bottom }, { top: view.top + props.revealInset, bottom: view.bottom }, margin)
  if (delta === 0) return false
  container.scrollBy({ top: delta, behavior: 'smooth' })
  return true
}

/** The first chunk (of those `eligible`) whose text reaches below the top of the visible area, or null. */
function firstVisibleChunk (eligible: (chunkId: string) => boolean = () => true): string | null {
  const container = root.value ? scrollContainer(root.value) : null
  if (!root.value || !container) return null
  const page = container === document.scrollingElement
  const top = (page ? 0 : container.getBoundingClientRect().top) + props.revealInset
  for (const el of Array.from(root.value.querySelectorAll<HTMLElement>('[data-chunk-id]'))) {
    const id = el.dataset.chunkId
    if (id && eligible(id) && el.getBoundingClientRect().bottom > top) return id
  }
  return null
}

defineExpose({ root, scrollToChunk, scrollToRange, revealRange, firstVisibleChunk })
</script>

<style scoped>
.document-text {
  max-width: none;
  margin: 0;
  font-size: 1.08rem;
  line-height: 2;
  color: rgba(15, 23, 42, 0.95);
}

.document-text p {
  margin: 0 0 18px;
}

/* Text exactly as stored (consecutive spaces and line breaks inside each chunk kept).
   Wrapping is still allowed so long lines don't overflow the column. */
.document-text--preserve-whitespace :deep(.text-segment) {
  white-space: pre-wrap;
}

/* A chunk's text has no line break at its end, so inline chunks would continue the
   previous chunk's last line, making each chunk's first line about twice as long.
   Each chunk starts on its own line instead. */
.document-text--preserve-whitespace :deep(.chunk-annotator) {
  display: block;
}

/* Slot wrappers only mark the owner's content; they add no box of their own. */
.text-pane-slot {
  display: contents;
}

@media (max-width: 599px) {
  .document-text {
    font-size: 1rem;
    line-height: 1.9;
  }
}
/* Whole-chunk evidence, behind any coloured tags/selection handles and distinct from the
   active scan passage. This is decoration only: no selection or annotation is created. */
.document-text :deep(.chunk-annotator.is-cited-chunk) {
  background: rgba(245, 158, 11, 0.19);
  box-shadow: inset 3px 0 0 #a16207;
  /* Keep the citation bar separate from the first letter of every line. */
  padding-inline-start: 12px;
  border-radius: 3px;
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
}

:global(.body--dark) .document-text :deep(.chunk-annotator.is-cited-chunk) {
  background: rgba(251, 191, 36, 0.27);
  box-shadow: inset 3px 0 0 #fbbf24;
}

</style>
