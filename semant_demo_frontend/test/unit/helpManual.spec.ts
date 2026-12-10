import fs from 'fs'
import path from 'path'
import { describe, expect, it } from 'vitest'

import { manual, manualFiles } from 'src/features/help/content'
import { HELP_TOPICS } from 'src/features/help/helpLinks'
import { foldText, searchHelp } from 'src/features/help/helpSearch'
import { buildManual, findArticle, hasSection, headingSlug, renderArticle, resolveHelpLink } from 'src/features/help/manual'
import { renderAnswerMarkdown } from 'src/shared/markdown'

// The built-in Help (#875): the bundled manual of docs/user/ obeys its contract (this file is
// `make check-manual`), and Help renders and searches it safely. Contract: docs/user/README.md.

const REPO = path.resolve(__dirname, '../../..')

const article = (front: string, body: string) => `---\n${front}\n---\n\n${body}\n`
const basic = (id: string, order: number, body = 'Text.', extra = '') =>
  ({ [`${id}.md`]: article(`group: Basics\norder: ${order}${extra}`, `# ${id} title\n\n${body}`) })
const errorsOf = (files: Record<string, string>) => buildManual(files).errors

describe('the bundled manual (docs/user/)', () => {
  it('has articles and violates none of the contract', () => {
    expect(manual.articles.length).toBeGreaterThan(0)
    expect(manual.errors).toEqual([])
  })

  it('bundles every Markdown file of docs/user/ but the author index', () => {
    const onDisk = fs.readdirSync(path.join(REPO, 'docs/user')).filter((name) => name.endsWith('.md') && name !== 'README.md')
    expect(onDisk.length).toBeGreaterThan(0)
    expect(Object.keys(manualFiles).sort()).toEqual(onDisk.sort())
  })

  it('points authors only at sources that exist', () => {
    for (const item of manual.articles) {
      for (const source of item.sources) {
        expect(fs.existsSync(path.join(REPO, source)), `${item.id}.md: source ${source}`).toBe(true)
      }
    }
  })

  it('has every contextual link of the pages', () => {
    for (const [topic, { article: id, section }] of Object.entries(HELP_TOPICS)) {
      const target = findArticle(manual, id)
      expect(target?.id, `${topic}: article ${id}`).toBe(id)
      if (section) expect(hasSection(target!, section), `${topic}: section ${section}`).toBe(true)
    }
  })
})

