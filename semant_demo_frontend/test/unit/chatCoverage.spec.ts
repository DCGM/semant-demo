import { describe, expect, it } from 'vitest'
import { documentCoverageText } from 'src/features/chat/chatCoverage'

describe('documentCoverageText', () => {
  it('names the first passages of a document cut to fit', () => {
    expect(documentCoverageText({ coverage: 'part', usedChunks: 40, totalChunks: 55 }))
      .toBe('Based on the first 40 of the 55 passages in the collection.')
  })

  it('names the passages chosen for the question (#843)', () => {
    const text = (usedChunks: number, retrieval: 'search' | 'beginning' | 'middle' | 'end') =>
      documentCoverageText({ coverage: 'retrieved', usedChunks, totalChunks: 900, retrieval })

    expect(text(6, 'search')).toBe('Based on 6 passages found for this question, of the 900 in the collection.')
    expect(text(1, 'search')).toBe('Based on 1 passage found for this question, of the 900 in the collection.')
    expect(text(0, 'search')).toBe('No passage of the 900 in the collection was found for this question.')
    expect(text(12, 'end')).toBe('Based on 12 passages from the end of the document (of 900 in the collection).')
    expect(text(0, 'end')).toBe('No passage of the 900 in the collection was found for this question.')
  })
})
