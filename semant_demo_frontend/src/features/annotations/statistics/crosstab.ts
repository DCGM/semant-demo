import { Cardinality, SpanType, type AnnotationCrosstab, type AnnotationCrosstabRequest, type Attribute, type CrosstabAxis } from 'src/generated/api'
import { orderedValues, valueName } from 'src/features/attributes/attributeForm'
import { annotationFilters, type ConcordanceFilters } from '../concordance/concordanceStore'
import {
  DIMENSIONS, DIMENSION_LABELS, STATUS_ORDER, applicableTags, attributeDrillChange, attributeFacetName, drillChange, valueLabel,
  type Dimension, type Labels
} from './statistics'

/**
 * The two-dimensional cross-tabulation of the workspace query (#820): its annotations counted by a
 * value of one dimension (rows) and of another (columns) at once, with the Missing line of each axis.
 * With an attribute among the dimensions the population is the query's confirmed annotations whose
 * tag the attribute applies to, as its accepted values count (#819). Every cell, line and the total
 * lead to the KWIC with exactly the annotations counted, where the list's filters can express them.
 */

/** A dimension: one of the distributions (#818) or `attribute:<id>` (#819). */
export type CrosstabDimension = string

const attributeIdOf = (dimension: CrosstabDimension) => (dimension.startsWith('attribute:') ? dimension.slice('attribute:'.length) : null)
const isBasic = (dimension: CrosstabDimension): dimension is Dimension => (DIMENSIONS as readonly string[]).includes(dimension)

/** The dimensions offered: the distributions, then the collection's current attributes. */
export function crosstabChoices (attributes: Attribute[]): { value: CrosstabDimension, label: string }[] {
  return [
    ...DIMENSIONS.map(d => ({ value: d as CrosstabDimension, label: DIMENSION_LABELS[d] })),
    ...attributes.filter(a => !a.retired).map(a => ({ value: attributeFacetName(a.id), label: a.name }))
  ]
}

/** Whether `dimension` can be tabulated in this collection (a known distribution or current attribute). */
export function isCrosstabDimension (dimension: unknown, attributes: Attribute[]): dimension is CrosstabDimension {
  return typeof dimension === 'string' && crosstabChoices(attributes).some(c => c.value === dimension)
}

export function dimensionLabel (dimension: CrosstabDimension, attributes: Attribute[]): string {
  if (isBasic(dimension)) return DIMENSION_LABELS[dimension]
  return attributes.find(a => a.id === attributeIdOf(dimension))?.name ?? 'Attribute'
}

export function crosstabRequest (f: ConcordanceFilters, rows: CrosstabDimension, columns: CrosstabDimension): AnnotationCrosstabRequest {
  return { ...annotationFilters(f), rows, columns }
}

/** The attributes among the dimensions. */
function dimensionAttributes (dimensions: CrosstabDimension[], attributes: Attribute[]): Attribute[] {
  return dimensions.map(attributeIdOf).flatMap(id => attributes.filter(a => a.id === id))
}

/** The filter change to the population counted: the query, with attributes among the dimensions its
 * confirmed annotations of the tags they apply to; null when that cannot be listed. */
export function populationChange (f: ConcordanceFilters, dimensions: CrosstabDimension[], attributes: Attribute[]): Partial<ConcordanceFilters> | null {
  let change: Partial<ConcordanceFilters> = {}
  for (const attribute of dimensionAttributes(dimensions, attributes)) {
    const tags = applicableTags(attribute, { ...f, ...change })
    if (!tags) return null
    change = { ...change, types: [SpanType.pos], tagIds: tags }
  }
  return change
}

/** The filter change narrowing `f` to the annotations of one line: a value, or (`value` null) none of the
 * dimension's values. Null when the list cannot show it (the Missing line of other than an attribute). */
function lineChange (dimension: CrosstabDimension, value: string | null, f: ConcordanceFilters, attributes: Attribute[]): Partial<ConcordanceFilters> | null {
  const attributeId = attributeIdOf(dimension)
  if (attributeId) {
    const attribute = attributes.find(a => a.id === attributeId)
    return attribute ? attributeDrillChange(attribute, value, f) : null
  }
  if (value === null || !isBasic(dimension)) return null
  return drillChange(dimension, value, f)
}

/** The filter change listing the population narrowed by each `[dimension, value]` in turn; null when
 * one of them cannot be listed. */
export function narrowedChange (f: ConcordanceFilters, dimensions: CrosstabDimension[], lines: [CrosstabDimension, string | null][],
  attributes: Attribute[]): Partial<ConcordanceFilters> | null {
  let change = populationChange(f, dimensions, attributes)
  for (const [dimension, value] of lines) {
    if (!change) return null
    const narrower = lineChange(dimension, value, { ...f, ...change }, attributes)
    change = narrower && { ...change, ...narrower }
  }
  return change
}

/** One line (row or column) of the table. */
export interface CrosstabLine {
  key: string
  /** The value; null for the Missing line. */
  value: string | null
  label: string
  kind: 'value' | 'missing'
  /** Annotations of the population with the value (without one, for Missing). */
  total: number
  /** Index of the line in the server's axis (the last for Missing). */
  index: number
  drill: Partial<ConcordanceFilters> | null
}

