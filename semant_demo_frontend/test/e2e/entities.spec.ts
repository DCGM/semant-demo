import { expect, test, type Page } from '@playwright/test'

import { fixture, useViewport } from './support'

// Identities (#948), without signing in: search -> detail -> mention -> reader and back. The
// identities are those of semant_demo_backend/tests/entity_seed.py.

const id = (n: number) => `5e3a0000-0000-4000-8000-0000000e410${n}`
const [NOVAK, NAMESAKE, FORGOTTEN, HIDDEN] = [id(1), id(2), id(5), id(6)]
const cards = (page: Page) => page.getByTestId('entity-card')

test('a namesake is found, told apart, and followed to a mention in the reader and back', async ({ page }) => {
  await page.goto('/#/entities')
  await expect(cards(page)).toHaveCount(6)
  await page.getByLabel('Name, alias or description').fill('novak')
  await page.getByRole('button', { name: 'Find' }).click()
  await expect(cards(page)).toHaveCount(2)
  await expect(cards(page).filter({ hasText: 'born 1832' })).toContainText('lékař')
  await cards(page).filter({ hasText: '1801–1875' }).getByRole('link', { name: 'Jan Novák' }).click()

  await expect(page).toHaveURL(new RegExp(`#/entities/${NOVAK}$`))
  await expect(page.getByTestId('entity-summary')).toContainText('3 mentions in 2 documents')
  await expect(page.getByTestId('mention')).toHaveCount(2) // the third is in a restricted document

  await page.getByRole('tab', { name: 'Documents' }).click()
  await expect(page.getByTestId('document')).toHaveCount(1) // two mentions, one row
  await page.getByTestId('document').click()
  const chunk = fixture.chunk('chronicle_1')
  await expect(page).toHaveURL(new RegExp(`#/documents/${fixture.document('chronicle').id}\\?chunk=${chunk.id}&start=34&end=43`))
  await expect(page.getByTestId('text-scroll')).toContainText('hejtman Jan Novák')
  await page.getByRole('link', { name: 'Back to the identity' }).click()
  await expect(page).toHaveURL(new RegExp(`#/entities/${NOVAK}\\?tab=documents$`))
  await expect(page.getByTestId('document')).toHaveCount(1)
})

test('Enter searches too, and browser back returns to the found identities', async ({ page }) => {
  await page.goto('/#/entities')
  const field = page.getByLabel('Name, alias or description')
  await field.fill('lékař')
  await field.press('Enter')
  await expect(cards(page)).toHaveCount(1)
  await cards(page).getByRole('link').click()
  await expect(page).toHaveURL(new RegExp(NAMESAKE))
  await page.goBack()
  await expect(cards(page)).toHaveCount(1)
  await expect(field).toHaveValue('lékař')
})

test('identities without a mention to show, and an unknown one, say so', async ({ page }) => {
  await useViewport(page, 'phone')
  await page.goto(`/#/entities/${HIDDEN}`)
  await expect(page.getByTestId('list-empty')).toContainText('None of the mentions is in a public document')
  await page.goto(`/#/entities/${FORGOTTEN}`)
  await expect(page.getByTestId('list-empty')).toContainText('No mention of this identity is known')
  await page.goto('/#/entities/5e3a0000-0000-4000-8000-0000000e4199')
  await expect(page.getByTestId('entity-not-found')).toBeVisible()
})
