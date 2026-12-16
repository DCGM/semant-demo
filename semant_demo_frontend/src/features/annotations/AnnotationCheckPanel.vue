<template>
  <div class="annotation-check-panel column no-wrap" data-testid="annotation-check-panel">
    <div class="q-px-md q-pt-sm q-pb-sm check-head">
      <q-btn-toggle
        :model-value="scope"
        :options="scopeOptions"
        spread
        dense
        no-caps
        unelevated
        toggle-color="primary"
        color="grey-2"
        text-color="grey-9"
        class="scope-toggle"
        aria-label="Check"
        :disable="busy"
        data-testid="annotation-check-scope"
        @update:model-value="(value: SetScope) => emit('update:scope', value)"
      />
      <div class="text-caption text-grey-8 q-mt-xs" data-testid="annotation-check-session-note">
        <q-icon name="info" size="14px" class="q-mr-xs" aria-hidden="true" />
        Session only: findings are suggestions to review, nothing is changed, and they are lost when you
        reload or leave the page.
      </div>
    </div>

    <q-separator />

    <div class="col scroll q-px-md q-py-sm">
      <!-- Choosing the check: shown until a check is planned. -->
      <section v-if="!check.set.value" aria-label="Choose a check" data-testid="annotation-check-form">
        <div v-if="!available" class="text-grey-7" data-testid="annotation-check-empty">{{ unavailableText }}</div>
        <template v-else>
          <div class="text-subtitle2">{{ setLabel }}</div>
          <q-option-group
            v-model="kind"
            :options="kindOptions"
            dense
            class="q-mt-sm"
            data-testid="annotation-check-kind"
          />
          <q-select
            v-if="kind === CheckKind.tagFit"
            v-model="tagId"
            :options="tagOptions"
            emit-value
            map-options
            dense
            outlined
            label="Tag"
            class="q-mt-sm"
            data-testid="annotation-check-tag"
          />
          <template v-else>
            <q-select
              v-model="attributeIds"
              :options="attributeOptions"
              emit-value
              map-options
              multiple
              use-chips
              dense
              outlined
              label="Attributes"
              class="q-mt-sm"
              :hint="attributeOptions.length ? 'Confirmed annotations with a value of these attributes are checked.' : 'This collection has no attributes.'"
              data-testid="annotation-check-attributes"
            />
          </template>
          <div class="text-caption text-grey-8 q-mt-sm">
            The set is fixed when you plan the check. An AI model reviews the annotations in batches and
            suggests which ones a person should look at again, with a reason.
          </div>
          <q-btn
            unelevated
            no-caps
            color="primary"
            icon="fact_check"
            label="Plan check"
            class="q-mt-sm"
            :loading="resolving || check.planning.value"
            :disable="!canPlan"
            data-testid="annotation-check-plan"
            @click="planCheck"
          />
          <q-banner v-if="formError" dense class="bg-red-1 text-negative q-mt-sm" role="alert">{{ formError }}</q-banner>
        </template>
      </section>

      <template v-else>
        <!-- What is checked, and the plan before any model call. -->
        <section aria-label="Check" data-testid="annotation-check-subject">
          <div class="row items-center no-wrap">
            <div class="col text-subtitle2" data-testid="annotation-check-label">{{ subjectLabel }}</div>
            <q-btn
              v-if="!check.running.value"
              flat
              dense
              no-caps
              size="sm"
              color="primary"
              icon="restart_alt"
              label="New check"
              data-testid="annotation-check-new"
              @click="newCheck"
            />
          </div>
          <div v-if="check.planning.value" class="text-caption text-grey-7" role="status">Planning…</div>
          <div v-if="plan" class="text-caption text-grey-8 q-mt-xs" data-testid="annotation-check-plan-text">
            {{ planText }}
          </div>
          <div v-if="setStale && check.set.value" class="stale-notice text-caption q-mt-xs" role="status">
            {{ check.set.value.scope === 'selection' ? 'The selection' : 'The filters' }} changed since this
            check was planned; it is still about the annotations above.
          </div>
        </section>

        <!-- Over the limit: an explicit bounded or sampled choice. -->
        <section v-if="plan && plan.needsBound && !started" class="q-mt-sm bound" aria-label="Which annotations" data-testid="annotation-check-bound">
          <div class="text-caption text-weight-medium">
            {{ n(plan.checkable) }} annotations are more than one check reviews ({{ n(plan.maxAnnotations) }}). Choose:
          </div>
          <q-option-group
            :model-value="bound"
            :options="boundOptions"
            dense
            @update:model-value="(value: CheckBound) => changeBound(value, limit)"
          />
          <q-input
            :model-value="limit"
            type="number"
            dense
            outlined
            :min="1"
            :max="plan.maxAnnotations"
            label="How many"
            class="q-mt-xs limit-input"
            :disable="bound === CheckBound.all"
            data-testid="annotation-check-limit"
            @change="(value: string | number) => changeBound(bound === CheckBound.all ? CheckBound.first : bound, clampLimit(value))"
          />
        </section>

        <div v-if="plan && !started" class="row q-gutter-sm q-mt-sm">
          <q-btn
            unelevated
            no-caps
            color="primary"
            icon="play_arrow"
            :label="`Check ${plan.toCheck ? n(plan.toCheck) : ''} annotations`"
            :disable="!plan.toCheck"
            data-testid="annotation-check-start"
            @click="check.start()"
          />
        </div>

        <q-banner v-if="check.error.value" dense class="bg-red-1 text-negative q-mt-sm" role="alert" data-testid="annotation-check-error">
          {{ check.error.value }}
        </q-banner>

        <!-- Progress and the end of the run (ADR 0003): findings arrive per batch. -->
        <section v-if="check.running.value" class="q-mt-sm" aria-label="Progress" data-testid="annotation-check-progress">
          <q-linear-progress :value="progressValue" color="primary" rounded class="q-mb-xs" />
          <div class="row items-center no-wrap">
            <div class="col text-caption" role="status">
              Checked {{ n(check.progress.value.checked) }} of {{ n(plan?.toCheck ?? 0) }} ·
              batch {{ n(check.progress.value.batches) }} of {{ n(plan?.batches ?? 0) }}
            </div>
            <q-btn flat dense no-caps color="negative" icon="stop" label="Stop" data-testid="annotation-check-stop" @click="check.cancel()" />
          </div>
        </section>
        <div
          v-if="summaryText"
          class="summary text-caption q-mt-sm"
          :class="`summary--${check.summary.value?.outcome}`"
          role="status"
          data-testid="annotation-check-summary"
        >
          {{ summaryText }}
        </div>
        <div v-if="configurationText" class="text-caption text-grey-7 q-mt-xs" data-testid="annotation-check-configuration">
          {{ configurationText }}
        </div>

        <!-- The queue. -->
        <section v-if="started" class="q-mt-md" aria-label="Findings" data-testid="annotation-check-findings">
          <div class="row items-center no-wrap q-mb-xs">
            <div class="col text-subtitle2">
              Review suggested ({{ n(check.visible.value.length) }})
            </div>
            <q-btn
              flat
              dense
              no-caps
              size="sm"
              color="primary"
              icon="list"
              label="Show in list"
              :disable="!check.visible.value.length"
              data-testid="annotation-check-show-list"
              @click="emit('show-in-list', [...new Set(check.visible.value.map(f => f.annotation_id))])"
            />
            <q-btn
              flat
              dense
              no-caps
              size="sm"
              color="primary"
              icon="skip_next"
              label="Next"
              :disable="!check.visible.value.length"
              data-testid="annotation-check-next"
              @click="openNext"
            />
          </div>
          <div v-if="!check.visible.value.length && !check.running.value" class="text-caption text-grey-8" data-testid="annotation-check-none">
            {{ check.findings.value.length
              ? 'Every finding was dismissed.'
              : `None found by this method in the ${n(check.progress.value.checked)} checked annotations. This does not mean they are all correct.` }}
          </div>
          <q-list separator dense class="findings">
            <q-item
              v-for="finding in check.visible.value"
              :key="finding.key"
              clickable
              :active="finding.key === activeKey"
              active-class="finding--active"
              class="finding"
              data-testid="annotation-check-finding"
              @click="openFinding(finding)"
            >
              <q-item-section>
                <q-item-label class="finding__text">“{{ finding.text }}”</q-item-label>
                <q-item-label caption class="row items-center q-gutter-x-xs">
                  <span class="text-weight-medium">{{ tagName(finding.tag_id) }}</span>
                  <template v-if="finding.attribute_id">
                    <span>· {{ attributeName(finding.attribute_id) }}: {{ finding.values?.join(', ') || 'no value' }}</span>
                  </template>
                  <q-badge
                    v-if="check.changed(finding)"
                    color="positive"
                    outline
                    label="Changed since check"
                    data-testid="annotation-check-changed"
                  />
                </q-item-label>
                <q-item-label class="finding__reason">{{ finding.reason }}</q-item-label>
                <q-item-label v-if="finding.suggestion" caption data-testid="annotation-check-suggestion">
                  Might fit better: <span class="text-weight-medium">{{ finding.suggestion }}</span>
                </q-item-label>
              </q-item-section>
              <q-item-section side top>
                <q-btn
                  flat
                  round
                  dense
                  size="sm"
                  icon="close"
                  aria-label="Dismiss for this session"
                  data-testid="annotation-check-dismiss"
                  @click.stop="check.dismiss(finding.key)"
                >
                  <q-tooltip>Dismiss for this session</q-tooltip>
                </q-btn>
              </q-item-section>
            </q-item>
          </q-list>
        </section>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CheckBound, CheckKind, type Attribute, type Tag } from 'src/generated/api'
