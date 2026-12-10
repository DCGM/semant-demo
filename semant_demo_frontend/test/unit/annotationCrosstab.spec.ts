import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { Quasar } from 'quasar'

import { Cardinality, SpanType, type AnnotationCrosstab, type Attribute } from 'src/generated/api'
import { defaultFilters, type ConcordanceFilters } from 'src/features/annotations/concordance/concordanceStore'
import AnnotationStatisticsPanel from 'src/features/annotations/statistics/AnnotationStatisticsPanel.vue'
import CrosstabView from 'src/features/annotations/statistics/CrosstabView.vue'
import { crosstabChoices, crosstabRequest, crosstabTable, isCrosstabDimension, narrowedChange, transposed } from 'src/features/annotations/statistics/crosstab'

// The cross-tabulation of the statistics view (#820): the table of the server's counts with Missing
// lines and totals, drill-downs that list exactly a cell's annotations (both values, and for an
// attribute its confirmed annotations of applicable tags), and visible truncation and multi-valued notes.

const color = (extra: Partial<Attribute> = {}): Attribute => ({
  id: 'a1',
  name: 'Colour',
  cardinality: Cardinality.multi,
  allTags: false,
  tagIds: ['t1'],
  retired: false,
  values: [{ id: 'red', label: 'Red' }, { id: 'green', label: 'Green' }],
  ...extra
} as Attribute)

const labels = { tags: [{ id: 't1', name: 'Person' }, { id: 't2', name: 'Place' }] as never, documents: [] }

/** Colour (rows) by year (columns) over 5 confirmed annotations of t1: one holds red and green. */
const byYear: AnnotationCrosstab = {
  rows: { facet: 'attribute:a1', values: [{ value: 'red', count: 2 }, { value: 'green', count: 2 }], missing: 2 },
  columns: { facet: 'year', values: [{ value: '1912', count: 4 }, { value: '1850', count: 1 }], missing: 1 },
  total: 5,
  confirmedApplicable: ['a1'],
  cells: [[1, 1, 0], [2, 0, 0], [1, 0, 1]]
}

const filters = (extra: Partial<ConcordanceFilters> = {}): ConcordanceFilters => ({ ...defaultFilters(), ...extra })

describe('the cross-tabulation model', () => {
  it('offers the distributions and the current attributes as dimensions', () => {
    const attributes = [color(), color({ id: 'gone', name: 'Gone', retired: true })]
    expect(crosstabChoices(attributes).map(c => c.value)).toEqual(
      ['type', 'tag', 'year', 'document', 'library', 'language', 'attribute:a1'])
    expect(isCrosstabDimension('attribute:gone', attributes)).toBe(false)
    expect(isCrosstabDimension('tag', attributes)).toBe(true)
    expect(crosstabRequest(filters({ text: 'Karel' }), 'tag', 'year')).toMatchObject({ rows: 'tag', columns: 'year', q: 'Karel' })
  })

  it('orders years in time, keeps the server cells and puts the Missing lines last', () => {
    const table = crosstabTable(byYear, 'attribute:a1', 'year', filters(), labels, [color()], true)
    expect(table.rows.map(r => r.label)).toEqual(['Red', 'Green', 'Not assigned'])
    expect(table.columns.map(c => c.label)).toEqual(['1850', '1912', 'Unknown year'])
    expect(table.cells.map(r => r.map(c => c.count))).toEqual([[1, 1, 0], [0, 2, 0], [0, 1, 1]])
    expect(table.rows.map(r => r.total)).toEqual([2, 2, 2])
  })

  it('lists a cell as its confirmed annotations of applicable tags with both values', () => {
    const table = crosstabTable(byYear, 'attribute:a1', 'year', filters({ text: 'Karel' }), labels, [color()], true)
    expect(table.cells[0]![1]!.drill).toEqual({
      types: [SpanType.pos],
      tagIds: ['t1'],
      attributeValues: ['a1:red'],
      attributeUnassigned: [],
      documentFilters: { ...defaultFilters().documentFilters, yearMin: 1912, yearMax: 1912 }
    })
    // Not assigned is a filter; an unknown year is not, so neither is its cell.
    expect(table.cells[2]![1]!.drill).toMatchObject({ attributeUnassigned: ['a1'], types: [SpanType.pos] })
    expect(table.cells[2]![2]!.drill).toBeNull()
    expect(table.columns[2]!.drill).toBeNull()
    expect(table.totalDrill).toEqual({ types: [SpanType.pos], tagIds: ['t1'] })
    // Nothing while a newer query is counted.
    expect(crosstabTable(byYear, 'attribute:a1', 'year', filters(), labels, [color()], false).cells[0]![1]!.drill).toBeNull()
  })

  it('narrows two attributes together and leaves out a value beside the queried ones', () => {
    const size = color({ id: 'a2', name: 'Size', cardinality: Cardinality.single, allTags: true, tagIds: [] })
    const both = narrowedChange(filters(), ['attribute:a1', 'attribute:a2'], [['attribute:a1', 'red'], ['attribute:a2', 'big']], [color(), size])
    expect(both).toMatchObject({ tagIds: ['t1'], attributeValues: ['a1:red', 'a2:big'] })
    // The query keeps red: green holders among them have no list filter (any value of one attribute matches).
    const queried = filters({ attributeValues: ['a1:red'] })
    expect(narrowedChange(queried, ['attribute:a1', 'tag'], [['attribute:a1', 'green'], ['tag', 't1']], [color()])).toBeNull()
    // No tag the attribute applies to within the query: nothing to list.
    expect(narrowedChange(filters({ tagIds: ['t2'] }), ['attribute:a1', 'tag'], [], [color()])).toBeNull()
  })
})

