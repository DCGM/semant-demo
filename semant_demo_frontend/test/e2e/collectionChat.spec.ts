import { expect, test, type Page } from '@playwright/test'
import { apiToken, ensureLoggedIn, fixture, logOut, sidebarPanelButton } from './support'

// Collection chat in the right sidebar of the collection pages (#247, ADR 0012). The server plans
// once, then searches the collection's passages for the question. The e2e profile's fake LLM
// answers the plan with text that is not JSON, so the chat falls back to searching the question;
// the answer is "Fake summary of N passage(s); last [docN]." for the passages found
// (tests/fake_providers.py::fake_chat_answer). The facts path is covered by the backend tests.
// "chronicles" holds chronicle_1, chronicle_2 and the letters' chunks; "newspapers" chronicle_3
// and the gazette's.

const CHAT_URL = /\/api\/user_collections\/[^/]+\/chat$/
// The answer's text; the note under it (passages found, facts read) follows in the same element.
const ANSWER = /^Fake summary of \d+ passage\(s\); last \[S1]\./
const answers = (page: Page) => page.getByTestId('chat-answer')
const chatPanel = (page: Page) => page.locator('[data-sidebar-panel="collection-chat"]')
const storedChats = (page: Page) =>
  page.evaluate(() => Object.keys(localStorage).filter(key => key.startsWith('semant.chat.')).length)

async function openCollection (page: Page, collectionKey: string) {
  await page.locator('.q-drawer').getByText('Collections', { exact: true }).click()
  await page.getByText(fixture.collection(collectionKey).name, { exact: true }).click()
  await expect(page.getByTestId('explore-collection')).toBeEnabled()
}

async function ask (page: Page, question: string) {
  await page.getByLabel('Ask about this collection').fill(question)
  await page.getByRole('button', { name: 'Send the question' }).click()
}

test('an answer cites the collection\'s passages, and a citation opens one in the Document panel', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openCollection(page, 'chronicles')
  await sidebarPanelButton(page, 'AI Chat').click()
  await expect(page.getByTestId('chat-scope')).toHaveText('Asking about this collection')

  const request = page.waitForRequest(CHAT_URL)
  await ask(page, 'hejtman Jan Novák')
  const sent = await request
  expect(sent.url()).toContain(`/api/user_collections/${fixture.collection('chronicles').id}/chat`)
  expect(sent.postDataJSON()).toEqual({ question: 'hejtman Jan Novák', history: [] })

  await expect(answers(page)).toHaveText(ANSWER)
  await expect(page.getByTestId('chat-coverage')).toContainText('found for this question, of the')

  await answers(page).getByRole('link', { name: '[S1]' }).click()
  await expect(page.getByTestId('right-sidebar-title')).toHaveText('Document')
  // A document of "chronicles": the chronicle or the letters, never the gazette.
  const titles = ['chronicle', 'letters'].map(key => fixture.document(key).properties.title)
  await expect(page.getByTestId('chunk-context-title')).toHaveText(new RegExp(`^(${titles.join('|')})$`))

  // Opened in the collection's document view at the cited passage.
  await page.getByTestId('chunk-context-open').click()
  await expect(page).toHaveURL(new RegExp(`/collections/${fixture.collection('chronicles').id}/documents/[^/?]+/v1\\?.*chunk=`))

  // Back in the collection, the chat comes once the collection has loaded again, and the sidebar
  // starts as its rail of icons (the tab's content keeps its width).
  await page.goBack()
  await expect(page.getByTestId('explore-collection')).toBeEnabled()
  await expect(sidebarPanelButton(page, 'AI Chat')).toBeVisible()
  await expect(page.locator('.q-drawer--right')).toHaveClass(/q-drawer--mini/)
})

test('the chat is on every collection tab but Annotations, and keeps its conversation across them', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openCollection(page, 'chronicles')
  await sidebarPanelButton(page, 'AI Chat').click()
  await ask(page, 'hejtman Jan Novák')
  await expect(answers(page)).toHaveText(ANSWER)

  // The Annotations tab has its own annotation chat until the two are joined.
  await page.getByRole('tab', { name: 'Annotations' }).click()
  await expect(chatPanel(page)).toHaveCount(0)

  await page.getByRole('tab', { name: 'Members' }).click()
  await sidebarPanelButton(page, 'AI Chat').click()
  await expect(page.getByTestId('chat-question')).toHaveText('hejtman Jan Novák')
  await expect(answers(page)).toHaveText(ANSWER)
})

test('each collection has its own conversation, kept in the browser until New conversation or sign-out', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await openCollection(page, 'chronicles')
  await sidebarPanelButton(page, 'AI Chat').click()
  await ask(page, 'hejtman Jan Novák')
  await expect(answers(page)).toHaveText(ANSWER)
  // Saved once the answer's stream has ended, a moment after its text shows.
  await expect.poll(() => storedChats(page)).toBe(1)

  await openCollection(page, 'newspapers')
  await sidebarPanelButton(page, 'AI Chat').click()
  await expect(page.getByLabel('Ask about this collection')).toBeVisible()
  await expect(answers(page)).toHaveCount(0)

  await openCollection(page, 'chronicles')
  await sidebarPanelButton(page, 'AI Chat').click()
  await expect(page.getByTestId('chat-question')).toHaveText('hejtman Jan Novák')

  // A follow-up continues the kept conversation.
  const request = page.waitForRequest(CHAT_URL)
  await ask(page, 'A dál?')
  expect((await request).postDataJSON().history).toHaveLength(2)
  await expect(answers(page)).toHaveCount(2)

  await page.getByTestId('chat-new-conversation').click()
  await expect(answers(page)).toHaveCount(0)
  await expect.poll(() => storedChats(page)).toBe(0)

  await ask(page, 'hejtman Jan Novák')
  await expect.poll(() => storedChats(page)).toBe(1)
  await logOut(page)
  expect(await storedChats(page)).toBe(0)
})

test('a user without collection read access cannot chat about it', async ({ request }) => {
  const response = await request.post(`/api/user_collections/${fixture.collection('chronicles').id}/chat`, {
    headers: { Authorization: `Bearer ${await apiToken(request, 'outsider')}` },
    data: { question: 'O čem je sbírka?', history: [] }
  })

  // ADR 0007: a collection the user cannot read answers "not found", not "forbidden".
  expect(response.status()).toBe(404)
})
