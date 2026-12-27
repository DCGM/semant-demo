<template>
  <div class="compare" :class="{ 'compare--stale': stale }" data-testid="statistics-compare" :aria-busy="stale ? 'true' : 'false'">
    <div class="compare__head">
      <q-btn flat dense no-caps color="primary" icon="arrow_back" label="All statistics" data-testid="compare-back" @click="emit('close')" />
      <h3 class="compare__title">Compare subsets</h3>
    </div>

    <div class="compare__controls">
      <q-select
        :model-value="a" :options="choices" option-value="value" option-label="label" emit-value map-options
        :option-disable="(c: SubsetChoice) => !!c.disabled" clearable
        dense outlined options-dense label="Subset A" class="compare__subset" data-testid="compare-a"
        @update:model-value="(v: SubsetSpec | null) => emit('subsets', v, b)"
      >
        <template #option="scope">
          <q-item v-bind="scope.itemProps">
            <q-item-section>
              <q-item-label>{{ scope.opt.label }}</q-item-label>
              <q-item-label v-if="scope.opt.disabled" caption>{{ scope.opt.disabled }}</q-item-label>
            </q-item-section>
          </q-item>
        </template>
      </q-select>
      <q-btn
        flat round dense icon="swap_horiz" color="primary" aria-label="Swap A and B" :disable="!a && !b"
        data-testid="compare-swap" @click="emit('subsets', b, a)"
      >
        <q-tooltip>Swap A and B</q-tooltip>
      </q-btn>
      <q-select
        :model-value="b" :options="choices" option-value="value" option-label="label" emit-value map-options
        :option-disable="(c: SubsetChoice) => !!c.disabled" clearable
        dense outlined options-dense label="Subset B" class="compare__subset" data-testid="compare-b"
        @update:model-value="(v: SubsetSpec | null) => emit('subsets', a, v)"
      >
        <template #option="scope">
          <q-item v-bind="scope.itemProps">
            <q-item-section>
              <q-item-label>{{ scope.opt.label }}</q-item-label>
              <q-item-label v-if="scope.opt.disabled" caption>{{ scope.opt.disabled }}</q-item-label>
            </q-item-section>
          </q-item>
        </template>
      </q-select>
      <q-select
        :model-value="dimension" :options="dimensions" emit-value map-options dense outlined options-dense
        label="Compare by" class="compare__dimension" data-testid="compare-dimension"
        @update:model-value="(d: string) => emit('dimension', d)"
      />
    </div>

    <p v-if="selectionChanged" class="compare__note compare__notice" data-testid="compare-selection-changed">
      {{ selectionChanged }}
      <q-btn flat dense no-caps color="primary" label="Compare the current selection" data-testid="compare-selection-refresh" @click="emit('refresh-selection')" />
    </p>
    <p v-if="statusNote && a && b" class="compare__note" data-testid="compare-status-note">{{ statusNote }}</p>
    <p v-if="personal" class="compare__note" data-testid="compare-personal">
      The current filters and the selection are yours alone: a link to this comparison shows another member their own.
      Compare saved filters to share it.
    </p>

    <div v-if="!a || !b" class="compare__state text-grey-8" data-testid="compare-choose">
      Choose subset {{ a ? 'B' : b ? 'A' : 'A and B' }}: the current filters, the selected annotations or a saved filter.
      <template v-if="offerSave">
        To compare the current filters with other filters, save them, then change the filters above.
      </template>
      <q-btn
        v-if="offerSave" flat dense no-caps color="primary" icon="bookmark_add" label="Save current filters…"
        data-testid="compare-save" @click="emit('save')"
      />
    </div>
    <p v-else-if="unavailable" class="compare__state text-grey-8" data-testid="compare-unavailable">
      {{ unavailable }}
    </p>
    <div v-else-if="error" class="compare__state text-negative" role="alert" data-testid="compare-error">
      {{ error }}
      <q-btn flat dense no-caps color="primary" label="Retry" @click="emit('retry')" />
    </div>
    <p v-else-if="!comparison" class="compare__state text-grey-8" data-testid="compare-loading">Comparing…</p>
    <template v-else>
      <!-- The overlap first: the subsets are never assumed disjoint. -->
      <div class="compare__overlap" data-testid="compare-overlap">
        <div class="compare__overlap-bar" role="img" :aria-label="overlapText">
          <span v-for="s in overlapSegments" :key="s.part" :class="`compare__segment compare__segment--${s.part}`" :style="{ flexGrow: s.count }" />
        </div>
        <ul class="compare__parts">
          <li v-for="p in PARTS" :key="p.part" :data-testid="`compare-part-${p.part}`">
            <span :class="`compare__swatch compare__swatch--${p.part}`" aria-hidden="true" />
            {{ partTitle(p.part) }}:
            <CountLink :count="partCount(comparison.total, p.part)" :title="`List the ${partTitle(p.part).toLowerCase()} annotations`" :disabled="stale" @drill="emit('drill', p.part, null)" />
          </li>
        </ul>
      </div>

      <p v-if="emptySubset" class="compare__state text-grey-8" data-testid="compare-empty">
        {{ emptySubset }}
      </p>
      <p v-else-if="!facet" class="compare__state text-grey-8" data-testid="compare-facet-unavailable">
        {{ dimensionName }} is not available for these subsets: too many source documents to count. Narrow them to see it.
      </p>
      <template v-else-if="table">
        <p class="compare__note" data-testid="compare-denominators">
          Shares are of each subset's own {{ attribute ? 'counted annotations' : 'annotations' }}:
          A {{ formatCount(table.total.a) }}, B {{ formatCount(table.total.b) }}.
          <template v-if="attribute">
            {{ attribute.name }} counts the confirmed annotations whose tag it applies to, as its accepted values (retained
            values of other tags are not counted).
          </template>
        </p>
        <p v-if="multiValued" class="compare__note" data-testid="compare-multi-valued">
          An annotation with several values of {{ attribute!.name }} is counted under each, so its lines can add up to more than the subset.
        </p>
        <div class="compare__scroll">
          <table class="compare__table" :data-testid="`compare-table-${dimension}`">
            <caption class="sr-only">{{ dimensionName }}: annotations of subset A and subset B, their shares and their overlap</caption>
            <thead>
              <tr>
                <th scope="col" class="compare__label-head">{{ dimensionName }}</th>
                <th scope="col" class="compare__num">A</th>
                <th scope="col" class="compare__share-head">% of A</th>
                <th scope="col" class="compare__num">B</th>
                <th scope="col" class="compare__share-head">% of B</th>
                <th scope="col" class="compare__num compare__overlap-head">Only in A</th>
                <th scope="col" class="compare__num compare__overlap-head">In both</th>
                <th scope="col" class="compare__num compare__overlap-head">Only in B</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="line in table.lines" :key="line.key" :class="{ 'compare__missing': line.value === null }" :data-testid="`compare-row-${line.key}`">
                <th scope="row" class="compare__label" :title="line.label">{{ line.label }}</th>
                <td class="compare__num"><CountLink :count="line.counts.a" :title="`${line.label}: list its annotations in A`" :disabled="stale" @drill="emit('drill', ComparisonPart.a, line)" /></td>
                <td class="compare__share">
                  <ShareBar :count="line.counts.a" :of="table.total.a" :largest="table.largestShare" side="a" />
                </td>
                <td class="compare__num"><CountLink :count="line.counts.b" :title="`${line.label}: list its annotations in B`" :disabled="stale" @drill="emit('drill', ComparisonPart.b, line)" /></td>
                <td class="compare__share">
                  <ShareBar :count="line.counts.b" :of="table.total.b" :largest="table.largestShare" side="b" />
                </td>
                <td v-for="p in OVERLAP_PARTS" :key="p" class="compare__num compare__overlap-cell" :data-testid="`compare-cell-${line.key}-${p}`">
                  <CountLink :count="partCount(line.counts, p)" :title="`${line.label}: list its annotations ${partTitle(p).toLowerCase()}`" :disabled="stale" @drill="emit('drill', p, line)" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="table.truncated" class="compare__note" data-testid="compare-truncated">
          Only the source documents with most annotations are listed.
        </p>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