describe('the cross-tabulation view', () => {
  const mountView = (props: Record<string, unknown> = {}) => mount(CrosstabView, {
    props: {
      filters: filters(), crosstab: byYear, error: null, rows: 'attribute:a1', columns: 'year', tags: labels.tags, documents: [], attributes: [color()], ...props
    },
    global: { plugins: [Quasar] }
  })

  it('shows the population, the multi-valued note, totals and drills a cell', async () => {
    const wrapper = mountView()
    expect(wrapper.get('[data-testid="crosstab-population"]').text()).toContain('5 confirmed annotations matching the query whose tag Colour applies to')
    expect(wrapper.get('[data-testid="crosstab-multi-valued"]').text()).toContain('counted under each')
    expect(wrapper.get('[data-testid="crosstab-total"]').text()).toBe('5')
    await wrapper.get('[data-testid="crosstab-cell-red-1912"] button').trigger('click')
    expect(wrapper.emitted('drill')![0]![0]).toMatchObject({ attributeValues: ['a1:red'] })
    expect(wrapper.find('[data-testid="crosstab-cell-__missing__-__missing__"] button').exists()).toBe(false)
  })

  it('shows row percentages of the row total', async () => {
    const wrapper = mountView()
    await wrapper.get('[data-testid="crosstab-share"]').findAll('button')[1]!.trigger('click')
    expect(wrapper.get('[data-testid="crosstab-cell-red-1912"]').text()).toBe('50.0 %')
  })

  it('says how many values are not shown and marks uncounted cells', () => {
    const truncated: AnnotationCrosstab = {
      rows: { facet: 'tag', values: [{ value: 't1', count: 4 }], missing: 1, truncated: 3 },
      columns: { facet: 'year', values: [{ value: '1912', count: 5 }], missing: 0 },
      total: 5,
      cells: [[4, 0], [null, null]]
    }
    const wrapper = mountView({ crosstab: truncated, rows: 'tag' })
    expect(wrapper.get('[data-testid="crosstab-rows-truncated"]').text()).toContain('3 more tag values')
    expect(wrapper.get('[data-testid="crosstab-truncated-totals"]').text()).toContain('need not add up to their row or column total')
    // Years left out by count leave gaps: said so, not "fewer annotations" alone.
    const years = mountView({ crosstab: { ...truncated, rows: { facet: 'year', values: [{ value: '1912', count: 4 }], missing: 1, truncated: 3 }, columns: { facet: 'tag', values: [{ value: 't1', count: 5 }], missing: 0 } }, rows: 'year', columns: 'tag' })
    expect(years.get('[data-testid="crosstab-rows-truncated"]').text()).toContain('not consecutive')
    expect(wrapper.get('[data-testid="crosstab-cell-__missing__-1912"]').text()).toBe('–')
  })

  it('counts nothing for a ranked query and shows an error with Retry', async () => {
    expect(mountView({ ranked: true, crosstab: null }).find('[data-testid="crosstab-ranked"]').exists()).toBe(true)
    const failed = mountView({ crosstab: null, error: 'Failed to load the cross-tabulation.' })
    expect(failed.get('[data-testid="crosstab-error"]').text()).toContain('Failed')
    expect(failed.find('[data-testid="crosstab-table"]').exists()).toBe(false)
  })
})

