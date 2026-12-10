import { Lexer, Marked, type Token, type Tokens } from 'marked'
import { escapeHtml } from 'src/shared/markdown'

/**
 * The user manual (#875): the Markdown articles of `docs/user/` as Help articles, their links,
 * headings and named images, and the checks of that contract. Pure: the files are passed in
 * (`content.ts` bundles them, the unit tests pass fixtures). The contract for authors is in
 * docs/user/README.md; keep the two in step.
 *
 * One interpretation of a link serves validation, rendering and the repository's link checker
 * (scripts/check_doc_links.py): `other.md#section` names the article `other` and its heading
 * `section` by GitHub's heading id, so the same link works on GitHub and in Help.
 */

/** An article's id: its file name without `.md`, lowercase words joined by `-`. */
export const ARTICLE_ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
/** The author index of docs/user/: never an article. */
export const AUTHOR_INDEX = 'README.md'
/** A named image `![alt](image:<id>)`; its file is produced at packaging (#877). */
export const IMAGE_SCHEME = 'image:'
/** Where a named image is served from, relative to the application. */
export const helpImageUrl = (id: string) => `help/images/${id}.png`

/** The id of a named image reference `image:<id>`, or null for any other image source. */
export function namedImageId (href: string): string | null {
  const id = href.startsWith(IMAGE_SCHEME) ? href.slice(IMAGE_SCHEME.length) : ''
  return ARTICLE_ID.test(id) ? id : null
}

const EXTERNAL_URL = /^(https?:|mailto:)/i
const ANY_SCHEME = /^[a-z][a-z0-9+.-]*:/i
const ARTICLE_FILE = /^([a-z0-9]+(?:-[a-z0-9]+)*)\.md$/
const HTML_COMMENT = /^\s*<!--[\s\S]*?-->\s*$/
const FRONT_MATTER = /^---\n([\s\S]*?)\n---\n/
const FRONT_MATTER_KEYS = ['group', 'order', 'aliases', 'sources'] as const

export interface HelpHeading {
  /** GitHub's heading id: the section's fragment, `#<id>`. */
  id: string
  text: string
  depth: number
}

export interface HelpSection {
  /** The heading's id; `null` for the text before the first section heading. */
  id: string | null
  heading: string
  /** The section's user-visible text (no author notes), for search. */
  text: string
}

export interface HelpArticle {
  id: string
  /** The single level-1 heading. */
  title: string
  group: string
  order: number
  /** Former ids that still open the article. */
  aliases: string[]
  /** The named images the article shows (`![alt](image:<id>)`): the files packaging must provide (#877). */
  images: string[]
  /** Author-only pointers to the sources the article describes; never shown or searched. */
  sources: string[]
  /** Every heading, the title included, in document order: the targets a link may name. */
  headings: HelpHeading[]
  sections: HelpSection[]
  /** The Markdown body, without front matter. */
  body: string
}

export interface HelpGroup {
  name: string
  articles: HelpArticle[]
}

export interface Manual {
  /** In navigation order. */
  articles: HelpArticle[]
  groups: HelpGroup[]
  /** Contract violations, `<file>: <problem>`; empty for a valid manual. */
  errors: string[]
}

export type HelpLinkTarget =
  | { kind: 'external', href: string }
  | { kind: 'article', articleId: string, section: string | null }
  | { kind: 'invalid', reason: string }

/** What a link in the article `fromId` points to; `section` is the decoded fragment. */
export function resolveHelpLink (href: string, fromId: string): HelpLinkTarget {
  const target = href.trim()
  if (EXTERNAL_URL.test(target)) return { kind: 'external', href: target }
  if (ANY_SCHEME.test(target) || target.startsWith('//')) return { kind: 'invalid', reason: 'only https, http and mailto links may leave Help' }
  const hashAt = target.indexOf('#')
  const file = hashAt < 0 ? target : target.slice(0, hashAt)
  const fragment = hashAt < 0 ? '' : target.slice(hashAt + 1)
  let articleId = fromId
  if (file) {
    const match = ARTICLE_FILE.exec(file)
    if (!match) return { kind: 'invalid', reason: 'a link within Help names an article file of docs/user/ (other.md#section)' }
    articleId = match[1]
  }
  let section: string | null = null
  if (fragment) {
    try {
      section = decodeURIComponent(fragment)
    } catch {
      return { kind: 'invalid', reason: 'malformed section fragment' }
    }
  }
  return { kind: 'article', articleId, section }
}

