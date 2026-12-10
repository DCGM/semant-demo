import { defineStore } from 'pinia'
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import type {
  DocumentPosition, DocumentRange, SpeechCapabilities, SpeechSegmentResponse, SpeechTextResponse, TextRange
} from 'src/generated/api'
import { useUserStore } from 'src/features/auth/userStore'
import { useQuotaStore } from 'src/features/quota/quotaStore'
import { aiErrorMessage, isAbortError, reportAiOperation, useApi } from 'src/shared/api'
import {
  BROWSER_MODEL, SPEECH_LANGUAGES, browserSpeechLanguage, loadPreferences, savePreferences, speechLanguage, speechLanguageName, voiceKey,
  type TtsPreferences
} from './ttsPreferences'

export { BROWSER_MODEL }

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
  /** The length of the text as the page shows it, when known (a selection): no length request then. */
  characters?: number | null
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

export type PlayerStatus = 'idle' | 'confirm' | 'loading' | 'playing' | 'paused' | 'ended' | 'error'

/** A speech model to choose: one the server synthesizes with (AI allowance), or the browser's own. */
export interface SpeechModelOption {
  id: string
  label: string
  hosted: boolean
  /** Languages it can speak here, each with its voices (the first is the default). */
  languages: Record<string, { id: string, label: string }[]>
  /** A typical cost of one character; 0 for the browser. */
  usdPerCharacter: number
}

/** The model, voice and language a segment is spoken with. */
export interface SpeechChoice {
  model: SpeechModelOption
  voice: string
  language: string
}

/** The estimate shown before a long playback, to be confirmed. */
export interface PlaybackEstimate {
  characters: number
  /** False: the text is longer than counted. */
  complete: boolean
  /** Estimated share of today's AI allowance, in percent; null when the allowance is unknown. */
  percent: number | null
  /** Share of today's allowance left, in percent; null when unknown. */
  leftPercent: number | null
  modelLabel: string
}

const FAILED = 'The text could not be read aloud.'
/** "Read from here" without a passage in view: it never reads the whole document instead. */
const NO_READING_POSITION = 'No passage to read from is in view. Scroll to the text to read from, or choose Read the whole document.'
/** The next hosted segment is asked for when the one playing has this many seconds left. */
export const PREFETCH_LEAD_SECONDS = 6
/** A playback whose estimate reaches this share of today's allowance (percent) asks first. */
export const CONFIRM_PERCENT = 3
/** A completed playback is kept for "Read again" when it is at most this long … */
export const REPLAY_MAX_CHARACTERS = 4000
/** … and for this long; another account, a new playback or leaving the page forgets it. */
export const REPLAY_TTL_MS = 30 * 60 * 1000

/** Makes the audio element of the player; replaced in unit tests (jsdom plays no audio). */
export const audioFactory = { create: (): HTMLAudioElement => new Audio() }

/** The browser's speech synthesis; replaced in unit tests (jsdom has none). */
export const browserSpeech = {
  synth: (): SpeechSynthesis | null => globalThis.speechSynthesis ?? null,
  utterance: (text: string): SpeechSynthesisUtterance => new SpeechSynthesisUtterance(text)
}

