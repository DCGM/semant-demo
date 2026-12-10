import { expect, test, type Locator, type Page } from '@playwright/test'
import { ensureLoggedIn, fixture, useViewport } from './support'

// The built-in Help (#875): the user manual of docs/user/ bundled with the build. Public, works
// while the server is unreachable, keyboard-operable, with direct section links that survive a
// reload and browser history in the hash router. These tests use the build's real manual but
// discover its articles, links and headings instead of naming its wording, so ordinary manual
// edits do not break them; the contract and the detailed rendering and search behaviour are
// tested on synthetic articles in test/unit/helpManual.spec.ts. Stable ids they rely on:
// the `search`, `collections` and `annotations` articles (the pages' contextual links, helpLinks.ts).

const drawerItem = (page: Page, label: string) => page.locator('.q-drawer--left .drawer-item').filter({ hasText: label })
const article = (page: Page) => page.getByTestId('help-article')
const title = (page: Page) => article(page).getByRole('heading', { level: 1 })
const chapters = (page: Page) => page.getByRole('navigation', { name: 'Help chapters' })
const heading = (page: Page, id: string) => article(page).locator(`[id="${id}"]`)
const endsWith = (path: string) => new RegExp(`${path.replace(/[/#?]/g, '\\$&')}$`)

/** The heading is at the top of the window, below the fixed header. */
async function expectArrivedAt (target: Locator): Promise<void> {
  await expect(target).toBeVisible()
  await expect.poll(async () => (await target.boundingBox())?.y ?? -1, { message: 'the section is not below the header' })
    .toBeGreaterThanOrEqual(64)
  expect((await target.boundingBox())!.y).toBeLessThan(200)
}

interface SectionLink { from: string, href: string, articleId: string, section: string }

/** The first link of the manual (in contents order) to a section of another or the same article. */
async function findSectionLink (page: Page, sameArticle: boolean): Promise<SectionLink> {
  await page.goto('/#/help')
  const contentsLinks = page.getByTestId('help-contents').locator('a[href^="#/help/"]')
  await expect(contentsLinks.first()).toBeVisible()
  const articles = await contentsLinks.evaluateAll((links) => links.map((link) => link.getAttribute('href')!))
  for (const from of articles) {
    await page.goto(`/${from}`)
    await expect(title(page)).toBeVisible()
    const fromId = from.slice('#/help/'.length)
    const hrefs = await article(page).locator('a[data-help-link]')
      .evaluateAll((links) => links.map((link) => link.getAttribute('href')!))
    for (const href of hrefs) {
      const match = /^#\/help\/([^#]+)#(.+)$/.exec(href)
      if (match && (match[1] === fromId) === sameArticle) return { from, href, articleId: match[1], section: match[2] }
    }
  }
  throw new Error(`the manual has no link to a section of ${sameArticle ? 'the same' : 'another'} article`)
}

