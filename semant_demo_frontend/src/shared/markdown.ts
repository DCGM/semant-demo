import { Marked, type Tokens } from 'marked'

/**
 * Markdown of an AI answer as HTML that is safe to show with `v-html`. The answer can repeat
 * text of the sources it discusses, so raw HTML in it is shown as text, links are kept only
 * for http(s) and mailto URLs (opened in a new tab) and images become their alt text: nothing
 * runs, loads or navigates the app by itself.
 */

export const escapeHtml = (text: string) => text
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;')
  .replace(/'/g, '&#39;')

const SAFE_URL = /^(https?:|mailto:)/i

const answerMarked = new Marked({
  gfm: true,
  breaks: true,
  renderer: {
    html ({ text }: Tokens.HTML | Tokens.Tag) {
      return escapeHtml(text)
    },
    link ({ href, title, tokens }: Tokens.Link) {
      const inner = this.parser.parseInline(tokens)
      if (!SAFE_URL.test(href.trim())) return inner
      const titleAttr = title ? ` title="${escapeHtml(title)}"` : ''
      return `<a href="${escapeHtml(href)}"${titleAttr} target="_blank" rel="noopener noreferrer">${inner}</a>`
    },
    image ({ text }: Tokens.Image) {
      return escapeHtml(text)
    }
  }
})

export function renderAnswerMarkdown (text: string): string {
  return answerMarked.parse(text, { async: false })
}
