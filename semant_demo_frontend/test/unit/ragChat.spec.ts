import { describe, expect, it } from 'vitest'

import { citedAnswer, ragHistory } from 'src/features/rag/ragChat'
import { MAX_HISTORY_TURNS } from 'src/features/chat/useScopedChat'

const passage = (id: string, text = `Text ${id}`) => ({ id, text, document: 'd1', document_object: { id: 'd1' } })

describe('citedAnswer', () => {
  it('keeps the sources in stream order and renumbers the text to them', () => {
    const answer = citedAnswer('B [doc2], A [doc1], B again [doc2], none [doc7].', [
      { citation: 2, chunk_id: 'b', passage: passage('b') },
      { citation: 1, chunk_id: 'a', passage: passage('a') }
    ])

    expect(answer.text).toBe('B [doc1], A [doc2], B again [doc1], none .')
    expect(answer.sources.map((source) => [source.id, source.text])).toEqual([['b', 'Text b'], ['a', 'Text a']])
  })

  it('leaves out a source without a passage and its citations', () => {
    const answer = citedAnswer('X [doc1] Y [doc2]', [
      { citation: 1, chunk_id: 'a', passage: null },
      { citation: 2, chunk_id: 'b', passage: passage('b') }
    ])

    expect(answer).toMatchObject({ text: 'X  Y [doc1]', sources: [{ id: 'b' }] })
  })
})

describe('ragHistory', () => {
  it('sends questions and answers with their sources by id, never their text', () => {
    const turns = ragHistory([
      { sender: 'AI', text: 'Greeting' },
      { sender: 'me', text: 'Q' },
      { sender: 'AI', text: 'A [doc1]', sources: [{ ...passage('a'), startPageId: 'p', fromPage: 1, toPage: 1, documentObject: { id: 'd1' } } as never] },
      { sender: 'AI', text: 'An error message' }
    ])

    expect(turns).toEqual([
      { role: 'user', text: 'Q', chunkIds: [] },
      { role: 'assistant', text: 'A [doc1]', chunkIds: ['a'] }
    ])
    expect(JSON.stringify(turns)).not.toContain('Text a')
  })

  it('keeps the last turns only', () => {
    const messages = Array.from({ length: MAX_HISTORY_TURNS + 6 }, (_, i) => ({ sender: 'me' as const, text: `q${i}` }))

    const turns = ragHistory(messages)

    expect(turns).toHaveLength(MAX_HISTORY_TURNS)
    expect(turns[0].text).toBe('q6')
  })
})