test('Help is in the navigation and About, and its contents open the articles', async ({ page }) => {
  await page.goto('/#/about')
  await page.getByRole('main').getByRole('link', { name: 'Help', exact: true }).click()
  await expect(page).toHaveURL(/#\/help$/)
  await expect(page.getByRole('heading', { name: 'Help', level: 1 })).toBeVisible()

  await page.goto('/#/search')
  await drawerItem(page, 'Help').click()
  const first = page.getByTestId('help-contents').locator('a[href^="#/help/"]').first()
  const href = (await first.getAttribute('href'))!
  const name = (await first.textContent())!.trim()
  await first.click()

  await expect(page).toHaveURL(endsWith(href))
  await expect(title(page)).toHaveText(name)
  await expect(chapters(page).locator(`a[href="${href}"]`)).toHaveAttribute('aria-current', 'page')
})

test('Help works while the server is unreachable and a stored session cannot be verified', async ({ page }) => {
  await page.route('**/api/**', (route) => route.abort('internetdisconnected'))
  const payload = Buffer.from(JSON.stringify({ sub: 'unverified-user' })).toString('base64url')
  await page.addInitScript((token) => localStorage.setItem('auth_token', token), `x.${payload}.y`)

  await page.goto('/#/help/search')

  await expect(page.locator('.session-banner')).toContainText('cannot currently be verified')
  const name = (await title(page).textContent())!.trim()
  await page.getByLabel('Search Help').fill(name)
  await expect(page.getByTestId('help-results').locator('a[href="#/help/search"]')).toBeVisible()
})

test('links to sections arrive below the header, and survive reload and browser history', async ({ page }) => {
  const link = await findSectionLink(page, false)

  // To another article's section.
  await article(page).locator(`a[href="${link.href}"]`).first().click()
  await expect(page).toHaveURL(endsWith(link.href))
  await expectArrivedAt(heading(page, link.section))
  await expect(heading(page, link.section)).toBeFocused()

  // Reload and a new tab keep the section.
  await page.reload()
  await expectArrivedAt(heading(page, link.section))
  const tab = await page.context().newPage()
  await tab.goto(page.url())
  await expectArrivedAt(heading(tab, link.section))
  await tab.close()

  // Back and forward.
  await page.goBack()
  await expect(page).toHaveURL(endsWith(link.from))
  await expect(title(page)).toBeVisible()
  await page.goForward()
  await expectArrivedAt(heading(page, link.section))
})

test('a link to a section of the same article arrives there, also again after scrolling away', async ({ page }) => {
  const link = await findSectionLink(page, true)
  const sameArticle = article(page).locator(`a[href="${link.href}"]`).first()

  await sameArticle.click()
  await expect(page).toHaveURL(endsWith(link.href))
  await expectArrivedAt(heading(page, link.section))
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await sameArticle.click()
  await expectArrivedAt(heading(page, link.section))
})

test('an unknown article or section says so and leads back to Help', async ({ page }) => {
  await page.goto('/#/help/no-such-article')
  await expect(page.getByRole('heading', { name: 'Help article not found' })).toBeVisible()
  await page.getByTestId('help-not-found').getByRole('link', { name: 'Help contents' }).click()
  await expect(page).toHaveURL(/#\/help$/)

  await page.goto('/#/help/search#no-such-section')
  await expect(title(page)).toBeInViewport()
})

test('search finds sections, links into them and says when nothing matches', async ({ page }) => {
  const { href, articleId, section } = await findSectionLink(page, false)
  await page.goto(`/#/help/${articleId}`)
  const words = (await heading(page, section).textContent())!.trim()

  await page.getByLabel('Search Help').fill(words)
  await expect(page).toHaveURL(/#\/help\?q=/)
  const result = page.getByTestId('help-results').locator(`a[href="${href}"]`)
  await expect(result).toBeVisible()
  await expect(page.getByTestId('help-search-status')).toHaveText(/^\d+ sections? match(es)? “.+”\.$/)
  await expect(page.getByTestId('help-results').locator('mark').first()).toBeVisible()
  await result.click()
  await expect(page).toHaveURL(endsWith(href))
  await expectArrivedAt(heading(page, section))

  await page.goBack() // the results again
  await expect(page.getByLabel('Search Help')).toHaveValue(words)
  await expect(page.getByTestId('help-results')).toBeVisible()

  await page.getByLabel('Search Help').fill('qzxjvwq')
  await expect(page.getByTestId('help-search-status')).toHaveText('No Help section matches “qzxjvwq”.')
  await expect(page.getByTestId('help-results')).toHaveCount(0)
})

test('the contextual link of Document search opens its article and returns to the same search', async ({ page }) => {
  await page.goto('/#/search?q=hrad')
  await expect(page).toHaveURL(/q=hrad/)
  await page.getByTestId('search-help').click()

  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(title(page)).toBeVisible()

  await drawerItem(page, 'Document search').click() // Search as it was left (kept page, #605)
  await expect(page).toHaveURL(/#\/search\?.*q=hrad/)
  await expect(page.getByRole('combobox', { name: 'Search query' })).toHaveValue('hrad')
})

test('the collection pages link to Help on collections, and on annotations from the annotation tabs', async ({ page }) => {
  await ensureLoggedIn(page, 'owner')
  await page.goto('/#/collections')
  await page.getByTestId('collections-help').click()
  await expect(page).toHaveURL(/#\/help\/collections$/)
  await expect(title(page)).toBeVisible()

  const collection = `/#/collections/${fixture.collection('chronicles').id}`
  for (const [tab, articleId] of [['documents', 'collections'], ['annotations', 'annotations'], ['tags', 'annotations']]) {
    await page.goto(`${collection}/${tab}`)
    await page.getByTestId('collection-help').click()
    await expect(page).toHaveURL(endsWith(`#/help/${articleId}`))
    await expect(title(page)).toBeVisible()
  }
})

test('Help is operable by keyboard', async ({ page }) => {
  await page.goto('/#/help')
  const searchArticle = chapters(page).locator('a[href="#/help/search"]')
  await page.getByLabel('Search Help').focus()
  for (let i = 0; i < 20 && !(await searchArticle.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Tab')
  }
  await expect(searchArticle).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(title(page)).toBeFocused()
})

test('on a phone the chapters fold away, also after choosing one, and an article is readable', async ({ page }) => {
  await useViewport(page, 'phone')
  await page.goto('/#/help/getting-started')

  await expect(chapters(page)).toBeHidden()
  await page.getByTestId('help-chapters-toggle').click()
  await chapters(page).locator('a[href="#/help/search"]').click()
  await expect(page).toHaveURL(/#\/help\/search$/)
  await expect(chapters(page)).toBeHidden()
  await expect(title(page)).toBeInViewport()
  // Nothing wider than the screen: no sideways scrolling of the page.
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
