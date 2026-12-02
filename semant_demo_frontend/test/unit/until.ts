import { flushPromises } from '@vue/test-utils'

// For a step whose outcome comes a few ticks later (a request through the generated client, an
// answer or a file read from its body, a menu Quasar renders on a later tick): the test waits
// for that outcome, not for a fixed number of ticks, which a loaded machine was not always done
// in (#637, #833, #917; CONTRIBUTING.md §4).

/**
 * Waits until `condition()` is truthy, at most `timeout` ms (1 s), then lets one more timer tick
 * pass, so that what the same step still does (a second request, an abort) has happened before
 * the exact checks that follow.
 *
 * It only waits and never fails: the assertion after it reports what was found instead (for
 * example "expected [] to have a length of 1"), so each call is followed by one. The budget is
 * measured with `performance.now()`, which a test faking only `Date` does not stop; it needs real
 * timers otherwise.
 */
export async function until (condition: () => unknown, { timeout = 1000 } = {}): Promise<void> {
  const deadline = performance.now() + timeout
  while (!condition() && performance.now() < deadline) await flushPromises()
  await new Promise(resolve => setTimeout(resolve, 0))
}
