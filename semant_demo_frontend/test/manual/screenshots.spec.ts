import { expect, test, type Locator, type Page } from '@playwright/test'
import { execFileSync } from 'child_process'
import { join } from 'path'
import { ensureLoggedIn, fixture } from '../e2e/support'

// The user manual's screenshots (#877): one capture scenario per named image the manual can
// reference (`![alt](image:<id>)` in docs/user). Only the images the manual references are
// captured, each into MANUAL_IMAGES_DIR/<id>.png (default public/help/images, ignored by Git,
// which the build packages as help/images/<id>.png). The `manual` project of
// playwright.config.ts runs this file against the seeded synthetic profile with fake AI
// providers, at a fixed viewport, locale, time zone and colour scheme. Deployment runs it in
// CI for the commit it deploys (.github/workflows/ci-cd.yml, manual-images); locally,
// `make manual-images` (fresh profile) or `make e2e-dev-manual-images` (running fast loop).
//
// A scenario waits for observable completion and returns the element whose bottom ends the
// image: the image is the page shown (below the drawer breakpoint the page has the window's
// width, without navigation and sidebars), from its top to there. Keep each scenario
// independent and read-only: the next one and the manual's text expect the seeded data.

type Scenario = (page: Page) => Promise<Locator>

// Kept pages (#605) stay in the DOM hidden, and collection tabs are pages within the
// collection's page: the outermost one shown.
const page = (p: Page) => p.locator('.q-page:visible').first()

const scenarios: Record<string, Scenario> = {
  /** search.md: Passages for a query with a passage-language filter, its chip and results. */
  'search-filtered-passages': async (p) => {
    await p.goto('/#/search?q=Lhota&chunk_languages=ces')
    await expect(p.locator('.q-chip', { hasText: 'Language: Czech' })).toBeVisible()
    await expect(p.locator('#result-2')).toBeVisible()
    return p.locator('#result-2')
  },

  /** read-sources.md: a search result opened in the reader, text beside its scan page. */
  'reader-text-and-scan': async (p) => {
    const passage = fixture.chunk('chronicle_1')
    await p.goto(`/#/documents/${fixture.document('chronicle').id}?chunk=${passage.id}&from=search`)
    await expect(p.getByTestId('scan-overlay')).toBeAttached()
    await expect(p.getByText(passage.text.slice(0, 20)).first()).toBeVisible()
    return page(p) // the scan fills the page
  },

  /** collections.md: a collection's documents with how much of each is included. */
  'collection-documents': async (p) => {
    await ensureLoggedIn(p, 'owner')
    await p.goto(`/#/collections/${fixture.collection('chronicles').id}/documents`)
    await expect(p.locator('.doc-stats-cell').first()).toBeVisible()
    await expect(p.locator('.doc-stats-cell--loading')).toHaveCount(0)
    return p.locator('.q-table__bottom:visible')
  },

  /** annotations.md: the Annotations workspace, occurrences with their context. */
  'annotations-workspace': async (p) => {
    await ensureLoggedIn(p, 'owner')
    await p.goto(`/#/collections/${fixture.collection('chronicles').id}/annotations`)
    await expect(p.getByTestId('kwic-row').first()).toBeVisible()
    return p.getByTestId('kwic-row').last()
  }
}

// The referenced ids, as packaging will verify them (scripts/manualImages.mjs, an ES module the
// compiled spec cannot import).
const FRONTEND = join(__dirname, '..', '..')
const referenced = new Map(Object.entries(JSON.parse(execFileSync(
  process.execPath, [join(FRONTEND, 'scripts', 'manualImages.mjs'), 'list', '--json'], { encoding: 'utf8' }
)) as Record<string, string[]>))
const outputDir = process.env.MANUAL_IMAGES_DIR ?? join(FRONTEND, 'public', 'help', 'images')

test('every image the manual references has a capture scenario', () => {
  const missing = [...referenced].filter(([id]) => !(id in scenarios))
    .map(([id, articles]) => `${id} (${articles.join(', ')})`)
  expect(missing, 'add a scenario to test/manual/screenshots.spec.ts').toEqual([])
})

for (const id of referenced.keys()) {
  test(`capture ${id}`, async ({ page: p }) => {
    test.skip(!(id in scenarios), 'no scenario (reported above)')
    const end = await scenarios[id](p)
    await p.evaluate(() => document.fonts.ready)
    await expect(p.locator('.q-notification')).toHaveCount(0) // no passing notice in the image
    const region = (await page(p).boundingBox())!
    const last = (await end.boundingBox())!
    // Within the window: what a reader recognizes on screen.
    const bottom = Math.min(last.y + last.height + 16, region.y + region.height, p.viewportSize()!.height)
    await p.screenshot({
      path: join(outputDir, `${id}.png`),
      clip: { x: region.x, y: region.y, width: region.width, height: bottom - region.y },
      animations: 'disabled',
      caret: 'hide'
    })
  })
}
