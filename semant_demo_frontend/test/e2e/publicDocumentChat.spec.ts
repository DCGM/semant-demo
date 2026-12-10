import { expect, test, type Page } from '@playwright/test'
import { chunkText, fixture, selectText, sidebarPanelButton } from './support'

// AI Chat in the public document view (#1022). The e2e profile's fake LLM answers
// "Fake summary of N passage(s); last [docN]." for the [docN]-labelled passages of the last
// user message (tests/fake_providers.py::fake_chat_answer). The fixture "chronicle" document is
// public and has 3 chunks (chronicle_1–3): without a collection the chat reads all of them, also
// chronicle_3, which is only in "newspapers".

const PUBLIC_CHAT_URL = /\/api\/documents\/[^/]+\/chat$/
const answers = (page: Page) => page.getByTestId('chat-answer')

async function ask (page: Page, question: string) {
  await page.getByLabel('Ask about this document').fill(question)
  await page.getByRole('button', { name: 'Send the question' }).click()
}

test('a guest asks about a public document and its selection, and a citation marks the passage in the text', async ({ page }) => {
  await page.goto(`/#/documents/${fixture.document('chronicle').id}`)
  await expect(chunkText(page, 'chronicle_1')).toBeVisible()
  await sidebarPanelButton(page, 'AI Chat').click()
  await expect(page.getByTestId('chat-scope')).toHaveText('Asking about this document')

  await ask(page, 'O čem je dokument?')
  // All three passages; [doc3] is chronicle_3.
  await expect(answers(page)).toHaveText('Fake summary of 3 passage(s); last [S1].')
  await answers(page).getByRole('link', { name: '[S1]' }).click()
  await expect(chunkText(page, 'chronicle_3')).toBeInViewport()
  await expect(chunkText(page, 'chronicle_3')).toHaveClass(/is-cited-chunk/)

  // A typed question is asked about the selection, by its position only.
  await selectText(page, 'chronicle_1', 0, 'chronicle_1', 4)
  await expect(page.getByTestId('chat-focus')).toBeVisible()
  const request = page.waitForRequest(PUBLIC_CHAT_URL)
  await ask(page, 'Co to znamená?')
  const body = (await request).postDataJSON()
  expect(body.focus).toEqual({ kind: 'selection', chunk_id: fixture.chunk('chronicle_1').id, start: 0, end: 4 })
  await expect(page.getByTestId('chat-question-focus')).toHaveCount(1)
  await expect(answers(page)).toHaveCount(2)
})
