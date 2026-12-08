/**
 * Citations of annotations in an answer about an annotation set (#978): the model cites the labels
 * the server gave it (`[A3]`, `[A3, A7]`). Only labels of the answer's own `sources` become links;
 * any other label (invented, or of another answer) stays plain text.
 */

const GROUP = /\[(\s*A\d+\s*(?:[,;]\s*A\d+\s*)*)\]/g
const LABEL = /A\d+/g

const escapeAttr = (text: string) => text.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

function linkText (text: string, sources: Readonly<Record<string, string>>): string {
  return text.replace(GROUP, (group: string, inner: string) => {
    const labels = inner.match(LABEL) ?? []
    if (!labels.some(l => sources[l])) return group
    const parts = labels.map(l => sources[l]
      ? `<button type="button" class="annotation-cite" data-annotation-id="${escapeAttr(sources[l])}" ` +
        `aria-label="Open annotation ${l}">${l}</button>`
      : l)
    return `[${parts.join(', ')}]`
  })
}

/**
 * `html` (an answer's rendered, sanitized Markdown) with the cited labels of `sources` as buttons
 * (`.annotation-cite`, `data-annotation-id`). Only text outside tags and outside code is changed.
 */
export function linkAnnotationCitations (html: string, sources: Readonly<Record<string, string>> | undefined): string {
  if (!sources || !Object.keys(sources).length) return html
  let inCode = 0
  return html.split(/(<[^>]*>)/).map(part => {
    if (part.startsWith('<')) {
      if (/^<(code|pre)\b/i.test(part)) inCode++
      else if (/^<\/(code|pre)>/i.test(part)) inCode = Math.max(0, inCode - 1)
      return part
    }
    return inCode ? part : linkText(part, sources)
  }).join('')
}
