import { expect, test } from '@playwright/test'
import { ensureLoggedIn, fixture, openDocument, selectText, sidebarPanelButton } from './support'

// Contextual translation in the right sidebar (#349). The e2e profile's fake LLM answers
// "Fake translation (<target code>): <source text>" with the text the server read
// (tests/fake_providers.py::fake_reader_translation). The fixture "chronicle" document (public)
// has chronicle_1 (order 0) and chronicle_2 (order 1) in "chronicles". The browser's language is
// en-US, so the target starts as English.

const first = fixture.chunk('chronicle_1').text
// From "hejtman" to the end of "Kronikář" in the next passage.
const start = first.indexOf('hejtman')
const acrossPassages = `${first.slice(start)}Kronikář`

test('the reader keeps the session\'s translations, shows each one\'s source and reopens the popover on the selection', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openDocument(page, 'chronicles', 'chronicle')
  const popover = page.locator('.annotation-popover')
  await selectText(page, 'chronicle_1', start, 'chronicle_2', 'Kronikář'.length)
  await popover.getByTestId('popover-translate').click()

  const panel = page.getByTestId('translation-panel')
  const entries = panel.getByTestId('translation-entry')
  await expect(entries.first().getByTestId('translation-result')).toHaveText(`Fake translation (eng): ${acrossPassages}`)
  await expect(entries.first().getByTestId('translation-original')).toHaveText(acrossPassages)
  await expect(entries.first().getByTestId('translation-reference')).toHaveText('English translation')
  // The popover closes for the sidebar; the selection stays, and a click on it opens the popover again.
  await expect(popover).toHaveCount(0)
  await page.locator('.chunk-annotator .is-selected').first().click()
  await expect(popover.getByTestId('popover-translate')).toBeVisible()

  // Another selection, into Czech: the first translation stays below it.
  await panel.getByTestId('translation-target').click()
  await page.getByRole('option', { name: 'Czech', exact: true }).click()
  await selectText(page, 'chronicle_2', 0, 'chronicle_2', 'Kronikář'.length)
  await popover.getByTestId('popover-translate').click()
  await expect(entries).toHaveCount(2)
  await expect(entries.first().getByTestId('translation-result')).toHaveText('Fake translation (ces): Kronikář')
  await expect(entries.first().getByTestId('translation-reference')).toHaveText('Czech translation')
  await expect(entries.nth(1).getByTestId('translation-result')).toHaveText(`Fake translation (eng): ${acrossPassages}`)
  // The earlier one again, into Czech.
  await entries.nth(1).getByTestId('translation-retranslate').click()
  await expect(entries).toHaveCount(3)
  await expect(entries.first().getByTestId('translation-result')).toHaveText(`Fake translation (ces): ${acrossPassages}`)

  // Its source, exactly: marked in the reader, from "hejtman" on into the next passage.
  await page.keyboard.press('Escape')
  await entries.nth(2).getByTestId('translation-show-source').click()
  const marked = page.locator('.chunk-annotator .is-active-passage')
  await expect(marked.first()).toBeVisible()
  expect((await marked.allTextContents()).join('')).toBe(acrossPassages)

  // Another document has none of these; back on this one, they are still there.
  await page.locator('.doc-header').getByRole('link', { name: 'Back to collection documents' }).click()
  await page.getByText(fixture.document('letters').properties.title, { exact: true }).click()
  await sidebarPanelButton(page, 'Language tools').click()
  await expect(panel.getByTestId('translation-empty')).toBeVisible()
  // Back through the collection's documents to this one, in the same tab.
  await page.goBack()
  await page.goBack()
  await sidebarPanelButton(page, 'Language tools').click()
  await expect(entries).toHaveCount(3)
})

test('anyone can translate a selection of a public document and return to its source', async ({ page }) => {
  await page.goto(`/#/documents/${fixture.document('chronicle').id}`)
  const words = first.slice(0, first.indexOf(' přijel'))
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', words.length)
  await page.getByTestId('selection-translate').click()

  const panel = page.getByTestId('translation-panel')
  const entry = panel.getByTestId('translation-entry')
  await expect(entry.getByTestId('translation-result')).toHaveText(`Fake translation (eng): ${words}`)
  await expect(entry.getByTestId('translation-reference')).toHaveText('English translation')
  await expect(page.getByTestId('selection-translate')).toHaveCount(0)

  // After a click elsewhere in the text, Show source marks the translated words again.
  await page.locator(`.chunk-annotator[data-chunk-id="${fixture.chunk('chronicle_2').id}"] .text-segment`).first().click()
  await entry.getByTestId('translation-show-source').click()
  await expect(page.locator('.chunk-annotator .is-active-passage')).toHaveText(words)
})
