import { expect, test } from '@playwright/test'
import { ensureLoggedIn, fixture, openDocument, selectText } from './support'

// Read aloud in the Language tools of the right sidebar (#350). The e2e profile's fake speech
// provider answers silent wav audio as long as 0.03 s per character
// (tests/fake_providers.py::fake_speech_wav), so the browser really plays each segment through.
// The fixture "chronicle" document (public) has chronicle_1 (order 0) and chronicle_2 (order 1)
// in "chronicles".

const first = fixture.chunk('chronicle_1').text
const start = first.indexOf('hejtman')
const acrossPassages = `${first.slice(start)}Kronikář`

test('the reader reads a selection and its reading position aloud, marking what is spoken', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openDocument(page, 'chronicles', 'chronicle')
  await selectText(page, 'chronicle_1', start, 'chronicle_2', 'Kronikář'.length)
  await page.locator('.annotation-popover').getByTestId('popover-read-aloud').click()

  const view = page.getByTestId('tts-view')
  await expect(view.getByTestId('tts-playing-label')).toHaveText('Original · Selection')
  // The part being spoken is marked in the reader: here the whole selection, one segment.
  const marked = page.locator('.chunk-annotator .is-active-passage')
  await expect(marked.first()).toBeVisible()
  expect((await marked.allTextContents()).join('')).toBe(acrossPassages)
  await expect(view.getByTestId('tts-status')).toContainText('Reading part 1 · Czech, ElevenLabs Flash v2.5')
  await expect(view.getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  await expect(marked).toHaveCount(0)

  // From the reading position (the toolbar), then stopped.
  await page.getByTestId('toolbar-read-aloud').locator('button').first().click()
  await expect(view.getByTestId('tts-playing-label')).toHaveText('Original · From here')
  await expect(marked.first()).toBeVisible()
  expect(first.startsWith((await marked.allTextContents()).join('').slice(0, 20))).toBe(true)
  await view.getByTestId('tts-stop').click()
  await expect(view.getByTestId('tts-replay')).toBeVisible()
  await expect(marked).toHaveCount(0)

  // A translation is listened to from its entry, with the small player in the Translate view.
  await selectText(page, 'chronicle_2', 0, 'chronicle_2', 'Kronikář'.length)
  await page.locator('.annotation-popover').getByTestId('popover-translate').click()
  const entry = page.getByTestId('translation-entry').first()
  await expect(entry.getByTestId('translation-result')).toHaveText('Fake translation (eng): Kronikář')
  await entry.getByTestId('translation-listen-translation').click()
  await expect(page.locator('[data-testid="tts-player"]:visible').getByTestId('tts-playing-label')).toHaveText('Translation · English')
  await expect(entry.getByTestId('translation-listen-translation')).toContainText('Stop')
  await expect(entry.getByTestId('translation-listen-translation')).toContainText('Listen to translation', { timeout: 15_000 })
})

test('anyone can listen to a selection of a public document', async ({ page }) => {
  await page.goto(`/#/documents/${fixture.document('chronicle').id}`)
  const words = first.slice(0, first.indexOf(' přijel'))
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', words.length)
  await page.getByTestId('selection-read-aloud').click()

  await expect(page.getByTestId('tts-view').getByTestId('tts-playing-label')).toHaveText('Original · Selection')
  await expect(page.locator('.chunk-annotator .is-active-passage')).toHaveText(words)
  await expect(page.getByTestId('tts-view').getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  await expect(page.getByTestId('tts-disclosure')).toContainText('through OpenRouter')
})