import { useQuotaStore } from 'src/features/quota/quotaStore'
import { MAX_SELECTION } from './annotationSelectionStore'
import type { AnnotationCheck, CheckOptions, QueuedFinding } from './useAnnotationCheck'
import type { AnnotationSet, SetScope } from './useAnnotationSetChat'

/**
 * The *Check* side of the workspace's *AI Chat* panel (#980): a session-only, read-only quality
 * check of the selected or all filtered annotations. The user chooses the check (one tag's fit, or
 * attribute values), sees the plan (how many, in how many batches, about what share of today's AI
 * allowance) and, over the limit, chooses the first annotations or a sample; then findings arrive
 * per batch. Each opens its annotation; the user acts with the existing controls, and a finding
 * whose annotation changed since the check is marked.
 */
const props = withDefaults(defineProps<{
  check: AnnotationCheck
  scope: SetScope
  /** Resolves the scope's set (as the set chat does). */
  resolve(scope: SetScope): Promise<AnnotationSet>
  selectionCount: number
  filteredCount: number | null
  topK?: { k: number, mode: string } | null
  /** The selection or the filters changed since the check's set was fixed. */
  setStale?: boolean
  tags: Tag[]
  attributes: Attribute[]
  /** The finding open in the Annotation panel. */
  activeKey?: string | null
  /** A tag to choose first (the open annotation's). */
  preferredTagId?: string | null
}>(), { topK: null, setStale: false, activeKey: null, preferredTagId: null })

