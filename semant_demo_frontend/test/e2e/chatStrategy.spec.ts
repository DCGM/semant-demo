import { expect, test, type Page } from '@playwright/test'
import { ensureLoggedIn, fixture, sidebarPanelButton } from './support'

// The app-wide AI chat strategy (#986): chosen in Settings (also by a guest), remembered per
// browser, sent with the AI Chat panels' questions and named under the answers. The e2e server
// loads no Chat Assistant configuration, so the list is offered here and the collection chat's
// answer with a configuration is answered here too (the backend tests run the pipelines).

const CONFIGURATION = {
  id: 'r', name: 'Test RAG', description: 'A configuration for the tests', history: true, explain: true, web_search: true
}
const CHAT_URL = /\/api\/user_collections\/[^/]+\/chat$/

async function offerConfiguration (page: Page) {
  await page.route('**/api/rag/configurations', (route) => route.fulfill({ json: [CONFIGURATION] }))
}

async function openSettings (page: Page) {
  await page.locator('.q-drawer').getByText('Settings', { exact: true }).click()
  await expect(page.getByTestId('settings-dialog')).toBeVisible()
}

async function choose (page: Page, name: string) {
  await page.getByTestId('settings-chat-strategy').click()
  await page.getByRole('option', { name: new RegExp(`^${name}`) }).click()
}

test('a guest chooses the AI chat strategy in Settings, and the choice is kept after a reload', async ({ page }) => {
  await offerConfiguration(page)
  await page.goto('/')

  await openSettings(page)
  await expect(page.getByTestId('settings-chat-strategy')).toContainText('Standard')
  await expect(page.getByTestId('settings-account')).toHaveCount(0)
  await choose(page, 'Test RAG')
  const notes = page.getByTestId('settings-chat-strategy-notes')
  await expect(notes).toContainText('answered with Standard')
  await expect(notes).toContainText('Web search is off in the AI Chat panels.')

  await page.reload()
  await openSettings(page)
  await expect(page.getByTestId('settings-chat-strategy')).toContainText('Test RAG')
})

test('the collection chat sends the chosen strategy and names it under the answer; Change opens Settings', async ({ page }) => {
  await offerConfiguration(page)
  await ensureLoggedIn(page, 'owner')
  await openSettings(page)
  await choose(page, 'Test RAG')
  await page.keyboard.press('Escape')

  let sent: Record<string, unknown> | null = null
  await page.route(CHAT_URL, async (route) => {
    sent = route.request().postDataJSON()
    const chunk = fixture.chunk('chronicle_1')
    await route.fulfill({
      contentType: 'application/x-ndjson',
      body: [
        { event: 'delta', text: 'Jan Novák [doc1].' },
        { event: 'sources', sources: [{ citation: 1, chunk_id: chunk.id, document_id: fixture.document('chronicle').id, order: chunk.order, from_page: null, to_page: null }] },
        { event: 'end', coverage: 'retrieved', used_chunks: 3, total_chunks: 12, retrieval: 'search', strategy: 'r' }
      ].map(event => JSON.stringify(event) + '\n').join('')
    })
  })
  await page.locator('.q-drawer').getByText('Collections', { exact: true }).click()
  await page.getByText(fixture.collection('chronicles').name, { exact: true }).click()
  await sidebarPanelButton(page, 'AI Chat').click()

  await expect(page.getByTestId('chat-strategy')).toContainText('Strategy: Test RAG')
  await page.getByLabel('Ask about this collection').fill('Kdo byl hejtman?')
  await page.getByRole('button', { name: 'Send the question' }).click()

  await expect(page.getByTestId('chat-coverage')).toContainText('Answered by Test RAG from 3 passages it found, of the 12 here.')
  expect(sent).toEqual({ question: 'Kdo byl hejtman?', history: [], strategy: 'r' })

  await page.getByTestId('chat-strategy-change').click()
  await expect(page.getByTestId('settings-dialog')).toBeVisible()
  await choose(page, 'Standard')
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('chat-strategy')).toContainText('Strategy: Standard')
})
