import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { Quasar } from 'quasar'

import type { DocumentHit } from 'src/generated/api'
import DocumentResultCard from 'src/features/search/DocumentResultCard.vue'

// The best passage of a Documents result (#607) with the text query's words marked (#925): a
// window with the first match when the passage is longer than the excerpt.

const global = { plugins: [[Quasar, {}]] as never[], stubs: { RouterLink: { template: '<a><slot /></a>' } } }

function hit (text: string, match: 'text' | 'metadata' = 'text'): DocumentHit {
  return {
    document: { id: 'doc-1', title: 'Kronika obce Lhota', _public: true },
    match,
    chunk: { id: 'chunk-1', text }
  } as unknown as DocumentHit
}

const mountCard = (text: string, queryTerms: string[] | null, match: 'text' | 'metadata' = 'text') =>
  mount(DocumentResultCard, { props: { hit: hit(text, match), number: 1, queryTerms }, global })
const excerpt = (card: ReturnType<typeof mountCard>) => card.get('[data-testid="document-result-evidence"]')
const filler = (n: number) => Array.from({ length: n }, () => 'slovo').join(' ')

describe('DocumentResultCard excerpt', () => {
  it('marks the query words in a short passage, shown whole', () => {
    const card = mountCard('  Požár v roce 1850 zničil polovinu obce Lhota.  ', ['lhota', 'požár'])

    expect(excerpt(card).text()).toBe('Požár v roce 1850 zničil polovinu obce Lhota.')
    expect(excerpt(card).findAll('mark').map(m => m.text())).toEqual(['Požár', 'Lhota'])
    expect(card.find('[data-testid="no-word-match"]').exists()).toBe(false)
  })

  it('shows a long passage from its start when the first match is in the first 320 characters', () => {
    const text = `Lhota ${filler(100)}`
    const shown = excerpt(mountCard(text, ['lhota'])).text()

    expect(shown.startsWith('Lhota slovo')).toBe(true)
    expect(shown.endsWith('…')).toBe(true)
    expect(shown.length).toBeLessThanOrEqual(321)
  })

  it('shows a window with a later first match, marked, between ellipses at word boundaries', () => {
    const text = `${filler(100)} Lhota ${filler(100)} Lhota`
    const card = mountCard(text, ['lhota'])
    const shown = excerpt(card).text()

    expect(shown).toMatch(/^…slovo( slovo)* Lhota( slovo)*…$/)
    expect(shown.length).toBeLessThanOrEqual(322)
    expect(excerpt(card).findAll('mark').map(m => m.text())).toEqual(['Lhota'])
  })

  it('stays as before without a match or a query', () => {
    const text = `${filler(100)} Lhoty`
    const before = `${text.slice(0, 320).trimEnd()}…`

    expect(excerpt(mountCard(text, ['lhota'])).text()).toBe(before)
    expect(excerpt(mountCard(text, null)).text()).toBe(before)
  })

  it('says when a passage matched by text has none of the query words, not for a metadata match', () => {
    const text = 'Milá Marie, píši Ti z Prahy.'
    expect(mountCard(text, ['lhota']).get('[data-testid="no-word-match"]').text())
      .toBe("The search words don't occur in this passage's text.")
    expect(mountCard(text, ['lhota'], 'metadata').find('[data-testid="no-word-match"]').exists()).toBe(false)
    expect(mountCard(text, null).find('[data-testid="no-word-match"]').exists()).toBe(false)
  })
})