/**
 * Two subsets of the collection's annotations compared (#821): subset A and subset B (the current
 * filters, the selection or a saved filter), how many annotations each has and how many both, and one
 * dimension counted in each with its share of the subset's own annotations, beside the overlap. Every
 * count emits `drill` with its part and line (null: the whole part): the page lists exactly those
 * annotations. `subsets` and `dimension` change what is compared.
 */
import { computed, defineComponent, h } from 'vue'
import { QBtn, QItem, QItemLabel, QItemSection, QSelect, QTooltip } from 'quasar'
import { ComparisonPart, type AnnotationComparison, type AnnotatedDocument, type Attribute, type Tag } from 'src/generated/api'
import {
  PARTS, QUERY, SELECTION, attributeOf, comparisonTable, facetOfComparison, isMultiValued, partCount, type ComparisonLine, type SubsetChoice, type SubsetSpec
} from './compare'
import { crosstabChoices, dimensionLabel, type CrosstabDimension } from './crosstab'
import { formatCount, formatShare } from './statistics'
import { MAX_SELECTION } from '../annotationSelectionStore'

const props = defineProps<{
  choices: SubsetChoice[]
  a: SubsetSpec | null
  b: SubsetSpec | null
  dimension: CrosstabDimension
  comparison: AnnotationComparison | null
  error: string | null
  /** Why a chosen subset cannot be compared now (e.g. it became ranked); null when both can. */
  unavailable: string | null
  stale?: boolean
  /** How the selection changed since it was taken for the comparison; null when it did not. */
  selectionChanged?: string | null
  /** Why A and B may differ by status alone; null when they count the same statuses. */
  statusNote?: string | null
  /** The current filters can be saved as a live filter from here. */
  canSave?: boolean
  tags: Tag[]
  documents: AnnotatedDocument[]
  attributes: Attribute[]
}>()
const emit = defineEmits<{
  subsets: [a: SubsetSpec | null, b: SubsetSpec | null]
  dimension: [dimension: CrosstabDimension]
  drill: [part: ComparisonPart, line: ComparisonLine | null]
  retry: []
  'refresh-selection': []
  save: []
  close: []
}>()

