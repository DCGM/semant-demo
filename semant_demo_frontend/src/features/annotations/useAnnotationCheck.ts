import { computed, ref, shallowRef } from 'vue'
import {
  CheckAnnotationsRequestToJSON, CheckBound, CheckKind, type CheckPlan
} from 'src/generated/api'
import {
  aiErrorMessage, captureSession, createContextGuard, isAbortError, postNdjson, reportAiOperation, useApi
} from 'src/shared/api'
import type { AnnotationSet } from './useAnnotationSetChat'

/**
 * The workspace's session-only quality check of an annotation set (#980): plan, run in batches
 * (`POST /api/ai/check_annotations`, NDJSON), and a queue of findings the user reviews with the
 * existing controls. Nothing is stored: dismissals and findings are lost on reload, and a finding
 * whose annotation changed since the check (its `editVersion` or `attributeVersion` moved) is
 * marked *changed since check*.
 */

/** What to check: one tag's fit, or the accepted values of attributes. */
export interface CheckOptions {
  kind: CheckKind
  tagId: string | null
  attributeIds: string[]
  /** Over the run's limit: the first annotations of the set, or a seeded sample. */
  bound: CheckBound
  limit: number | null
}

/** What the batch bar's *Check with AI* menu chose: one tag's fit, or the values of the given attributes. */
export type CheckChoice =
  | { kind: typeof CheckKind.tagFit, tagId: string }
  | { kind: typeof CheckKind.attributes, attributeIds: string[] }

/** A planned check this small starts without asking (#980); a larger one, or one over the limit,
 * shows its plan first. */
export const AUTO_START_BATCHES = 2

/** Stream events are not in the OpenAPI schema: keep these in step with the backend's
 * `schemas.CheckFinding`, `CheckConfiguration` and `AnnotationCheckEvent`. */
export interface CheckFinding {
  annotation_id: string
  tag_id?: string | null
  attribute_id?: string | null
  values?: string[]
  text?: string
  reason: string
  suggestion?: string | null
  edit_version?: number | null
  attribute_version?: number | null
}

export interface CheckConfiguration {
  method: string
  feature: string
  model?: string | null
  tier?: string | null
  provider?: string | null
  temperature?: number | null
  batch_size: number
  sample_seed?: number | null
}

export type CheckOutcome = 'complete' | 'partial' | 'failed'

interface CheckEvent {
  event: 'start' | 'batch' | 'end'
  configuration?: CheckConfiguration
  batch?: number
  checked?: number
  findings?: CheckFinding[]
  invalid?: number
  skipped?: number
  error?: string
  outcome?: CheckOutcome
  total?: number
  failed_batches?: number[]
  stop_reason?: 'quota_exhausted' | 'access_revoked' | null
}

/** A finding in the queue. */
export interface QueuedFinding extends CheckFinding {
  /** Its place in the queue, stable while the check's findings are kept. */
  key: string
  dismissed: boolean
}

/** How the run ended; `cancelled` when the user stopped it, `interrupted` when its stream ended early. */
export interface CheckSummary {
  outcome: CheckOutcome | 'cancelled' | 'interrupted'
  checked: number
  total: number
  failedBatches: number[]
  invalid: number
  skipped: number
  error: string | null
}

/** The versions of an annotation as the page last saw them. */
export interface SeenVersions { editVersion?: number | null, attributeVersion?: number | null }

/** Whether the annotation changed since the check read it (an edit, a review, an assignment). A
 * missing version is 0, as a stored annotation without one (the check's read and the list's rows may
 * differ in leaving it out). */
export function changedSince (finding: CheckFinding, seen: SeenVersions | undefined): boolean {
  if (!seen) return false
  const moved = (then: number | null | undefined, now: number | null | undefined) =>
    now !== undefined && (then ?? 0) !== (now ?? 0)
  return moved(finding.edit_version, seen.editVersion) || moved(finding.attribute_version, seen.attributeVersion)
}

export const CHECK_PATH = '/ai/check_annotations'

