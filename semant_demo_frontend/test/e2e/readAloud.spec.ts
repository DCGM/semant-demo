import { expect, test, type Page } from '@playwright/test'
import { ensureLoggedIn, fixture, openDocument, selectText } from './support'

// Read aloud in the Language tools of the right sidebar (#350). The e2e profile's fake speech
// provider answers silent audio as long as 0.03 s per character
// (tests/fake_providers.py::fake_speech_wav), so the browser really plays each segment through;
// the profile cuts segments at about 50 characters (tests/e2e_server.py), so the short fixture
// texts are read in several. The fixture "chronicle" document (public) has chronicle_1 (order 0)
// and chronicle_2 (order 1) in "chronicles".

const first = fixture.chunk('chronicle_1').text
const second = fixture.chunk('chronicle_2').text
const start = first.indexOf('hejtman')
const acrossPassages = `${first.slice(start)}Kronikář`

/** The text marked as being read aloud (a CSS Custom Highlight over the unchanged text). */
const spokenText = (page: Page) => page.evaluate(() => {
  const highlight = (CSS.highlights as unknown as Map<string, Iterable<Range>>).get('semant-spoken')
  return highlight ? Array.from(highlight).map(range => range.toString()).join('') : ''
})

test('the reader reads a selection and its reading position aloud, marking what is spoken', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openDocument(page, 'chronicles', 'chronicle')
  await selectText(page, 'chronicle_1', start, 'chronicle_2', 'Kronikář'.length)
  await page.locator('.annotation-popover').getByTestId('popover-read-aloud').click()

  const view = page.getByTestId('tts-view')
  await expect(view.getByTestId('tts-playing-label')).toHaveText('Original · Selection')
  // The part being spoken is marked in the reader, segment by segment, from the selection's start.
  await expect.poll(() => spokenText(page)).not.toBe('')
  expect(acrossPassages.startsWith(await spokenText(page))).toBe(true)
  await expect(view.getByTestId('tts-status')).toContainText('· Czech, Qwen-Audio-3.1-TTS Flash')
  await expect(view.getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  expect(await spokenText(page)).toBe('')

  // Read again: from this tab's memory, without new synthesis.
  const synthesized: string[] = []
  page.on('request', request => { if (request.url().endsWith('/api/tts/segment')) synthesized.push(request.url()) })
  await view.getByTestId('tts-replay').click()
  await expect(view.getByTestId('tts-status')).toContainText('(again, from memory)')
  await expect(view.getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  expect(synthesized).toEqual([])

  // From the reading position (the toolbar): its estimate first, then read until stopped.
  await page.getByTestId('toolbar-read-aloud').locator('button').first().click()
  await expect(view.getByTestId('tts-estimate')).toContainText('characters with Qwen-Audio-3.1-TTS Flash')
  await view.getByTestId('tts-confirm-play').click()
  await expect(view.getByTestId('tts-playing-label')).toHaveText('Original · From here')
  await expect.poll(() => spokenText(page)).not.toBe('')
  expect(first.startsWith(await spokenText(page))).toBe(true)
  await view.getByTestId('tts-stop').click()
  await expect(view.getByTestId('tts-replay')).toBeVisible()
  expect(await spokenText(page)).toBe('')

  // A translation is listened to from its entry, with the small player in the Translate view.
  await selectText(page, 'chronicle_2', 0, 'chronicle_2', 'Kronikář'.length)
  await page.locator('.annotation-popover').getByTestId('popover-translate').click()
  const entry = page.getByTestId('translation-entry').first()
  await expect(entry.getByTestId('translation-result')).toHaveText('Fake translation (eng): Kronikář')
  await entry.getByTestId('translation-listen-translation').click()
  await expect(page.locator('[data-testid="tts-player"]:visible').getByTestId('tts-playing-label')).toHaveText('Translation · English')
  await expect(entry.getByTestId('translation-listen-translation')).toContainText('Stop')
  await expect(entry.getByTestId('translation-listen-translation')).toContainText('Listen to translation (English)', { timeout: 15_000 })
})

test('anyone can listen to a selection of a public document', async ({ page }) => {
  await page.goto(`/#/documents/${fixture.document('chronicle').id}`)
  const words = first.slice(0, first.indexOf(' přijel'))
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', words.length)
  await page.getByTestId('selection-read-aloud').click()

  await expect(page.getByTestId('tts-view').getByTestId('tts-playing-label')).toHaveText('Original · Selection')
  await expect.poll(() => spokenText(page)).toBe(words)
  await expect(page.getByTestId('tts-view').getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  await expect(page.getByTestId('tts-disclosure')).toContainText('through OpenRouter')
})

test('in the public document, a selection made while the text is read aloud stays with its actions', async ({ page }) => {
  await page.goto(`/#/documents/${fixture.document('chronicle').id}`)
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', 4)
  await page.getByTestId('selection-translate').click()
  await page.getByTestId('language-tools-listen').click()

  // Read the whole public document from the first passage shown, after its estimate.
  const view = page.getByTestId('tts-view')
  await view.getByTestId('tts-read-here').click()
  await expect(view.getByTestId('tts-estimate')).toBeVisible()
  await view.getByTestId('tts-confirm-play').click()
  await expect(view.getByTestId('tts-playing-label')).toHaveText('Original · From here')
  await expect(view.getByTestId('tts-status')).toContainText('Reading part 1')

  // A new selection while the reading moves on, segment by segment, and when it ends.
  const words = second.slice(0, second.indexOf(' zaznamenal'))
  await selectText(page, 'chronicle_2', 0, 'chronicle_2', words.length)
  const selection = () => page.evaluate(() => window.getSelection()?.toString() ?? '')
  await expect(page.getByTestId('selection-read-aloud')).toBeVisible()
  await expect(view.getByTestId('tts-status')).toContainText('Reading part 3', { timeout: 15_000 })
  expect(await selection()).toBe(words)
  await expect(page.getByTestId('selection-read-aloud')).toBeVisible()
  await expect(view.getByTestId('tts-status')).toHaveText('Finished.', { timeout: 15_000 })
  expect(await selection()).toBe(words)
  await expect(page.getByTestId('selection-translate')).toBeVisible()
  await expect(view.getByTestId('tts-read-selection')).toBeVisible() // the Language tools have it too

  // Clearing the selection takes its actions away.
  await page.evaluate(() => window.getSelection()?.removeAllRanges())
  await expect(page.getByTestId('selection-translate')).toBeHidden()
})

test('opening the document in another collection stops its reading and forgets it', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openDocument(page, 'chronicles', 'chronicle')
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', first.length)
  await page.locator('.annotation-popover').getByTestId('popover-read-aloud').click()
  const view = page.getByTestId('tts-view')
  await expect(view.getByTestId('tts-status')).toContainText('Reading part 2', { timeout: 15_000 })

  await openDocument(page, 'newspapers', 'chronicle')

  // Nothing of the chronicles reading stays: no player (so nothing to read again), no mark.
  await expect(page.getByTestId('tts-playing-label')).toHaveCount(0)
  expect(await spokenText(page)).toBe('')
})
