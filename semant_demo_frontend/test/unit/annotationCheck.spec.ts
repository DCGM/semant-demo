import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Quasar } from 'quasar'

import AnnotationCheckPanel from 'src/features/annotations/AnnotationCheckPanel.vue'
import { changedSince, useAnnotationCheck, type CheckOptions } from 'src/features/annotations/useAnnotationCheck'
import type { AnnotationSet } from 'src/features/annotations/useAnnotationSetChat'

// The session-only quality check of an annotation set (#980): planned before any model call, run in
// batches whose findings arrive as they come, cancellable with the arrived findings kept, and a
// queue whose findings are marked when their annotation changed since the check.

const encoder = new TextEncoder()
const SET: AnnotationSet = { scope: 'selection', collectionId: 'c1', ids: ['a1', 'a2', 'a3'], result: { kind: 'complete' }, seed: 0, source: '' }
const TAG_FIT: CheckOptions = { kind: 'tag_fit', tagId: 't1', attributeIds: [], bound: 'all', limit: null }
const PLAN = {
  requested: 3,
  missing: 0,
  unavailable: 0,
  checkable: 3,
  max_annotations: 200,
  needs_bound: false,
  to_check: 3,
  batch_size: 2,
  batches: 2,
  estimated_usd: 0.1
}
const finding = (id: string, extra: Record<string, unknown> = {}) => ({
  annotation_id: id, tag_id: 't1', text: `text of ${id}`, reason: `Reason for ${id}`, edit_version: 1, attribute_version: 0, ...extra
})

let runs: { body: Record<string, unknown>, controller: ReadableStreamDefaultController<Uint8Array>, signal?: AbortSignal | null }[]
let planBodies: Record<string, unknown>[]
/** Answers the plans instead of the default (a failure, or one held back). */
let planAnswer: (() => Promise<Response>) | null
const originalFetch = globalThis.fetch

function send (run: number, value: unknown) {
  runs[run]!.controller.enqueue(encoder.encode(JSON.stringify(value) + '\n'))
}

beforeEach(() => {
  setActivePinia(createPinia())
  runs = []
  planBodies = []
  planAnswer = null
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input instanceof Request ? input.url : input)
    const body = JSON.parse(String(init?.body ?? (input instanceof Request ? await input.text() : '{}')))
    if (url.endsWith('/api/ai/check_annotations/plan')) {
      planBodies.push(body)
      if (planAnswer) return planAnswer()
      return new Response(JSON.stringify({ ...PLAN, needs_bound: body.bound === 'all' && body.annotation_ids.length > 100 }),
        { status: 200, headers: { 'Content-Type': 'application/json' } })
    }
    if (url.endsWith('/api/ai/check_annotations')) {
      let controller!: ReadableStreamDefaultController<Uint8Array>
      const stream = new ReadableStream<Uint8Array>({ start (c) { controller = c } })
      const signal = init?.signal
      signal?.addEventListener('abort', () => controller.error(new DOMException('aborted', 'AbortError')))
      runs.push({ body, controller, signal })
      return new Response(stream, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } })
    }
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
  }) as unknown as typeof fetch
})

afterEach(() => {
  globalThis.fetch = originalFetch
})

describe('changedSince', () => {
  it('marks a finding whose annotation\'s edit or attribute version moved', () => {
    const f = finding('a1')
    expect(changedSince(f, undefined)).toBe(false)
    expect(changedSince(f, { editVersion: 1, attributeVersion: 0 })).toBe(false)
    expect(changedSince(f, { editVersion: 2, attributeVersion: 0 })).toBe(true)
    expect(changedSince(f, { editVersion: 1, attributeVersion: 1 })).toBe(true)
    // A version left out is 0 (the check's read and the list's rows may differ in that).
    expect(changedSince({ ...f, attribute_version: null }, { editVersion: 1, attributeVersion: 0 })).toBe(false)
    expect(changedSince({ ...f, attribute_version: undefined }, { editVersion: 1, attributeVersion: null })).toBe(false)
  })
})