describe('the manual contract', () => {
  it('orders articles and groups by their order', () => {
    const built = buildManual({
      ...basic('b', 20),
      'a.md': article('group: Start\norder: 10', '# A'),
      'README.md': 'The author index, not an article.'
    })
    expect(built.errors).toEqual([])
    expect(built.articles.map((item) => item.id)).toEqual(['a', 'b'])
    expect(built.groups.map((group) => group.name)).toEqual(['Start', 'Basics'])
  })

  it('reports front matter that is missing, unknown or malformed', () => {
    expect(errorsOf({ 'a.md': '# A\n' })).toEqual(['a.md: the article must start with front matter (--- group, order ---)'])
    expect(errorsOf({ 'a.md': article('order: x', '# A') })).toEqual([
      'a.md: front matter: "group" (the navigation group) is required',
      'a.md: front matter: "order" must be a whole number'
    ])
    expect(errorsOf({ 'a.md': article('group: G\norder: 1\ntitle: A', '# A') })).toEqual(['a.md: front matter: unknown key "title"'])
    expect(errorsOf({ 'a.md': article('group: G\norder: 1\n  - stray', '# A') })).toEqual(['a.md: front matter: list item outside a list: "- stray"'])
  })

  it('reports invalid ids, duplicate ids/aliases and ambiguous order', () => {
    expect(errorsOf({ 'Bad_Name.md': article('group: G\norder: 1', '# A') }))
      .toEqual(['Bad_Name.md: the file name must be lowercase words joined by "-", ending in .md'])
    expect(errorsOf({ ...basic('a', 10, 'Text.', '\naliases: [b]'), ...basic('b', 20) }))
      .toEqual(['b.md: id or alias "b" is already used by a.md'])
    expect(errorsOf({ ...basic('a', 10, 'Text.', '\naliases: [Old_Name]') })).toEqual(['a.md: alias "Old_Name" is not a valid article id'])
    expect(errorsOf({ ...basic('a', 10), ...basic('b', 10) }))
      .toEqual(['b.md: order 10 is also a.md\'s; navigation order must be unambiguous'])
  })

  it('reports a group split by another group', () => {
    expect(errorsOf({
      ...basic('a', 10),
      'b.md': article('group: Other\norder: 20', '# B'),
      ...basic('c', 30)
    })).toEqual(['c.md: group "Basics" is split by another group; give its articles consecutive orders'])
  })

  it('reports a missing, late or second title and headings that are not plain text', () => {
    expect(errorsOf({ 'a.md': article('group: G\norder: 1', 'Text.') })).toEqual(['a.md: the article needs a level-1 heading, its title'])
    expect(errorsOf({ 'a.md': article('group: G\norder: 1', 'Text.\n\n# A') })).toEqual(['a.md: the title (level-1 heading) must come first'])
    expect(errorsOf({ 'a.md': article('group: G\norder: 1', '# A\n\n# B') })).toEqual(['a.md: a second level-1 heading "B"; the article has one title'])
  })

  it('accepts only top-level # headings of plain text and code, which every reader gives the same id', () => {
    const plainOnly = 'use plain text and `code` only (no emphasis, escapes, links, images or HTML)'
    expect(errorsOf(basic('a', 1, '## See [B](a.md)'))).toEqual([`a.md: heading "See [B](a.md)": ${plainOnly}`])
    expect(errorsOf(basic('a', 1, '## _Search_ filters'))).toEqual([`a.md: heading "_Search_ filters": ${plainOnly}`])
    expect(errorsOf(basic('a', 1, '## **Bold** step'))).toEqual([`a.md: heading "**Bold** step": ${plainOnly}`])
    expect(errorsOf(basic('a', 1, '## 1\\. step'))).toEqual([`a.md: heading "1\\. step": ${plainOnly}`])
    expect(errorsOf(basic('a', 1, 'Underlined\n----------'))).toEqual(['a.md: heading "Underlined": write it with # (underlined headings are not supported)'])
    expect(errorsOf(basic('a', 1, '> ## Quoted\n\n- ## Listed'))).toEqual([
      'a.md: heading "Quoted": headings must not be inside a list or quote',
      'a.md: heading "Listed": headings must not be inside a list or quote'
    ])
  })

  it('derives the heading ids the repository link checker derives (shared fixture)', () => {
    const fixture = JSON.parse(fs.readFileSync(path.join(REPO, 'semant_demo_backend/tests/fixtures/heading_ids.json'), 'utf-8')) as { headings: [string, string][] }
    const markdown = fixture.headings.map(([heading]) => heading).join('\n\nText.\n\n')
    const built = buildManual({ 'a.md': article('group: G\norder: 1', markdown) })
    expect(built.errors).toEqual([])
    const [only] = built.articles
    expect(only.headings.map((heading) => heading.id)).toEqual(fixture.headings.map(([, id]) => id))
    // Rendering and search use the same ids.
    const rendered = [...renderArticle(only).matchAll(/<h\d id="([^"]+)"/g)].map((match) => match[1])
    expect(rendered).toEqual(fixture.headings.map(([, id]) => id))
    expect(only.sections.map((section) => section.id)).toEqual([null, ...fixture.headings.slice(1).map(([, id]) => id)])
  })

  it('accepts links to the title and to any repeated heading by its numbered id', () => {
    expect(errorsOf(basic('a', 1, 'Back to [the top](#a-title), [second](#step-1).\n\n## Step\n\n## Step'))).toEqual([])
  })

  it('accepts author notes and refuses other raw HTML', () => {
    expect(errorsOf(basic('a', 1, '<!-- note for authors -->\n\nText <!-- inline note --> here.'))).toEqual([])
    expect(errorsOf(basic('a', 1, '<script>alert(1)</script>'))).toEqual([
      'a.md: raw HTML is not allowed: "<script>alert(1)</script>"; author notes are <!-- comments -->'
    ])
    expect(errorsOf(basic('a', 1, 'Press <kbd>Enter</kbd>.'))).toHaveLength(2)
  })

  it('resolves links to articles, their sections and external sites', () => {
    const files = {
      ...basic('a', 1, 'See [b](b.md), [its part](b.md#a-part), [mine](#mine), [site](https://example.org) and [mail](mailto:x@example.org).\n\n## Mine'),
      ...basic('b', 2, '## A part')
    }
    expect(errorsOf(files)).toEqual([])
  })

  it('reports links to unknown articles or sections and unsupported targets', () => {
    expect(errorsOf(basic('a', 1, '[x](missing.md) [y](a.md#nowhere) [z](#nowhere-else)'))).toEqual([
      'a.md: link "missing.md": there is no article "missing"',
      'a.md: link "a.md#nowhere": a.md has no heading with the id "nowhere"',
      'a.md: link "#nowhere-else": a.md has no heading with the id "nowhere-else"'
    ])
    const unsupported = errorsOf(basic('a', 1, '[a](javascript:alert(1)) [b](//evil.example) [c](../EXPLORATION.md) [d](README.md)'))
    expect(unsupported).toEqual([
      'a.md: link "javascript:alert(1)": only https, http and mailto links may leave Help',
      'a.md: link "//evil.example": only https, http and mailto links may leave Help',
      'a.md: link "../EXPLORATION.md": a link within Help names an article file of docs/user/ (other.md#section)',
      'a.md: link "README.md": a link within Help names an article file of docs/user/ (other.md#section)'
    ])
  })

  it('checks named images and their alt text without the image files', () => {
    const built = buildManual(basic('a', 1, '![The results](image:results)\n\n![The results again](image:results)'))
    expect(built.errors).toEqual([])
    expect(built.articles[0].images).toEqual(['results']) // the files packaging must provide (#877)
    expect(errorsOf(basic('a', 1, '![](image:results)'))).toEqual(['a.md: image "image:results" needs alt text'])
    const notNamed = 'Help shows only named images (![alt](image:<id>), id in lowercase words joined by "-")'
    expect(errorsOf(basic('a', 1, '![A scan](https://example.org/x.png)'))).toEqual([`a.md: image "https://example.org/x.png": ${notNamed}`])
    expect(errorsOf(basic('a', 1, '![A scan](image:Bad_Id)'))).toEqual([`a.md: image "image:Bad_Id": ${notNamed}`])
  })

  it('links search hits to the right one of repeated headings', () => {
    const built = buildManual(basic('a', 1, '## Step\n\nFirst.\n\n## Step\n\nSecond needle.'))
    expect(searchHelp(built.articles, 'needle').map((result) => result.section)).toEqual(['step-1'])
    expect(headingSlug('Filter the results')).toBe('filter-the-results')
  })
})

