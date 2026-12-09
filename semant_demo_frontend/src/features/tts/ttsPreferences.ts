/**
 * Read aloud preferences (#350), kept in this browser only and per principal (an account, or
 * the anonymous reader), so switching accounts does not mix them: the speech model (a hosted one,
 * or `BROWSER_MODEL`, the browser's own voices), the voice chosen for each model and language, the
 * language source text is pronounced in (automatic: the document's language; it is never
 * translated) and the playback speed. The server's catalog stays authoritative: a
 * saved model or voice it no longer offers falls back, visibly, to a valid one.
 */

/** The model id of the browser's own speech synthesis (no provider, no AI allowance). */
export const BROWSER_MODEL = 'browser'

export interface TtsPreferences {
  /** The chosen model (a hosted model's id or `BROWSER_MODEL`); null: the server's default. */
  model: string | null
  /** The voice chosen per `model|language`. */
  voices: Record<string, string>
  /** The language source text is pronounced in; null: the document's language. */
  originalLanguage: string | null
  /** The browser's playback speed (never a new synthesis). */
  rate: number
}

export const RATES = [0.75, 1, 1.25, 1.5, 1.75, 2]

export const DEFAULT_PREFERENCES: TtsPreferences = { model: null, voices: {}, originalLanguage: null, rate: 1 }

const KEY_PREFIX = 'semant.tts.preferences.'

/** The storage key of a principal's preferences (`guest` for an anonymous reader). */
export const preferencesKey = (principal: string | null | undefined) => KEY_PREFIX + (principal || 'guest')

export const voiceKey = (model: string, language: string) => `${model}|${language}`

/** The saved preferences, each value checked for its type; defaults for anything missing or invalid. */
export function loadPreferences (principal: string | null | undefined): TtsPreferences {
  try {
    const raw = JSON.parse(globalThis.localStorage?.getItem(preferencesKey(principal)) ?? 'null') as unknown
    if (!raw || typeof raw !== 'object') return { ...DEFAULT_PREFERENCES, voices: {} }
    const saved = raw as Partial<Record<keyof TtsPreferences, unknown>>
    const voices: Record<string, string> = {}
    if (saved.voices && typeof saved.voices === 'object') {
      for (const [key, voice] of Object.entries(saved.voices as Record<string, unknown>)) {
        if (typeof voice === 'string') voices[key] = voice
      }
    }
    return {
      model: typeof saved.model === 'string' ? saved.model : null,
      voices,
      originalLanguage: typeof saved.originalLanguage === 'string' ? saved.originalLanguage : null,
      rate: typeof saved.rate === 'number' && RATES.includes(saved.rate) ? saved.rate : 1
    }
  } catch {
    return { ...DEFAULT_PREFERENCES, voices: {} }
  }
}

export function savePreferences (principal: string | null | undefined, preferences: TtsPreferences): void {
  try {
    globalThis.localStorage?.setItem(preferencesKey(principal), JSON.stringify(preferences))
  } catch {
    // Not remembered where storage is unavailable; the choice still holds in this tab.
  }
}

/** ISO 639-2 codes of document metadata and translation targets, as the ISO 639-1 codes speech uses. */
const TWO_LETTER: Record<string, string> = {
  ces: 'cs', cze: 'cs', slk: 'sk', slo: 'sk', eng: 'en', deu: 'de', ger: 'de', pol: 'pl', fra: 'fr', fre: 'fr'
}

/** A language code (`cs`, `ces`, `cs-CZ`) as the ISO 639-1 code speech uses, or null. */
export function speechLanguage (code: string | null | undefined): string | null {
  if (!code) return null
  const primary = code.toLowerCase().split(/[-_]/)[0] ?? ''
  if (/^[a-z]{2}$/.test(primary)) return primary
  return TWO_LETTER[primary] ?? null
}

const NAMES: Record<string, string> = {
  cs: 'Czech', sk: 'Slovak', en: 'English', de: 'German', pl: 'Polish', fr: 'French'
}

/** The languages read aloud when the server's catalog cannot be read (the browser's voices still speak). */
export const SPEECH_LANGUAGES = Object.keys(NAMES)

/** The English name of a speech language, or its code. */
export const speechLanguageName = (code: string) => NAMES[code] ?? code

/** The first speech language among the browser's preferences, else Czech. */
export function browserSpeechLanguage (supported: string[]): string {
  const nav = globalThis.navigator
  const preferred = nav?.languages?.length ? nav.languages : [nav?.language ?? '']
  for (const tag of preferred) {
    const code = speechLanguage(tag)
    if (code && supported.includes(code)) return code
  }
  return supported.includes('cs') ? 'cs' : (supported[0] ?? 'cs')
}