describe('useAnnotationCheck', () => {
  it('plans first, then shows findings per batch and the outcome', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    expect(planBodies[0]).toMatchObject({ collection_id: 'c1', annotation_ids: ['a1', 'a2', 'a3'], check: 'tag_fit', tag_id: 't1', bound: 'all' })
    expect(check.plan.value?.toCheck).toBe(3)
    expect(runs).toHaveLength(0) // nothing runs before Start

    const running = check.start()
    await flushPromises()
    expect(runs[0]!.body.seed).toBe(planBodies[0]!.seed) // the planned sample is the one run
    send(0, { event: 'start', configuration: { method: 'llm_review', feature: 'annotation_check', model: 'm', batch_size: 2 } })
    send(0, { event: 'batch', batch: 1, checked: 2, findings: [finding('a1')], invalid: 1, skipped: 0 })
    await flushPromises()
    expect(check.findings.value.map(f => f.annotation_id)).toEqual(['a1'])
    expect(check.progress.value).toEqual({ batches: 1, checked: 2 })
    expect(check.running.value).toBe(true)
    send(0, { event: 'batch', batch: 2, checked: 0, findings: [], invalid: 0, skipped: 0, error: 'This batch could not be reviewed.' })
    send(0, { event: 'end', outcome: 'partial', checked: 2, total: 3, invalid: 1, skipped: 0, failed_batches: [2] })
    runs[0]!.controller.close()
    await running
    expect(check.summary.value).toMatchObject({ outcome: 'partial', checked: 2, total: 3, failedBatches: [2], invalid: 1 })
    expect(check.configuration.value?.model).toBe('m')
    expect(check.unreviewed.value).toBe(1)
  })

  it('keeps the arrived findings when stopped', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 2, findings: [finding('a1'), finding('a2')], invalid: 0, skipped: 0 })
    await flushPromises()
    check.cancel()
    await running
    expect(runs[0]!.signal?.aborted).toBe(true)
    expect(check.findings.value).toHaveLength(2)
    expect(check.summary.value).toMatchObject({ outcome: 'cancelled', checked: 2, total: 3 })
    expect(check.running.value).toBe(false)
  })

  it('marks a finding changed when its annotation\'s versions move, and dismisses for the session', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 3, findings: [finding('a1'), finding('a2'), finding('a3')], invalid: 0, skipped: 0 })
    send(0, { event: 'end', outcome: 'complete', checked: 3, total: 3, invalid: 0, skipped: 0, failed_batches: [] })
    runs[0]!.controller.close()
    await running

    check.observe([{ id: 'a1', editVersion: 1, attributeVersion: 0 }, { id: 'a2', editVersion: 2, attributeVersion: 0 }])
    const [first, second, third] = check.findings.value
    expect(check.changed(first!)).toBe(false)
    expect(check.changed(second!)).toBe(true)
    expect(check.unreviewed.value).toBe(2)

    check.dismiss(third!.key)
    expect(check.visible.value.map(f => f.annotation_id)).toEqual(['a1', 'a2'])
    expect(check.unreviewed.value).toBe(1)
    // Next steps through the findings left to review (not dismissed, not changed), wrapping.
    expect(check.next(null)?.annotation_id).toBe('a1')
    expect(check.next(second!.key)?.annotation_id).toBe('a1')
    expect(check.next(first!.key)).toBeNull() // no other is left
    check.restoreDismissed()
    expect(check.next(first!.key)?.annotation_id).toBe('a3')
    expect(check.next(third!.key)?.annotation_id).toBe('a1')
    check.dismiss(third!.key)
    expect(check.about('a2')).toHaveLength(1)

    check.clear()
    expect(check.findings.value).toEqual([])
    expect(check.set.value).toBeNull()
  })

  /** Runs `check` over `SET` with these findings in one batch. */
  async function runWith (check: ReturnType<typeof useAnnotationCheck>, findings: unknown[], end: Record<string, unknown> = {}) {
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    const at = runs.length - 1
    send(at, { event: 'batch', batch: 1, checked: 3, findings, invalid: 0, skipped: 0 })
    send(at, { event: 'end', outcome: 'complete', checked: 3, total: 3, invalid: 0, skipped: 0, failed_batches: [], ...end })
    runs[at]!.controller.close()
    await running
  }

  it('forgets an earlier check\'s results when a new one is planned', async () => {
    const check = useAnnotationCheck()
    await runWith(check, [finding('a1')])
    await check.prepare({ ...SET, ids: ['b1'] }, TAG_FIT)
    expect(check.plan.value?.toCheck).toBe(3)
    expect(check.findings.value).toEqual([])
    expect(check.summary.value).toBeNull()
    expect(check.configuration.value).toBeNull()
  })

  it('steps past the other findings of the same annotation when asked', async () => {
    const check = useAnnotationCheck()
    await runWith(check, [finding('a1', { attribute_id: 'x' }), finding('a1', { attribute_id: 'y' }), finding('a2')])
    const first = check.findings.value[0]!
    expect(check.next(first.key)?.attribute_id).toBe('y')
    expect(check.next(first.key, { otherAnnotation: true })?.annotation_id).toBe('a2')
  })

  it('keeps the plan shown while another bound is planned, and does not start meanwhile', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    let answer!: (r: Response) => void
    planAnswer = () => new Promise(resolve => { answer = resolve })
    const planning = check.rebound('sample', 2)
    await flushPromises()
    expect(check.planning.value).toBe(true)
    expect(check.plan.value?.toCheck).toBe(3)
    await check.start()
    expect(runs).toHaveLength(0)
    answer(new Response(JSON.stringify({ ...PLAN, to_check: 2 }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    await planning
    expect(check.plan.value?.toCheck).toBe(2)
    expect(planBodies[1]).toMatchObject({ bound: 'sample', limit: 2 })
  })

  it('drops the events of a check cleared meanwhile (another collection or account)', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 2, findings: [finding('a1')], invalid: 0, skipped: 0 })
    check.clear() // before the batch's line was read
    expect(runs[0]!.signal?.aborted).toBe(true)
    await running.catch(() => undefined)
    await flushPromises()
    expect(check.findings.value).toEqual([])
    expect(check.summary.value).toBeNull()
  })
})

