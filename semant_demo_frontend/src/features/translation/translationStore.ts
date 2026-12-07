import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import {
  TranslationRequestTargetLanguageEnum, type TranslationResponse
} from 'src/generated/api'
import { useUserStore } from 'src/features/auth/userStore'
import { aiErrorMessage, isAbortError, reportAiOperation, useApi } from 'src/shared/api'

export type TargetLanguage = TranslationRequestTargetLanguageEnum

/** The languages a text can be translated into (`TargetLanguage` of the backend); Czech is the fallback default. */
export const TARGET_LANGUAGES: { value: TargetLanguage, label: string }[] = [
  { value: TranslationRequestTargetLanguageEnum.ces, label: 'Czech' },
  { value: TranslationRequestTargetLanguageEnum.slk, label: 'Slovak' },
  { value: TranslationRequestTargetLanguageEnum.eng, label: 'English' },
  { value: TranslationRequestTargetLanguageEnum.deu, label: 'German' },
  { value: TranslationRequestTargetLanguageEnum.pol, label: 'Polish' },
  { value: TranslationRequestTargetLanguageEnum.fra, label: 'French' }
]

/** A browser language's primary subtag (`navigator.languages`, e.g. `cs` of `cs-CZ`) as a target. */
const BROWSER_LANGUAGES: Record<string, TargetLanguage> = {
  cs: TranslationRequestTargetLanguageEnum.ces,
  sk: TranslationRequestTargetLanguageEnum.slk,
  en: TranslationRequestTargetLanguageEnum.eng,
  de: TranslationRequestTargetLanguageEnum.deu,
  pl: TranslationRequestTargetLanguageEnum.pol,
  fr: TranslationRequestTargetLanguageEnum.fra
}

/** Where this browser keeps the target language last chosen (for anonymous readers too). */
export const TARGET_STORAGE_KEY = 'semant.translation.target'

const isTarget = (value: unknown): value is TargetLanguage =>
  TARGET_LANGUAGES.some(l => l.value === value)

/**
 * The target language a reader starts with: the one last chosen in this browser, else the first
 * supported language of the browser's preferences, else Czech.
 */
export function initialTarget (): TargetLanguage {
  try {
    const stored = globalThis.localStorage?.getItem(TARGET_STORAGE_KEY)
    if (isTarget(stored)) return stored
  } catch {
    // Storage may be unavailable (privacy settings); the browser's languages decide.
  }
  const nav = globalThis.navigator
  const preferred = nav?.languages?.length ? nav.languages : [nav?.language ?? '']
  for (const tag of preferred) {
    const code = BROWSER_LANGUAGES[tag.toLowerCase().split('-')[0] ?? '']
    if (code) return code
  }
  return TranslationRequestTargetLanguageEnum.ces
}

/** The name of a language code (a target, or a document's `language` metadata), or the code itself. */
export function languageName (code: string | null | undefined): string | null {
  if (!code) return null
  return TARGET_LANGUAGES.find(l => l.value === code)?.label ?? code
}

/**
 * The text to translate (#349) and where the page shows it. `text`, as the user sees it, is all the
 * request carries (with `languageHint`, e.g. the document's catalogue language, a hint only): the
 * translation API reads no document. The rest stays with the entry, to label the source and show it
 * again (`citeInReader`): the document (read through `collectionId`, or the public document when
 * null), the chunk the text starts in and UTF-16 offsets from that chunk's start (`end` may run
 * into later chunks), and the orders of the chunks it starts and ends in, as the page knew them.
 */
export interface TranslationSource {
  documentId: string
  collectionId: string | null
  chunkId: string
  start: number
  end: number
  order: number | null
  endOrder: number | null
  text: string
  languageHint?: string | null
}

/** Whether two sources name the same range (whatever their preview text). */
export function sameSource (a: TranslationSource | null, b: TranslationSource | null): boolean {
  if (!a || !b) return a === b
  return a.documentId === b.documentId && a.collectionId === b.collectionId && a.chunkId === b.chunkId &&
    a.start === b.start && a.end === b.end
}

/** "Passage 3" or "Passages 3–4" (1-based chunk orders), or null when the page did not know them. */
export function passageLabel (source: TranslationSource): string | null {
  if (source.order == null) return null
  const first = source.order + 1
  const last = (source.endOrder ?? source.order) + 1
  return last > first ? `Passages ${first}–${last}` : `Passage ${first}`
}

/** The longest text one request translates, in UTF-16 code units (`MAX_TRANSLATION_CHARS` of the backend). */
export const MAX_TRANSLATION_CHARS = 4000

/** The most translations kept in a session; the oldest go first. */
export const MAX_ENTRIES = 30

