import fs from 'fs'
import os from 'os'
import path from 'path'
import { afterEach, describe, expect, it } from 'vitest'

import { manual } from 'src/features/help/content'
import { buildManual, renderArticle } from 'src/features/help/manual'
import {
  cleanBundle, MANIFEST, referencedImages, verifyBundle, writeManifest
} from '../../scripts/manualImages.mjs'

// The manual's screenshots (#877): the ids packaging requires are exactly the named images
// Help shows, and a bundle is accepted only when complete, unchanged and for the built commit.

const article = (body: string) => `---\ngroup: Basics\norder: 10\n---\n\n# Title\n\n${body}\n`
const PNG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3])
const COMMIT = 'a'.repeat(40)

const dirs: string[] = []
afterEach(() => { for (const dir of dirs.splice(0)) fs.rmdirSync(dir, { recursive: true }) })
function bundle (ids: string[]): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'manual-images-'))
  dirs.push(dir)
  for (const id of ids) fs.writeFileSync(path.join(dir, `${id}.png`), PNG)
  writeManifest(dir, COMMIT, ids)
  return dir
}

describe('the referenced images', () => {
  // The review cases of #1018: Markdown that a pattern match gets wrong either way.
  it('are exactly the images Help renders, read with its parser', () => {
    const body = [
      '![Shown](image:shown) and again ![Shown twice](image:shown).',
      '![Angle brackets](<image:angle-brackets>) and ![Titled](image:titled "A title").',
      '![Reference][ref]\n\n[ref]: image:by-reference',
      '[![Linked](image:linked)](getting-started.md)',
      'Escaped: \\![Escaped](image:escaped).',
      '<!-- ![Note](image:in-note) -->',
      'Code: `![Code](image:in-code)`.',
      '```\n![Fenced](image:in-fence)\n```',
      '    ![Indented](image:in-indented-code)',
      '![Last](image:last-one)'
    ].join('\n\n')
    const expected = ['shown', 'angle-brackets', 'titled', 'by-reference', 'linked', 'last-one']
    const [parsed] = buildManual({ 'a.md': article(body) }).articles
    expect(parsed.images).toEqual(expected)
    const rendered = [...renderArticle(parsed).matchAll(/<img src="help\/images\/([^"]+)\.png"/g)].map((m) => m[1])
    expect([...new Set(rendered)]).toEqual(expected)

    const docs = fs.mkdtempSync(path.join(os.tmpdir(), 'manual-docs-'))
    dirs.push(docs)
    fs.writeFileSync(path.join(docs, 'a.md'), article(body))
    fs.writeFileSync(path.join(docs, 'README.md'), '![Authors only](image:authors-only)\n')
    expect(Object.fromEntries(referencedImages(docs))).toEqual(
      Object.fromEntries([...expected].sort().map((id) => [id, ['a.md']]))
    )
  })

  it('of the real manual agree with the bundled Help', () => {
    const shown = [...new Set(manual.articles.flatMap((item) => item.images))].sort()
    expect([...referencedImages().keys()]).toEqual(shown)
  })
})

describe('a bundle of captured images', () => {
  it('is accepted when complete, unchanged and for the commit', () => {
    expect(verifyBundle(bundle(['one', 'two']), { commit: COMMIT, ids: ['one', 'two'] })).toEqual([])
  })

  it('is refused without a manifest: the capture did not finish', () => {
    const dir = bundle(['one'])
    fs.unlinkSync(path.join(dir, MANIFEST))
    expect(verifyBundle(dir, { ids: ['one'] })).toEqual([expect.stringContaining('is missing: the screenshots were not captured')])
  })

  it('is refused for another revision', () => {
    expect(verifyBundle(bundle(['one']), { commit: 'b'.repeat(40), ids: ['one'] }))
      .toEqual([`the screenshots were captured for commit ${COMMIT}, not ${'b'.repeat(40)}`])
  })

  it('is refused when an image is missing, extra, changed or not a PNG', () => {
    expect(verifyBundle(bundle(['one']), { ids: ['one', 'two'] }))
      .toEqual(['image "two" is referenced by the manual but was not captured'])
    expect(verifyBundle(bundle(['one', 'old']), { ids: ['one'] }))
      .toEqual(['image "old" was captured but the manual does not reference it'])

    const dir = bundle(['one', 'two', 'three'])
    fs.unlinkSync(path.join(dir, 'one.png'))
    fs.writeFileSync(path.join(dir, 'two.png'), Buffer.concat([PNG, PNG]))
    fs.writeFileSync(path.join(dir, 'three.png'), 'not an image')
    fs.writeFileSync(path.join(dir, 'stale.png'), PNG)
    expect(verifyBundle(dir, { ids: ['one', 'two', 'three'] })).toEqual([
      'one.png is missing', 'two.png differs from the captured image', 'three.png is not a PNG image', 'unexpected file stale.png'
    ])
  })

  it('is emptied before a capture, removing only its images and manifest', () => {
    const dir = bundle(['one'])
    fs.writeFileSync(path.join(dir, 'keep.txt'), 'not ours')
    cleanBundle(dir)
    expect(fs.readdirSync(dir)).toEqual(['keep.txt'])
  })
})