describe('rendering an article', () => {
  const render = (body: string, extra = '') => renderArticle(buildManual(basic('a', 1, body, extra)).articles[0])

  it('gives headings their ids and turns article links into Help routes', () => {
    const html = render('See [b](b.md#a-part) and [here](#step).\n\n## Step')
    expect(html).toContain('<h1 id="a-title" tabindex="-1">a title</h1>')
    expect(html).toContain('<h2 id="step" tabindex="-1">Step</h2>')
    expect(html).toContain('<a href="#/help/b#a-part" data-help-link>b</a>')
    expect(html).toContain('<a href="#/help/a#step" data-help-link>here</a>')
  })

  it('opens external links apart and shows unsafe links as text', () => {
    const html = render('[site](https://example.org) [bad](javascript:alert(1)) [data](data:text/html,x)')
    expect(html).toContain('<a href="https://example.org" target="_blank" rel="noopener noreferrer">site</a>')
    expect(html).not.toMatch(/javascript:|data:/)
    expect(html).toContain('bad')
  })

  it('shows raw HTML as text and leaves author notes out', () => {
    const html = render('<!-- secret author note -->\n\nBefore <img src=x onerror="alert(1)"> after\n\n<script>alert(2)</script>')
    expect(html).not.toMatch(/<img|<script|secret author note/)
    expect(html).toContain('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;')
  })

  it('loads named images from the packaged images and nothing else', () => {
    expect(render('![The results list](image:results)'))
      .toContain('<img src="help/images/results.png" alt="The results list" loading="lazy">')
    const other = render('![a scan](https://example.org/x.png) ![bad id](image:Bad_Id)')
    expect(other).not.toContain('<img')
    expect(other).toContain('a scan')
  })

  it('leaves the AI answer renderer as it was: no internal links or images there', () => {
    expect(renderAnswerMarkdown('[b](b.md#a-part)')).not.toContain('<a')
    expect(renderAnswerMarkdown('![x](image:results)')).not.toContain('<img')
  })

  it('resolves links the same way for validation and rendering', () => {
    expect(resolveHelpLink('b.md#A%20part', 'a')).toEqual({ kind: 'article', articleId: 'b', section: 'A part' })
    expect(resolveHelpLink('#x', 'a')).toEqual({ kind: 'article', articleId: 'a', section: 'x' })
    expect(resolveHelpLink(' HTTPS://example.org ', 'a')).toEqual({ kind: 'external', href: 'HTTPS://example.org' })
  })
})

