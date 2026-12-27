import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Quasar } from 'quasar'

import SelectionBar from 'src/features/annotations/concordance/SelectionBar.vue'
import type { ReviewReport } from 'src/features/annotations/concordance/annotationReviewStore'
import { CheckKind, ReviewAction, type Attribute, type Tag } from 'src/generated/api'

// The workspace's selection and review bar (#459): explicit counts, hidden members, batch
// actions naming their target count, and per-item results with a retry of failed items.

const base = {
  selectedCount: 0,
  total: 120,
  hiddenSelected: 0,
  shownError: null,
  allSelected: false,
  resolving: false,
  tags: [],
  running: false,
  progress: 0,
  runningTarget: 0,
  report: null
}

const mountBar = (props: Partial<InstanceType<typeof SelectionBar>['$props']> = {}) =>
  mount(SelectionBar, { props: { ...base, ...props }, global: { plugins: [[Quasar, {}]] } })

const byTestId = (wrapper: ReturnType<typeof mountBar>, id: string) => wrapper.find(`[data-testid="${id}"]`)

describe('SelectionBar', () => {
  it('says when nothing is selected and offers all matches with their count', async () => {
    const wrapper = mountBar()
    expect(wrapper.text()).toContain('No annotations selected')
    expect(byTestId(wrapper, 'review-approve').exists()).toBe(false)
    await byTestId(wrapper, 'select-all-matches').trigger('click')
    expect(byTestId(wrapper, 'select-all-matches').text()).toBe('Select all 120 matches')
    expect(wrapper.emitted('select-all')).toHaveLength(1)
  })

  it('names the target count of batch actions and shows hidden members', async () => {
    const wrapper = mountBar({ selectedCount: 12, hiddenSelected: 3 })
    expect(byTestId(wrapper, 'review-approve').text()).toContain('Confirm 12')
    expect(byTestId(wrapper, 'review-delete').text()).toContain('Delete 12…')
    expect(byTestId(wrapper, 'hidden-selected').text()).toContain('3 selected not shown by these filters')
    await byTestId(wrapper, 'review-reject').trigger('click')
    await byTestId(wrapper, 'deselect-hidden').trigger('click')
    expect(wrapper.emitted('review')).toEqual([[ReviewAction.reject]])
    expect(wrapper.emitted('deselect-hidden')).toHaveLength(1)
  })

  it('reports saved, failed, uncertain and missing items and retries only the failed ones', async () => {
    const report: ReviewReport = {
      action: ReviewAction.approve,
      tagId: null,
      target: 10,
      saved: ['a', 'b', 'c', 'd', 'e', 'f', 'g'],
      failed: [{ id: 'h', message: 'x', uncertain: false, version: 0 }, { id: 'i', message: 'y', uncertain: true, version: 2 }],
      conflicts: [],
      missing: ['j'],
      notSent: 0,
      error: null
    }
    const wrapper = mountBar({ selectedCount: 9, report })
    const text = byTestId(wrapper, 'review-report').text()
    expect(text).toContain('Confirmed 7 of 10 annotations. 1 failed.')
    expect(text).toContain('1 uncertain')
    expect(text).toContain('1 no longer exist')
    expect(text).toContain('Saved changes are kept.')
    expect(byTestId(wrapper, 'review-retry').text()).toContain('Retry 2')
    await byTestId(wrapper, 'review-retry').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('offers no retry when every annotation was saved', () => {
    const report: ReviewReport = {
      action: ReviewAction.delete,
      tagId: null,
      target: 2,
      saved: ['a', 'b'],
      failed: [],
      conflicts: [],
      missing: [],
      notSent: 0,
      error: null
    }
    const wrapper = mountBar({ report })
    expect(byTestId(wrapper, 'review-report').find('span').text()).toBe('Deleted 2 of 2 annotations.')
    expect(wrapper.find('[data-testid="review-retry"]').exists()).toBe(false)
  })

  it('reports annotations changed by someone else apart from failures and offers to show them', async () => {
    const report: ReviewReport = {
      action: ReviewAction.reject,
      tagId: null,
      target: 5,
      saved: ['a', 'b', 'c'],
      failed: [],
      conflicts: [{ id: 'd', version: 3 }, { id: 'e', version: 1 }],
      missing: [],
      notSent: 0,
      error: null
    }
    const wrapper = mountBar({ selectedCount: 5, report })
    const text = byTestId(wrapper, 'review-report').text()
    expect(text).toContain('Rejected 3 of 5 annotations.')
    expect(text).toContain('2 were changed by someone else since you selected them; not saved.')
    expect(text).not.toContain('failed')
    // Conflicts are not retried: sending them again would overwrite a change not seen yet.
    expect(byTestId(wrapper, 'review-retry').exists()).toBe(false)
    await byTestId(wrapper, 'review-show-changed').trigger('click')
    expect(wrapper.emitted('show-changed')).toHaveLength(1)
  })

  it('disables actions while a review is running and shows its progress', () => {
    const wrapper = mountBar({ selectedCount: 400, running: true, progress: 200, runningTarget: 400 })
    expect(byTestId(wrapper, 'review-approve').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Saving 200 / 400')
  })

  it('offers to undo the last change and says when it cannot be undone (#461)', async () => {
    const wrapper = mountBar({ undoable: { kind: 'boundary', items: [{ id: 'a', version: 2, values: { start: 0, end: 3 } }] } })
    expect(byTestId(wrapper, 'undo-bar').text()).toContain('Last change: you changed the boundaries of 1 annotation.')
    await byTestId(wrapper, 'undo').trigger('click')
    expect(wrapper.emitted('undo')).toHaveLength(1)

    await wrapper.setProps({ undoable: null, undoNote: 'Deleted annotations cannot be restored.' })
    expect(byTestId(wrapper, 'undo-bar').text()).toBe('Deleted annotations cannot be restored.')
    expect(byTestId(wrapper, 'undo').exists()).toBe(false)
  })

  it('reports an undo per item', () => {
    const report: ReviewReport = {
      action: 'restore',
      tagId: null,
      target: 3,
      saved: ['a'],
      failed: [],
      conflicts: [{ id: 'b', version: 4 }],
      missing: ['c'],
      notSent: 0,
      error: null
    }
    expect(byTestId(mountBar({ report }), 'review-report').text())
      .toContain('Undo: restored 1 of 3 annotations. 1 was changed again since then; not restored. 1 no longer exist')
  })

  it('uses the singular in the headline for a single annotation (#531)', () => {
    const report: ReviewReport = {
      action: ReviewAction.reject,
      tagId: null,
      target: 1,
      saved: ['a'],
      failed: [],
      conflicts: [],
      missing: [],
      notSent: 0,
      error: null
    }
    expect(byTestId(mountBar({ report }), 'review-report').text()).toContain('Rejected 1 of 1 annotation.')
  })

  it('offers a quality check of the selection by tag fit or attribute values (#980)', async () => {
    const tags = [{ id: 't1', name: 'Reform', color: '#f00' }, { id: 't2', name: 'Place', color: '#0f0' }] as Tag[]
    const checkAttributes = [{ id: 'b1', name: 'Stance' }, { id: 'b2', name: 'Speaker' }] as Attribute[]
    const wrapper = mount(SelectionBar, {
      props: { ...base, selectedCount: 4, checkTags: tags, checkAttributes },
      global: { plugins: [[Quasar, {}]] },
      attachTo: document.body
    })
    expect(byTestId(wrapper, 'check-selection').attributes('aria-label')).toBe('Check the 4 selected with AI')
    await byTestId(wrapper, 'check-selection').trigger('click')
    await flushPromises()
    const items = (id: string) => Array.from(document.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`))
    const tagItems = items('check-tag-fit')
    const allAttributes = items('check-attributes-all')
    const oneAttribute = items('check-attribute')
    expect(tagItems.map(i => i.textContent?.trim())).toEqual(['Reform', 'Place'])
    expect(oneAttribute.map(i => i.textContent?.trim())).toEqual(['Stance', 'Speaker'])
    tagItems[1]!.click()
    allAttributes[0]!.click()
    oneAttribute[0]!.click()
    expect(wrapper.emitted('check')).toEqual([
      [{ kind: CheckKind.tagFit, tagId: 't2' }],
      [{ kind: CheckKind.attributes, attributeIds: ['b1', 'b2'] }],
      [{ kind: CheckKind.attributes, attributeIds: ['b1'] }]
    ])
    wrapper.unmount()
  })

  it('shows how many of the selection a tag check would review, or that none is left to check', async () => {
    const texts = async (props: Record<string, unknown>, id: string) => {
      const wrapper = mount(SelectionBar, { props: { ...base, selectedCount: 4, ...props }, global: { plugins: [[Quasar, {}]] }, attachTo: document.body })
      await byTestId(wrapper, 'check-selection').trigger('click')
      await flushPromises()
      const found = Array.from(document.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`)).map(i => i.textContent?.trim())
      wrapper.unmount()
      return found
    }
    const checkTags = [{ id: 't1', name: 'Reform', color: '#f00' }] as Tag[]
    expect(await texts({ checkTags, checkTagCounts: new Map([['t1', 3]]) }, 'check-tag-count')).toEqual(['3'])
    expect(await texts({ checkTags, checkTagCounts: null }, 'check-tag-count')).toEqual([])
    expect(await texts({ checkTags: [], checkTagCounts: new Map(), tags: checkTags }, 'check-no-tags'))
      .toEqual(['All the selected are rejected; a tag check leaves those out.'])
    expect(await texts({ checkTags: [], checkTagCounts: null, tags: [] }, 'check-no-tags')).toEqual(['This collection has no tags.'])
  })

  it('disables the check while one is planned or run', () => {
    const wrapper = mountBar({ selectedCount: 4, checkBusy: true })
    expect(byTestId(wrapper, 'check-selection').attributes('disabled')).toBeDefined()
  })
})