/** The route path of an article (and section) in the hash-routed application. */
export function helpHref (articleId: string, section: string | null = null): string {
  return `#/help/${encodeURIComponent(articleId)}${section ? `#${encodeURIComponent(section)}` : ''}`
}

/** GitHub's id for a heading text (github-slugger), as scripts/check_doc_links.py computes it. */
export function headingSlug (text: string): string {
  return Array.from(text.toLowerCase())
    .filter((ch) => /[\p{L}\p{N}\p{M} _-]/u.test(ch))
    .join('')
    .replace(/ /g, '-')
}

/** Ids of headings in document order, a repeated one with GitHub's `-1`, `-2`... */
class Slugger {
  private seen = new Map<string, number>()
  next (text: string): string {
    const base = headingSlug(text)
    let id = base
    while (this.seen.has(id)) {
      const count = (this.seen.get(base) ?? 0) + 1
      this.seen.set(base, count)
      id = `${base}-${count}`
    }
    this.seen.set(id, 0)
    return id
  }
}

// The heading syntax Help supports, so that Help, GitHub and scripts/check_doc_links.py derive
// the same id from it (the shared cases: semant_demo_backend/tests/fixtures/heading_ids.json):
// `#` headings at the top level of the article (not underlined, not in a list or quote) whose
// text is plain text and code spans (no emphasis, escapes, links, images or HTML).
const HEADING_INLINE = new Set(['text', 'codespan'])
const ATX_HEADING = /^ {0,3}#{1,6}(?:[ \t]|$)/

function inlineText (tokens: Token[] | undefined): string {
  return (tokens ?? []).map((token) => {
    if (token.type === 'html') return ''
    if ('tokens' in token && token.tokens?.length) return inlineText(token.tokens)
    return 'text' in token ? String(token.text) : ''
  }).join('')
}

/** The user-visible text of block tokens; author notes (HTML comments) and raw HTML are left out. */
function plainText (tokens: Token[]): string {
  const parts: string[] = []
  const visit = (token: Token) => {
    if (token.type === 'html' || token.type === 'space') return
    if (token.type === 'list') return (token as Tokens.List).items.forEach(visit)
    if (token.type === 'table') {
      const table = token as Tokens.Table
      table.header.forEach((cell) => parts.push(inlineText(cell.tokens)))
      table.rows.forEach((row) => row.forEach((cell) => parts.push(inlineText(cell.tokens))))
      return
    }
    if (token.type === 'image') return parts.push((token as Tokens.Image).text)
    if ('tokens' in token && token.tokens?.length) {
      // Block containers hold blocks; paragraphs, headings and list text hold inline tokens.
      const inline = ['paragraph', 'heading', 'text', 'link', 'em', 'strong', 'del'].includes(token.type)
      if (inline) parts.push(inlineText(token.tokens))
      else token.tokens.forEach(visit)
      return
    }
    if ('text' in token) parts.push(String(token.text))
  }
  tokens.forEach(visit)
  return parts.join(' ').replace(/\s+/g, ' ').trim()
}

interface FrontMatter {
  values: Partial<Record<typeof FRONT_MATTER_KEYS[number], string | string[]>>
  errors: string[]
}

/**
 * The article's front matter: `key: value`, `key: [a, b]` or `key:` followed by `  - item`
 * lines. Nothing else of YAML is accepted, so every reader agrees on what it says.
 */