const emit = defineEmits<{
  'update:scope': [scope: SetScope]
  open: [finding: QueuedFinding]
  'show-in-list': [ids: string[]]
}>()

const quota = useQuotaStore()
const n = (count: number) => count.toLocaleString('en')
const plural = (count: number, word: string, words = `${word}s`) => `${n(count)} ${count === 1 ? word : words}`

const kind = ref<CheckKind>(CheckKind.tagFit)
const tagId = ref<string | null>(null)
const attributeIds = ref<string[]>([])
const resolving = ref(false)
const formError = ref<string | null>(null)

const kindOptions = [
  { label: 'Tag fit: do the annotations fit the tag’s definition and examples?', value: CheckKind.tagFit },
  { label: 'Attribute values: are the accepted values consistent with their definitions?', value: CheckKind.attributes }
]
const tagOptions = computed(() => props.tags.map(t => ({ label: t.name, value: t.id })))
const activeAttributes = computed(() => props.attributes.filter(a => !a.retired))
const attributeOptions = computed(() => activeAttributes.value.map(a => ({ label: a.name, value: a.id })))

watch(() => [props.preferredTagId, props.tags.map(t => t.id).join()] as const, ([preferred]) => {
  if (!tagId.value || !props.tags.some(t => t.id === tagId.value)) {
    tagId.value = (preferred && props.tags.some(t => t.id === preferred)) ? preferred : props.tags[0]?.id ?? null
  }
}, { immediate: true })
watch(() => activeAttributes.value.map(a => a.id).join(), () => {
  // All of the collection's attributes by default; one deselected stays so.
  attributeIds.value = activeAttributes.value.map(a => a.id)
}, { immediate: true })

