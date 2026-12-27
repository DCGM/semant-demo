<template>
  <div class="annotation-check-panel column no-wrap" data-testid="annotation-check-panel">
    <!-- 1. What is checked: fixed at the top. -->
    <header class="q-px-md q-pt-sm q-pb-xs" data-testid="annotation-check-subject">
      <div class="row items-center no-wrap">
        <div class="col text-subtitle2 ellipsis" data-testid="annotation-check-label">{{ subjectLabel }}</div>
        <q-btn
          flat
          round
          dense
          size="sm"
          icon="close"
          aria-label="Close the check"
          :disable="check.running.value || check.planning.value"
          data-testid="annotation-check-close"
          @click="emit('close')"
        >
          <q-tooltip>Close the check (its findings are forgotten)</q-tooltip>
        </q-btn>
      </div>
      <div class="text-caption text-grey-7" data-testid="annotation-check-session-note">
        Session only: suggestions to review, nothing is changed; lost when you reload or leave the page.
      </div>
    </header>

    <!-- 2. The run's state: plan, progress and outcome take turns in one slot of a steady height,
         so nothing below moves while a check runs. -->
    <section class="status q-mx-md q-mb-sm" aria-label="Run" aria-live="polite" data-testid="annotation-check-status">
      <div v-if="check.planning.value" class="text-caption text-grey-7" role="status">Planning…</div>

      <template v-else-if="plan && !started">
        <div class="text-caption" data-testid="annotation-check-plan-text">{{ planText }}</div>
        <div v-if="plan.needsBound" class="q-mt-xs" data-testid="annotation-check-bound">
          <div class="text-caption text-weight-medium">
            {{ n(plan.checkable) }} annotations are more than one check reviews ({{ n(plan.maxAnnotations) }}). Choose:
          </div>
          <q-option-group
            :model-value="bound"
            :options="boundOptions"
            dense
            size="sm"
            class="text-caption"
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
        </div>
        <q-btn
          unelevated
          dense
          no-caps
          color="primary"
          icon="play_arrow"
          :label="`Check ${plan.toCheck ? n(plan.toCheck) : ''} annotations`"
          :disable="!plan.toCheck"
          class="q-mt-xs"
          data-testid="annotation-check-start"
          @click="check.start()"
        />
      </template>

      <template v-else-if="check.running.value">
        <q-linear-progress :value="progressValue" color="primary" rounded class="q-mb-xs" />
        <div class="row items-center no-wrap" data-testid="annotation-check-progress">
          <div class="col text-caption" role="status">
            Checked {{ n(check.progress.value.checked) }} of {{ n(plan?.toCheck ?? 0) }} ·
            batch {{ n(check.progress.value.batches) }} of {{ n(plan?.batches ?? 0) }}
          </div>
          <q-btn flat dense no-caps size="sm" color="negative" icon="stop" label="Stop" data-testid="annotation-check-stop" @click="check.cancel()" />
        </div>
      </template>

      <template v-else-if="summaryText">
        <div class="summary text-caption" :class="`summary--${check.summary.value?.outcome}`" role="status" data-testid="annotation-check-summary">
          {{ summaryText }}
        </div>
        <div v-if="configurationText" class="text-caption text-grey-7 q-mt-xs" data-testid="annotation-check-configuration">
          {{ configurationText }}
        </div>
      </template>

      <q-banner v-if="check.error.value" dense class="bg-red-1 text-negative q-mt-xs text-caption" role="alert" data-testid="annotation-check-error">
        {{ check.error.value }}
      </q-banner>
      <div v-if="setStale" class="stale-notice text-caption q-mt-xs" role="status">
        The selection changed since this check was planned; it is still about the annotations above.
      </div>
    </section>

    <q-separator />

    <!-- 3. The findings: picking one highlights its row and the panel stays; *Open* shows it in
         Annotation to act on it. -->
    <section v-if="started" class="col column no-wrap" aria-label="Findings" data-testid="annotation-check-findings">
      <div class="row items-center no-wrap q-px-md q-py-xs">
        <div class="col text-subtitle2">Review suggested ({{ n(check.visible.value.length) }})</div>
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
          @click="focusNext"
        />
        <q-btn
          flat
          dense
          no-caps
          size="sm"
          color="primary"
          icon="filter_list"
          label="Show in list"
          :disable="!check.visible.value.length"
          data-testid="annotation-check-show-list"
          @click="emit('show-in-list', [...new Set(check.visible.value.map(f => f.annotation_id))])"
        >
          <q-tooltip>List only the findings' annotations (Back to your filters returns)</q-tooltip>
        </q-btn>
      </div>
      <div class="col scroll">
        <div v-if="!check.visible.value.length && !check.running.value" class="q-px-md text-caption text-grey-8" data-testid="annotation-check-none">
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
            @click="emit('focus', finding)"
          >
            <q-item-section>
              <q-item-label class="finding__text">“{{ finding.text }}”</q-item-label>
              <q-item-label caption class="row items-center q-gutter-x-xs">
                <span class="text-weight-medium">{{ tagName(finding.tag_id) }}</span>
                <span v-if="finding.attribute_id">· {{ attributeName(finding.attribute_id) }}: {{ finding.values?.join(', ') || 'no value' }}</span>
                <q-badge v-if="check.changed(finding)" color="positive" outline label="Changed since check" data-testid="annotation-check-changed" />
              </q-item-label>
              <q-item-label class="finding__reason">{{ finding.reason }}</q-item-label>
              <q-item-label v-if="finding.suggestion" caption data-testid="annotation-check-suggestion">
                Might fit better: <span class="text-weight-medium">{{ finding.suggestion }}</span>
              </q-item-label>
            </q-item-section>
            <q-item-section side top class="finding__actions">
              <q-btn
                flat
                dense
                no-caps
                size="sm"
                color="primary"
                label="Open"
                data-testid="annotation-check-open"
                @click.stop="emit('open', finding)"
              >
                <q-tooltip>Show it in the Annotation panel to change it</q-tooltip>
              </q-btn>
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
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { CheckBound, CheckKind, type Attribute, type Tag } from 'src/generated/api'
import { useQuotaStore } from 'src/features/quota/quotaStore'
import type { AnnotationCheck, QueuedFinding } from './useAnnotationCheck'