function parseFrontMatter (block: string): FrontMatter {
  const values: FrontMatter['values'] = {}
  const errors: string[] = []
  let listKey: typeof FRONT_MATTER_KEYS[number] | null = null
  for (const line of block.split('\n')) {
    if (!line.trim()) continue
    const item = /^\s+-\s+(.+?)\s*$/.exec(line)
    if (item) {
      if (!listKey) errors.push(`front matter: list item outside a list: "${line.trim()}"`)
      else (values[listKey] as string[]).push(item[1])
      continue
    }
    listKey = null
    const entry = /^([a-z]+):(?:\s+(.*?))?\s*$/.exec(line)
    if (!entry) {
      errors.push(`front matter: unsupported line "${line}"`)
      continue
    }
    const key = entry[1] as typeof FRONT_MATTER_KEYS[number]
    if (!FRONT_MATTER_KEYS.includes(key)) {
      errors.push(`front matter: unknown key "${entry[1]}"`)
      continue
    }
    if (key in values) errors.push(`front matter: "${key}" is given twice`)
    const value = entry[2] ?? ''
    if (!value) {
      values[key] = []
      listKey = key
    } else if (value.startsWith('[') && value.endsWith(']')) {
      values[key] = value.slice(1, -1).split(',').map((part) => part.trim()).filter(Boolean)
    } else {
      values[key] = value
    }
  }
  return { values, errors }
}

const asList = (value: string | string[] | undefined): string[] => Array.isArray(value) ? value : value ? [value] : []

interface ParsedFile {
  article: HelpArticle | null
  errors: string[]
  /** Links and images, checked against the whole manual. */
  links: string[]
  images: { href: string, alt: string }[]
}

function parseArticleFile (fileName: string, raw: string): ParsedFile {
  const errors: string[] = []
  const links: string[] = []
  const images: ParsedFile['images'] = []
  const idMatch = ARTICLE_FILE.exec(fileName)
  if (!idMatch) return { article: null, errors: ['the file name must be lowercase words joined by "-", ending in .md'], links, images }
  const id = idMatch[1]
  const text = raw.replace(/\r\n?/g, '\n')
  const front = FRONT_MATTER.exec(text)
  if (!front) return { article: null, errors: ['the article must start with front matter (--- group, order ---)'], links, images }
  const { values, errors: frontErrors } = parseFrontMatter(front[1])
  errors.push(...frontErrors)
  const group = typeof values.group === 'string' ? values.group : ''
  if (!group) errors.push('front matter: "group" (the navigation group) is required')
  const order = typeof values.order === 'string' && /^\d+$/.test(values.order) ? Number(values.order) : NaN
  if (Number.isNaN(order)) errors.push('front matter: "order" must be a whole number')
  const aliases = asList(values.aliases)
  const sources = asList(values.sources)
  for (const alias of aliases) if (!ARTICLE_ID.test(alias)) errors.push(`alias "${alias}" is not a valid article id`)

  const body = text.slice(front[0].length)
  const tokens = new Lexer({ gfm: true }).lex(body)
  // Every heading id, the title's included, in document order: links may name any of them.
  const slugger = new Slugger()
  const headingIds = new Map<Token, string>()
  const headings: HelpHeading[] = []
  let title = ''
  for (const token of tokens) {
    if (token.type !== 'heading') continue
    const heading = token as Tokens.Heading
    const text = inlineText(heading.tokens)
    const headingId = slugger.next(text)
    headingIds.set(token, headingId)
    headings.push({ id: headingId, text, depth: heading.depth })
    if (!ATX_HEADING.test(heading.raw)) errors.push(`heading "${text}": write it with # (underlined headings are not supported)`)
    if (heading.tokens.some((t) => !HEADING_INLINE.has(t.type))) {
      errors.push(`heading "${heading.text}": use plain text and \`code\` only (no emphasis, escapes, links, images or HTML)`)
    }
    if (heading.depth === 1) {
      if (title) errors.push(`a second level-1 heading "${text}"; the article has one title`)
      else title = text
    }
  }
  new Marked().walkTokens(tokens, (token) => {
    if (token.type === 'heading' && !headingIds.has(token)) {
      errors.push(`heading "${(token as Tokens.Heading).text}": headings must not be inside a list or quote`)
    } else if (token.type === 'link') {
      links.push((token as Tokens.Link).href)
    } else if (token.type === 'image') {
      const image = token as Tokens.Image
      images.push({ href: image.href, alt: image.text })
    } else if (token.type === 'html' && !HTML_COMMENT.test((token as Tokens.HTML).raw)) {
      errors.push(`raw HTML is not allowed: "${(token as Tokens.HTML).raw.trim().slice(0, 40)}"; author notes are <!-- comments -->`)
    }
  })
  const firstBlock = tokens.find((token) => token.type !== 'space' && !(token.type === 'html' && HTML_COMMENT.test(token.raw)))
  if (!title) errors.push('the article needs a level-1 heading, its title')
  else if (firstBlock?.type !== 'heading' || (firstBlock as Tokens.Heading).depth !== 1) errors.push('the title (level-1 heading) must come first')

  // The reference is the declaration: its id names the packaged file, its text is the alt text.
  const namedImages: string[] = []
  for (const image of images) {
    const id = namedImageId(image.href)
    if (id === null) errors.push(`image "${image.href}": Help shows only named images (![alt](image:<id>), id in lowercase words joined by "-")`)
    else if (!namedImages.includes(id)) namedImages.push(id)
    if (!image.alt.trim()) errors.push(`image "${image.href}" needs alt text`)
  }

  return {
    article: {
      id,
      title,
      group,
      order,
      aliases,
      images: namedImages,
      sources,
      headings,
      sections: sectionsOf(tokens, title, headingIds),
      body
    },
    errors,
    links,
    images
  }
}

