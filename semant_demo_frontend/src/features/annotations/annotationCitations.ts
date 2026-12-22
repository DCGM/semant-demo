/**
 * Citations of annotations in an answer about an annotation set (#978): the model cites the labels
 * the server gave it in square brackets (`[A3]`, `[A3, A7]`, `[see A3]`, `[A1–A5]`). Recognized as
 * the server's `check_citations` does (`set_chat.py`): every label inside a bracketed group of at
 * most 200 characters. Only labels of the answer's own `sources` become links; any other label
 * (invented, or of another answer) stays plain text.
 */

const GROUP = /\[([^[\]]{1,200})\]/g
const LABEL = /\bA\d+\b/g

const escapeAttr = (text: string) => text.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

function linkText (text: string, sources: Readonly<Record<string, string>>): string {
  return text.replace(GROUP, (group: string, inner: string) => {
    if (!(inner.match(LABEL) ?? []).some(l => sources[l])) return group
    // The group's own text stays (escaped as rendered); only its known labels become buttons.
    const linked = inner.replace(LABEL, (l: string) => sources[l]
      ? `<button type="button" class="annotation-cite" data-annotation-id="${escapeAttr(sources[l])}" ` +
        `aria-label="Open annotation ${l}">${l}</button>`
      : l)
    return `[${linked}]`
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