const randomId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`).replace(/[^A-Za-z0-9_-]/g, '')

/** Decodes a base64 segment into a blob the audio element plays. */
function audioBlob (base64: string, mediaType: string): Blob {
  const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0))
  return new Blob([bytes], { type: mediaType })
}

type Cursor = { position: DocumentPosition | null } | { offset: number }

/** One segment as the player has it: hosted audio or the text the browser speaks, and where it lies. */
interface Part {
  audio: Blob | null
  text: string | null
  documentRange: DocumentRange | null
  textRange: TextRange | null
  next: Cursor | null
  characters: number
}

/** A completed hosted playback kept for "Read again" (memory only, never stored). */
interface Replay { key: string, parts: Part[], at: number }

const itemKey = (speech: SpeechItem) => speech.kind === 'translation'
  ? `t|${speech.language}|${speech.text}`
  : `o|${speech.documentId}|${speech.collectionId ?? ''}|${speech.chunkId ?? ''}|${speech.start}|${speech.end ?? ''}`

/**
 * Read aloud (#350): the one player of the app. It plays original text (a document range, read
 * by the server in the caller's access) or a translation's text, one segment at a time, either
 * synthesized by a hosted model (each segment one AI operation against the daily allowance) or
 * spoken by the browser's own voices (no AI operation: the server only gives the text).
 *
 * Spending is kept to what is heard: the next hosted segment is asked for only when the one
 * playing nears its end, a long playback states its estimated allowance use and waits for a
 * confirmation, and a completed short playback is kept in memory so "Read again" plays it without
 * new requests. Stopping, a new playback or another account abandons the requests and the audio.
 * Settings changed while playing apply from the next segment (one already requested with the old
 * settings is requested again); the speed is the browser's and never asks for new audio.
 *
 * The spoken document range (`spokenRange`) is for the reader to mark; a translation has no
 * place in the document, so it has none.
 */
export const useTtsStore = defineStore('tts', () => {
  const capabilities = shallowRef<SpeechCapabilities | null>(null)
  const capabilitiesError = ref<string | null>(null)
  const principal = () => useUserStore().getUserId ?? null
  const preferences = ref<TtsPreferences>(loadPreferences(principal()))
  const browserVoices = shallowRef<SpeechSynthesisVoice[]>([])

  const item = shallowRef<SpeechItem | null>(null)
  const status = ref<PlayerStatus>('idle')
  const error = ref<string | null>(null)
  /** Segments started in this playback. */
  const segment = ref(0)
  const spokenRange = shallowRef<SpokenRange | null>(null)
  /** Progress of a translation (share of its text spoken); null for an original. */
  const textProgress = ref<number | null>(null)
  const choice = shallowRef<SpeechChoice | null>(null)
  /** The estimate waiting for a confirmation (`status` 'confirm'). */
  const estimate = shallowRef<PlaybackEstimate | null>(null)
  /** Whether the playing item comes from the replay memory (no request, no allowance). */
  const replaying = ref(false)

  let session = 0
  let audio: HTMLAudioElement | null = null
  let objectUrl: string | null = null
  let utterance: SpeechSynthesisUtterance | null = null
  let replay: Replay | null = null
  /** Whether the last item was started as a long playback (its "Read again" asks first too). */
  let itemLong = false
  /** Settles the wait for the part playing (its end) when the playback is abandoned. */
  let settleWait: (() => void) | null = null
  const controllers = new Set<AbortController>()

  const active = computed(() => status.value === 'loading' || status.value === 'playing' || status.value === 'paused')

  // ── Models and voices ──

  // The browser's voices load late (Chrome) and change when the system's do: read once, then on
  // every change, with one listener for the store's life.
  let voicesSynth: SpeechSynthesis | null = null
  const readBrowserVoices = () => { if (voicesSynth) browserVoices.value = voicesSynth.getVoices() }
  function loadBrowserVoices () {
    if (voicesSynth) return
    voicesSynth = browserSpeech.synth()
    if (!voicesSynth) return
    readBrowserVoices()
    voicesSynth.addEventListener?.('voiceschanged', readBrowserVoices)
  }
  onScopeDispose(() => {
    voicesSynth?.removeEventListener?.('voiceschanged', readBrowserVoices)
    voicesSynth = null
  })

  async function loadCapabilities (): Promise<SpeechCapabilities | null> {
    loadBrowserVoices()
    if (capabilities.value) return capabilities.value
    try {
      capabilities.value = await useApi().default.ttsCapabilitiesApiTtsCapabilitiesGet()
      capabilitiesError.value = null
    } catch (err) {
      capabilitiesError.value = await aiErrorMessage(err, 'Read aloud is not available right now.')
    }
    return capabilities.value
  }

  /** Every language some hosted model speaks, in catalog order: the languages read aloud. */
  const languages = computed(() => {
    if (!capabilities.value?.models.length) return SPEECH_LANGUAGES
    const codes: string[] = []
    for (const model of capabilities.value?.models ?? []) {
      for (const { code } of model.languages) if (!codes.includes(code)) codes.push(code)
    }
    return codes
  })

  const browserModel = computed<SpeechModelOption | null>(() => {
    if (!browserSpeech.synth()) return null
    const byLanguage: SpeechModelOption['languages'] = {}
    for (const code of languages.value) {
      const voices = browserVoices.value.filter(v => speechLanguage(v.lang) === code)
      if (voices.length) byLanguage[code] = voices.map(v => ({ id: v.voiceURI, label: `${v.name}${v.localService ? '' : ' (online)'}` }))
    }
    return { id: BROWSER_MODEL, label: 'Browser voice (this device)', hosted: false, languages: byLanguage, usdPerCharacter: 0 }
  })

  /** The models to choose from: the hosted ones the server offers (when it can synthesize), and the browser's. */
  const models = computed<SpeechModelOption[]>(() => {
    const caps = capabilities.value
    const hosted = caps?.available
      ? caps.models.map(m => ({
        id: m.id,
        label: m.label,
        hosted: true,
        languages: Object.fromEntries(m.languages.map(l => [l.code, l.voices])),
        usdPerCharacter: m.estimatedUsdPerCharacter
      }))
      : []
    return browserModel.value ? [...hosted, browserModel.value] : hosted
  })

  /** The chosen model: the saved one if still offered, else the server's default, else the browser's. */
  const model = computed<SpeechModelOption | null>(() => {
    const all = models.value
    return all.find(m => m.id === preferences.value.model) ??
      all.find(m => m.id === capabilities.value?.defaultModel) ??
      all[0] ?? null
  })

  function save () {
    savePreferences(principal(), preferences.value)
  }

  /** The spoken language of an item: a translation's target; for an original the chosen language,
   * else the document's, else the browser's. */
  function languageOf (speech: SpeechItem): string {
    if (speech.kind === 'translation') return speechLanguage(speech.language) ?? speech.language
    return originalLanguage(speech.languageHint)
  }

  /** The language an original with the language metadata `hint` is pronounced in. */
  function originalLanguage (hint: string | null | undefined): string {
    const chosen = preferences.value.originalLanguage
    if (chosen && languages.value.includes(chosen)) return chosen
    const hinted = speechLanguage(hint)
    if (hinted && languages.value.includes(hinted)) return hinted
    return browserSpeechLanguage(languages.value)
  }

  /**
   * The chosen model and its voice for `language` (the saved voice, else the first). No other
   * model is ever taken instead: null when the chosen one has no voice for the language
   * (`unavailableReason` says why).
   */
  function choose (language: string): SpeechChoice | null {
    const chosen = model.value
    const voices = chosen?.languages[language]
    if (!chosen || !voices?.length) return null
    const saved = preferences.value.voices[voiceKey(chosen.id, language)]
    return { model: chosen, voice: voices.find(v => v.id === saved)?.id ?? voices[0]!.id, language }
  }

  function unavailableReason (language: string): string {
    const chosen = model.value
    if (!chosen) return 'No speech model is available.'
    if (!chosen.hosted) {
      return `This browser has no ${speechLanguageName(language)} voice. Choose a hosted model, or install a ${speechLanguageName(language)} voice in your system.`
    }
    return `${chosen.label} has no ${speechLanguageName(language)} voice. Choose another model.`
  }

  // ── Playback ──

  /** Stops the audio or speech playing; a wait for its end is settled (the loop then sees why). */
  function releaseAudio () {
    const settle = settleWait
    settleWait = null
    if (audio) {
      audio.pause()
      audio.onended = audio.onerror = audio.ontimeupdate = null
    }
    if (objectUrl) URL.revokeObjectURL(objectUrl)
    objectUrl = null
    if (utterance) {
      utterance.onend = utterance.onerror = null
      utterance = null
      browserSpeech.synth()?.cancel()
    }
    settle?.()
  }

  /** Waits for the part playing: settled by `ended`, by `failed`, or (resolved) by `releaseAudio`. */
  function waitForPart (listen: (ended: () => void, failed: (err: Error) => void) => void): Promise<void> {
    return new Promise((resolve, reject) => {
      let open = true
      const settle = (finish: () => void) => {
        if (!open) return
        open = false
        if (settleWait === cancel) settleWait = null
        finish()
      }
      const cancel = () => settle(resolve)
      settleWait = cancel
      listen(() => settle(resolve), err => settle(() => reject(err)))
    })
  }

  function abandonRequests () {
    for (const controller of controllers) controller.abort()
    controllers.clear()
  }

  /** Abandons the playback: its requests, its audio and its marks. */
  function stop () {
    session++
    abandonRequests()
    releaseAudio()
    status.value = 'idle'
    error.value = null
    estimate.value = null
    spokenRange.value = null
    textProgress.value = null
  }

  function pause () {
    if (status.value !== 'playing') return
    if (utterance) browserSpeech.synth()?.pause()
    else audio?.pause()
    status.value = 'paused'
  }

  function resume () {
    if (status.value !== 'paused') return
    status.value = 'playing'
    if (utterance) browserSpeech.synth()?.resume()
    else void audio?.play().catch(() => { /* reported by the element's error event */ })
  }

  /**
   * Plays one part; resolves when it has ended, rejects when it cannot be played. `nearEnd` is
   * called once when the audio has `PREFETCH_LEAD_SECONDS` left (at once for the browser's speech).
   */
  function playPart (part: Part, chosen: SpeechChoice, mine: number, nearEnd: () => void): Promise<void> {
    releaseAudio()
    if (mine !== session) return Promise.resolve()
    if (status.value !== 'paused') status.value = 'playing'
    if (part.text !== null) return speak(part.text, chosen, mine, nearEnd)
    audio ??= audioFactory.create()
    const element = audio
    objectUrl = URL.createObjectURL(part.audio!)
    element.src = objectUrl
    element.playbackRate = preferences.value.rate
    let asked = false
    const ask = () => { if (!asked) { asked = true; nearEnd() } }
    return waitForPart((ended, failed) => {
      element.ontimeupdate = () => {
        const left = (element.duration - element.currentTime) / (element.playbackRate || 1)
        if (Number.isFinite(left) && left <= PREFETCH_LEAD_SECONDS) ask()
      }
      element.onended = () => { ask(); ended() }
      element.onerror = () => failed(new Error('The audio could not be played.'))
      if (status.value === 'playing') element.play().catch(failed)
    })
  }

  /** Speaks `text` with the browser's voice; its next text costs nothing, so it is asked for at once. */
  function speak (text: string, chosen: SpeechChoice, mine: number, nearEnd: () => void): Promise<void> {
    const synth = browserSpeech.synth()
    if (!synth) return Promise.reject(new Error('This browser cannot read aloud.'))
    const voice = browserVoices.value.find(v => v.voiceURI === chosen.voice) ?? null
    const spoken = browserSpeech.utterance(text)
    spoken.voice = voice
    spoken.lang = voice?.lang ?? chosen.language
    spoken.rate = preferences.value.rate
    utterance = spoken
    nearEnd()
    return waitForPart((ended, failed) => {
      spoken.onend = () => ended()
      spoken.onerror = (event) => {
        if (mine !== session || event.error === 'interrupted' || event.error === 'canceled') ended()
        else failed(new Error('This browser could not read the text aloud.'))
      }
      synth.speak(spoken)
      if (status.value === 'paused') synth.pause()
    })
  }

  /** A part on its way: the settings it was asked with, where it starts, the part. */
  interface Pending { key: string, cursor: Cursor, promise: Promise<Part> }

  const settingsKey = (chosen: SpeechChoice) => `${chosen.model.id}|${chosen.voice}|${chosen.language}`

  function sourceOf (speech: SpeechItem, cursor: Cursor) {
    return speech.kind === 'translation'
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
  }

  const nextCursor = (answer: { nextPosition?: DocumentPosition | null, nextOffset?: number | null }): Cursor | null =>
    answer.nextPosition ? { position: answer.nextPosition } : answer.nextOffset != null ? { offset: answer.nextOffset } : null

  /** Requests one part of `speech` from `cursor` with `chosen`: hosted audio, or the browser's text. */
  function request (speech: SpeechItem, chosen: SpeechChoice, playbackId: string, index: number, cursor: Cursor): Pending {
    const controller = new AbortController()
    controllers.add(controller)
    const source = sourceOf(speech, cursor)
    let promise: Promise<Part>
    if (!chosen.model.hosted) {
      promise = useApi().default.ttsTextApiTtsTextPost({ speechTextRequest: { source, segmentIndex: index } },
        { signal: controller.signal }).then((answer: SpeechTextResponse) => ({
        audio: null,
        text: answer.text,
        documentRange: answer.documentRange ?? null,
        textRange: answer.textRange ?? null,
        next: answer.text ? nextCursor(answer) : null,
        characters: answer.text.length
      }))
    } else {
      promise = useApi().default.ttsSegmentApiTtsSegmentPost({
        speechSegmentRequest: {
          source,
          model: chosen.model.id,
          language: chosen.language,
          voice: chosen.voice,
          sourceLanguage: speech.kind === 'original' ? speech.languageHint ?? null : null,
          playbackId,
          segmentIndex: index,
          playbackRate: preferences.value.rate
        }
      }, { signal: controller.signal }).then((answer: SpeechSegmentResponse) => ({
        audio: answer.audio ? audioBlob(answer.audio, answer.mediaType ?? 'audio/mpeg') : null,
        text: null,
        documentRange: answer.documentRange ?? null,
        textRange: answer.textRange ?? null,
        next: nextCursor(answer),
        characters: answer.characters
      })).finally(() => reportAiOperation())
    }
    promise = promise.finally(() => controllers.delete(controller))
    // A part abandoned (stopped, replaced) is never awaited: its rejection is expected.
    promise.catch(() => undefined)
    return { key: settingsKey(chosen), cursor, promise }
  }

  /** The replay of `speech` kept from its last completed playback with the current settings, if any. */
  function replayOf (speech: SpeechItem, chosen: SpeechChoice): Part[] | null {
    if (!replay || Date.now() - replay.at > REPLAY_TTL_MS) {
      replay = null
      return null
    }
    return replay.key === `${itemKey(speech)}#${settingsKey(chosen)}` ? replay.parts : null
  }

  /** Whether `speech` would be played from memory (no request, no allowance). */
  function canReplay (speech: SpeechItem): boolean {
    const chosen = choose(languageOf(speech))
    return !!chosen && !!replayOf(speech, chosen)
  }

  /**
   * Starts reading `speech`, replacing any playback: the one way a playback begins. A hosted
   * reading estimated at `CONFIRM_PERCENT` of today's allowance or more, or any `long` one (from
   * here, the whole document), first shows its estimate and waits for `confirm()`; one kept in
   * memory, or spoken by the browser, starts at once.
   */
  async function start (speech: SpeechItem, { long = false } = {}): Promise<void> {
    stop()
    const mine = session
    item.value = speech
    itemLong = long
    choice.value = null
    segment.value = 0
    status.value = 'loading'
    if (!await loadCapabilities() && !browserModel.value) {
      if (mine === session) fail(capabilitiesError.value ?? FAILED)
      return
    }
    if (mine !== session) return
    const chosen = choose(languageOf(speech))
    if (!chosen) return fail(unavailableReason(languageOf(speech)))
    if (!chosen.model.hosted || replayOf(speech, chosen)) return run(speech, mine)
    let measured: { characters: number, complete: boolean }
    try {
      measured = await measure(speech)
    } catch (err) {
      if (mine !== session || isAbortError(err)) return
      return fail(await aiErrorMessage(err, FAILED))
    }
    if (mine !== session) return
    const found = estimateOf(measured, chosen.model)
    if (!long && (found.percent === null || found.percent < CONFIRM_PERCENT)) return run(speech, mine)
    estimate.value = found
    status.value = 'confirm'
  }

  /** The speakable length of `speech`: known for a translation and a selection, else asked for. */
  async function measure (speech: SpeechItem): Promise<{ characters: number, complete: boolean }> {
    if (speech.kind === 'translation') return { characters: speech.text.trim().length, complete: true }
    if (speech.characters != null) return { characters: speech.characters, complete: true }
    const controller = new AbortController()
    controllers.add(controller)
    try {
      return await useApi().default.ttsLengthApiTtsLengthPost({
        speechLengthRequest: { source: sourceOf(speech, { position: null }) }
      }, { signal: controller.signal })
    } finally {
      controllers.delete(controller)
    }
  }

  function estimateOf ({ characters, complete }: { characters: number, complete: boolean }, chosen: SpeechModelOption): PlaybackEstimate {
    const quota = useQuotaStore().status
    const usd = characters * chosen.usdPerCharacter
    const limit = quota?.limitUsd ?? 0
    return {
      characters,
      complete,
      percent: limit > 0 ? usd / limit * 100 : null,
      leftPercent: quota && limit > 0 ? Math.max(0, quota.remainingUsd / limit * 100) : null,
      modelLabel: chosen.label
    }
  }

  /** Starts the playback whose estimate is shown (with the settings chosen by now). */
  function confirm () {
    if (status.value !== 'confirm' || !item.value) return
    estimate.value = null
    status.value = 'loading'
    void run(item.value, session)
  }

  /** Reads the last item again: from memory when it was kept, else anew (with the estimate if long). */
  function replayItem () {
    const speech = item.value
    if (speech) void start(speech, { long: itemLong })
  }

  /** Reads `speech` from its beginning in the playback `mine`, segment by segment, until it ends or is abandoned. */
  async function run (speech: SpeechItem, mine: number): Promise<void> {
    const language = languageOf(speech)
    let chosen = choose(language)
    if (!chosen) return fail(unavailableReason(language))
    choice.value = chosen

    const kept = replayOf(speech, chosen)
    replaying.value = !!kept
    const playbackId = randomId()
    // The parts of a hosted playback, kept for "Read again" while it stays short.
    let recorded: Part[] | null = chosen.model.hosted && !kept ? [] : null
    let recordedCharacters = 0
    let index = 0
    let pending: Pending | null = kept ? null : request(speech, chosen, playbackId, 0, sourceStart(speech))
    try {
      while (true) {
        if (mine !== session) return // stopped, or another playback started
        let part: Part
        if (kept) {
          if (index >= kept.length) break
          part = kept[index]!
        } else {
          if (!pending) break
          if ((status.value as PlayerStatus) === 'playing') status.value = 'loading' // between segments
          part = await pending.promise
          if (mine !== session) return
          // Settings changed while this part was on its way: ask for it again with the new ones.
          const now = choose(language)
          if (!now) return fail(unavailableReason(language))
          if (pending.key !== settingsKey(now)) {
            chosen = now
            choice.value = now
            recorded = null // a playback of mixed settings is not kept
            pending = request(speech, chosen, playbackId, index, pending.cursor)
            part = await pending.promise
            if (mine !== session) return
          }
          pending = null
        }
        if (recorded) {
          recordedCharacters += part.characters
          if (recordedCharacters <= REPLAY_MAX_CHARACTERS) recorded.push(part)
          else recorded = null
        }
        segment.value = index + 1
        mark(speech, part)
        const next = part.next
        const following = index + 1
        const current = chosen
        const askNext = () => {
          if (!kept && next && !pending && mine === session) pending = request(speech, current, playbackId, following, next)
        }
        if (part.audio || part.text) await playPart(part, chosen, mine, askNext)
        askNext()
        index++
      }
      if (mine !== session) return
      releaseAudio()
      status.value = 'ended'
      spokenRange.value = null
      textProgress.value = speech.kind === 'translation' ? 1 : null
      if (recorded?.length) replay = { key: `${itemKey(speech)}#${settingsKey(chosen)}`, parts: recorded, at: Date.now() }
    } catch (err) {
      if (mine !== session || isAbortError(err)) return
      fail(err instanceof Error && !('response' in err) ? err.message : await aiErrorMessage(err, FAILED))
    }
  }

  const sourceStart = (speech: SpeechItem): Cursor => speech.kind === 'translation' ? { offset: 0 } : { position: null }

  function fail (message: string) {
    abandonRequests()
    releaseAudio()
    status.value = 'error'
    error.value = message
    estimate.value = null
    spokenRange.value = null
  }

  function mark (speech: SpeechItem, part: Part) {
    if (speech.kind === 'original' && part.documentRange) {
      const r = part.documentRange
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
    if (speech.kind === 'translation' && part.textRange) {
      textProgress.value = speech.text.length ? part.textRange.end / speech.text.length : 1
    }
  }

  /** Whether `entryId`'s original or translation is the item playing (or paused, loading, awaiting confirmation). */
  function playingEntry (entryId: number, kind: SpeechItem['kind']): boolean {
    return (active.value || status.value === 'confirm') && item.value?.kind === kind && item.value.entryId === entryId
  }

  /**
   * Reads a document from the reader's position (`here`: the passage `position`) or whole, after
   * its estimate. Without a position "here" reads nothing and says so: never the whole document instead.
   */
  function readDocument (
    document: Pick<OriginalSpeech, 'documentId' | 'collectionId' | 'languageHint'>, scope: 'here' | 'document', position: string | null
  ): Promise<void> {
    if (scope === 'here' && !position) {
      leave()
      status.value = 'error'
      error.value = NO_READING_POSITION
      return Promise.resolve()
    }
    return start({
      kind: 'original',
      ...document,
      chunkId: scope === 'here' ? position : null,
      start: 0,
      end: null,
      scope: scope === 'here' ? 'From here' : 'Document'
    }, { long: true })
  }

  /** Stops and forgets the item and its kept replay: its document, collection or account is left. */
  function leave () {
    stop()
    item.value = null
    itemLong = false
    replay = null
  }

  /** Forgets the kept replay (e.g. the page's document or access changed). */
  function forgetReplay () {
    replay = null
  }

  function setModel (id: string) {
    preferences.value = { ...preferences.value, model: id }
    save()
  }

  function setVoice (modelId: string, language: string, voice: string) {
    preferences.value = { ...preferences.value, voices: { ...preferences.value.voices, [voiceKey(modelId, language)]: voice } }
    save()
  }

  function setOriginalLanguage (language: string | null) {
    preferences.value = { ...preferences.value, originalLanguage: language }
    save()
  }

  /** The speed: applies at once to hosted audio, from the next part to the browser's speech. */
  function setRate (rate: number) {
    preferences.value = { ...preferences.value, rate }
    if (audio) audio.playbackRate = rate
    save()
  }

  // Another account (or signing out): nothing of the playback stays, and its preferences apply.
  watch(principal, () => {
    leave()
    preferences.value = loadPreferences(principal())
  })

  return {
    capabilities,
    capabilitiesError,
    preferences,
    browserVoices,
    models,
    model,
    item,
    status,
    error,
    segment,
    spokenRange,
    textProgress,
    choice,
    estimate,
    replaying,
    active,
    languages,
    loadCapabilities,
    languageOf,
    originalLanguage,
    choose,
    unavailableReason,
    canReplay,
    start,
    confirm,
    replayItem,
    readDocument,
    leave,
    pause,
    resume,
    stop,
    playingEntry,
    forgetReplay,
    setModel,
    setVoice,
    setOriginalLanguage,
    setRate
  }
})
