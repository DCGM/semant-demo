import { describe, expect, it } from 'vitest'

import { useSpanConversations } from 'src/features/annotations/spanConversations'

describe('useSpanConversations', () => {
  it('keeps one copy per annotation of a collection, without empty answers', () => {
    const kept = useSpanConversations()
    const messages = [{ role: 'user' as const, content: 'Q' }, { role: 'assistant' as const, content: '' }]
    kept.keep('c1', 's1', 'r1', messages)
    messages.push({ role: 'user', content: 'later' })
    expect(kept.get('c1', 's1', 'r1')).toEqual({ messages: [{ role: 'user', content: 'Q' }], outdated: false })
    expect(kept.get('c2', 's1', 'r1')).toEqual({ messages: [], outdated: false })
    kept.keep('c1', 's2', 'r1', [
      { role: 'user', content: 'Q' },
      { role: 'assistant', content: 'Part', stopped: true },
      { role: 'user', content: 'Q2' },
      { role: 'assistant', content: 'Cut', interrupted: true }
    ])
    const { messages: second } = kept.get('c1', 's2', 'r1')
    expect(second[1]).toEqual({ role: 'assistant', content: 'Part', stopped: true })
    expect(second[3]).toEqual({ role: 'assistant', content: 'Cut', interrupted: true })
    kept.keep('c1', 's3', 'r1', [{ role: 'user', content: 'Q' }, { role: 'assistant', content: '', stopped: true }])
    expect(kept.get('c1', 's3', 'r1').messages[1]).toEqual({ role: 'assistant', content: '', stopped: true })
    kept.keep('c1', 's3', 'r1', [])
    kept.keep('c1', 's2', 'r1', [])
    kept.keep('c1', 's1', 'r1', [])
    expect(kept.size).toBe(0)
  })

  it('drops a conversation about an earlier version of its annotation and reports it outdated', () => {
    const kept = useSpanConversations()
    kept.keep('c1', 's1', 'person|ch|0|3', [{ role: 'user', content: 'Q' }])

    expect(kept.get('c1', 's1', 'place|ch|0|3')).toEqual({ messages: [], outdated: true })
    // Dropped: asked again, there is nothing, not even for the version it was about.
    expect(kept.get('c1', 's1', 'person|ch|0|3')).toEqual({ messages: [], outdated: false })
  })

  it('forgets every conversation on clear (another account)', () => {
    const kept = useSpanConversations()
    kept.keep('c1', 's1', 'r', [{ role: 'user', content: 'Q' }])
    kept.clear()
    expect(kept.size).toBe(0)
    expect(kept.get('c1', 's1', 'r').messages).toEqual([])
  })

  it('forgets the least recently left conversation beyond its limit', () => {
    const kept = useSpanConversations(2)
    for (const id of ['s1', 's2', 's1', 's3']) kept.keep('c1', id, 'r', [{ role: 'user', content: id }])
    expect(['s1', 's2', 's3'].map(id => kept.get('c1', id, 'r').messages.length)).toEqual([1, 0, 1])
  })
})
