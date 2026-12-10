// The manual's named images (#875, #877): which images an article shows, read the way Help
// renders it. Plain JavaScript on Marked, so Help (manual.ts) and the packaging script
// (scripts/manualImages.mjs, run with plain Node by the image build) share one interpretation.
import { Lexer, Marked } from 'marked'

/** A name: lowercase words joined by `-` (article and image ids). */
export const NAME = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
/** A named image `![alt](image:<id>)`; its file is produced at packaging (#877). */
export const IMAGE_SCHEME = 'image:'
/** An article file's front matter, which is not part of its body. */
export const FRONT_MATTER = /^---\n([\s\S]*?)\n---\n/

/** The id of a named image reference `image:<id>`, or null for any other image source. */
export function namedImageId (href) {
  const id = href.startsWith(IMAGE_SCHEME) ? href.slice(IMAGE_SCHEME.length) : ''
  return NAME.test(id) ? id : null
}

/** An article body's Markdown tokens, as Help lexes and renders them. */
export const lexArticle = (body) => new Lexer({ gfm: true }).lex(body)

/** Every image of the tokens, nested ones included, in document order. */
export function imagesOf (tokens) {
  const images = []
  new Marked().walkTokens(tokens, (token) => {
    if (token.type === 'image') images.push({ href: token.href, alt: token.text })
  })
  return images
}

/** The distinct named image ids an article file (front matter and body) shows. */
export function shownImageIds (articleFile) {
  const text = articleFile.replace(/\r\n?/g, '\n')
  const front = FRONT_MATTER.exec(text)
  const ids = []
  for (const { href } of imagesOf(lexArticle(front ? text.slice(front[0].length) : text))) {
    const id = namedImageId(href)
    if (id !== null && !ids.includes(id)) ids.push(id)
  }
  return ids
}
