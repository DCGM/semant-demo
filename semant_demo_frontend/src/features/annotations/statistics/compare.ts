import {
  Cardinality, ComparisonPart, RetrievalMode, SpanType, type AnnotationComparison, type AnnotationFilters, type Attribute,
  type ComparisonFacet, type PartCounts, type SavedSelection
} from 'src/generated/api'
import { annotationFilters, type ConcordanceFilters } from '../concordance/concordanceStore'
import { filtersOf } from '../concordance/savedFilters'
import { lineLabel, type CrosstabDimension } from './crosstab'
import { STATUS_LABELS, STATUS_ORDER, type Labels } from './statistics'

/**
 * Comparison of two subsets of the collection's annotations (#821). A subset is the workspace's current
 * filters, the current selection (a snapshot of its ids, every status) or a saved live filter (#824).
 * Subsets may overlap: every figure is given for A, for B and for both, and A only / B only are their
 * differences. Shares are of each subset's own annotations (its own denominator). Every count lists
 * exactly its annotations (`compare/ids`, then the list restricted to them).
 */

/** A subset as named in the URL: `query`, `selection` or `saved:<id>`. */
export type SubsetSpec = string

export const QUERY: SubsetSpec = 'query'
export const SELECTION: SubsetSpec = 'selection'
export const savedSpec = (id: string): SubsetSpec => `saved:${id}`

export interface SubsetContext {
  filters: ConcordanceFilters
  selectedIds: string[]
  saved: SavedSelection[]
}

export interface SubsetChoice {
  value: SubsetSpec
  label: string
  /** Why it cannot be compared; null when it can. */
  disabled: string | null
}

const savedOf = (spec: SubsetSpec, saved: SavedSelection[]) =>
  spec.startsWith('saved:') ? saved.find(s => s.id === spec.slice('saved:'.length) && s.query) ?? null : null

/** The subsets offered: the current filters, the selection and every saved live filter. */
export function subsetChoices (ctx: SubsetContext): SubsetChoice[] {
  const ranked = 'A ranked top k is not compared: clear the similarity ranking'
  return [
    { value: QUERY, label: 'Current filters', disabled: ctx.filters.mode !== RetrievalMode.lexical ? ranked : null },
    {
      value: SELECTION,
      label: `Selected annotations (${ctx.selectedIds.length})`,
      disabled: ctx.selectedIds.length ? null : 'No annotations are selected'
    },
    ...ctx.saved.filter(s => s.query).map(s => ({
      value: savedSpec(s.id),
      label: s.name,
      disabled: filtersOf(s.query!).mode !== RetrievalMode.lexical ? ranked : null
    }))
  ]
}

/** Whether `spec` is shaped as a subset (`query`, `selection` or `saved:<id>`), whether or not it exists. */
export function isSubsetSpec (spec: unknown): spec is SubsetSpec {
  return spec === QUERY || spec === SELECTION || (typeof spec === 'string' && /^saved:.+/.test(spec))
}

/** The first subset that can be compared now: the current filters unless they rank, else the selection
 * or a saved filter. */
export function firstSubset (ctx: SubsetContext): SubsetSpec {
  return subsetChoices(ctx).find(c => !c.disabled)?.value ?? QUERY
}

/** Whether `spec` names a subset that exists now (a deleted saved filter does not). */
export function isSubset (spec: unknown, ctx: SubsetContext): spec is SubsetSpec {
  return typeof spec === 'string' && subsetChoices(ctx).some(c => c.value === spec)
}

export function subsetLabel (spec: SubsetSpec, ctx: SubsetContext): string {
  if (spec === QUERY) return 'Current filters'
  if (spec === SELECTION) return 'Selected annotations'
  return savedOf(spec, ctx.saved)?.name ?? 'Saved filter'
}

/** The annotation query of a subset; null when it cannot be compared (ranked, empty, deleted). */
export function subsetFilters (spec: SubsetSpec, ctx: SubsetContext): AnnotationFilters | null {
  if (subsetChoices(ctx).find(c => c.value === spec)?.disabled !== null) return null
  if (spec === QUERY) return annotationFilters(ctx.filters)
  if (spec === SELECTION) return { types: Object.values(SpanType), annotationIds: [...ctx.selectedIds] }
  const saved = savedOf(spec, ctx.saved)
  return saved ? { ...annotationFilters(filtersOf(saved.query!)), annotationIds: undefined } : null
}

/** Why subsets A and B have nothing to compare: the same subset, or two with the same filters (e.g.
 * the current filters as the open saved filter). Null when they differ. */
export function sameSubsetReason (a: SubsetSpec, b: SubsetSpec, ctx: SubsetContext): string | null {
  if (a === b) return 'A and B are the same subset: choose another one to see what differs.'
  const first = subsetFilters(a, ctx)
  const second = subsetFilters(b, ctx)
  if (!first || !second || JSON.stringify(first) !== JSON.stringify(second)) return null
  return `A and B select the same annotations: "${subsetLabel(a, ctx)}" has the same filters as "${subsetLabel(b, ctx)}". ` +
    (a === QUERY || b === QUERY
      ? 'Change the current filters above, or choose another subset, to see what differs.'
      : 'Choose another subset to see what differs.')
}