describe('AnnotationCheckPanel', () => {
  const mountPanel = (check = useAnnotationCheck(), props: Record<string, unknown> = {}) => mount(AnnotationCheckPanel, {
    global: { plugins: [Quasar] },
    props: {
      check,
      tags: [{ id: 't1', name: 'Reform', shorthand: 'R', color: '#000', pictogram: '', definition: '', examples: [] }],
      attributes: [],
      ...props
    }
  })

  it('shows the plan of a check waiting for confirmation, and starts or closes it', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const wrapper = mountPanel(check)
    await flushPromises()
    expect(planBodies[0]).toMatchObject({ check: 'tag_fit', tag_id: 't1', scope: 'selection' })
    expect(wrapper.find('[data-testid="annotation-check-label"]').text()).toBe('Tag fit: Reform · 3 selected annotations')
    expect(wrapper.find('[data-testid="annotation-check-plan-text"]').text()).toContain('3 of 3 annotations can be checked.')
    expect(wrapper.find('[data-testid="annotation-check-run-text"]').text()).toContain('Checks 3 annotations in 2 batches of up to 2.')
    expect(wrapper.find('[data-testid="annotation-check-session-note"]').text()).toContain('lost when you reload')
    expect(wrapper.find('[data-testid="annotation-check-start"]').exists()).toBe(true)
    await wrapper.find('[data-testid="annotation-check-close"]').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('offers to plan again when planning failed', async () => {
    const check = useAnnotationCheck()
    planAnswer = async () => new Response('{}', { status: 500, headers: { 'Content-Type': 'application/json' } })
    await check.prepare(SET, TAG_FIT)
    const wrapper = mountPanel(check)
    expect(wrapper.find('[data-testid="annotation-check-error"]').exists()).toBe(true)
    planAnswer = null
    await wrapper.find('[data-testid="annotation-check-retry-plan"]').trigger('click')
    await flushPromises()
    expect(planBodies[1]).toMatchObject({ annotation_ids: ['a1', 'a2', 'a3'], tag_id: 't1' })
    expect(wrapper.find('[data-testid="annotation-check-error"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="annotation-check-start"]').exists()).toBe(true)
  })

  it('says how many of the set are not checked and why', async () => {
    const check = useAnnotationCheck()
    planAnswer = async () => new Response(JSON.stringify({ ...PLAN, checkable: 1, to_check: 1, batches: 1, missing: 1 }),
      { status: 200, headers: { 'Content-Type': 'application/json' } })
    await check.prepare(SET, TAG_FIT)
    const text = mountPanel(check).find('[data-testid="annotation-check-plan-text"]').text()
    expect(text).toBe('1 of 3 annotations can be checked. 1 not checked: another tag, or rejected. 1 can no longer be read and is left out.')
  })

  it('offers a stopped check again, and dismissed findings back', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 2, findings: [finding('a1'), finding('a2')], invalid: 0, skipped: 0 })
    await flushPromises()
    check.cancel()
    await running
    const wrapper = mountPanel(check, { setStale: true })
    // Changing the selection after the run is ordinary work, not worth a notice.
    expect(wrapper.find('.stale-notice').exists()).toBe(false)
    expect(wrapper.find('[data-testid="annotation-check-counts"]').exists()).toBe(false)
    await wrapper.find('[data-testid="annotation-check-again"]').trigger('click')
    expect(wrapper.emitted('again')).toHaveLength(1)
    await wrapper.find('[data-testid="annotation-check-dismiss"]').trigger('click')
    expect(wrapper.find('[data-testid="annotation-check-counts"]').text()).toContain('1 left to review · 1 dismissed')
    await wrapper.find('[data-testid="annotation-check-restore"]').trigger('click')
    expect(wrapper.findAll('[data-testid="annotation-check-finding"]')).toHaveLength(2)
  })

  it('says that no findings means none found by this method', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 3, findings: [], invalid: 0, skipped: 0 })
    send(0, { event: 'end', outcome: 'complete', checked: 3, total: 3, invalid: 0, skipped: 0, failed_batches: [] })
    runs[0]!.controller.close()
    await running
    const wrapper = mountPanel(check)
    await flushPromises()
    expect(wrapper.find('[data-testid="annotation-check-none"]').text()).toContain('None found by this method in the 3 checked annotations')
    // Nothing to go through: no header, Next or Show in list.
    expect(wrapper.find('[data-testid="annotation-check-findings-head"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="annotation-check-next"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="annotation-check-summary"]').text()).toContain('Check complete. Checked 3 of 3.')
  })

  it('lists findings with reason and suggestion; opening and dismissing them', async () => {
    const check = useAnnotationCheck()
    await check.prepare(SET, TAG_FIT)
    const running = check.start()
    await flushPromises()
    send(0, { event: 'batch', batch: 1, checked: 3, findings: [finding('a1', { suggestion: 'Tradition' }), finding('a2')], invalid: 0, skipped: 0 })
    send(0, { event: 'end', outcome: 'complete', checked: 3, total: 3, invalid: 0, skipped: 0, failed_batches: [] })
    runs[0]!.controller.close()
    await running
    check.observe([{ id: 'a2', editVersion: 5, attributeVersion: 0 }])
    const wrapper = mountPanel(check)
    await flushPromises()

    const items = wrapper.findAll('[data-testid="annotation-check-finding"]')
    expect(items).toHaveLength(2)
    expect(items[0]!.text()).toContain('Reason for a1')
    expect(items[0]!.find('[data-testid="annotation-check-suggestion"]').text()).toContain('Tradition')
    expect(items[1]!.find('[data-testid="annotation-check-changed"]').exists()).toBe(true)

    // Picking a finding only highlights its row (the panel stays); *Open* shows it in Annotation.
    await items[0]!.trigger('click')
    expect(wrapper.emitted('focus')?.[0]?.[0]).toMatchObject({ annotation_id: 'a1' })
    expect(wrapper.emitted('open')).toBeUndefined()
    await items[1]!.find('[data-testid="annotation-check-open"]').trigger('click')
    expect(wrapper.emitted('open')?.[0]?.[0]).toMatchObject({ annotation_id: 'a2' })
    expect(wrapper.emitted('focus')).toHaveLength(1)
    await wrapper.find('[data-testid="annotation-check-show-list"]').trigger('click')
    expect(wrapper.emitted('show-in-list')?.[0]?.[0]).toEqual(['a1', 'a2'])
    await items[0]!.find('[data-testid="annotation-check-dismiss"]').trigger('click')
    expect(wrapper.findAll('[data-testid="annotation-check-finding"]')).toHaveLength(1)
  })
})
