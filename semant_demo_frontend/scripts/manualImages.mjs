#!/usr/bin/env node
// The user manual's screenshots (#877): which images the manual references, and the bundle
// of captured images that deployment packages with the build.
//
// Articles in docs/user reference a named image as `![alt](image:<id>)` (#875); Help loads it
// from help/images/<id>.png. The images are not committed: test/manual/screenshots.spec.ts
// captures every referenced id from the seeded synthetic instance into a bundle directory
// (public/help/images, ignored by Git), this script writes the bundle's manifest, and the
// image build (deploy/Dockerfile) verifies the bundle against the commit it builds before and
// after packaging it. No dependencies: the image build runs it with plain Node.
//
//   node scripts/manualImages.mjs list [--json]              referenced ids and their articles
//   node scripts/manualImages.mjs clean <dir>                remove a bundle's images and manifest
//   node scripts/manualImages.mjs manifest <dir> <commit>    write <dir>/manifest.json
//   node scripts/manualImages.mjs verify <dir> [<commit>]    check a bundle; exit 1 on a problem
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const FRONTEND = join(dirname(fileURLToPath(import.meta.url)), '..')
export const DOCS_DIR = join(FRONTEND, '..', 'docs', 'user')
/** Where captures are written and packaged from; vite copies public/ into the build. */
export const BUNDLE_DIR = join(FRONTEND, 'public', 'help', 'images')
export const MANIFEST = 'manifest.json'
const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])

/**
 * The named image ids an article's Markdown shows. Help renders neither author notes (HTML
 * comments) nor code as images, so references there do not count; the unit tests check that
 * this agrees with the Help parser (src/features/help/manual.ts) on the real manual.
 */
export function imageIdsOf (markdown) {
  const shown = markdown
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?^ {0,3}\1[^\n]*$/gm, '')
    .replace(/(`+)[\s\S]*?\1/g, '')
  const ids = []
  for (const match of shown.matchAll(/!\[[^\]]*\]\(\s*image:([a-z0-9]+(?:-[a-z0-9]+)*)\s*\)/g)) {
    if (!ids.includes(match[1])) ids.push(match[1])
  }
  return ids
}

/** Every referenced id (sorted) with the articles that show it; the authors' README is not an article. */
export function referencedImages (docsDir = DOCS_DIR) {
  const images = new Map()
  for (const file of readdirSync(docsDir).filter((f) => f.endsWith('.md') && f !== 'README.md').sort()) {
    for (const id of imageIdsOf(readFileSync(join(docsDir, file), 'utf8'))) {
      images.set(id, [...(images.get(id) ?? []), file])
    }
  }
  return new Map([...images].sort(([a], [b]) => a.localeCompare(b)))
}

const sha256 = (file) => createHash('sha256').update(readFileSync(file)).digest('hex')

/** Empties a bundle before a capture: only its images and manifest; creates the directory. */
export function cleanBundle (dir) {
  mkdirSync(dir, { recursive: true })
  for (const file of readdirSync(dir).filter((f) => f === MANIFEST || f.endsWith('.png'))) unlinkSync(join(dir, file))
}

/** Records the bundle's commit and each image's digest, after every capture succeeded. */
export function writeManifest (dir, commit, ids = [...referencedImages().keys()]) {
  const images = Object.fromEntries(ids.map((id) => [id, sha256(join(dir, `${id}.png`))]))
  writeFileSync(join(dir, MANIFEST), `${JSON.stringify({ commit, images }, null, 2)}\n`)
}

/**
 * Problems of a bundle: it must be complete for the manual's references, captured for
 * `commit` (when given), unchanged since its manifest and hold nothing else. Empty when valid.
 */
export function verifyBundle (dir, { commit, ids = [...referencedImages().keys()] } = {}) {
  const manifestPath = join(dir, MANIFEST)
  if (!existsSync(manifestPath)) return [`${manifestPath} is missing: the screenshots were not captured, or their capture did not finish`]
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
  const problems = []
  if (commit && manifest.commit !== commit) {
    problems.push(`the screenshots were captured for commit ${manifest.commit}, not ${commit}`)
  }
  const listed = Object.keys(manifest.images ?? {})
  for (const id of ids.filter((i) => !listed.includes(i))) problems.push(`image "${id}" is referenced by the manual but was not captured`)
  for (const id of listed.filter((i) => !ids.includes(i))) problems.push(`image "${id}" was captured but the manual does not reference it`)
  for (const id of listed) {
    const file = join(dir, `${id}.png`)
    if (!existsSync(file)) problems.push(`${id}.png is missing`)
    else if (!readFileSync(file).subarray(0, 8).equals(PNG_SIGNATURE)) problems.push(`${id}.png is not a PNG image`)
    else if (sha256(file) !== manifest.images[id]) problems.push(`${id}.png differs from the captured image`)
  }
  const expected = new Set([MANIFEST, ...listed.map((id) => `${id}.png`)])
  for (const file of readdirSync(dir).filter((f) => !expected.has(f))) problems.push(`unexpected file ${file}`)
  return problems
}

function main ([command, dir, commit]) {
  if (command === 'list' && dir === '--json') {
    console.log(JSON.stringify(Object.fromEntries(referencedImages())))
    return 0
  }
  if (command === 'list') {
    for (const [id, articles] of referencedImages()) console.log(`${id}\t${articles.join(', ')}`)
    return 0
  }
  if (command === 'clean' && dir) {
    cleanBundle(dir)
    return 0
  }
  if (command === 'manifest' && dir && commit) {
    writeManifest(dir, commit)
    console.log(`manual screenshots: wrote ${join(dir, MANIFEST)} for ${commit}`)
    return 0
  }
  if (command === 'verify' && dir) {
    const problems = verifyBundle(dir, { commit })
    for (const problem of problems) console.error(`manual screenshots: ${problem}`)
    if (!problems.length) console.log(`manual screenshots: ${dir} holds every referenced image${commit ? ` of ${commit}` : ''}`)
    return problems.length ? 1 : 0
  }
  console.error('usage: manualImages.mjs list [--json] | clean <dir> | manifest <dir> <commit> | verify <dir> [<commit>]')
  return 2
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) process.exitCode = main(process.argv.slice(2))
