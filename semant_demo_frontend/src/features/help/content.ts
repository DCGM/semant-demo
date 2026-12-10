import { buildManual, renderArticle, type HelpArticle, type Manual } from './manual'

/**
 * The manual bundled with this build (#875): the Markdown of `docs/user/` read at build time,
 * so Help needs no request, sign-in or AI and always matches the build's commit. The unit test
 * test/unit/helpManual.spec.ts fails on any contract violation; here they are only logged.
 * The dev server reads the files when it starts: restart it to see an edited article.
 */

// Every Markdown file of docs/user/ except the author index (README.md), which is not shipped.
const raw = import.meta.globEager<string>('../../../../docs/user/!(README).md', { as: 'raw' })

/** File name -> Markdown of the manual's article files. */
export const manualFiles: Record<string, string> = Object.fromEntries(
  Object.entries(raw).map(([path, text]) => [path.slice(path.lastIndexOf('/') + 1), text])
)

export const manual: Manual = buildManual(manualFiles)

if (manual.errors.length && process.env.NODE_ENV !== 'production') {
  console.error(`Help: the manual in docs/user/ violates its contract:\n${manual.errors.join('\n')}`)
}

const rendered = new Map<string, string>()

/** The article's safe HTML, rendered once. */
export function articleHtml (article: HelpArticle): string {
  let html = rendered.get(article.id)
  if (html === undefined) {
    html = renderArticle(article)
    rendered.set(article.id, html)
  }
  return html
}
