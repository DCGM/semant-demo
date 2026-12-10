import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Quasar } from 'quasar'

import { useUserStore } from 'src/features/auth/userStore'
import LanguageToolsPanel from 'src/features/languageTools/LanguageToolsPanel.vue'
import { useLanguageToolsStore } from 'src/features/languageTools/languageToolsStore'
import { useQuotaStore } from 'src/features/quota/quotaStore'
import TranslationPanel from 'src/features/translation/TranslationPanel.vue'
import { useTranslationStore, type TranslationSource } from 'src/features/translation/translationStore'
import TtsPlayer from 'src/features/tts/TtsPlayer.vue'
import TtsSettings from 'src/features/tts/TtsSettings.vue'
import {
  loadPreferences, preferencesKey, savePreferences, speechLanguage, browserSpeechLanguage
} from 'src/features/tts/ttsPreferences'
import {
  BROWSER_MODEL, PREFETCH_LEAD_SECONDS, audioFactory, browserSpeech, useTtsStore, type SpeechItem
} from 'src/features/tts/ttsStore'
import type { QuotaStatusResponse, UserRead } from 'src/generated/api'

// #350: read aloud — preferences, the one player (segments, lazy prefetch, no substitution, stop,
// settings changes, replay from memory, the estimate of a long playback, the browser's own voice),
// and the Language tools panel with translation entries.