const FAILED = 'The text could not be translated.'

/** A document's `language` as the API's hint (an ISO 639 code), or none. */
const hint = (language: string | null | undefined) =>
  language && /^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/.test(language) ? language : null

/** One translation of the session: its source, its target and how its request went. */
export interface TranslationEntry {
  id: number
  source: TranslationSource
  target: TargetLanguage
  /** The answer, once there is one. */
  result: TranslationResponse | null
  loading: boolean
  error: string | null
}

/**
 * The Translation tool of the right sidebar (#349): the translations of this reading session,
 * newest first, each with its source (a range of a document, shown again with `citeInReader`) and
 * target language. Kept in the browser tab only: nothing is saved, and a change of account forgets
 * them. An entry point (the reader's selection, the public document's selection; later Explore
 * results, #787) calls `translate` and shows the panel. A translation is requested only by the
 * user, never because the selection changed; each request belongs to its own entry, so an answer
 * that arrives after the selection changed is shown with the source it was made from, never with
 * the current selection.
 */
export const useTranslationStore = defineStore('translation', () => {
  const entries = ref<TranslationEntry[]>([])
  const target = ref<TargetLanguage>(initialTarget())
  const requests = new Map<number, AbortController>()
  /** Incremented by `reset`: a request of an earlier session updates nothing. */
  let session = 0
  let nextId = 1

  const loading = computed(() => entries.value.some(e => e.loading))

  /** The session's translations of one document, as read in one context (a collection, or public). */
  function entriesFor (documentId: string, collectionId: string | null): TranslationEntry[] {
    return entries.value.filter(e => e.source.documentId === documentId && e.source.collectionId === collectionId)
  }

  /** The entry's reactive copy in the list, if it is still there. */
  const find = (id: number) => entries.value.find(e => e.id === id)

  function drop (id: number) {
    requests.get(id)?.abort()
    requests.delete(id)
    entries.value = entries.value.filter(e => e.id !== id)
  }

  /**
   * Translates `source` into `language` (default: the chosen target) as a new entry at the top.
   * The same source already translated into the same language (or on its way) moves to the top
   * instead of being asked for again; a failed one is asked for again.
   */
  async function translate (source: TranslationSource, language: TargetLanguage = target.value): Promise<void> {
    const same = entries.value.find(e => sameSource(e.source, source) && e.target === language)
    if (same && !same.error) {
      entries.value = [same, ...entries.value.filter(e => e !== same)]
      return
    }
    if (same) drop(same.id)
    const id = nextId++
    const tooLong = source.text.length > MAX_TRANSLATION_CHARS
    const blank = !source.text.trim()
    entries.value = [{
      id,
      source,
      target: language,
      result: null,
      loading: !tooLong && !blank,
      error: tooLong
        ? `The selection is too long to translate: at most ${MAX_TRANSLATION_CHARS} characters at once. Select a shorter passage.`
        : blank ? 'The selection holds no text to translate.' : null
    }, ...entries.value]
    for (const old of entries.value.slice(MAX_ENTRIES)) drop(old.id)
    if (tooLong || blank) return

    const mine = session
    const controller = new AbortController()
    requests.set(id, controller)
    const settle = (change: Partial<TranslationEntry>) => {
      const entry = find(id)
      if (entry && mine === session) Object.assign(entry, { loading: false, ...change })
    }
    try {
      const answer = await useApi().default.translateApiTranslationPost({
        translationRequest: { text: source.text, targetLanguage: language, sourceLanguageHint: hint(source.languageHint) }
      }, { signal: controller.signal })
      settle(answer.targetLanguage === language ? { result: answer } : { error: FAILED })
    } catch (err) {
      if (isAbortError(err) || controller.signal.aborted) return
      settle({ error: await aiErrorMessage(err, FAILED) })
    } finally {
      requests.delete(id)
      reportAiOperation()
    }
  }

  /** Chooses the target language of the next translations, and remembers it in this browser. */
  function setTarget (language: TargetLanguage) {
    target.value = language
    try {
      globalThis.localStorage?.setItem(TARGET_STORAGE_KEY, language)
    } catch {
      // Not remembered where storage is unavailable; the choice still holds in this tab.
    }
  }

  /** Removes one translation, abandoning its request. */
  function remove (id: number) {
    drop(id)
  }

  /** Forgets every translation of the session and abandons the running requests. */
  function reset () {
    session++
    for (const controller of requests.values()) controller.abort()
    requests.clear()
    entries.value = []
  }

  // Another account (or signing out) does not see the previous one's translations.
  watch(() => useUserStore().getUserId, reset)

  return { entries, target, loading, entriesFor, translate, setTarget, remove, reset }
})