/**
 * The quality check's card at the top of the workspace's *AI Chat* panel (#980): a session-only,
 * read-only check of a fixed set, started from the batch bar (*Check N*). It shows what is checked,
 * the plan (how many, in how many batches, about what share of today's AI allowance) when the run
 * waits for confirmation or, over the limit, for the first annotations or a sample; then progress,
 * the outcome and the method. The findings are reviewed in the list (a filter of their
 * annotations) and the Annotation panel; their reasons can also be read here.
 */
const props = withDefaults(defineProps<{
  check: AnnotationCheck
  /** The selection changed since the check's set was fixed. */
  setStale?: boolean
  tags: Tag[]
  attributes: Attribute[]
  /** The finding open in the Annotation panel. */
  activeKey?: string | null
}>(), { setStale: false, activeKey: null })

const emit = defineEmits<{
  /** Highlight the finding's annotation; the panel stays. */
  focus: [finding: QueuedFinding]
  /** Show the finding's annotation in the Annotation panel. */
  open: [finding: QueuedFinding]
  'show-in-list': [ids: string[]]
  close: []
}>()

const quota = useQuotaStore()
const n = (count: number) => count.toLocaleString('en')
const plural = (count: number, word: string, words = `${word}s`) => `${n(count)} ${count === 1 ? word : words}`

const started = computed(() => props.check.running.value || !!props.check.summary.value || props.check.findings.value.length > 0)
const plan = computed(() => props.check.plan.value)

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

function focusNext () {
  const next = props.check.next(props.activeKey)
  if (next) emit('focus', next)
}
</script>

<style scoped>
.annotation-check-panel {
  height: 100%;
  min-height: 0;
}

/* One slot for plan, progress and outcome: a steady minimum height, so the findings below do
   not move as the run goes from one to the next. */
.status {
  min-height: 72px;
}

.stale-notice {
  color: #8a6d00;
  background: #fff8e1;
  border-radius: 4px;
  padding: 4px 8px;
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

.finding__actions {
  flex-direction: row;
  align-items: center;
}

.finding__reason {
  font-size: 13px;
  white-space: pre-line;
}
</style>
