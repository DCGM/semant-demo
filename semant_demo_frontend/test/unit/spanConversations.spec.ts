import { describe, expect, it } from 'vitest'

import { useSpanConversations } from 'src/features/annotations/spanConversations'

describe('useSpanConversations', () => {
  it('keeps one copy per annotation of a collection, without empty answers', () => {
    const kept = useSpanConversations()
    const messages = [{ role: 'user' as const, content: 'Q' }, { role: 'assistant' as const, content: '' }]
    kept.keep('c1', 's1', messages)
    messages.push({ role: 'user', content: 'later' })
    expect(kept.get('c1', 's1')).toEqual([{ role: 'user', content: 'Q' }])
    expect(kept.get('c2', 's1')).toEqual([])
    kept.keep('c1', 's2', [{ role: 'user', content: 'Q' }, { role: 'assistant', content: 'Part', stopped: true }])
    expect(kept.get('c1', 's2')[1]).toEqual({ role: 'assistant', content: 'Part', stopped: true })
    kept.keep('c1', 's2', [])
    kept.keep('c1', 's1', [])
    expect(kept.size).toBe(0)
  })

  it('forgets the least recently left conversation beyond its limit', () => {
    const kept = useSpanConversations(2)
    for (const id of ['s1', 's2', 's1', 's3']) kept.keep('c1', id, [{ role: 'user', content: id }])
    expect([kept.get('c1', 's1').length, kept.get('c1', 's2').length, kept.get('c1', 's3').length]).toEqual([1, 0, 1])
  })
})
