import { describe, expect, it } from 'vitest'
import { collectionCoverageText, documentCoverageText, searchCoverageText, strategyCoverageText } from 'src/features/chat/chatCoverage'
import type { ChatFact } from 'src/features/chat/useScopedChat'

describe('documentCoverageText', () => {
  it('names the part of a document used', () => {
    expect(documentCoverageText({ coverage: 'part', usedChunks: 40, totalChunks: 55 }))
      .toBe('Based on 40 of the 55 passages in the collection.')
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

  it('names the selection or annotation the answer was given (#843)', () => {
    const text = (focus: 'selection' | 'annotation', retrieval: 'search' | 'end' | null) =>
      documentCoverageText({ coverage: 'retrieved', usedChunks: 5, totalChunks: 900, retrieval, focus })

    expect(text('selection', null)).toBe('Based on the selection and the passages around it: 5 passages of the 900 in the collection.')
    expect(text('annotation', 'search'))
      .toBe('Based on the annotation and passages found for this question: 5 passages of the 900 in the collection.')
    expect(text('selection', 'end'))
      .toBe('Based on the selection and passages from the end of the document: 5 passages of the 900 in the collection.')
    // Passages chosen around a selection that then did not fit the model's input.
    expect(documentCoverageText({ coverage: 'retrieved', usedChunks: 5, totalChunks: 900, retrieval: null, focus: null }))
      .toBe('Based on 5 passages around the selection, of the 900 in the collection.')
  })
})

describe('searchCoverageText', () => {
  it('names the first results used, or those chosen for the question (#931)', () => {
    const text = (coverage: 'part' | 'retrieved', usedChunks: number, retrieval: 'search' | 'top' | null = null) =>
      searchCoverageText({ coverage, usedChunks, totalChunks: 600, retrieval })

    expect(text('part', 20)).toBe('Based on the first 20 of 600 results.')
    expect(text('retrieved', 8, 'search')).toBe('Based on 8 results found for this question, of 600.')
    expect(text('retrieved', 1, 'search')).toBe('Based on 1 result found for this question, of 600.')
    expect(text('retrieved', 0, 'search')).toBe('None of the 600 results was found for this question.')
    expect(text('retrieved', 25, 'top')).toBe('Based on the 25 best-ranked of 600 results.')
  })
})

describe('collectionCoverageText', () => {
  it('names the passages found and the collection facts read (#247)', () => {
    const text = (usedChunks: number, retrieval: 'search' | null, facts?: ChatFact[]) =>
      collectionCoverageText({ coverage: 'retrieved', usedChunks, totalChunks: 300, retrieval, ...(facts ? { facts } : {}) })

    expect(text(4, 'search')).toBe('Based on 4 passages found for this question, of the 300 in the collection.')
    expect(text(1, 'search', ['tags'])).toBe(
      "Based on 1 passage found for this question, of the 300 in the collection. Also read the collection's tags.")
    expect(text(0, 'search', ['stats', 'documents'])).toBe(
      "No passage of the 300 in the collection was found for this question. Also read the collection's statistics and documents list.")
    expect(text(0, null, ['stats', 'tags', 'documents'])).toBe("Based on the collection's statistics, tags and documents list.")
    expect(text(0, null)).toBe("Based on the collection's name and description only.")
    expect(collectionCoverageText({ coverage: 'retrieved', usedChunks: 0, totalChunks: 0, retrieval: 'search', facts: ['stats'] }))
      .toBe("The collection has no passages to search. Also read the collection's statistics.")
  })
})

describe('strategyCoverageText (#986)', () => {
  it('names the configuration and how many passages it found of the scope', () => {
    expect(strategyCoverageText({ coverage: 'retrieved', usedChunks: 5, totalChunks: 120, retrieval: 'search', strategy: 'a' }, 'Agentic-RAG'))
      .toBe('Answered by Agentic-RAG from 5 passages it found, of the 120 here.')
    expect(strategyCoverageText({ coverage: 'retrieved', usedChunks: 1, totalChunks: 3, strategy: 'a' }, 'Basic'))
      .toBe('Answered by Basic from 1 passage it found, of the 3 here.')
    expect(strategyCoverageText({ coverage: 'retrieved', usedChunks: 0, totalChunks: 3, strategy: 'a' }, 'Basic'))
      .toBe('Answered by Basic from no passage it found, of the 3 here.')
  })
})
