import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Quasar } from 'quasar'

import { useUserStore } from 'src/features/auth/userStore'
import LanguageToolsPanel from 'src/features/languageTools/LanguageToolsPanel.vue'
import { useLanguageToolsStore } from 'src/features/languageTools/languageToolsStore'
import TranslationPanel from 'src/features/translation/TranslationPanel.vue'
import { useTranslationStore, type TranslationSource } from 'src/features/translation/translationStore'
import {
  loadPreferences, preferencesKey, savePreferences, speechLanguage, browserSpeechLanguage
} from 'src/features/tts/ttsPreferences'
import { audioFactory, useTtsStore, type SpeechItem } from 'src/features/tts/ttsStore'
import type { UserRead } from 'src/generated/api'

// #350: read aloud — preferences, the one player (segments, prefetch, fallback, stop, settings
// changes), the spoken range for the reader, and the Language tools panel with translation entries.

const ELEVEN = 'elevenlabs/eleven-flash-v2.5'
const MISTRAL = 'mistralai/voxtral-mini-tts-3-0'
const CAPABILITIES = {
  default_model: ELEVEN,
  max_text_chars: 4000,
  available: true,
  models: [
    {
      id: ELEVEN,
      label: 'ElevenLabs Flash v2.5',
      provider: 'elevenlabs',
      languages: ['cs', 'de', 'en'].map(code => ({ code, voices: [{ id: 'sarah', label: 'Sarah' }, { id: 'george', label: 'George' }] }))
    },
    {
      id: MISTRAL,
      label: 'Mistral Voxtral TTS 3',
      provider: 'mistral',
      languages: [{ code: 'de', voices: [{ id: 'voice_481', label: 'Heidi' }] }]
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
    model: ELEVEN,
    voice: 'sarah',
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
interface Pending { body: Record<string, any>, signal: AbortSignal | null | undefined, answer: (r: Response) => void }

class FakeAudio {
  src = ''
  playbackRate = 1
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  play = vi.fn(() => Promise.resolve())
  pause = vi.fn()
}

const TRANSLATION: SpeechItem = { kind: 'translation', text: 'Farář psal kroniku. Hejtman přijel.', language: 'ces', entryId: 7 }
const ORIGINAL: SpeechItem = {
  kind: 'original', documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 30, languageHint: 'ces', scope: 'Selection'
}

describe('read aloud', () => {
  const originalFetch = globalThis.fetch
  let segments: Pending[]
  let audios: FakeAudio[]

  async function answer (response: Response) {
    await flushPromises()
    const next = segments.shift()
    if (!next) throw new Error('no segment request is waiting')
    next.answer(response)
    await flushPromises()
  }

  /** The current segment's audio ends. */
  async function finishAudio () {
    audios[audios.length - 1]!.onended?.()
    await flushPromises()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['cs-CZ'])
    segments = []
    audios = []
    vi.spyOn(audioFactory, 'create').mockImplementation(() => {
      const audio = new FakeAudio()
      audios.push(audio)
      return audio as unknown as HTMLAudioElement
    })
    URL.createObjectURL = vi.fn(() => 'blob:segment')
    URL.revokeObjectURL = vi.fn()
    globalThis.fetch = vi.fn((input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      const url = String(input)
      if (url.endsWith('/api/tts/capabilities')) return Promise.resolve(json(CAPABILITIES))
      expect(url).toMatch(/\/api\/tts\/segment$/)
      return new Promise<Response>((resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
        segments.push({ body: JSON.parse(String(init?.body)), signal: init?.signal, answer: resolve })
      })
    }) as typeof fetch
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
    vi.restoreAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  describe('preferences', () => {
    it('are kept per principal, and invalid saved values fall back to the defaults', () => {
      savePreferences('u1', { model: MISTRAL, voices: { [`${MISTRAL}|de`]: 'voice_481' }, originalLanguage: 'de', rate: 1.5 })
      localStorage.setItem(preferencesKey(null), JSON.stringify({ model: 3, voices: { x: 1 }, rate: 7 }))

      expect(loadPreferences('u1')).toEqual({ model: MISTRAL, voices: { [`${MISTRAL}|de`]: 'voice_481' }, originalLanguage: 'de', rate: 1.5 })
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
    it('reads a translation segment by segment in its target language, asking for the next while one plays', async () => {
      const tts = useTtsStore()

      const done = tts.play(TRANSLATION)
      await flushPromises()
      expect(segments[0]!.body).toMatchObject({
        source: { kind: 'text', text: TRANSLATION.text, offset: 0 },
        model: ELEVEN,
        language: 'cs',
        voice: 'sarah',
        segment_index: 0,
        playback_rate: 1
      })
      const playbackId = segments[0]!.body.playback_id
      await answer(json(segment({ text_range: { start: 0, end: 19 }, next_offset: 20 })))

      expect(tts.status).toBe('playing')
      expect(tts.textProgress).toBeCloseTo(19 / TRANSLATION.text.length)
      expect(audios[0]!.play).toHaveBeenCalled()
      // The next segment is on its way while the first plays.
      expect(segments[0]!.body).toMatchObject({ source: { offset: 20 }, segment_index: 1, playback_id: playbackId })

      await answer(json(segment({ text_range: { start: 20, end: 35 } })))
      await finishAudio()
      await finishAudio()
      await done

      expect(tts.status).toBe('ended')
      expect(segments).toEqual([])
    })

    it('reads an original as a document range and gives the reader the part being spoken', async () => {
      const tts = useTtsStore()

      void tts.play(ORIGINAL)
      await flushPromises()
      expect(segments[0]!.body).toMatchObject({
        source: { kind: 'document', document_id: 'd1', collection_id: 'c1', chunk_id: 'k1', start: 4, end: 30, position: null },
        language: 'cs',
        source_language: 'ces'
      })
      await answer(json(segment({
        document_range: { chunk_id: 'k1', order: 3, start: 4, end: 18, end_order: 3 },
        next_position: { chunk_id: 'k1', offset: 19 }
      })))

      expect(tts.spokenRange).toEqual({ documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 18, order: 3, endOrder: 3 })
      expect(segments[0]!.body.source.position).toEqual({ chunk_id: 'k1', offset: 19 })

      tts.stop()
      expect(tts.spokenRange).toBeNull()
    })

    it('falls back visibly to a model that speaks the language, never silently', async () => {
      const tts = useTtsStore()
      await tts.loadCapabilities()
      tts.setModel(MISTRAL)

      expect(tts.choose('cs')).toMatchObject({ voice: 'sarah', fallback: 'Mistral Voxtral TTS 3 has no Czech voice; reading with ElevenLabs Flash v2.5.' })
      expect(tts.choose('de')).toMatchObject({ voice: 'voice_481', fallback: null })
      expect(tts.choose('fr')).toBeNull()
    })

    it('stops: abandons the request and the audio, and asks for nothing more', async () => {
      const tts = useTtsStore()
      void tts.play(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ next_offset: 20 })))
      const prefetch = segments[0]!

      tts.stop()
      await flushPromises()

      expect(prefetch.signal?.aborted).toBe(true)
      expect(audios[0]!.pause).toHaveBeenCalled()
      expect(tts.status).toBe('idle')
    })

    it('applies a new voice from the next segment and the speed at once', async () => {
      const tts = useTtsStore()
      void tts.play(TRANSLATION)
      await flushPromises()
      await answer(json(segment({ next_offset: 20 })))

      tts.setVoice(ELEVEN, 'cs', 'george')
      tts.setRate(1.5)
      expect(audios[0]!.playbackRate).toBe(1.5)
      await answer(json(segment({ next_offset: 30 }))) // asked for with the old voice
      await finishAudio()

      // The segment asked for with the old voice is asked for again with the new one.
      expect(segments[0]!.body).toMatchObject({ voice: 'george', source: { offset: 20 }, segment_index: 1, playback_rate: 1.5 })
      expect(JSON.parse(localStorage.getItem(preferencesKey(null))!)).toMatchObject({ rate: 1.5 })
    })

    it('shows a refusal or failure and stops; another account stops the playback', async () => {
      const tts = useTtsStore()
      void tts.play(TRANSLATION)
      await flushPromises()
      await answer(json({ detail: 'The speech provider could not read this text aloud. Please try again.' }, 502))

      expect(tts.status).toBe('error')
      expect(tts.error).toBe('The speech provider could not read this text aloud. Please try again.')

      void tts.play(TRANSLATION)
      await flushPromises()
      useUserStore().user = { id: 'u9' } as UserRead
      await flushPromises()
      expect(tts.status).toBe('idle')
      expect(tts.item).toBeNull()
    })
  })

  describe('Language tools', () => {
    const SOURCE: TranslationSource = {
      documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 30, order: 0, endOrder: 0, text: 'Farář psal kroniku', languageHint: 'ces'
    }

    function mountPanel (component: typeof LanguageToolsPanel | typeof TranslationPanel, props: Record<string, unknown> = {}) {
      return mount(component, { props: { documentId: 'd1', collectionId: 'c1', ...props }, global: { plugins: [Quasar] } })
    }

    it('lets a translation entry be heard in its original and its translation, without leaving the view', async () => {
      const translation = useTranslationStore()
      translation.entries = [{ id: 7, source: SOURCE, target: 'deu', result: { targetLanguage: 'deu', translation: 'Der Pfarrer schrieb die Chronik' }, loading: false, error: null }]
      const wrapper = mountPanel(TranslationPanel)

      await wrapper.get('[data-testid="translation-listen-original"]').trigger('click')
      await flushPromises()
      expect(segments.at(-1)!.body).toMatchObject({ source: { kind: 'document', chunk_id: 'k1', start: 4, end: 30 }, language: 'cs' })
      expect(wrapper.get('[data-testid="translation-listen-original"]').text()).toContain('Stop')

      await wrapper.get('[data-testid="translation-listen-translation"]').trigger('click')
      await flushPromises()
      expect(segments.at(-1)!.body).toMatchObject({ source: { kind: 'text', text: 'Der Pfarrer schrieb die Chronik' }, language: 'de' })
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
    })
  })
})