const busy = computed(() => props.check.running.value || props.check.planning.value || resolving.value)
const started = computed(() => props.check.running.value || !!props.check.summary.value || props.check.findings.value.length > 0)
const plan = computed(() => props.check.plan.value)

const scopeOptions = computed(() => [
  { label: `Selected (${n(props.selectionCount)})`, value: 'selection' },
  {
    label: props.topK ? `Top ${n(props.filteredCount ?? props.topK.k)}` : `All filtered${props.filteredCount != null ? ` (${n(props.filteredCount)})` : ''}`,
    value: 'filters'
  }
])

const tooMany = computed(() => props.scope === 'filters' && (props.filteredCount ?? 0) > MAX_SELECTION)
const available = computed(() => props.scope === 'selection'
  ? props.selectionCount > 0
  : (props.filteredCount ?? 1) > 0 && !tooMany.value)
const unavailableText = computed(() => props.scope === 'selection'
  ? 'No annotations are selected. Check annotations in the list (also on other pages) to check them.'
  : tooMany.value
    ? `More than ${n(MAX_SELECTION)} annotations match. Narrow the filters, or check selected annotations.`
    : 'No annotations match the current filters.')
const setLabel = computed(() => props.scope === 'selection'
  ? `Check ${plural(props.selectionCount, 'selected annotation')}`
  : props.topK
    ? `Check the top ${n(props.filteredCount ?? props.topK.k)} annotations by relevance`
    : `Check all ${props.filteredCount != null ? plural(props.filteredCount, 'filtered annotation') : 'filtered annotations'}`)

const canPlan = computed(() => !busy.value && available.value && (kind.value === CheckKind.tagFit
  ? !!tagId.value
  : attributeIds.value.length > 0))

async function planCheck () {
  formError.value = null
  resolving.value = true
  try {
    const set = await props.resolve(props.scope)
    const options: CheckOptions = {
      kind: kind.value,
      tagId: kind.value === CheckKind.tagFit ? tagId.value : null,
      attributeIds: kind.value === CheckKind.attributes ? [...attributeIds.value] : [],
      bound: CheckBound.all,
      limit: null
    }
    await props.check.prepare(set, options)
  } catch (e) {
    formError.value = (e as { message?: string })?.message || 'The annotations could not be resolved.'
  } finally {
    resolving.value = false
  }
}

function newCheck () {
  props.check.reset()
}

const tagName = (id: string | null | undefined) => props.tags.find(t => t.id === id)?.name ?? 'Unknown tag'
const attributeName = (id: string | null | undefined) => props.attributes.find(a => a.id === id)?.name ?? 'Unknown attribute'

const subjectLabel = computed(() => {
  const options = props.check.options.value
  const set = props.check.set.value
  if (!options || !set) return ''
  const what = options.kind === CheckKind.tagFit
    ? `Tag fit: ${tagName(options.tagId)}`
    : `Attribute values: ${options.attributeIds.map(attributeName).join(', ')}`
  const of = set.result.kind === 'top_k'
    ? `the top ${n(set.ids.length)} by relevance`
    : set.scope === 'selection' ? plural(set.ids.length, 'selected annotation') : plural(set.ids.length, 'filtered annotation')
  return `${what} · ${of}`
})

const bound = computed(() => props.check.options.value?.bound ?? CheckBound.all)
const limit = computed(() => props.check.options.value?.limit ?? plan.value?.maxAnnotations ?? null)
const boundOptions = computed(() => [
  { label: `The first ${n(limit.value ?? 0)} in the set’s order${props.check.set.value?.result.kind === 'top_k' ? ' (the most relevant)' : ''}`, value: CheckBound.first },
  { label: `A random sample of ${n(limit.value ?? 0)}, spread over documents`, value: CheckBound.sample }
])
const clampLimit = (value: string | number) => {
  const max = plan.value?.maxAnnotations ?? 1
  const parsed = Math.round(Number(value))
  return Number.isFinite(parsed) ? Math.min(max, Math.max(1, parsed)) : max
}
function changeBound (value: CheckBound, count: number | null) {
  void props.check.rebound(value, count ?? plan.value?.maxAnnotations ?? null)
}