describe('breaking a distribution down in the statistics view', () => {
  const facets = (population = 'filtered') => ({
    population,
    self_exclusion: false,
    k: population === 'top_k' ? 10 : null,
    facets: [
      { facet: 'type', values: [{ value: 'pos', count: 5 }], missing: 0, total: 5 },
      { facet: 'tag', values: [{ value: 't1', count: 5 }], missing: 0, total: 5 },
      { facet: 'attribute:a1', values: [{ value: 'red', count: 2, inapplicable: 0 }, { value: 'green', count: 2, inapplicable: 0 }], missing: 1, total: 5, eligible: 5, withValue: 4, assignments: 4 }
    ]
  }) as never
  const mountPanel = (props: Record<string, unknown> = {}) => mount(AnnotationStatisticsPanel, {
    props: { filters: filters(), statistics: facets(), error: null, tags: labels.tags, documents: [], attributes: [color()], dimension: null, ...props },
    global: { plugins: [Quasar] }
  })

  it('offers Break down on every card, an attribute\'s included, but not for a ranked top k', () => {
    const wrapper = mountPanel()
    expect(wrapper.find('[data-testid="statistics-breakdown-tag"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="statistics-breakdown-attribute:a1"]').exists()).toBe(true)
    const ranked = mountPanel({ statistics: facets('top_k') })
    expect(ranked.find('[data-testid="statistics-breakdown-tag"]').exists()).toBe(false)
  })

  it('shows an attribute in full and asks for a breakdown from the detail', async () => {
    const wrapper = mountPanel({ dimension: 'attribute:a1' })
    const detail = wrapper.get('[data-testid="statistics-detail-attribute:a1"]')
    expect(detail.text()).toContain('Colour')
    expect(detail.findAll('[data-testid="statistics-attribute-a1-values"] tbody tr')).toHaveLength(3) // red, green, Not assigned
    expect(wrapper.find('[data-testid="statistics-attribute-a1-all"]').exists()).toBe(false)
    const select = wrapper.getComponent({ name: 'QSelect' })
    select.vm.$emit('update:modelValue', 'year')
    expect(wrapper.emitted('breakdown')![0]).toEqual(['attribute:a1', 'year'])
    select.vm.$emit('update:modelValue', null)
    expect(wrapper.emitted('breakdown')![1]).toEqual(['attribute:a1', null])
  })

  it('shows the cross-tabulation in the detail when broken down, and swaps its axes', async () => {
    const wrapper = mountPanel({ dimension: 'attribute:a1', by: 'year', crosstab: byYear })
    expect(wrapper.find('[data-testid="crosstab-table"]').exists()).toBe(true)
    await wrapper.get('[data-testid="statistics-breakdown-swap"]').trigger('click')
    expect(wrapper.emitted('breakdown')![0]).toEqual(['year', 'attribute:a1'])
  })
})

describe('the cross-tabulation view while other dimensions are counted', () => {
  it('never labels the previous pair\'s counts with the new pair\'s values', () => {
    const wrapper = mount(CrosstabView, {
      props: { filters: filters(), crosstab: byYear, error: null, stale: true, rows: 'tag', columns: 'library', tags: labels.tags, documents: [], attributes: [color()] },
      global: { plugins: [Quasar] }
    })
    expect(wrapper.find('[data-testid="crosstab-table"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="crosstab-loading"]').text()).toContain('Counting tag by library')
  })
})

describe('swapping rows and columns', () => {
  it('transposes the counts', () => {
    const swapped = transposed(byYear)
    expect(swapped.rows.facet).toBe('year')
    expect(swapped.columns.facet).toBe('attribute:a1')
    expect(swapped.cells).toEqual([[1, 2, 1], [1, 0, 0], [0, 0, 1]])
    expect(transposed(swapped).cells).toEqual(byYear.cells)
  })
})
