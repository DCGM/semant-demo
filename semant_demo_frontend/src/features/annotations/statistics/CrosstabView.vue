<template>
  <div class="crosstab" :class="{ 'crosstab--stale': stale }" data-testid="statistics-crosstab" :aria-busy="stale ? 'true' : 'false'">
    <div class="crosstab__controls">
      <q-btn-toggle
        v-model="share"
        dense no-caps unelevated toggle-color="primary" color="grey-2" text-color="dark"
        aria-label="Show" data-testid="crosstab-share"
        :options="[{ value: 'count', label: 'Counts' }, { value: 'row', label: 'Row %' }, { value: 'column', label: 'Column %' }]"
      />
    </div>

    <p v-if="ranked" class="crosstab__warning" data-testid="crosstab-ranked">
      A cross-tabulation counts every match of the filters. Clear the similarity ranking to see it.
    </p>
    <div v-else-if="error" class="crosstab__state text-negative" role="alert" data-testid="crosstab-error">
      {{ error }}
      <q-btn flat dense no-caps color="primary" label="Retry" @click="emit('retry')" />
    </div>
    <p v-else-if="!current" class="crosstab__state text-grey-8" data-testid="crosstab-loading">
      Counting {{ rowsLabel.toLowerCase() }} by {{ columnsLabel.toLowerCase() }}…
    </p>
    <template v-else-if="table && current">
      <p class="crosstab__note" data-testid="crosstab-population">
        <strong>{{ formatCount(table.total) }}</strong> {{ populationText(current, [rows, columns], attributes) }},
        each counted in the cell of its {{ rowsLabel.toLowerCase() }} and its {{ columnsLabel.toLowerCase() }}.
        <template v-if="share === 'row'">Percentages are of the row's total.</template>
        <template v-else-if="share === 'column'">Percentages are of the column's total.</template>
      </p>
      <p v-for="a in multiValued" :key="a.id" class="crosstab__note" data-testid="crosstab-multi-valued">
        An annotation with several values of {{ a.name }} is counted under each, so its lines can add up to more than {{ formatCount(table.total) }}.
      </p>
      <p v-if="table.total === 0" class="crosstab__state text-grey-8" data-testid="crosstab-empty">
        No annotations to count.
      </p>
      <template v-else>
        <div class="crosstab__scroll">
          <table class="crosstab__table" data-testid="crosstab-table">
            <caption class="sr-only">Annotations by {{ rowsLabel }} (rows) and {{ columnsLabel }} (columns)</caption>
            <thead>
              <tr>
                <th scope="col" class="crosstab__corner">{{ rowsLabel }} \ {{ columnsLabel }}</th>
                <th v-for="c in table.columns" :key="c.key" scope="col" :class="['crosstab__column', `crosstab__${c.kind}`]">
                  <LineLabel :line="c" :test-id="`crosstab-column-${c.key}`" @drill="change => emit('drill', change)" />
                </th>
                <th scope="col" class="crosstab__column crosstab__total-head">Total</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in table.rows" :key="r.key" :class="`crosstab__${r.kind}`">
                <th scope="row" class="crosstab__row">
                  <LineLabel :line="r" :test-id="`crosstab-row-${r.key}`" @drill="change => emit('drill', change)" />
                </th>
                <td
                  v-for="(cell, j) in table.cells[i]" :key="table.columns[j]!.key"
                  class="crosstab__cell" :style="{ background: shade(cell.count) }"
                  :data-testid="`crosstab-cell-${r.key}-${table.columns[j]!.key}`"
                >
                  <button
                    v-if="cell.drill" type="button" class="crosstab__link"
                    :title="`${r.label} · ${table.columns[j]!.label}: list its ${formatCount(cell.count ?? 0)} annotations`"
                    @click="emit('drill', cell.drill)"
                  >{{ shown(cell.count, r.total, table.columns[j]!.total) }}</button>
                  <span
                    v-else
                    :title="cell.count == null ? 'Not counted: some values of this axis are not shown' : `${r.label} · ${table.columns[j]!.label}`"
                  >{{ shown(cell.count, r.total, table.columns[j]!.total) }}</span>
                </td>
                <td class="crosstab__cell crosstab__total">{{ formatCount(r.total) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th scope="row" class="crosstab__row crosstab__total-head">Total</th>
                <td v-for="c in table.columns" :key="c.key" class="crosstab__cell crosstab__total">{{ formatCount(c.total) }}</td>
                <td class="crosstab__cell crosstab__total" data-testid="crosstab-total">
                  <button
                    v-if="table.totalDrill" type="button" class="crosstab__link"
                    :title="`List all ${formatCount(table.total)} annotations counted`"
                    @click="emit('drill', table.totalDrill)"
                  >{{ formatCount(table.total) }}</button>
                  <template v-else>{{ formatCount(table.total) }}</template>
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p v-for="note in truncationNotes" :key="note.testId" class="crosstab__note" :data-testid="note.testId">
          {{ note.text }}
        </p>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
/**
 * A distribution broken down by a second dimension (#820): the query's annotations counted by a value
 * of the `rows` dimension (the distribution shown) and of the `columns` one (the breakdown), with each
 * axis's Missing line, row and column totals, and counts or row/column percentages. A cell, a line's
 * label and the total list exactly their annotations (`drill`). The detail view around it chooses the
 * dimensions.
 */
import { computed, defineComponent, h, ref, type PropType } from 'vue'
import { QBtn, QBtnToggle } from 'quasar'
import type { AnnotatedDocument, AnnotationCrosstab, Attribute, Tag } from 'src/generated/api'
import type { ConcordanceFilters } from '../concordance/concordanceStore'
import {
  crosstabTable, dimensionLabel, multiValuedAttributes, populationText, type CrosstabDimension, type CrosstabLine,
  type CrosstabShare
} from './crosstab'
import { formatCount, formatShare } from './statistics'

const props = defineProps<{
  filters: ConcordanceFilters
  crosstab: AnnotationCrosstab | null
  error: string | null
  /** A newer query or pair of dimensions is being counted: the table is of the previous one. */
  stale?: boolean
  /** The query is ranked: nothing is counted. */
  ranked?: boolean
  rows: CrosstabDimension
  columns: CrosstabDimension
  tags: Tag[]
  documents: AnnotatedDocument[]
  attributes: Attribute[]
}>()
const emit = defineEmits<{ drill: [change: Partial<ConcordanceFilters>], retry: [] }>()

/** A line's label: a button listing its annotations when it has a drill-down. */
const LineLabel = defineComponent({
  props: { line: { type: Object as PropType<CrosstabLine>, required: true }, testId: { type: String, required: true } },
  emits: ['drill'],
  setup (p, { emit: e }) {
    return () => (p.line.drill
      ? h('button', {
        type: 'button',
        class: 'crosstab__link',
        title: `${p.line.label}: list its ${formatCount(p.line.total)} annotations`,
        'data-testid': p.testId,
        onClick: () => e('drill', p.line.drill)
      }, p.line.label)
      : h('span', { title: p.line.label, 'data-testid': p.testId }, p.line.label))
  }
})

const share = ref<CrosstabShare>('count')
const rowsLabel = computed(() => dimensionLabel(props.rows, props.attributes))
const columnsLabel = computed(() => dimensionLabel(props.columns, props.attributes))
const multiValued = computed(() => multiValuedAttributes([props.rows, props.columns], props.attributes))
/** The answer, when it is of the dimensions shown: an answer of the previous pair would label its
 * counts with the new pair's values. (Of an earlier query it stays, dimmed as `stale`.) */
const current = computed(() => (props.crosstab?.rows.facet === props.rows && props.crosstab.columns.facet === props.columns
  ? props.crosstab
  : null))
const table = computed(() => (current.value
  ? crosstabTable(current.value, props.rows, props.columns, props.filters,
    { tags: props.tags, documents: props.documents }, props.attributes, !props.stale)
  : null))

/** What the bounded axes leave out (#820 review): which values, and that the totals still count them. */
const truncationNotes = computed(() => {
  const result = current.value
  if (!result) return []
  const notes: { testId: string, text: string }[] = []
  const axisNote = (axis: typeof result.rows, label: string, where: 'rows' | 'columns') => {
    const n = axis.truncated ?? 0
    if (!n) return
    const text = axis.facet === 'year'
      ? `Only the ${axis.values.length} years with most annotations are shown as ${where}: ${formatCount(n)} other years, ` +
        'between or around them, are left out, so the years shown are not consecutive.'
      : `${formatCount(n)} more ${label.toLowerCase()} values with fewer annotations are not shown as ${where}.`
    notes.push({ testId: `crosstab-${where}-truncated`, text })
  }
  axisNote(result.rows, rowsLabel.value, 'rows')
  axisNote(result.columns, columnsLabel.value, 'columns')
  if (notes.length) {
    notes.push({
      testId: 'crosstab-truncated-totals',
      text: 'The totals and percentages also count the annotations of the values not shown, so the cells shown ' +
        'add up to less than their row or column total (and its percentages to less than 100 %).'
    })
  }
  return notes
})

function shown (count: number | null, rowTotal: number, columnTotal: number): string {
  if (count == null) return '–'
  if (share.value === 'count') return formatCount(count)
  const of = share.value === 'row' ? rowTotal : columnTotal
  return of ? formatShare(count / of) : '–'
}

/** The cell's background: darker the more annotations, none for 0. */
function shade (count: number | null): string | undefined {
  if (!count || !table.value) return undefined
  return `rgba(59, 110, 168, ${(0.08 + 0.42 * (count / table.value.largest)).toFixed(3)})`
}
</script>

<style scoped>
.crosstab--stale {
  opacity: 0.5;
  transition: opacity 0.15s;
}

.crosstab__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.crosstab__warning {
  background: #fffbeb;
  border-left: 3px solid #d69e2e;
  padding: 6px 10px;
  margin: 0 0 12px;
  font-size: 0.875rem;
}

.crosstab__state {
  padding: 24px 0;
}

.crosstab__note {
  color: #4a5568;
  font-size: 0.85rem;
  margin: 4px 0 8px;
}

.crosstab__scroll {
  overflow-x: auto;
  max-width: 100%;
}

.crosstab__table {
  border-collapse: collapse;
  font-size: 0.875rem;
}

.crosstab__table th,
.crosstab__table td {
  padding: 4px 8px;
  border: 1px solid #e2e8f0;
  line-height: 1.4;
}

.crosstab__corner {
  text-align: left;
  font-weight: 600;
  color: #4a5568;
  white-space: nowrap;
}

.crosstab__column {
  font-weight: 600;
  text-align: right;
  vertical-align: bottom;
  max-width: 10rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.crosstab__row {
  font-weight: 400;
  text-align: left;
  max-width: 18rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.crosstab__cell {
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  min-width: 3.5em;
}

.crosstab__total,
.crosstab__total-head {
  background: #f7fafc;
  font-weight: 600;
}

.crosstab__missing,
th.crosstab__missing {
  font-style: italic;
}

.crosstab__link {
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  color: var(--q-primary);
  cursor: pointer;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

.crosstab__link:hover,
.crosstab__link:focus-visible {
  text-decoration: underline;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
