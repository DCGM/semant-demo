import { defineStore } from 'pinia'
import { computed, ref, shallowRef, watch } from 'vue'
import type { DocumentPosition, SpeechCapabilities, SpeechModelInfo, SpeechSegmentResponse } from 'src/generated/api'
import { useUserStore } from 'src/features/auth/userStore'
import { aiErrorMessage, isAbortError, reportAiOperation, useApi } from 'src/shared/api'
import {
  browserSpeechLanguage, loadPreferences, savePreferences, speechLanguage, speechLanguageName, voiceKey,
  type TtsPreferences
} from './ttsPreferences'

/**
 * Original text to read aloud: a range of a document, as the reader gives ranges (`end`, UTF-16 from
 * the start of `chunkId`, may run into later chunks; null: read on to the end of the document, or of
 * the collection's part of it). The server reads the text itself, in the caller's access.
 */
export interface OriginalSpeech {
  kind: 'original'
  documentId: string
  collectionId: string | null
  /** Null: the whole document (or the collection's part of it) from its beginning. */
  chunkId: string | null
  start: number
  end: number | null
  /** The document's language metadata: the default spoken language (a hint only). */
  languageHint?: string | null
  /** What is read, for the player: "Selection", "From here", "Document". */
  scope: string
  /** The translation entry this original belongs to, if it was started from one. */
  entryId?: number | null
}

/** A translation to read aloud: the text the panel shows, in its known target language. */
export interface TranslationSpeech {
  kind: 'translation'
  text: string
  /** The translation's target language (`ces`, ...), the spoken language. */
  language: string
  entryId?: number | null
}

export type SpeechItem = OriginalSpeech | TranslationSpeech

/** The part of a document being spoken: the reader marks and reveals it. */
export interface SpokenRange {
  documentId: string
  collectionId: string | null
  chunkId: string
  start: number
  end: number
  order: number | null
  endOrder: number | null
}

export type PlayerStatus = 'idle' | 'loading' | 'playing' | 'paused' | 'ended' | 'error'

/** The model, voice and language a segment is requested with, and why another model is used. */
export interface SpeechChoice {
  model: SpeechModelInfo
  voice: string
  language: string
  /** Set when the chosen model cannot speak the language and another one reads instead. */
  fallback: string | null
}

const FAILED = 'The text could not be read aloud.'

/** Makes the audio element of the player; replaced in unit tests (jsdom plays no audio). */
export const audioFactory = { create: (): HTMLAudioElement => new Audio() }