const OVERLAP_PARTS = [ComparisonPart.aOnly, ComparisonPart.both, ComparisonPart.bOnly]

const dimensions = computed(() => crosstabChoices(props.attributes))
const dimensionName = computed(() => dimensionLabel(props.dimension, props.attributes))
const attribute = computed(() => attributeOf(props.dimension, props.attributes))
const multiValued = computed(() => isMultiValued(props.dimension, props.attributes))
const facet = computed(() => facetOfComparison(props.comparison, props.dimension))
const table = computed(() => (facet.value
  ? comparisonTable(facet.value, { tags: props.tags, documents: props.documents }, props.attributes)
  : null))

/** Saving is offered only where it helps: the chosen subset is the current filters (or none is chosen),
 * so the other one cannot be them; with a saved filter chosen, the current filters are a choice. */
const offerSave = computed(() => !!props.canSave && (props.a ?? props.b ?? QUERY) === QUERY)
/** A subset is the user's own (the current filters or the selection): a link does not carry it. */
const personal = computed(() => [props.a, props.b].some(s => s === QUERY || s === SELECTION))
const subsetName = (spec: SubsetSpec | null) => props.choices.find(c => c.value === spec)?.label ?? ''
function partTitle (part: ComparisonPart): string {
  switch (part) {
    case ComparisonPart.a: return `A (${subsetName(props.a)})`
    case ComparisonPart.b: return `B (${subsetName(props.b)})`
    default: return PARTS.find(p => p.part === part)!.label
  }
}

const overlapSegments = computed(() => (props.comparison
  ? OVERLAP_PARTS.map(part => ({ part, count: partCount(props.comparison!.total, part) })).filter(s => s.count > 0)
  : []))
/** Why there is nothing to compare: a subset without annotations; null when both have some. */
const emptySubset = computed(() => {
  const t = props.comparison?.total
  if (!t || (t.a && t.b)) return null
  const which = t.a ? 'Subset B has' : t.b ? 'Subset A has' : 'Neither subset has any'
  return `${which}${t.a || t.b ? ' no' : ''} annotations: there is nothing to compare. Change the filters or choose another subset.`
})
const overlapText = computed(() => {
  const t = props.comparison?.total
  if (!t) return ''
  return `Only in A ${formatCount(t.a - t.both)}, in both ${formatCount(t.both)}, only in B ${formatCount(t.b - t.both)}`
})

/** A count that lists its annotations; zero is plain text, and so is a count above what can be listed
 * at once, with the reason as its title. */
