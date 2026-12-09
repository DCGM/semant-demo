import { expect, test, type Page } from '@playwright/test'
import { useViewport } from './support'

// The built-in Help (#875): the user manual of docs/user/ bundled with the build. Public, works
// while the server is unreachable, keyboard-operable, with direct section links that survive a
// reload and browser history in the hash router. The checked articles are the build's own
// (getting-started.md, search.md); their contract is test/unit/helpManual.spec.ts.

const drawerItem = (page: Page, label: string) => page.locator('.q-drawer--left .drawer-item').filter({ hasText: label })
const article = (page: Page) => page.getByTestId('help-article')
const chapters = (page: Page) => page.getByRole('navigation', { name: 'Help chapters' })

/** The heading's distance from the top of the window: below the fixed header, near the top. */
async function expectArrivedAt (page: Page, name: string): Promise<void> {
  const heading = article(page).getByRole('heading', { name, exact: true })
  await expect(heading).toBeVisible()
  await expect.poll(async () => (await heading.boundingBox())?.y ?? -1, { message: `"${name}" is not at the top, below the header` })
    .toBeGreaterThanOrEqual(64)
  expect((await heading.boundingBox())!.y).toBeLessThan(200)
}

test('Help is in the navigation and About, and its contents open the articles', async ({ page }) => {
  await page.goto('/#/about')
  await page.getByRole('main').getByRole('link', { name: 'Help', exact: true }).click()
  await expect(page).toHaveURL(/#\/help$/)
  await expect(page.getByRole('heading', { name: 'Help', level: 1 })).toBeVisible()

  await page.goto('/#/search')
  await drawerItem(page, 'Help').click()
  const contents = page.getByTestId('help-contents')
  await expect(contents.getByRole('heading', { name: 'Getting started', level: 2 })).toBeVisible()
  await contents.getByRole('link', { name: 'Search documents' }).click()

  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(article(page).getByRole('heading', { name: 'Search documents', level: 1 })).toBeVisible()
  await expect(chapters(page).getByRole('link', { name: 'Search documents' })).toHaveAttribute('aria-current', 'page')
  await expect(article(page)).not.toContainText('Author note') // author notes are not shown
})

test('Help works while the server is unreachable and a stored session cannot be verified', async ({ page }) => {
  await page.route('**/api/**', (route) => route.abort('internetdisconnected'))
  const payload = Buffer.from(JSON.stringify({ sub: 'unverified-user' })).toString('base64url')
  await page.addInitScript((token) => localStorage.setItem('auth_token', token), `x.${payload}.y`)

  await page.goto('/#/help/getting-started')

  await expect(page.locator('.session-banner')).toContainText('cannot currently be verified')
  await expect(article(page).getByRole('heading', { name: 'Getting started', level: 1 })).toBeVisible()
  await page.getByLabel('Search Help').fill('filters')
  await expect(page.getByTestId('help-results').getByRole('link').first()).toBeVisible()
})

test('links to sections arrive below the header, and survive reload and browser history', async ({ page }) => {
  await page.goto('/#/help/getting-started')

  // To another article's section.
  await article(page).getByRole('link', { name: 'Filter the results' }).click()
  await expect(page).toHaveURL(/#\/help\/search#filter-the-results$/)
  await expectArrivedAt(page, 'Filter the results')
  await expect(article(page).getByRole('heading', { name: 'Filter the results' })).toBeFocused()

  // Reload and a new tab keep the section.
  await page.reload()
  await expectArrivedAt(page, 'Filter the results')
  const tab = await page.context().newPage()
  await tab.goto(page.url())
  await expectArrivedAt(tab, 'Filter the results')
  await tab.close()

  // Back and forward.
  await page.goBack()
  await expect(page).toHaveURL(/#\/help\/getting-started$/)
  await expect(article(page).getByRole('heading', { name: 'Getting started', level: 1 })).toBeVisible()
  await page.goForward()
  await expectArrivedAt(page, 'Filter the results')

  // A section of the same article, then the same link again after scrolling away.
  await page.goto('/#/help/search')
  const sameArticle = article(page).getByRole('listitem').filter({ hasText: 'Remove some filters' }).getByRole('link')
  await sameArticle.click()
  await expect(page).toHaveURL(/#\/help\/search#filter-the-results$/)
  await expectArrivedAt(page, 'Filter the results')
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await sameArticle.click()
  await expectArrivedAt(page, 'Filter the results')
})

test('an unknown article or section says so and leads back to Help', async ({ page }) => {
  await page.goto('/#/help/no-such-article')
  await expect(page.getByRole('heading', { name: 'Help article not found' })).toBeVisible()
  await page.getByTestId('help-not-found').getByRole('link', { name: 'Help contents' }).click()
  await expect(page).toHaveURL(/#\/help$/)

  await page.goto('/#/help/search#no-such-section')
  await expect(article(page).getByRole('heading', { name: 'Search documents', level: 1 })).toBeInViewport()
})

test('search finds sections, links into them and says when nothing matches', async ({ page }) => {
  await page.goto('/#/help/getting-started')
  await page.getByLabel('Search Help').fill('chips')

  await expect(page).toHaveURL(/#\/help\?q=chips$/)
  await expect(page.getByTestId('help-search-status')).toHaveText('1 section matches “chips”.')
  const result = page.getByTestId('help-results').getByRole('link', { name: /Filter the results/ })
  await expect(page.getByTestId('help-results').locator('mark').first()).toHaveText('chips')
  await result.click()
  await expect(page).toHaveURL(/#\/help\/search#filter-the-results$/)
  await expectArrivedAt(page, 'Filter the results')

  await page.goBack() // the results again
  await expect(page.getByLabel('Search Help')).toHaveValue('chips')
  await expect(page.getByTestId('help-results')).toBeVisible()

  await page.getByLabel('Search Help').fill('xylophone')
  await expect(page.getByTestId('help-search-status')).toHaveText('No Help section matches “xylophone”.')
  await expect(page.getByRole('link', { name: 'Help contents' }).last()).toBeVisible()
})

test('the contextual link of Document search opens its article and returns to the same search', async ({ page }) => {
  await page.goto('/#/search?q=hrad')
  await expect(page).toHaveURL(/q=hrad/)
  await page.getByTestId('search-help').click()

  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(article(page).getByRole('heading', { name: 'Search documents', level: 1 })).toBeVisible()

  await drawerItem(page, 'Document search').click() // Search as it was left (kept page, #605)
  await expect(page).toHaveURL(/#\/search\?.*q=hrad/)
  await expect(page.getByRole('combobox', { name: 'Search query' })).toHaveValue('hrad')
})

test('Help is operable by keyboard', async ({ page }) => {
  await page.goto('/#/help')
  const searchDocuments = chapters(page).getByRole('link', { name: 'Search documents' })
  await page.getByLabel('Search Help').focus()
  for (let i = 0; i < 10 && !(await searchDocuments.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Tab')
  }
  await expect(searchDocuments).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(article(page).getByRole('heading', { name: 'Search documents', level: 1 })).toBeFocused()
})

test('on a phone the chapters fold away and an article is readable', async ({ page }) => {
  await useViewport(page, 'phone')
  await page.goto('/#/help/getting-started')

  await expect(chapters(page)).toBeHidden()
  await page.getByTestId('help-chapters-toggle').click()
  await chapters(page).getByRole('link', { name: 'Search documents' }).click()
  await expect(page).toHaveURL(/#\/help\/search$/)
  const heading = article(page).getByRole('heading', { name: 'Search documents', level: 1 })
  await expect(heading).toBeVisible()
  // Nothing wider than the screen: no sideways scrolling of the page.
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