const randomId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`).replace(/[^A-Za-z0-9_-]/g, '')

/** Decodes a base64 segment into an object URL the audio element plays. */
function audioUrl (base64: string, mediaType: string): string {
  const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0))
  return URL.createObjectURL(new Blob([bytes], { type: mediaType }))
}

/**
 * Read aloud (#350): the one player of the app. It plays original text (a document range, read
 * by the server in the caller's access) or a translation's text, one segment at a time: while a
 * segment plays, only the next is requested, and every request is one AI operation against the
 * daily allowance. Stopping, a new playback or another account abandons the requests and the
 * audio; nothing is kept. Settings changed while playing apply from the next segment (one
 * already requested with the old settings is requested again); the speed is the browser's and
 * never asks for new audio.
 *
 * The spoken document range (`spokenRange`) is for the reader to mark; a translation has no
 * place in the document, so it has none.
 */
export const useTtsStore = defineStore('tts', () => {
  const capabilities = shallowRef<SpeechCapabilities | null>(null)
  const capabilitiesError = ref<string | null>(null)
  const principal = () => useUserStore().getUserId ?? null
  const preferences = ref<TtsPreferences>(loadPreferences(principal()))

  const item = shallowRef<SpeechItem | null>(null)
  const status = ref<PlayerStatus>('idle')
  const error = ref<string | null>(null)
  /** Segments started in this playback. */
  const segment = ref(0)
  const spokenRange = shallowRef<SpokenRange | null>(null)
  /** Progress of a translation (share of its text spoken); null for an original. */
  const textProgress = ref<number | null>(null)
  const choice = shallowRef<SpeechChoice | null>(null)

  let session = 0
  let audio: HTMLAudioElement | null = null
  let objectUrl: string | null = null
  const controllers = new Set<AbortController>()

  const active = computed(() => status.value === 'loading' || status.value === 'playing' || status.value === 'paused')

  async function loadCapabilities (): Promise<SpeechCapabilities | null> {
    if (capabilities.value) return capabilities.value
    try {
      capabilities.value = await useApi().default.ttsCapabilitiesApiTtsCapabilitiesGet()
      capabilitiesError.value = null
    } catch (err) {
      capabilitiesError.value = await aiErrorMessage(err, 'Read aloud is not available right now.')
    }
    return capabilities.value
  }

  function save () {
    savePreferences(principal(), preferences.value)
  }

  const modelOf = (id: string | null) => capabilities.value?.models.find(m => m.id === id) ?? null
  const speaks = (model: SpeechModelInfo, language: string) => model.languages.find(l => l.code === language) ?? null

  /** Every language some model speaks, in catalog order. */
  const languages = computed(() => {
    const codes: string[] = []
    for (const model of capabilities.value?.models ?? []) {
      for (const { code } of model.languages) if (!codes.includes(code)) codes.push(code)
    }
    return codes
  })

  /** The spoken language of an item: a translation's target; for an original the chosen language,
   * else the document's, else the browser's. */
  function languageOf (speech: SpeechItem): string {
    if (speech.kind === 'translation') return speechLanguage(speech.language) ?? speech.language
    return originalLanguage(speech.languageHint)
  }

  /** The language an original with the language metadata `hint` is read in. */
  function originalLanguage (hint: string | null | undefined): string {
    const chosen = preferences.value.originalLanguage
    if (chosen && languages.value.includes(chosen)) return chosen
    const hinted = speechLanguage(hint)
    if (hinted && languages.value.includes(hinted)) return hinted
    return browserSpeechLanguage(languages.value)
  }

  /**
   * The model and voice for `language`: the chosen model (else the server's default) with the
   * voice chosen for it, else its default voice. A model that cannot speak the language is not
   * replaced silently: the fallback says which reads instead. Null when no model speaks it.
   */
  function choose (language: string): SpeechChoice | null {
    const caps = capabilities.value
    if (!caps) return null
    const preferred = modelOf(preferences.value.model) ?? modelOf(caps.defaultModel)
    if (!preferred) return null
    let model = preferred
    let fallback: string | null = null
    if (!speaks(preferred, language)) {
      const other = [modelOf(caps.defaultModel), ...caps.models].find(m => m && speaks(m, language))
      if (!other) return null
      model = other
      fallback = `${preferred.label} has no ${speechLanguageName(language)} voice; reading with ${other.label}.`
    }
    const voices = speaks(model, language)?.voices ?? []
    const saved = preferences.value.voices[voiceKey(model.id, language)]
    const voice = voices.find(v => v.id === saved)?.id ?? voices[0]?.id
    if (!voice) return null
    return { model, voice, language, fallback }
  }

  function releaseAudio () {
    if (audio) {
      audio.pause()
      audio.onended = audio.onerror = null
    }
    if (objectUrl) URL.revokeObjectURL(objectUrl)
    objectUrl = null
  }

  /** Abandons the playback: its requests, its audio and its marks. */
  function stop () {
    session++
    for (const controller of controllers) controller.abort()
    controllers.clear()
    releaseAudio()
    status.value = 'idle'
    error.value = null
    spokenRange.value = null
    textProgress.value = null
  }

  function pause () {
    if (status.value !== 'playing' || !audio) return
    audio.pause()
    status.value = 'paused'
  }

  function resume () {
    if (status.value !== 'paused' || !audio) return
    status.value = 'playing'
    void audio.play().catch(() => { /* reported by the element's error event */ })
  }

  /** Plays one decoded segment; resolves when it has ended, rejects when it cannot be played. */
  function playSegment (answer: SpeechSegmentResponse, mine: number): Promise<void> {
    releaseAudio()
    audio ??= audioFactory.create()
    const element = audio
    objectUrl = audioUrl(answer.audio ?? '', answer.mediaType ?? 'audio/mpeg')
    element.src = objectUrl
    element.playbackRate = preferences.value.rate
    return new Promise((resolve, reject) => {
      element.onended = () => resolve()
      element.onerror = () => reject(new Error('The audio could not be played.'))
      if (mine !== session) return resolve()
      if (status.value !== 'paused') status.value = 'playing'
      if (status.value === 'playing') element.play().catch(reject)
    })
  }

  type Cursor = { position: DocumentPosition | null } | { offset: number }
  /** A segment on its way: the settings it was asked with, where it starts, its answer. */
  interface Pending { key: string, cursor: Cursor, promise: Promise<SpeechSegmentResponse> }

  /** Requests one segment of `speech` from `cursor`; the settings key it was asked with comes along. */
  function request (speech: SpeechItem, playbackId: string, index: number, cursor: Cursor, mine: number): Pending {
    const language = languageOf(speech)
    const chosen = choose(language)
    if (!chosen) {
      const promise = Promise.reject(new Error(`No speech model offers ${speechLanguageName(language)}.`))
      promise.catch(() => undefined)
      return { key: '', cursor, promise }
    }
    const key = `${chosen.model.id}|${chosen.voice}|${language}`
    const controller = new AbortController()
    controllers.add(controller)
    const source = speech.kind === 'translation'
      ? { kind: 'text' as const, text: speech.text, offset: 'offset' in cursor ? cursor.offset : 0 }
      : {
          kind: 'document' as const,
          documentId: speech.documentId,
          collectionId: speech.collectionId,
          chunkId: speech.chunkId,
          start: speech.start,
          end: speech.end,
          position: 'position' in cursor ? cursor.position : null
        }
    const promise = useApi().default.ttsSegmentApiTtsSegmentPost({
      speechSegmentRequest: {
        source,
        model: chosen.model.id,
        language,
        voice: chosen.voice,
        sourceLanguage: speech.kind === 'original' ? speech.languageHint ?? null : null,
        playbackId,
        segmentIndex: index,
        playbackRate: preferences.value.rate
      }
    }, { signal: controller.signal }).then((answer) => {
      if (mine === session) choice.value = chosen
      return answer
    }).finally(() => {
      controllers.delete(controller)
      reportAiOperation()
    })
    // A segment abandoned (stopped, replaced) is never awaited: its rejection is expected.
    promise.catch(() => undefined)
    return { key, cursor, promise }
  }

  const settingsKey = (speech: SpeechItem) => {
    const language = languageOf(speech)
    const chosen = choose(language)
    return chosen ? `${chosen.model.id}|${chosen.voice}|${language}` : ''
  }

  /** Starts reading `speech` from its beginning, replacing any playback. */
  async function play (speech: SpeechItem): Promise<void> {
    stop()
    const mine = session
    item.value = speech
    status.value = 'loading'
    segment.value = 0
    choice.value = null
    if (!await loadCapabilities()) {
      if (mine === session) fail(capabilitiesError.value ?? FAILED)
      return
    }
    if (mine !== session) return
    const playbackId = randomId()
    let index = 0
    let pending: Pending | null = request(speech, playbackId, 0, speech.kind === 'translation'
      ? { offset: 0 }
      : { position: null }, mine)
    try {
      while (pending) {
        if (mine !== session) return // stopped, or another playback started
        if ((status.value as PlayerStatus) === 'playing') status.value = 'loading' // between segments: the next is on its way
        let answer: SpeechSegmentResponse = await pending.promise
        if (mine !== session) return
        // Settings changed while this segment was on its way: ask for it again with the new ones.
        if (pending.key !== settingsKey(speech)) {
          pending = request(speech, playbackId, index, pending.cursor, mine)
          answer = await pending.promise
          if (mine !== session) return
        }
        const next: Cursor | null = answer.nextPosition
          ? { position: answer.nextPosition }
          : answer.nextOffset != null ? { offset: answer.nextOffset } : null
        segment.value = index + 1
        mark(speech, answer)
        pending = next ? request(speech, playbackId, index + 1, next, mine) : null
        if (answer.audio) await playSegment(answer, mine)
        index++
      }
      if (mine !== session) return
      releaseAudio()
      status.value = 'ended'
      spokenRange.value = null
      textProgress.value = speech.kind === 'translation' ? 1 : null
    } catch (err) {
      if (mine !== session || isAbortError(err)) return
      fail(err instanceof Error && !('response' in err) ? err.message : await aiErrorMessage(err, FAILED))
    }
  }

  function fail (message: string) {
    for (const controller of controllers) controller.abort()
    controllers.clear()
    releaseAudio()
    status.value = 'error'
    error.value = message
    spokenRange.value = null
  }

  function mark (speech: SpeechItem, answer: SpeechSegmentResponse) {
    if (speech.kind === 'original' && answer.documentRange) {
      const r = answer.documentRange
      spokenRange.value = {
        documentId: speech.documentId,
        collectionId: speech.collectionId,
        chunkId: r.chunkId,
        start: r.start,
        end: r.end,
        order: r.order ?? null,
        endOrder: r.endOrder ?? null
      }
    }
    if (speech.kind === 'translation' && answer.textRange) {
      textProgress.value = speech.text.length ? answer.textRange.end / speech.text.length : 1
    }
  }

  /** Whether `entryId`'s original or translation is the item playing (or paused, or loading). */
  function playingEntry (entryId: number, kind: SpeechItem['kind']): boolean {
    return active.value && item.value?.kind === kind && item.value.entryId === entryId
  }

  function setModel (model: string) {
    preferences.value = { ...preferences.value, model }
    save()
  }

  function setVoice (model: string, language: string, voice: string) {
    preferences.value = { ...preferences.value, voices: { ...preferences.value.voices, [voiceKey(model, language)]: voice } }
    save()
  }

  function setOriginalLanguage (language: string | null) {
    preferences.value = { ...preferences.value, originalLanguage: language }
    save()
  }

  /** The browser's speed: applies at once, without new audio. */
  function setRate (rate: number) {
    preferences.value = { ...preferences.value, rate }
    if (audio) audio.playbackRate = rate
    save()
  }

  // Another account (or signing out): nothing of the playback stays, and its preferences apply.
  watch(principal, () => {
    stop()
    item.value = null
    preferences.value = loadPreferences(principal())
  })

  return {
    capabilities,
    capabilitiesError,
    preferences,
    item,
    status,
    error,
    segment,
    spokenRange,
    textProgress,
    choice,
    active,
    languages,
    loadCapabilities,
    languageOf,
    originalLanguage,
    choose,
    play,
    pause,
    resume,
    stop,
    playingEntry,
    setModel,
    setVoice,
    setOriginalLanguage,
    setRate
  }
})
