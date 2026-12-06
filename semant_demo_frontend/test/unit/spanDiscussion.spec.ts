import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import useSpanDiscussion, { INTERRUPTED } from 'src/features/annotations/useSpanDiscussion'
import { endSession } from 'src/shared/api'
import { muteConsole } from './console'

const encoder = new TextEncoder()
const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

/** A reply stream that keeps delivering after abort (a read already under way). */
function replyStream () {
  let controller!: { enqueue (chunk: Uint8Array): void, close (): void }
  const body = new ReadableStream<Uint8Array>({ start (c) { controller = c } })
  return {
    body,
    delta: (text: string) => controller.enqueue(encoder.encode(JSON.stringify({ delta: text }) + '\n')),
    line: (value: object) => controller.enqueue(encoder.encode(JSON.stringify(value) + '\n')),
    /** The backend's end of a complete reply: `{"done": true}`, then the stream closes. */
    done: () => { controller.enqueue(encoder.encode('{"done": true}\n')); controller.close() },
    close: () => controller.close()
  }
}

describe('useSpanDiscussion', () => {
  const originalFetch = globalThis.fetch
  let streams: ReturnType<typeof replyStream>[]
  let bodies: unknown[]

  beforeEach(() => {
    streams = []
    bodies = []
    globalThis.fetch = vi.fn((_url: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const stream = replyStream()
      streams.push(stream)
      bodies.push(JSON.parse(String(init?.body)))
      return Promise.resolve(new Response(stream.body))
    }) as typeof fetch
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('streams the reply and sends the history without the placeholder', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Why?')
    await flush()
    streams[0].delta('Be')
    streams[0].delta('cause.')
    streams[0].done()
    await sending

    expect(bodies[0]).toEqual({ collection_id: 'c1', span_id: 's1', messages: [{ role: 'user', content: 'Why?' }] })
    expect(chat.messages.value).toEqual([{ role: 'user', content: 'Why?' }, { role: 'assistant', content: 'Because.' }])
    expect([chat.isStreaming.value, chat.error.value]).toEqual([false, null])
  })

  it('marks a reply whose stream closed without its done event as interrupted', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Why?')
    await flush()
    streams[0].delta('Because')
    streams[0].close() // cut off: no {"done": true}
    await sending

    expect(chat.messages.value[1]).toEqual({ role: 'assistant', content: 'Because', interrupted: true })
    expect([chat.isStreaming.value, chat.error.value]).toEqual([false, INTERRUPTED])
  })

  it('marks a reply that failed after it started as interrupted, with the error', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Why?')
    await flush()
    streams[0].delta('Partly')
    streams[0].line({ error: 'The assistant reply failed.' })
    streams[0].close()
    await sending

    expect(chat.messages.value[1]).toEqual({ role: 'assistant', content: 'Partly', interrupted: true })
    expect(chat.error.value).toBe('The assistant reply failed.')
  })

  it('marks a reply that closed before anything arrived, so its question is visibly unanswered', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Why?')
    await flush()
    streams[0].close()
    await sending

    expect(chat.messages.value).toEqual([{ role: 'user', content: 'Why?' }, { role: 'assistant', content: '', interrupted: true }])
    expect(chat.error.value).toBe(INTERRUPTED)
  })

  it('sends only answered turns: an unanswered question is left out with its empty reply', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' }, [
      { role: 'user', content: 'Stopped one' }, { role: 'assistant', content: '', stopped: true },
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'A1' },
      { role: 'user', content: 'Failed one' }, { role: 'assistant', content: '', interrupted: true }
    ])
    const sending = chat.send('Q2')
    await flush()
    streams[0].done()
    await sending

    expect((bodies[0] as { messages: unknown }).messages).toEqual([
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'A1' }, { role: 'user', content: 'Q2' }])
  })

  it('drops the late reply of an ended session (sign-out, another account)', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Q')
    await flush()
    streams[0].delta('Before')
    await flush()

    endSession()
    streams[0].delta(' after the session ended')
    streams[0].done()
    await sending

    expect(chat.messages.value.map((m) => m.content)).toEqual(['Q', 'Before'])
    expect(chat.messages.value[1].interrupted).toBeUndefined()
    expect([chat.isStreaming.value, chat.error.value]).toEqual([false, null])
  })

  it('keeps a late reply of the previous span out of the new conversation', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const old = chat.send('About s1')
    await flush()

    chat.reset({ collectionId: 'c1', spanId: 's2' }) // dialog reopened for another span
    const current = chat.send('About s2')
    await flush()
    streams[0].delta('late answer about s1')
    streams[0].close()
    await old

    expect(chat.messages.value).toEqual([{ role: 'user', content: 'About s2' }, { role: 'assistant', content: '' }])
    expect(chat.isStreaming.value).toBe(true) // the old reply's end does not end the new one

    streams[1].delta('answer about s2')
    streams[1].done()
    await current
    expect(chat.messages.value.map((m) => m.content)).toEqual(['About s2', 'answer about s2'])
  })

  it('explains a refusal for the daily AI allowance and marks the empty reply interrupted', async () => {
    const logged = muteConsole('error')
    globalThis.fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({
      detail: 'Insufficient remaining daily AI allowance for this operation; it resets at 2026-10-18 00:00 UTC.',
      code: 'llm_quota_exhausted',
      principal: 'guest',
      reset_at: '2026-10-18T00:00:00Z',
      limit_usd: 0.25,
      used_usd: 0.25
    }), { status: 429 }))) as typeof fetch
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })

    await chat.send('Why?')

    expect(chat.error.value).toMatch(/^Today's AI allowance has no room for this request, so nothing was generated\. It resets /)
    expect(chat.messages.value).toEqual([{ role: 'user', content: 'Why?' }, { role: 'assistant', content: '', interrupted: true }])
    expect([chat.isStreaming.value, (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.length]).toEqual([false, 1])
    expect(logged).toHaveBeenCalledWith('Span discussion failed', expect.anything())
  })

  it('drops deltas after cancel and keeps what arrived before', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Q1')
    await flush()
    streams[0].delta('partial')
    await flush()

    chat.cancel()
    const next = chat.send('Q2')
    await flush()
    streams[0].delta(' late')
    streams[0].close()
    await sending

    expect(chat.messages.value.map((m) => m.content)).toEqual(['Q1', 'partial', 'Q2', ''])
    expect(chat.messages.value.map((m) => m.stopped ?? false)).toEqual([false, true, false, false]) // only the stopped reply
    expect(chat.messages.value[1].interrupted).toBeUndefined() // stopped, not interrupted
    expect(chat.isStreaming.value).toBe(true)
    chat.cancel()
    streams[1].close()
    await next
    // Stopped before anything arrived: the empty reply stays, marked, under its question.
    expect(chat.messages.value.slice(2)).toEqual([{ role: 'user', content: 'Q2' }, { role: 'assistant', content: '', stopped: true }])
  })

  it('removes an empty reply that ended complete', async () => {
    const chat = useSpanDiscussion()
    chat.reset({ collectionId: 'c1', spanId: 's1' })
    const sending = chat.send('Q')
    await flush()
    streams[0].done()
    await sending

    expect(chat.messages.value).toEqual([{ role: 'user', content: 'Q' }])
  })
})