const CountLink = defineComponent({
  props: { count: { type: Number, required: true }, title: { type: String, required: true }, disabled: Boolean },
  emits: ['drill'],
  setup (p, { emit: e }) {
    return () => {
      if (p.count > MAX_SELECTION) {
        return h('span', {
          class: 'compare__too-many',
          title: `More than ${formatCount(MAX_SELECTION)} annotations cannot be listed at once: list one value of the table ` +
            'instead, or narrow the subsets.'
        }, formatCount(p.count))
      }
      return p.count > 0 && !p.disabled
        ? h('button', { type: 'button', class: 'compare__link', title: p.title, onClick: () => e('drill') }, formatCount(p.count))
        : h('span', { class: p.count ? '' : 'text-grey-6' }, formatCount(p.count))
    }
  }
})

/** A share of a subset with a bar scaled to the largest share of either subset. */
const ShareBar = defineComponent({
  props: { count: { type: Number, required: true }, of: { type: Number, required: true }, largest: { type: Number, required: true }, side: { type: String, required: true } },
  setup (p) {
    return () => {
      const share = p.of ? p.count / p.of : 0
      return h('span', { class: 'compare__share-cell' }, [
        h('span', { class: 'compare__bar-track', 'aria-hidden': 'true' },
          [h('span', { class: `compare__bar compare__bar--${p.side}`, style: { width: `${p.largest ? (share / p.largest) * 100 : 0}%` } })]),
        h('span', { class: 'compare__share-value' }, formatShare(share))
      ])
    }
  }
})
</script>

<style scoped>
.compare--stale {
  opacity: 0.5;
  transition: opacity 0.15s;
}

.compare__head,
.compare__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.compare__title {
  font-size: 1rem;
  font-weight: 600;
  margin: 0;
}

.compare__subset {
  min-width: 240px;
}

.compare__dimension {
  min-width: 200px;
  margin-left: 8px;
}

.compare__state {
  padding: 24px 0;
}

.compare__note {
  color: #4a5568;
  font-size: 0.85rem;
  margin: 4px 0 8px;
  max-width: 900px;
}

.compare__too-many {
  cursor: help;
  text-decoration: underline dotted;
}

.compare__notice {
  color: #7a5c00;
}

.compare__overlap {
  margin: 8px 0 12px;
  max-width: 900px;
}

.compare__overlap-bar {
  display: flex;
  height: 10px;
  border-radius: 5px;
  overflow: hidden;
  background: #edf2f7;
}

.compare__parts {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  list-style: none;
  padding: 0;
  margin: 6px 0 0;
  font-size: 0.9rem;
}

.compare__swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  margin-right: 4px;
}

/* A blue, B orange; the overlap between them. */
.compare__segment--a_only,
.compare__swatch--a_only,
.compare__swatch--a {
  background: #3b82c4;
}

.compare__segment--b_only,
.compare__swatch--b_only,
.compare__swatch--b {
  background: #dd8a2c;
}

.compare__segment--both,
.compare__swatch--both {
  background: #8a6fb0;
}

.compare__scroll {
  overflow-x: auto;
}

.compare__table {
  border-collapse: collapse;
  font-size: 0.9rem;
  min-width: 760px;
}

.compare__table th,
.compare__table td {
  padding: 4px 8px;
  border-bottom: 1px solid #e2e8f0;
  text-align: left;
  white-space: nowrap;
}

.compare__label {
  font-weight: 400;
  max-width: 22rem;
  overflow: hidden;
  text-overflow: ellipsis;
}

.compare__missing .compare__label {
  font-style: italic;
  color: #4a5568;
}

.compare__num {
  text-align: right !important;
  font-variant-numeric: tabular-nums;
}

.compare__overlap-head,
.compare__overlap-cell {
  background: #f7fafc;
}

.compare__share-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.compare__bar-track {
  display: inline-block;
  width: 90px;
  height: 8px;
  background: #edf2f7;
  border-radius: 4px;
  overflow: hidden;
}

.compare__bar {
  display: block;
  height: 100%;
}

.compare__bar--a {
  background: #3b82c4;
}

.compare__bar--b {
  background: #dd8a2c;
}

.compare__share-value {
  min-width: 3.5rem;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.compare__link {
  background: none;
  border: 0;
  padding: 0;
  color: var(--q-primary);
  cursor: pointer;
  font: inherit;
  text-decoration: underline;
  text-decoration-color: transparent;
}

.compare__link:hover,
.compare__link:focus-visible {
  text-decoration-color: currentColor;
}
</style>
