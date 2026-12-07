import { afterEach, describe, expect, it } from 'vitest'

import { citeInReader, clearReaderCitation, requestedCitation } from 'src/features/documents/readerCitation'

afterEach(clearReaderCitation)

describe('citeInReader', () => {
  it('scopes requests and re-triggers on a second click of the same citation', () => {
    citeInReader('chunk-a', 3, 'document-1', 'collection-1')
    const firstToken = requestedCitation.value?.token
    citeInReader('chunk-a', 3, 'document-1', 'collection-1')

    expect(requestedCitation.value).toMatchObject({
      documentId: 'document-1', collectionId: 'collection-1', chunkId: 'chunk-a', order: 3
    })
    expect(requestedCitation.value?.token).not.toBe(firstToken)
  })

  it('cites a whole chunk by default, or an exact range running on into a later chunk', () => {
    citeInReader('chunk-a', 3, 'document-1', 'collection-1')
    expect(requestedCitation.value?.range).toBeNull()
    citeInReader('chunk-a', 3, 'document-1', null, { start: 5, end: 40, endOrder: 4 })
    expect(requestedCitation.value).toMatchObject({
      chunkId: 'chunk-a', order: 3, collectionId: null, range: { start: 5, end: 40, endOrder: 4 }
    })
  })

  it('can clear the request without retaining a stale chunk', () => {
    citeInReader('chunk-b', null, 'document-2', null)
    clearReaderCitation()
    expect(requestedCitation.value).toBeNull()
  })
})
