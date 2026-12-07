import { flushPromises } from '@vue/test-utils'

// For a step whose outcome comes a few ticks later (a request through the generated client, an
// answer or a file read from its body, a menu Quasar renders on a later tick): the test waits
// for that outcome, not for a fixed number of ticks, which a loaded machine was not always done
// in (#637, #833, #917; CONTRIBUTING.md §4).

/**
 * Waits until `condition()` is truthy. It polls at least `polls` times (50), and goes on until
 * `timeout` ms (1 s) have passed: a runner that stalls for the whole second still polls as often
 * as a fixed tick count would (#919 review).
 *
 * It returns as soon as the condition holds, without polling if it already does. A poll lets a
 * timer tick pass, so after one, what the step chains on at once (promises, a request started
 * right after) has run; what it does later, behind a timer, is not waited for: a check of that
 * waits for it itself, or counts the call that starts it.
 *
 * It only waits and never fails: the assertion after it reports what was found instead (for
 * example "expected [] to have a length of 1"), so each call is followed by one. The budget is
 * measured with `performance.now()`, which a test faking only `Date` does not stop; it needs real
 * timers otherwise.
 */
export async function until (condition: () => unknown, { polls = 50, timeout = 1000 } = {}): Promise<void> {
  const deadline = performance.now() + timeout
  for (let i = 0; !condition() && (i < polls || performance.now() < deadline); i++) await flushPromises()
}