const QWEN = 'qwen/qwen-audio-3.1-tts-flash'
const HEYGEN = 'heygen/heygen-voice-1-turbo'
const CAPABILITIES = {
  default_model: QWEN,
  max_text_chars: 4000,
  available: true,
  models: [
    {
      id: QWEN,
      label: 'Qwen-Audio-3.1-TTS Flash',
      provider: 'alibaba',
      estimated_usd_per_character: 0.00001,
      languages: ['cs', 'de', 'en'].map(code => ({ code, voices: [{ id: `jitrenka_${code}`, label: 'Jitřenka' }, { id: `iskra_${code}`, label: 'Iskra' }] }))
    },
    {
      id: HEYGEN,
      label: 'HeyGen Voice Turbo',
      provider: 'heygen',
      estimated_usd_per_character: 0.000004,
      languages: [{ code: 'de', voices: [{ id: 'nadine', label: 'Nadine' }] }]
    }
  ]
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** A segment answer: `audio` (base64 of a tiny body) unless null, and where the next one starts. */
function segment (fields: Record<string, unknown> = {}) {
  return {
    audio: btoa('RIFF'),
    media_type: 'audio/wav',
    model: QWEN,
    voice: 'jitrenka_cs',
    language: 'cs',
    characters: 4,
    document_range: null,
    text_range: null,
    next_position: null,
    next_offset: null,
    ...fields
  }
}

// The request bodies are read field by field, as JSON.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
interface Pending { url: string, body: Record<string, any>, signal: AbortSignal | null | undefined, answer: (r: Response) => void }

class FakeAudio {
  src = ''
  playbackRate = 1
  duration = 20
  currentTime = 0
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  ontimeupdate: (() => void) | null = null
  play = vi.fn(() => Promise.resolve())
  pause = vi.fn()
}

class FakeUtterance {
  voice: unknown = null
  lang = ''
  rate = 1
  onend: (() => void) | null = null
  onerror: ((e: { error: string }) => void) | null = null
  text: string
  constructor (text: string) { this.text = text }
}

const TRANSLATION: SpeechItem = { kind: 'translation', text: 'Farář psal kroniku. Hejtman přijel.', language: 'ces', entryId: 7 }
const ORIGINAL: SpeechItem = {
  kind: 'original', documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 30, languageHint: 'ces', scope: 'Selection'
}
const QUOTA = { principal: 'guest', limitUsd: 0.25, usedUsd: 0.05, remainingUsd: 0.2, exhausted: false, nearLimit: false } as unknown as QuotaStatusResponse

describe('read aloud', () => {
  const originalFetch = globalThis.fetch
  const { createObjectURL, revokeObjectURL } = URL
  let requests: Pending[]
  let audios: FakeAudio[]
  let spoken: FakeUtterance[]
  const synth = {
    speak: vi.fn((u: FakeUtterance) => spoken.push(u)),
    cancel: vi.fn(),
    pause: vi.fn(),
    resume: vi.fn(),
    getVoices: vi.fn(() => VOICES),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn()
  }
  const VOICES = [{ voiceURI: 'cs-zuzana', name: 'Zuzana', lang: 'cs-CZ', localService: true }]

  /** The requests to `path` (`segment`, `text`, `length`) waiting for an answer. */
  const waiting = (path: string) => requests.filter(r => r.url.endsWith(`/api/tts/${path}`))

  async function answer (response: Response, path = 'segment') {
    await flushPromises()
    const next = waiting(path)[0]
    if (!next) throw new Error(`no ${path} request is waiting`)
    requests.splice(requests.indexOf(next), 1)
    next.answer(response)
    await flushPromises()
  }

  const audio = () => audios[audios.length - 1]!

  /** The current segment's audio nears its end: the next segment may be asked for. */
  async function nearEnd () {
    audio().currentTime = audio().duration - PREFETCH_LEAD_SECONDS + 1
    audio().ontimeupdate?.()
    await flushPromises()
  }

  /** The current segment's audio ends. */
  async function finishAudio () {
    audio().onended?.()
    await flushPromises()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['cs-CZ'])
    requests = []
    audios = []
    spoken = []
    vi.spyOn(audioFactory, 'create').mockImplementation(() => {
      const created = new FakeAudio()
      audios.push(created)
      return created as unknown as HTMLAudioElement
    })
    vi.spyOn(browserSpeech, 'synth').mockReturnValue(synth as unknown as SpeechSynthesis)
    vi.spyOn(browserSpeech, 'utterance').mockImplementation(text => new FakeUtterance(text) as unknown as SpeechSynthesisUtterance)
    URL.createObjectURL = vi.fn(() => 'blob:segment')
    URL.revokeObjectURL = vi.fn()
    globalThis.fetch = vi.fn((input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const url = String(input)
      if (url.endsWith('/api/tts/capabilities')) return Promise.resolve(json(CAPABILITIES))
      expect(url).toMatch(/\/api\/tts\/(segment|text|length)$/)
      return new Promise<Response>((resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
        requests.push({ url, body: JSON.parse(String(init?.body)), signal: init?.signal, answer: resolve })
      })
    }) as typeof fetch
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
    // Assigned, not spied on (jsdom has neither): restored by hand.
    URL.createObjectURL = createObjectURL
    URL.revokeObjectURL = revokeObjectURL
    vi.restoreAllMocks()
    for (const mock of Object.values(synth)) mock.mockClear()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  describe('preferences', () => {
    it('are kept per principal, and invalid saved values fall back to the defaults', () => {
      savePreferences('u1', { model: HEYGEN, voices: { [`${HEYGEN}|de`]: 'nadine' }, originalLanguage: 'de', rate: 1.5 })
      localStorage.setItem(preferencesKey(null), JSON.stringify({ model: 3, voices: { x: 1 }, rate: 7 }))

      expect(loadPreferences('u1')).toEqual({ model: HEYGEN, voices: { [`${HEYGEN}|de`]: 'nadine' }, originalLanguage: 'de', rate: 1.5 })
      expect(loadPreferences(null)).toEqual({ model: null, voices: {}, originalLanguage: null, rate: 1 })
      expect(loadPreferences('u2').model).toBeNull()
    })

    it('read language codes of metadata, translations and browsers as speech languages', () => {
      expect([speechLanguage('ces'), speechLanguage('cze'), speechLanguage('deu'), speechLanguage('en-GB'), speechLanguage('xx1')])
        .toEqual(['cs', 'cs', 'de', 'en', null])
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['ja', 'de-AT'])
      expect(browserSpeechLanguage(['cs', 'de'])).toBe('de')
    })
  })

  describe('player', () => {
    it('reads a translation in its target language, asking for the next segment only as the current one ends', async () => {
      const tts = useTtsStore()

      const done = tts.start(TRANSLATION)
      await flushPromises()
      expect(waiting('segment')[0]!.body).toMatchObject({
        source: { kind: 'text', text: TRANSLATION.text, offset: 0 },
        model: QWEN,
        language: 'cs',
        voice: 'jitrenka_cs',
        segment_index: 0,
        playback_rate: 1
      })
      const playbackId = waiting('segment')[0]!.body.playback_id
      await answer(json(segment({ text_range: { start: 0, end: 19 }, next_offset: 20 })))

      expect(tts.status).toBe('playing')
      expect(tts.textProgress).toBeCloseTo(19 / TRANSLATION.text.length)
      expect(audio().play).toHaveBeenCalled()
      expect(waiting('segment')).toEqual([]) // nothing is synthesized ahead while most of it is still to be heard

      await nearEnd()
      expect(waiting('segment')[0]!.body).toMatchObject({ source: { offset: 20 }, segment_index: 1, playback_id: playbackId })
      await nearEnd()
      expect(waiting('segment')).toHaveLength(1) // asked for once

      await answer(json(segment({ text_range: { start: 20, end: 35 } })))
      await finishAudio()
      await finishAudio()
      await done

      expect(tts.status).toBe('ended')
      expect(requests).toEqual([])
    })

    it('reads an original as a document range and gives the reader the part being spoken', async () => {
      const tts = useTtsStore()

      void tts.start(ORIGINAL)
      await answer(json({ characters: 26, complete: true }), 'length') // no allowance known: no estimate shown
      expect(waiting('segment')[0]!.body).toMatchObject({
        source: { kind: 'document', document_id: 'd1', collection_id: 'c1', chunk_id: 'k1', start: 4, end: 30, position: null },
        language: 'cs',
        source_language: 'ces'
      })
      await answer(json(segment({
        document_range: { chunk_id: 'k1', order: 3, start: 4, end: 18, end_order: 3 },
        next_position: { chunk_id: 'k1', offset: 19 }
      })))

      expect(tts.spokenRange).toEqual({ documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 18, order: 3, endOrder: 3 })
      await finishAudio()
      expect(waiting('segment')[0]!.body.source.position).toEqual({ chunk_id: 'k1', offset: 19 })

      tts.stop()
      expect(tts.spokenRange).toBeNull()
    })

    it('never reads with another model than the chosen one', async () => {
      const tts = useTtsStore()
      await tts.loadCapabilities()
      tts.setModel(HEYGEN)

      expect(tts.choose('cs')).toBeNull()
      expect(tts.choose('de')).toMatchObject({ voice: 'nadine' })
      await tts.start(TRANSLATION)

      expect(tts.status).toBe('error')
      expect(tts.error).toBe('HeyGen Voice Turbo has no Czech voice. Choose another model.')
      expect(requests).toEqual([])
    })

    it('stops: abandons the request and the audio, and asks for nothing more', async () => {
      const tts = useTtsStore()
      void tts.start(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ next_offset: 20 })))
      await nearEnd()
      const prefetch = waiting('segment')[0]!

      tts.stop()
      await flushPromises()

      expect(prefetch.signal?.aborted).toBe(true)
      expect(audio().pause).toHaveBeenCalled()
      expect(tts.status).toBe('idle')
    })

    it('applies a new voice from the next segment and the speed at once', async () => {
      const tts = useTtsStore()
      void tts.start(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ next_offset: 20 })))
      await nearEnd()

      tts.setVoice(QWEN, 'cs', 'iskra_cs')
      tts.setRate(1.5)
      expect(audio().playbackRate).toBe(1.5)
      await answer(json(segment({ next_offset: 30 }))) // asked for with the old voice
      await finishAudio()

      // The segment asked for with the old voice is asked for again with the new one.
      expect(waiting('segment')[0]!.body).toMatchObject({ voice: 'iskra_cs', source: { offset: 20 }, segment_index: 1, playback_rate: 1.5 })
      expect(JSON.parse(localStorage.getItem(preferencesKey(null))!)).toMatchObject({ rate: 1.5 })
    })

    it('shows a refusal or failure and stops; another account stops the playback', async () => {
      const tts = useTtsStore()
      void tts.start(TRANSLATION)
      await flushPromises()
      await answer(json({ detail: 'The speech provider could not read this text aloud. Please try again.' }, 502))

      expect(tts.status).toBe('error')
      expect(tts.error).toBe('The speech provider could not read this text aloud. Please try again.')

      void tts.start(TRANSLATION)
      await flushPromises()
      useUserStore().user = { id: 'u9' } as UserRead
      await flushPromises()
      expect(tts.status).toBe('idle')
      expect(tts.item).toBeNull()
    })

    it('reads a short finished playback again from memory, without a request, until the account changes', async () => {
      const tts = useTtsStore()
      const done = tts.start(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ text_range: { start: 0, end: 35 } })))
      await finishAudio()
      await done
      expect(tts.canReplay(TRANSLATION)).toBe(true)

      tts.replayItem()
      await flushPromises()
      expect(tts.status).toBe('playing')
      expect(tts.replaying).toBe(true)
      expect(requests).toEqual([])
      expect(audio().play).toHaveBeenCalledTimes(2)
      await finishAudio()
      expect(tts.status).toBe('ended')

      tts.setVoice(QWEN, 'cs', 'iskra_cs')
      expect(tts.canReplay(TRANSLATION)).toBe(false) // other settings: read anew
      tts.setVoice(QWEN, 'cs', 'jitrenka_cs')
      expect(tts.canReplay(TRANSLATION)).toBe(true)
      useUserStore().user = { id: 'u9' } as UserRead
      await flushPromises()
      expect(tts.canReplay(TRANSLATION)).toBe(false)
    })

    it('does not keep a long playback for replay', async () => {
      const tts = useTtsStore()
      const done = tts.start(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ characters: 5000 })))
      await finishAudio()
      await done

      expect(tts.status).toBe('ended')
      expect(tts.canReplay(TRANSLATION)).toBe(false)
    })

    it('shows the estimated allowance use of a long playback and starts it only when confirmed', async () => {
      useQuotaStore().status = QUOTA
      const tts = useTtsStore()
      const document: SpeechItem = { ...ORIGINAL, chunkId: null, start: 0, end: null, scope: 'Document' }

      void tts.start(document, { long: true })
      await flushPromises()
      expect(waiting('length')[0]!.body).toMatchObject({ source: { kind: 'document', document_id: 'd1', chunk_id: null } })
      await answer(json({ characters: 5000, complete: true }), 'length')

      expect(tts.status).toBe('confirm')
      expect(tts.estimate).toMatchObject({ characters: 5000, percent: 20, leftPercent: 80, modelLabel: 'Qwen-Audio-3.1-TTS Flash' })
      expect(waiting('segment')).toEqual([])

      tts.confirm()
      await flushPromises()
      expect(waiting('segment')).toHaveLength(1)
    })

    it('starts a short reading at once, and a costly one only after a confirmation', async () => {
      useQuotaStore().status = QUOTA
      const tts = useTtsStore()

      void tts.start({ ...ORIGINAL, characters: 30 })
      await flushPromises()
      expect(waiting('length')).toEqual([])
      expect(waiting('segment')).toHaveLength(1)

      void tts.start({ ...ORIGINAL, characters: 2000 }) // 2000 × 0.00001 USD: 8 % of the allowance
      await flushPromises()
      expect(tts.status).toBe('confirm')
      expect(tts.estimate?.percent).toBeCloseTo(8)
    })

    it('reads with the browser voice: text from the server, spoken on the device, no AI operation', async () => {
      const tts = useTtsStore()
      await tts.loadCapabilities()
      tts.setModel(BROWSER_MODEL)
      expect(tts.choose('cs')).toMatchObject({ voice: 'cs-zuzana' })

      void tts.start(TRANSLATION)
      await flushPromises()
      expect(waiting('length')).toEqual([])
      expect(waiting('text')[0]!.body).toEqual({ source: { kind: 'text', text: TRANSLATION.text, offset: 0 }, segment_index: 0 })
      await answer(json({ text: 'Farář psal kroniku.', text_range: { start: 0, end: 19 }, next_offset: 20 }), 'text')

      expect(spoken[0]).toMatchObject({ text: 'Farář psal kroniku.', lang: 'cs-CZ', rate: 1 })
      expect(waiting('text')[0]!.body).toMatchObject({ source: { offset: 20 }, segment_index: 1 }) // free: asked at once
      await answer(json({ text: 'Hejtman přijel.', text_range: { start: 20, end: 35 } }), 'text')
      spoken[0]!.onend?.()
      await flushPromises()
      expect(spoken[1]!.text).toBe('Hejtman přijel.')
      spoken[1]!.onend?.()
      await flushPromises()

      expect(tts.status).toBe('ended')
      expect(waiting('segment')).toEqual([])
    })

    it('stopping settles the playback waiting for its hosted audio to end', async () => {
      const tts = useTtsStore()
      let settled = false
      const done = tts.start(TRANSLATION).then(() => { settled = true })
      await answer(json(segment({ next_offset: 20 })))
      expect(tts.status).toBe('playing')

      tts.stop()
      await done

      expect(settled).toBe(true)
      expect(audio().onended).toBeNull()
      expect(audio().ontimeupdate).toBeNull()
      expect(tts.status).toBe('idle')
      expect(requests).toEqual([])
    })

    it('stopping settles the playback waiting for a segment to be requested, and abandons the request', async () => {
      const tts = useTtsStore()
      let settled = false
      const done = tts.start(TRANSLATION).then(() => { settled = true })
      await flushPromises()
      const asked = waiting('segment')[0]!

      tts.stop()
      await done

      expect(settled).toBe(true)
      expect(asked.signal?.aborted).toBe(true)
      expect(tts.status).toBe('idle')
    })

    it('stopping settles the playback waiting for the browser to finish speaking', async () => {
      const tts = useTtsStore()
      await tts.loadCapabilities()
      tts.setModel(BROWSER_MODEL)
      let settled = false
      const done = tts.start(TRANSLATION).then(() => { settled = true })
      await answer(json({ text: 'Farář psal kroniku.', text_range: { start: 0, end: 19 }, next_offset: 20 }), 'text')
      expect(spoken).toHaveLength(1)
      const prefetch = waiting('text')[0]!

      tts.stop() // the fake browser, like some real ones, reports nothing for a cancelled utterance
      await done

      expect(settled).toBe(true)
      expect(synth.cancel).toHaveBeenCalled()
      expect(spoken[0]!.onend).toBeNull()
      expect(prefetch.signal?.aborted).toBe(true)
      expect(tts.status).toBe('idle')
    })

    it('listens for the browser\'s voices once, and no more once the store is gone', async () => {
      const tts = useTtsStore()
      synth.getVoices.mockReturnValueOnce([])
      await tts.loadCapabilities()
      await tts.loadCapabilities()
      void tts.start(TRANSLATION)
      await flushPromises()
      expect(synth.addEventListener).toHaveBeenCalledTimes(1)
      const [event, listener] = synth.addEventListener.mock.calls[0] as unknown as [string, () => void]
      expect(event).toBe('voiceschanged')

      tts.$dispose()

      expect(synth.removeEventListener).toHaveBeenCalledWith('voiceschanged', listener)
    })

    it('reads a document from the reading position, or says there is none: never the whole document instead', async () => {
      const tts = useTtsStore()
      const document = { documentId: 'd1', collectionId: 'c1', languageHint: 'ces' }
      void tts.readDocument(document, 'here', 'k2')
      await flushPromises()
      expect(waiting('length')[0]!.body).toMatchObject({ source: { kind: 'document', chunk_id: 'k2', start: 0, end: null } })
      expect(tts.item).toMatchObject({ scope: 'From here', chunkId: 'k2' })
      const asked = waiting('length')[0]!

      await tts.readDocument(document, 'here', null)

      expect(asked.signal?.aborted).toBe(true)
      expect(tts.status).toBe('error')
      expect(tts.error).toContain('No passage to read from is in view')
      expect(tts.item).toBeNull() // nothing to read again
      tts.replayItem()
      await flushPromises()
      expect(requests).toEqual([asked]) // the abandoned one only

      void tts.readDocument(document, 'document', null)
      await flushPromises()
      expect(waiting('length').at(-1)!.body).toMatchObject({ source: { chunk_id: null } })
      expect(tts.item).toMatchObject({ scope: 'Document' })
    })

    it('forgets the item and its kept replay when its document or collection is left', async () => {
      const tts = useTtsStore()
      const done = tts.start(TRANSLATION)
      await answer(json(segment({ text_range: { start: 0, end: 35 } })))
      await finishAudio()
      await done
      expect(tts.canReplay(TRANSLATION)).toBe(true)

      tts.leave()

      expect(tts.item).toBeNull()
      expect(tts.status).toBe('idle')
      expect(tts.canReplay(TRANSLATION)).toBe(false)
    })

    it('says so when the browser has no voice for the language, without using a hosted model', async () => {
      const tts = useTtsStore()
      await tts.loadCapabilities()
      tts.setModel(BROWSER_MODEL)

      await tts.start({ ...TRANSLATION, language: 'deu' })

      expect(tts.status).toBe('error')
      expect(tts.error).toContain('This browser has no German voice')
      expect(requests).toEqual([])
    })
  })

  describe('Language tools', () => {
    const SOURCE: TranslationSource = {
      documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 30, order: 0, endOrder: 0, text: 'Farář psal kroniku', languageHint: 'ces'
    }

    function mountPanel (component: typeof LanguageToolsPanel | typeof TranslationPanel | typeof TtsSettings | typeof TtsPlayer, props: Record<string, unknown> = {}) {
      return mount(component, { props: { documentId: 'd1', collectionId: 'c1', ...props }, global: { plugins: [Quasar] } })
    }

    it('lets a translation entry be heard in its original and its translation, without leaving the view', async () => {
      const translation = useTranslationStore()
      translation.entries = [{ id: 7, source: SOURCE, target: 'deu', result: { targetLanguage: 'deu', translation: 'Der Pfarrer schrieb die Chronik' }, loading: false, error: null }]
      const wrapper = mountPanel(TranslationPanel)

      await wrapper.get('[data-testid="translation-listen-original"]').trigger('click')
      await flushPromises()
      expect(waiting('segment').at(-1)!.body).toMatchObject({ source: { kind: 'document', chunk_id: 'k1', start: 4, end: 30 }, language: 'cs' })
      expect(wrapper.get('[data-testid="translation-listen-original"]').text()).toContain('Stop')
      expect(wrapper.get('[data-testid="translation-listen-translation"]').text()).toContain('Listen to translation (German)')

      await wrapper.get('[data-testid="translation-listen-translation"]').trigger('click')
      await flushPromises()
      expect(waiting('segment').at(-1)!.body).toMatchObject({ source: { kind: 'text', text: 'Der Pfarrer schrieb die Chronik' }, language: 'de' })
      expect(wrapper.get('[data-testid="translation-listen-original"]').text()).toContain('Listen to original')
    })

    it('switches between Translate and Read aloud without stopping playback', async () => {
      const wrapper = mountPanel(LanguageToolsPanel, { selection: SOURCE, canReadDocument: true })
      await flushPromises()
      const tools = useLanguageToolsStore()
      tools.show('listen')
      await flushPromises()

      await wrapper.get('[data-testid="tts-read-selection"]').trigger('click')
      await flushPromises()
      await answer(json(segment({ document_range: { chunk_id: 'k1', order: 0, start: 4, end: 30, end_order: 0 } })))
      expect(wrapper.get('[data-testid="tts-playing-label"]').text()).toBe('Original · Selection')

      tools.show('translate')
      await flushPromises()
      expect(useTtsStore().status).toBe('playing')
      expect(wrapper.find('[data-testid="tts-pause"]').exists()).toBe(true) // the small player

      await wrapper.get('[data-testid="language-tools-listen"]').trigger('click')
      await wrapper.get('[data-testid="tts-read-here"]').trigger('click')
      expect(tools.readingRequest).toMatchObject({ scope: 'here', documentId: 'd1', collectionId: 'c1' })
      expect(wrapper.get('[data-testid="tts-disclosure"]').text()).toContain('sent to the provider')

      await wrapper.get('[data-testid="tts-go-translate"]').trigger('click')
      expect(tools.view).toBe('translate')
    })

    it('shows why "Read from here" read nothing when no passage is in view', async () => {
      const wrapper = mountPanel(LanguageToolsPanel, { selection: SOURCE, canReadDocument: true })
      useLanguageToolsStore().show('listen')
      await useTtsStore().readDocument({ documentId: 'd1', collectionId: 'c1', languageHint: 'ces' }, 'here', null)
      await flushPromises()

      expect(wrapper.get('[data-testid="tts-view"] [data-testid="tts-error"]').text())
        .toBe('No passage to read from is in view. Scroll to the text to read from, or choose Read the whole document.')
      expect(wrapper.find('[data-testid="tts-replay"]').exists()).toBe(false) // nothing to read again
      expect(wrapper.find('[data-testid="tts-empty"]').exists()).toBe(false)
      expect(requests).toEqual([])
    })

    it('names the language setting for what it does: pronunciation, not translation', async () => {
      const wrapper = mountPanel(TtsSettings)
      await useTtsStore().loadCapabilities()
      await wrapper.get('.q-item').trigger('click') // unfold the settings
      await flushPromises()

      expect(wrapper.text()).toContain('Source text language')
      expect(wrapper.text()).toContain('It is not translated')
      expect(wrapper.text()).not.toContain('Read originals in')
    })

    it('asks before a long playback, showing its share of the allowance', async () => {
      useQuotaStore().status = QUOTA
      const wrapper = mountPanel(TtsPlayer)
      void useTtsStore().start({ ...ORIGINAL, chunkId: 'k1', end: null, scope: 'From here' }, { long: true })
      await flushPromises()
      await answer(json({ characters: 300, complete: false }), 'length')

      expect(wrapper.get('[data-testid="tts-estimate"]').text())
        .toBe('More than 300 characters with Qwen-Audio-3.1-TTS Flash: about 1 % of today\'s AI allowance (80 % left). Only the parts you listen to are charged.')
      await wrapper.get('[data-testid="tts-confirm-cancel"]').trigger('click')
      expect(useTtsStore().status).toBe('idle')
    })
  })
})
