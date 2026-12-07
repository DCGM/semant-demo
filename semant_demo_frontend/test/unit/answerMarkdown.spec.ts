import { describe, expect, it } from 'vitest'

import { renderAnswerMarkdown } from 'src/shared/markdown'

// An AI answer's Markdown (#679): formatting is rendered, nothing in it can run or load.

describe('renderAnswerMarkdown', () => {
  it('renders formatting, lists and line breaks', () => {
    const html = renderAnswerMarkdown('**Yes.** It is a *person*:\n\n- name\n- role')
    expect(html).toContain('<strong>Yes.</strong>')
    expect(html).toContain('<em>person</em>')
    expect(html).toContain('<li>name</li>')
  })

  it('shows raw HTML as text', () => {
    const html = renderAnswerMarkdown('Before <img src=x onerror="alert(1)"> <script>alert(2)</script> after')
    expect(html).not.toMatch(/<img|<script/)
    expect(html).toContain('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;')
  })

  it('keeps only http(s) and mailto links, opened apart, and no images', () => {
    expect(renderAnswerMarkdown('[site](https://example.org)')).toContain('<a href="https://example.org" target="_blank" rel="noopener noreferrer">site</a>')
    expect(renderAnswerMarkdown('[bad](javascript:alert(1))')).not.toContain('<a')
    const image = renderAnswerMarkdown('![a scan](https://example.org/x.png)')
    expect(image).not.toContain('<img')
    expect(image).toContain('a scan')
  })
})