/** The request of a check of `set` with `options` (also its plan's). */
export function checkRequest (set: AnnotationSet, options: CheckOptions, seed: number) {
  return {
    collectionId: set.collectionId,
    scope: set.scope,
    annotationIds: set.ids,
    result: { kind: set.result.kind, mode: set.result.mode, k: set.result.k ?? null },
    check: options.kind,
    tagId: options.kind === CheckKind.tagFit ? options.tagId : null,
    attributeIds: options.kind === CheckKind.attributes ? options.attributeIds : [],
    bound: options.bound,
    limit: options.bound === CheckBound.all ? null : options.limit,
    seed
  }
}

const newSeed = () => Math.floor(Math.random() * 2 ** 31)

export function useAnnotationCheck () {
  const api = useApi().default
  /** The set and options of the planned or run check. */
  const set = shallowRef<AnnotationSet | null>(null)
  const options = shallowRef<CheckOptions | null>(null)
  const seed = ref(0)
  const plan = shallowRef<CheckPlan | null>(null)
  const planning = ref(false)
  const running = ref(false)
  const error = ref<string | null>(null)
  const configuration = shallowRef<CheckConfiguration | null>(null)
  const findings = ref<QueuedFinding[]>([])
  const progress = ref({ batches: 0, checked: 0 })
  const summary = ref<CheckSummary | null>(null)
  /** Versions of annotations as the page shows them now (`observe`), for *changed since check*. */
  const seen = ref<Record<string, SeenVersions>>({})
  const current = createContextGuard()
  let abort: AbortController | null = null
  let cancelled = false

  /** Forgets the results of a run (not its set and options). */
  function forgetResults () {
    findings.value = []
    summary.value = null
    configuration.value = null
    progress.value = { batches: 0, checked: 0 }
    error.value = null
  }

  /** Plans a check of `forSet` with `forOptions`: what it would check, in how many batches, at what
   * estimate. No model call. An earlier check's results are forgotten, so its outcome is never shown
   * as the new one's. */
  function prepare (forSet: AnnotationSet, forOptions: CheckOptions) {
    plan.value = null
    return replan(forSet, forOptions)
  }

  async function replan (forSet: AnnotationSet, forOptions: CheckOptions) {
    stopRun()
    current.enter()
    const isCurrent = current.capture()
    running.value = false
    forgetResults()
    set.value = forSet
    options.value = forOptions
    seed.value = newSeed()
    planning.value = true
    try {
      const planned = await api.planAnnotationCheckApiAiCheckAnnotationsPlanPost({
        checkAnnotationsRequest: checkRequest(forSet, forOptions, seed.value)
      })
      if (isCurrent()) plan.value = planned
    } catch (e) {
      const message = await aiErrorMessage(e, 'The check could not be planned.')
      if (isCurrent()) {
        plan.value = null
        error.value = message
      }
    } finally {
      if (isCurrent()) planning.value = false
    }
  }

  /** Changes the bound of the planned check (over the limit) and plans it again; the earlier plan
   * stays shown meanwhile, so the choice keeps its place and focus. */
  async function rebound (bound: CheckBound, limit: number | null) {
    if (!set.value || !options.value) return
    await replan(set.value, { ...options.value, bound, limit })
  }

  /** Plans the same check again after planning failed. */
  async function retryPlan () {
    if (set.value && options.value) await prepare(set.value, options.value)
  }

  /** Runs the planned check: findings arrive per batch; the earlier findings are replaced. */
  async function start () {
    if (!set.value || !options.value || !plan.value || planning.value || running.value) return
    stopRun()
    current.enter()
    const isCurrent = current.capture()
    const inSession = captureSession()
    const live = () => isCurrent() && inSession()
    forgetResults()
    running.value = true
    cancelled = false
    const controller = new AbortController()
    abort = controller
    let ended = false
    try {
      await postNdjson(CHECK_PATH, CheckAnnotationsRequestToJSON(checkRequest(set.value, options.value, seed.value)), {
        signal: controller.signal,
        onValue: (value) => {
          if (!live()) return
          const event = value as CheckEvent
          if (event.event === 'start') {
            configuration.value = event.configuration ?? null
          } else if (event.event === 'batch') {
            progress.value = { batches: progress.value.batches + 1, checked: progress.value.checked + (event.checked ?? 0) }
            const offset = findings.value.length
            findings.value.push(...(event.findings ?? []).map((f, i) => ({ ...f, key: `${event.batch}-${offset + i}`, dismissed: false })))
          } else if (event.event === 'end') {
            ended = true
            summary.value = {
              outcome: event.outcome ?? 'failed',
              checked: event.checked ?? 0,
              total: event.total ?? 0,
              failedBatches: event.failed_batches ?? [],
              invalid: event.invalid ?? 0,
              skipped: event.skipped ?? 0,
              error: event.error ?? null
            }
          }
        },
        onInvalid: (line, e) => console.warn('Annotation check: malformed NDJSON line', line, e)
      })
    } catch (e) {
      if (live() && !isAbortError(e)) error.value = await aiErrorMessage(e, 'The check failed.')
    } finally {
      reportAiOperation()
      if (live()) {
        running.value = false
        abort = null
        if (!ended && (findings.value.length || progress.value.batches || cancelled)) {
          // Stopped by the user, or the stream ended early: what arrived stays.
          summary.value = {
            outcome: cancelled ? 'cancelled' : 'interrupted',
            checked: progress.value.checked,
            total: plan.value?.toCheck ?? 0,
            failedBatches: [],
            invalid: 0,
            skipped: 0,
            error: null
          }
        }
      }
    }
  }

  function stopRun () {
    if (abort) {
      cancelled = true
      abort.abort()
      abort = null
    }
  }

  /** Stops a running check; the findings that arrived stay. */
  function cancel () {
    if (!running.value) return
    stopRun()
  }

  /** Forgets the check and its findings (another collection or account, or a new check). */
  function clear () {
    stopRun()
    current.enter()
    running.value = false
    planning.value = false
    set.value = null
    options.value = null
    plan.value = null
    forgetResults()
    seen.value = {}
  }

  /** Records the versions the page shows for annotations (rows read, edited or opened). */
  function observe (rows: readonly ({ id: string } & SeenVersions)[]) {
    const ids = new Set(findings.value.map(f => f.annotation_id))
    for (const row of rows) {
      if (!ids.has(row.id)) continue
      const before = seen.value[row.id]
      if (before?.editVersion === row.editVersion && before?.attributeVersion === row.attributeVersion) continue
      seen.value[row.id] = { editVersion: row.editVersion, attributeVersion: row.attributeVersion }
    }
  }

  const changed = (finding: CheckFinding) => changedSince(finding, seen.value[finding.annotation_id])

  function dismiss (key: string) {
    const finding = findings.value.find(f => f.key === key)
    if (finding) finding.dismissed = true
  }

  /** Brings the dismissed findings back. */
  function restoreDismissed () {
    for (const finding of findings.value) finding.dismissed = false
  }

  /** Findings left to review: not dismissed and not changed since the check. */
  const open = computed(() => findings.value.filter(f => !f.dismissed && !changed(f)))
  const visible = computed(() => findings.value.filter(f => !f.dismissed))

  /** The next finding left to review after `key` (wrapping), or the first; null when no other is
   * left. With `otherAnnotation` also not about the same annotation, whose findings are shown together. */
  function next (key: string | null, { otherAnnotation = false } = {}): QueuedFinding | null {
    const list = findings.value
    const at = key ? list.findIndex(f => f.key === key) : -1
    const from = list[at]
    const following = [...list.slice(at + 1), ...list.slice(0, Math.max(at, 0))]
    return following.find(f => !f.dismissed && !changed(f) &&
      !(otherAnnotation && f.annotation_id === from?.annotation_id)) ?? null
  }

  /** The findings about an annotation (not dismissed). */
  const about = (annotationId: string | null | undefined) =>
    annotationId ? visible.value.filter(f => f.annotation_id === annotationId) : []

  return {
    set: computed(() => set.value),
    options: computed(() => options.value),
    plan: computed(() => plan.value),
    planning: computed(() => planning.value),
    running: computed(() => running.value),
    error: computed(() => error.value),
    configuration: computed(() => configuration.value),
    findings: computed(() => findings.value),
    visible,
    open,
    progress: computed(() => progress.value),
    summary: computed(() => summary.value),
    /** Findings not yet reviewed: leaving the page loses them. */
    unreviewed: computed(() => open.value.length),
    prepare,
    rebound,
    retryPlan,
    start,
    cancel,
    clear,
    observe,
    changed,
    dismiss,
    restoreDismissed,
    next,
    about
  }
}

export type AnnotationCheck = ReturnType<typeof useAnnotationCheck>