/** The article split at its level-2+ headings, with their user-visible text. */
function sectionsOf (tokens: Token[], title: string, headingIds: Map<Token, string>): HelpSection[] {
  const sections: HelpSection[] = []
  let current: HelpSection = { id: null, heading: title, text: '' }
  let blocks: Token[] = []
  const close = () => {
    current.text = plainText(blocks)
    sections.push(current)
  }
  for (const token of tokens) {
    if (token.type === 'heading') {
      const text = inlineText((token as Tokens.Heading).tokens)
      const id = headingIds.get(token) ?? null
      if ((token as Tokens.Heading).depth === 1) continue
      close()
      current = { id, heading: text, text: '' }
      blocks = []
    } else {
      blocks.push(token)
    }
  }
  close()
  return sections.filter((section) => section.id !== null || section.text)
}

/**
 * The manual of `files` (file name -> Markdown; the author index is skipped), in navigation
 * order, with every violation of the contract: front matter, titles and headings, raw HTML,
 * duplicate ids and aliases, navigation order and groups, links to unknown articles or
 * sections and images that are not named or have no alt text.
 */
export function buildManual (files: Record<string, string>): Manual {
  const errors: string[] = []
  const parsed: { file: string, result: ParsedFile }[] = []
  for (const file of Object.keys(files).sort()) {
    if (file === AUTHOR_INDEX) continue
    const result = parseArticleFile(file, files[file])
    parsed.push({ file, result })
    errors.push(...result.errors.map((error) => `${file}: ${error}`))
  }
  const articles = parsed.flatMap(({ result }) => result.article ? [result.article] : [])
    .sort((a, b) => a.order - b.order || a.id.localeCompare(b.id))

  const owners = new Map<string, string>()
  for (const article of articles) {
    for (const name of [article.id, ...article.aliases]) {
      const owner = owners.get(name)
      if (owner) errors.push(`${article.id}.md: id or alias "${name}" is already used by ${owner}.md`)
      else owners.set(name, article.id)
    }
  }
  const orders = new Map<number, string>()
  for (const article of articles) {
    const other = orders.get(article.order)
    if (other) errors.push(`${article.id}.md: order ${article.order} is also ${other}.md's; navigation order must be unambiguous`)
    else orders.set(article.order, article.id)
  }

  // Groups appear in the order of their first article and hold consecutive articles.
  const groups: HelpGroup[] = []
  for (const article of articles) {
    const last = groups[groups.length - 1]
    if (last?.name === article.group) {
      last.articles.push(article)
      continue
    }
    if (groups.some((group) => group.name === article.group)) {
      errors.push(`${article.id}.md: group "${article.group}" is split by another group; give its articles consecutive orders`)
    }
    groups.push({ name: article.group, articles: [article] })
  }

  const byId = new Map(articles.map((article) => [article.id, article]))
  for (const { file, result } of parsed) {
    if (!result.article) continue
    for (const href of result.links) {
      const target = resolveHelpLink(href, result.article.id)
      if (target.kind === 'invalid') {
        errors.push(`${file}: link "${href}": ${target.reason}`)
      } else if (target.kind === 'article') {
        const article = byId.get(target.articleId)
        if (!article) errors.push(`${file}: link "${href}": there is no article "${target.articleId}"`)
        else if (target.section && !article.headings.some((heading) => heading.id === target.section!.toLowerCase())) {
          errors.push(`${file}: link "${href}": ${article.id}.md has no heading with the id "${target.section}"`)
        }
      }
    }
  }
  return { articles, groups, errors }
}