/** The run's estimate as a share of today's allowance (the app shows shares, not amounts). */
const costText = computed(() => {
  const p = plan.value
  const limitUsd = quota.status?.limitUsd
  if (!p || !p.toCheck) return ''
  if (!limitUsd || limitUsd <= 0) return ''
  const share = p.estimatedUsd / limitUsd * 100
  const shown = share < 1 ? 'less than 1%' : `about ${Math.round(share)}%`
  const left = quota.status ? Math.max(0, quota.status.remainingUsd / limitUsd * 100) : null
  return ` It uses ${shown} of today’s AI allowance` + (left != null ? ` (${Math.round(left)}% left).` : '.')
})

const planText = computed(() => {
  const p = plan.value
  if (!p) return ''
  const unread = (p.missing ?? 0) + (p.unavailable ?? 0)
  const parts = [`${plural(p.checkable, 'annotation')} of the ${n(p.requested)} can be checked.`]
  if (unread) parts.push(`${n(unread)} can no longer be read and ${unread === 1 ? 'is' : 'are'} left out.`)
  if (p.toCheck) {
    parts.push(`Checks ${plural(p.toCheck, 'annotation')} in ${plural(p.batches, 'batch', 'batches')} of up to ${n(p.batchSize)}.` + costText.value)
  }
  return parts.join(' ')
})

const progressValue = computed(() => {
  const total = plan.value?.batches ?? 0
  return total ? props.check.progress.value.batches / total : 0
})

const summaryText = computed(() => {
  const s = props.check.summary.value
  if (!s) return ''
  const checked = `Checked ${n(s.checked)} of ${n(s.total)}.`
  const extra = [
    s.failedBatches.length ? `${plural(s.failedBatches.length, 'batch', 'batches')} failed (${s.failedBatches.join(', ')}).` : '',
    s.invalid ? `${plural(s.invalid, 'invalid item')} of the model’s output ${s.invalid === 1 ? 'was' : 'were'} dropped.` : '',
    s.skipped ? `${plural(s.skipped, 'annotation')} changed, deleted or left the collection during the check and ${s.skipped === 1 ? 'was' : 'were'} not reviewed.` : '',
    s.error ?? ''
  ].filter(Boolean).join(' ')
  const head = {
    complete: 'Check complete.',
    partial: 'Check partly done.',
    failed: 'Check failed.',
    cancelled: 'Check stopped; the findings so far are kept.',
    interrupted: 'Check interrupted; the findings so far are kept.'
  }[s.outcome]
  return [head, checked, extra].filter(Boolean).join(' ')
})

const configurationText = computed(() => {
  const c = props.check.configuration.value
  if (!c) return ''
  const model = [c.model, c.tier ? `${c.tier} tier` : null].filter(Boolean).join(', ')
  const sample = c.sample_seed != null ? `, sample seed ${c.sample_seed}` : ''
  return `Method: LLM review${model ? ` (${model})` : ''}, batches of ${c.batch_size}${sample}.`
})

function openFinding (finding: QueuedFinding) {
  emit('open', finding)
}

function openNext () {
  const next = props.check.next(props.activeKey)
  if (next) emit('open', next)
}
</script>

<style scoped>
.annotation-check-panel {
  height: 100%;
  min-height: 0;
}

.scope-toggle :deep(.q-btn) {
  font-size: 12px;
  padding: 2px 6px;
}

.stale-notice {
  color: #8a6d00;
  background: #fff8e1;
  border-radius: 4px;
  padding: 4px 8px;
}

.bound {
  background: #f5f7fa;
  border-radius: 4px;
  padding: 6px 8px;
}

.limit-input {
  max-width: 140px;
}

.summary {
  border-radius: 4px;
  padding: 4px 8px;
  background: #eef4ff;
}

.summary--partial,
.summary--cancelled,
.summary--interrupted {
  background: #fff8e1;
  color: #6d5500;
}

.summary--failed {
  background: #fdecea;
  color: #8a1c13;
}

.finding {
  padding-left: 4px;
  padding-right: 4px;
}

.finding--active {
  background: #e8f0fe;
}

.finding__text {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.finding__reason {
  font-size: 13px;
  white-space: pre-line;
}
</style>
