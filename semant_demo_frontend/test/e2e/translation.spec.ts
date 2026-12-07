import { expect, test } from '@playwright/test'
import { ensureLoggedIn, fixture, openDocument, selectText, sidebarPanelButton } from './support'

// Contextual translation in the right sidebar (#349). The e2e profile's fake LLM answers
// "Fake translation (<target code>): <source text>" with the text the server read
// (tests/fake_providers.py::fake_reader_translation). The fixture "chronicle" document has
// chronicle_1 and chronicle_2 in "chronicles".

test('a selection across passages is translated in the sidebar, into Czech and then English, and forgotten in another document', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openDocument(page, 'chronicles', 'chronicle')
  const first = fixture.chunk('chronicle_1').text
  // From "hejtman" to the end of "Kronikář" in the next passage.
  const start = first.indexOf('hejtman')
  await selectText(page, 'chronicle_1', start, 'chronicle_2', 'Kronikář'.length)
  const source = `${first.slice(start)}Kronikář`

  await page.locator('.annotation-popover').getByTestId('popover-translate').click()

  const panel = page.getByTestId('translation-panel')
  await expect(panel).toBeVisible()
  await expect(panel.getByTestId('translation-result')).toHaveText(`Fake translation (ces): ${source}`)
  await expect(panel.getByTestId('translation-original')).toHaveText(source)
  await expect(panel.getByTestId('translation-scope')).toContainText('across 2 passages')
  // The popover closes; the reader keeps the selection.
  await expect(page.locator('.annotation-popover')).toHaveCount(0)
  await expect(page.locator('.chunk-annotator .is-selected').first()).toBeVisible()

  await panel.getByTestId('translation-target').click()
  await page.getByRole('option', { name: 'English', exact: true }).click()
  await expect(panel.getByTestId('translation-result')).toHaveText(`Fake translation (ces): ${source}`)
  await panel.getByTestId('translation-retranslate').click()
  await expect(panel.getByTestId('translation-result')).toHaveText(`Fake translation (eng): ${source}`)

  // Another document does not show this document's translation.
  await page.locator('.doc-header').getByRole('link', { name: 'Back to collection documents' }).click()
  await page.getByText(fixture.document('letters').properties.title, { exact: true }).click()
  await sidebarPanelButton(page, 'Translate').click()
  await expect(panel.getByTestId('translation-empty')).toBeVisible()
  await expect(panel.getByTestId('translation-result')).toHaveCount(0)
})