/** Where `name` (an id or a former id) leads, or undefined. */
export function findArticle (manual: Manual, name: string): HelpArticle | undefined {
  return manual.articles.find((article) => article.id === name) ??
    manual.articles.find((article) => article.aliases.includes(name))
}

/** Whether `section` is a heading of `article`, as a link or a contextual link names it. */
export const hasSection = (article: HelpArticle, section: string) =>
  article.headings.some((heading) => heading.id === section.toLowerCase())

/**
 * The article as HTML that is safe to show with `v-html` (Help's own policy; AI answers keep
 * `renderAnswerMarkdown`). Headings get their ids; links to articles become Help routes
 * (`data-help-link`, which the page navigates in-app), http(s)/mailto links open apart and
 * every other link is its text; named images load from the application's packaged images,
 * any other image is its alt text; raw HTML is shown as text and author notes are left out.
 */
export function renderArticle (article: HelpArticle): string {
  // The ids the article was validated with, in document order (its headings are all top-level).
  let nextHeading = 0
  const marked = new Marked({
    gfm: true,
    renderer: {
      heading ({ tokens, depth }: Tokens.Heading) {
        const id = article.headings[nextHeading++]?.id ?? headingSlug(inlineText(tokens))
        // tabindex -1: arriving at a section moves the focus to it (HelpPage).
        return `<h${depth} id="${escapeHtml(id)}" tabindex="-1">${this.parser.parseInline(tokens)}</h${depth}>\n`
      },
      html ({ text }: Tokens.HTML | Tokens.Tag) {
        return HTML_COMMENT.test(text) ? '' : escapeHtml(text)
      },
      link ({ href, title, tokens }: Tokens.Link) {
        const inner = this.parser.parseInline(tokens)
        const target = resolveHelpLink(href, article.id)
        const titleAttr = title ? ` title="${escapeHtml(title)}"` : ''
        if (target.kind === 'external') {
          return `<a href="${escapeHtml(target.href)}"${titleAttr} target="_blank" rel="noopener noreferrer">${inner}</a>`
        }
        if (target.kind === 'article') {
          return `<a href="${escapeHtml(helpHref(target.articleId, target.section?.toLowerCase() ?? null))}"${titleAttr} data-help-link>${inner}</a>`
        }
        return inner
      },
      image ({ href, text }: Tokens.Image) {
        const id = namedImageId(href)
        if (id === null) return escapeHtml(text)
        return `<img src="${escapeHtml(helpImageUrl(id))}" alt="${escapeHtml(text)}" loading="lazy">`
      }
    }
  })
  return marked.parse(article.body, { async: false })
}