/** A note when A and B count different statuses (e.g. the selection, every status, against the
 * default filters, confirmed and suggested): a part can then differ by status alone. Null otherwise. */
export function statusNote (a: SubsetSpec, b: SubsetSpec, ctx: SubsetContext): string | null {
  const statuses = (spec: SubsetSpec) => {
    const types = subsetFilters(spec, ctx)?.types
    return types ? STATUS_ORDER.filter(t => types.includes(t)) : null
  }
  const first = statuses(a)
  const second = statuses(b)
  if (!first || !second || first.join() === second.join()) return null
  const named = (types: SpanType[]) => types.map(t => STATUS_LABELS[t].toLowerCase()).join(', ')
  return `The subsets count different statuses: A ${named(first)}; B ${named(second)}. An annotation can be in ` +
    'one subset only because of its status.'
}

/** The default second subset: the selection when there is one, else the first comparable saved filter. */
export function defaultOther (first: SubsetSpec, ctx: SubsetContext): SubsetSpec | null {
  return subsetChoices(ctx).find(c => c.value !== first && !c.disabled && c.value !== QUERY)?.value ?? null
}

/** The parts a count can belong to, in table order. */
export const PARTS: { part: ComparisonPart, label: string }[] = [
  { part: ComparisonPart.a, label: 'A' },
  { part: ComparisonPart.b, label: 'B' },
  { part: ComparisonPart.aOnly, label: 'Only in A' },
  { part: ComparisonPart.both, label: 'In both' },
  { part: ComparisonPart.bOnly, label: 'Only in B' }
]

/** The count of `part`; A only and B only are the subsets without their overlap. */
export function partCount (counts: PartCounts, part: ComparisonPart): number {
  switch (part) {
    case ComparisonPart.a: return counts.a
    case ComparisonPart.b: return counts.b
    case ComparisonPart.both: return counts.both
    case ComparisonPart.aOnly: return counts.a - counts.both
    case ComparisonPart.bOnly: return counts.b - counts.both
  }
  return 0
}

export interface ComparisonLine {
  key: string
  /** Null: the Missing line (no value; an attribute's *Not assigned*). */
  value: string | null
  label: string
  counts: PartCounts
}

export interface ComparisonTable {
  facet: string
  lines: ComparisonLine[]
  /** The annotations each part counts: the share denominators. */
  total: PartCounts
  /** The largest share of either subset, for the bars. */
  largestShare: number
  truncated: boolean
}

/** The table of one compared dimension: its values in display order (statuses in their order, years in
 * time, an attribute's as the server gives them: in definition order), then the Missing line. */
export function comparisonTable (facet: ComparisonFacet, labels: Labels, attributes: Attribute[]): ComparisonTable {
  const values = [...facet.values]
  if (facet.facet === 'type') values.sort((a, b) => STATUS_ORDER.indexOf(a.value as SpanType) - STATUS_ORDER.indexOf(b.value as SpanType))
  else if (facet.facet === 'year') values.sort((a, b) => Number(a.value) - Number(b.value))
  const lines: ComparisonLine[] = values.map(v => ({
    key: v.value, value: v.value, label: lineLabel(facet.facet, v.value, labels, attributes), counts: v.counts
  }))
  if (facet.missing.a || facet.missing.b) {
    lines.push({ key: '__missing__', value: null, label: lineLabel(facet.facet, null, labels, attributes), counts: facet.missing })
  }
  const share = (n: number, of: number) => (of ? n / of : 0)
  const largestShare = Math.max(0, ...lines.flatMap(l => [share(l.counts.a, facet.total.a), share(l.counts.b, facet.total.b)]))
  return { facet: facet.facet, lines, total: facet.total, largestShare, truncated: !!facet.truncated }
}

export function facetOfComparison (result: AnnotationComparison | null, facet: string): ComparisonFacet | null {
  return result?.facets.find(f => f.facet === facet) ?? null
}

/** The attribute of a dimension, when it is one. */
export function attributeOf (dimension: CrosstabDimension, attributes: Attribute[]): Attribute | null {
  return dimension.startsWith('attribute:') ? attributes.find(a => `attribute:${a.id}` === dimension) ?? null : null
}

/** Whether the dimension's values can add up to more than the annotations (a multi-valued attribute). */
export function isMultiValued (dimension: CrosstabDimension, attributes: Attribute[]): boolean {
  return attributeOf(dimension, attributes)?.cardinality === Cardinality.multi
}

/** What the "Only" filter of a listed part is called: the part by its subsets' names (the list does not
 * show which subset was A), then the value when one. */
export function partLabel (part: ComparisonPart, line: ComparisonLine | null, dimensionLabel: string,
  names: { a: string, b: string }): string {
  const a = `"${names.a}"`
  const b = `"${names.b}"`
  const subset = {
    [ComparisonPart.a]: `In ${a}`,
    [ComparisonPart.b]: `In ${b}`,
    [ComparisonPart.aOnly]: `In ${a}, not ${b}`,
    [ComparisonPart.both]: `In both ${a} and ${b}`,
    [ComparisonPart.bOnly]: `In ${b}, not ${a}`
  }[part]
  return line ? `${subset} · ${dimensionLabel}: ${line.label}` : subset
}
