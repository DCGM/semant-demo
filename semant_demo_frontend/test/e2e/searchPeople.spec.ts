import { expect, test, type Page } from '@playwright/test'

import { fixture, useViewport } from './support'

// Explore filtered by people (#996), without signing in, on the identities of
// semant_demo_backend/tests/entity_seed.py: Jan Novák the hejtman is mentioned in two passages of
// the chronicle; his namesake, a physician, in none of this store's documents.

const NOVAK = '5e3a0000-0000-4000-8000-0000000e4101'
const UNKNOWN = '5e3a0000-0000-4000-8000-0000000e4199'
const chronicle = fixture.document('chronicle').properties.title
const documents = (page: Page) => page.getByTestId('document-result-open')
const chips = (page: Page) => page.getByTestId('applied-filters')

async function choosePerson (page: Page, typed: string, description: string) {
  await page.getByRole('button', { name: 'Search filters' }).click()
  await page.getByLabel('People').click()
  await page.getByLabel('People').pressSequentially(typed)
  await page.getByTestId('entity-option').filter({ hasText: description }).click()
  await page.keyboard.press('Escape')
}

test('a person is found by the beginning of a name and filters documents, then passages', async ({ page }) => {
  await useViewport(page, 'wide')
  await page.goto('/#/search')
  await page.getByRole('button', { name: 'Search filters' }).click()
  await page.getByLabel('People').click()
  await page.getByLabel('People').pressSequentially('nov')
  const candidates = page.getByTestId('entity-option')
  await expect(candidates).toHaveCount(2)
  await expect(candidates.filter({ hasText: 'hejtman' })).toContainText('3 mentions, published 1851–1860')
  await expect(candidates.filter({ hasText: 'lékař' })).toContainText('0 mentions')
  await candidates.filter({ hasText: 'hejtman' }).click()
  await page.keyboard.press('Escape')

  const query = page.getByRole('combobox', { name: 'Search query' })
  await query.press('Enter')
  await expect(chips(page)).toContainText('Person: Jan Novák (1801–1875)')
  await expect(page).toHaveURL(new RegExp(`entities=${NOVAK}`))
  await expect(documents(page)).toHaveCount(1)
  await expect(documents(page)).toContainText(chronicle)

  // With a text query, only passages that mention him themselves; the chip and the URL stay.
  await query.fill('Lhota')
  await query.press('Enter')
  await expect(page.locator('.search-result')).toHaveCount(2)
  await expect(page).toHaveURL(new RegExp(`entities=${NOVAK}`))
  await page.reload()
  await expect(chips(page)).toContainText('Person: Jan Novák (1801–1875)')
  await expect(page.locator('.search-result')).toHaveCount(2)

  await chips(page).getByRole('button', { name: 'Remove' }).first().click()
  await expect(page).not.toHaveURL(/entities=/)
  await expect(page.locator('.search-result').nth(2)).toBeVisible()
  await page.goBack()
  await expect(page.locator('.search-result')).toHaveCount(2)
})

test('a recent search runs again with its person', async ({ page }) => {
  await useViewport(page, 'wide')
  await page.goto('/#/search')
  await choosePerson(page, 'nov', 'hejtman')
  const query = page.getByRole('combobox', { name: 'Search query' })
  await query.fill('Lhota')
  await query.press('Enter')
  await expect(page.locator('.search-result')).toHaveCount(2)
  await page.goto('/#/about')
  await page.goto('/#/search')
  await page.reload()
  await page.getByRole('combobox', { name: 'Search query' }).click()
  const entry = page.getByRole('option').filter({ hasText: 'Person: Jan Novák (1801–1875)' })
  await entry.click()
  await expect(chips(page)).toContainText('Person: Jan Novák')
  await expect(page.locator('.search-result')).toHaveCount(2)
})

test('a card opened at the bottom of the window is shown whole once it is loaded', async ({ page }) => {
  await useViewport(page, 'wide')
  await page.goto('/#/search?q=hejtman')
  const chip = page.locator('.search-result').first().getByTestId('entity-chip').first()
  await chip.scrollIntoViewIfNeeded()
  const { y, height } = (await chip.boundingBox())!
  // The window ends below the loading line, not below the loaded card.
  await page.setViewportSize({ width: 1440, height: Math.ceil(y + height + 70) })
  await page.route(`**/api/entities/${NOVAK}`, async route => {
    await new Promise(resolve => setTimeout(resolve, 1000))
    await route.continue()
  })
  await chip.click()
  await expect(page.getByTestId('entity-popover').getByRole('button', { name: 'Filter by this person' })).toBeInViewport({ ratio: 1 })
})

test('the page of a person leads to their documents; a person that no longer exists finds none', async ({ page }) => {
  await page.goto(`/#/entities/${NOVAK}`)
  await page.getByRole('link', { name: 'Search with this person' }).click()
  await expect(chips(page)).toContainText('Person: Jan Novák')
  await expect(documents(page)).toHaveCount(1)

  await page.goto(`/#/search?entities=${UNKNOWN}`)
  await expect(chips(page)).toContainText('Person: Unknown person')
  await expect(page.getByText('No documents match these filters.')).toBeVisible()
  await expect(page).toHaveURL(new RegExp(`entities=${UNKNOWN}`))
})

test('a passage names its people; one opens their card, filters by them or leads to their page', async ({ page }) => {
  await useViewport(page, 'wide')
  await page.goto('/#/search?q=hejtman')
  const chip = page.locator('.search-result').first().getByTestId('entity-chip').filter({ hasText: 'Jan Novák' })
  await chip.click()
  const card = page.getByTestId('entity-popover')
  await expect(card).toContainText('1801–1875')
  await page.keyboard.press('Escape')
  await expect(card).toHaveCount(0)
  await expect(chip).toBeFocused()

  await chip.click()
  await card.getByRole('button', { name: 'Filter by this person' }).click()
  await expect(chips(page)).toContainText('Person: Jan Novák (1801–1875)')
  await expect(page).toHaveURL(new RegExp(`q=hejtman.*entities=${NOVAK}`))
  await expect(page.locator('.search-result')).toHaveCount(2)

  await page.getByTestId('results-mode-documents').click()
  const result = page.locator('.document-result').first()
  await expect(result.getByRole('group', { name: 'Mentioned in this document:' })).toContainText('Jan Novák')
  await expect(result.getByTestId('document-result-people')).toHaveText('1 person mentioned in the whole document')
  await result.getByTestId('entity-chip').first().click()
  await card.getByRole('link', { name: 'Open details' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Jan Novák' })).toBeVisible()
  await page.goBack()
  await expect(result).toBeVisible()
})