export interface CrosstabCell {
  /** Null: not counted (the rest of a tag or status axis not shown). */
  count: number | null
  drill: Partial<ConcordanceFilters> | null
}

export interface CrosstabTable {
  rows: CrosstabLine[]
  columns: CrosstabLine[]
  /** `cells[r][c]` for `rows[r]` and `columns[c]`. */
  cells: CrosstabCell[][]
  total: number
  totalDrill: Partial<ConcordanceFilters> | null
  /** The largest cell, for the shading. */
  largest: number
}

const MISSING_LABELS: Record<Dimension, string> = {
  type: 'No status',
  tag: 'No tag',
  year: 'Unknown year',
  document: 'No source document',
  library: 'Unknown library',
  language: 'Unknown language'
}

export function lineLabel (dimension: CrosstabDimension, value: string | null, labels: Labels, attributes: Attribute[]): string {
  const attributeId = attributeIdOf(dimension)
  if (attributeId) {
    if (value === null) return 'Not assigned'
    const attribute = attributes.find(a => a.id === attributeId)
    const defined = attribute?.values?.find(v => v.id === value)
    return defined ? valueName(defined) : 'Unknown value'
  }
  if (!isBasic(dimension)) return value ?? 'Missing'
  return value === null ? MISSING_LABELS[dimension] : valueLabel(dimension, value, labels)
}

/** The values of an axis in display order: statuses in their order, years in time, an attribute's in
 * its definition order, the others as the server gave them (most annotations first). */
function axisValues (axis: CrosstabAxis, dimension: CrosstabDimension, attributes: Attribute[]) {
  const values = axis.values.map((v, index) => ({ ...v, index }))
  if (dimension === 'type') values.sort((a, b) => STATUS_ORDER.indexOf(a.value as SpanType) - STATUS_ORDER.indexOf(b.value as SpanType))
  else if (dimension === 'year') values.sort((a, b) => Number(a.value) - Number(b.value))
  else {
    const attribute = attributes.find(a => a.id === attributeIdOf(dimension))
    if (attribute) {
      const order = orderedValues(attribute).map(v => v.id)
      values.sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value))
    }
  }
  return values
}

/** The table of a cross-tabulation of `f` by `rows` and `columns`; `drillable` false (a newer query is
 * being counted) leaves out every drill-down. */
export function crosstabTable (result: AnnotationCrosstab, rows: CrosstabDimension, columns: CrosstabDimension,
  f: ConcordanceFilters, labels: Labels, attributes: Attribute[], drillable: boolean): CrosstabTable {
  const dimensions = [rows, columns]
  const drill = (lines: [CrosstabDimension, string | null][]) => (drillable ? narrowedChange(f, dimensions, lines, attributes) : null)
  const linesOf = (axis: CrosstabAxis, dimension: CrosstabDimension): CrosstabLine[] => {
    const lines: CrosstabLine[] = axisValues(axis, dimension, attributes).map(v => ({
      key: v.value,
      value: v.value,
      label: lineLabel(dimension, v.value, labels, attributes),
      kind: 'value',
      total: v.count,
      index: v.index,
      drill: drill([[dimension, v.value]])
    }))
    if (axis.missing > 0) {
      lines.push({
        key: '__missing__',
        value: null,
        label: lineLabel(dimension, null, labels, attributes),
        kind: 'missing',
        total: axis.missing,
        index: axis.values.length,
        drill: drill([[dimension, null]])
      })
    }
    return lines
  }
  const rowLines = linesOf(result.rows, rows)
  const columnLines = linesOf(result.columns, columns)
  const cells = rowLines.map(r => columnLines.map(c => {
    const count = result.cells[r.index]?.[c.index] ?? null
    return { count, drill: count ? drill([[rows, r.value], [columns, c.value]]) : null }
  }))
  const largest = Math.max(1, ...cells.flat().map(c => c.count ?? 0))
  return { rows: rowLines, columns: columnLines, cells, total: result.total, totalDrill: drill([]), largest }
}

/** The attributes among the dimensions that hold several values per annotation: their lines overlap. */
export function multiValuedAttributes (dimensions: CrosstabDimension[], attributes: Attribute[]): Attribute[] {
  return dimensionAttributes(dimensions, attributes).filter(a => a.cardinality === Cardinality.multi)
}

/** The population counted, said in words. */
export function populationText (result: AnnotationCrosstab, dimensions: CrosstabDimension[], attributes: Attribute[]): string {
  const counted = dimensionAttributes(dimensions, attributes)
  if (!counted.length) return 'annotations matching the query'
  const names = counted.map(a => a.name).join(' and ')
  return `confirmed annotations matching the query whose tag ${names} ${counted.length > 1 ? 'both apply' : 'applies'} to`
}

export type CrosstabShare = 'count' | 'row' | 'column'

/** The same counts with rows and columns swapped. */
export function transposed (result: AnnotationCrosstab): AnnotationCrosstab {
  const columns = result.cells[0]?.length ?? 0
  return {
    ...result,
    rows: result.columns,
    columns: result.rows,
    cells: Array.from({ length: columns }, (_, j) => result.cells.map(line => line[j] ?? null))
  }
}