describe('searching Help', () => {
  const searched = buildManual({
    ...basic('start', 1, 'Welcome to the corpus.\n\n<!-- hidden author word: zebra -->\n\n## Sign in\n\nAn account adds collections.', '\nsources:\n  - docs/secretsource.md'),
    ...basic('search', 2, '## Filter the results\n\nFilters narrow the documents by year.\n\n## Čeština\n\nPříliš žluťoučký kůň.')
  })

  it('finds sections by heading, title or text, best first', () => {
    const results = searchHelp(searched.articles, 'filter')
    expect(results.map((result) => [result.article.id, result.section])).toEqual([['search', 'filter-the-results']])
    expect(searchHelp(searched.articles, 'collections account').map((result) => result.section)).toEqual(['sign-in'])
  })

  it('needs every word, ignoring case and diacritics', () => {
    expect(searchHelp(searched.articles, 'ZLUTOUCKY kun').map((result) => result.section)).toEqual(['čeština'])
    expect(searchHelp(searched.articles, 'filter zebra')).toEqual([])
    expect(searchHelp(searched.articles, '  ')).toEqual([])
  })

  it('never finds author notes or source pointers', () => {
    expect(searchHelp(searched.articles, 'zebra')).toEqual([])
    expect(searchHelp(searched.articles, 'secretsource')).toEqual([])
  })

  it('marks the words in an excerpt of the section', () => {
    const [result] = searchHelp(searched.articles, 'year')
    expect(result.snippet.filter((part) => part.match).map((part) => part.text)).toEqual(['year'])
    expect(result.snippet.map((part) => part.text).join('')).toBe('Filters narrow the documents by year.')
  })

  it('folds text without changing its length', () => {
    expect(foldText('Příliš ŽLUŤOUČKÝ')).toBe('prilis zlutoucky')
    expect(foldText('ﬁ😀').length).toBe('ﬁ😀'.length)
  })
})
