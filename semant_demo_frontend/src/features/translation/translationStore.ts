import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import {
  TranslationRequestTargetLanguageEnum, type TranslationResponse
} from 'src/generated/api'
import { aiErrorMessage, createContextGuard, isAbortError, reportAiOperation, useApi } from 'src/shared/api'

export type TargetLanguage = TranslationRequestTargetLanguageEnum

/** The languages a text can be translated into (`TargetLanguage` of the backend), Czech first: the default. */
export const TARGET_LANGUAGES: { value: TargetLanguage, label: string }[] = [
  { value: TranslationRequestTargetLanguageEnum.ces, label: 'Czech' },
  { value: TranslationRequestTargetLanguageEnum.slk, label: 'Slovak' },
  { value: TranslationRequestTargetLanguageEnum.eng, label: 'English' },
  { value: TranslationRequestTargetLanguageEnum.deu, label: 'German' },
  { value: TranslationRequestTargetLanguageEnum.pol, label: 'Polish' },
  { value: TranslationRequestTargetLanguageEnum.fra, label: 'French' }
]

/** The name of a language code (a target, or a document's `language` metadata), or the code itself. */
export function languageName (code: string | null | undefined): string | null {
  if (!code) return null
  return TARGET_LANGUAGES.find(l => l.value === code)?.label ?? code
}

/**
 * The text to translate (#349), named by its position: a document (read through `collectionId`,
 * which limits it to the collection's chunks, or as a public document when null), the chunk the
 * text starts in and UTF-16 offsets from that chunk's start (`end` may run into later chunks).
 * `text` is the text as the page shows it, for the preview before the answer only: the request
 * never carries it, the server reads the text itself.
 */
export interface TranslationSource {
  documentId: string
  collectionId: string | null
  chunkId: string
  start: number
  end: number
  text: string
}

/** Whether two sources name the same range (whatever their preview text). */
export function sameSource (a: TranslationSource | null, b: TranslationSource | null): boolean {
  if (!a || !b) return a === b
  return a.documentId === b.documentId && a.collectionId === b.collectionId && a.chunkId === b.chunkId &&
    a.start === b.start && a.end === b.end
}

/** The longest text one request translates, in UTF-16 code units (`MAX_TRANSLATION_CHARS` of the backend). */
export const MAX_TRANSLATION_CHARS = 4000

const FAILED = 'The text could not be translated.'

/**
 * The Translation tool of the right sidebar (#349): one source, its translation into the chosen
 * language, kept for this page only (nothing is saved). An entry point (the reader's selection;
 * later Explore results and the document preview, #787) calls `translate` with a source and shows
 * the panel. A translation is requested only by the user (an entry point or the panel's button),
 * never because the selection changed. A new request, `reset` (the page's document, collection or
 * account changed, or the page was left) abort the running one, and its late answer is dropped:
 * a translation is only ever shown with the source it was made from.
 */
export const useTranslationStore = defineStore('translation', () => {
  const source = shallowRef<TranslationSource | null>(null)
  const target = ref<TargetLanguage>(TranslationRequestTargetLanguageEnum.ces)
  const result = shallowRef<TranslationResponse | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const guard = createContextGuard()
  let abort: AbortController | null = null

  function stop () {
    guard.enter()
    abort?.abort()
    abort = null
    loading.value = false
  }

  /**
   * Translates `next` (default: the current source) into `language` (default: the chosen target).
   * The previous translation is shown no longer, whatever the answer.
   */
  async function translate (next: TranslationSource | null = source.value,
    language: TargetLanguage = target.value): Promise<void> {
    if (!next) return
    stop()
    source.value = next
    target.value = language
    result.value = null
    error.value = null
    if (next.end - next.start > MAX_TRANSLATION_CHARS) {
      error.value = `The selection is too long to translate: at most ${MAX_TRANSLATION_CHARS} characters at once. ` +
        'Select a shorter passage.'
      return
    }
    const isCurrent = guard.capture()
    const controller = new AbortController()
    abort = controller
    loading.value = true
    try {
      const answer = await useApi().default.translateApiTranslationPost({
        translationRequest: {
          documentId: next.documentId,
          collectionId: next.collectionId,
          chunkId: next.chunkId,
          start: next.start,
          end: next.end,
          targetLanguage: language
        }
      }, { signal: controller.signal })
      if (!isCurrent()) return
      // The answer echoes its range: one for another source is never shown as this one's.
      const answered: TranslationSource = { ...next, ...answer, collectionId: answer.collectionId ?? null }
      if (!sameSource(answered, next) || answer.targetLanguage !== language) {
        error.value = FAILED
        return
      }
      result.value = answer
    } catch (err) {
      if (!isCurrent() || isAbortError(err)) return
      error.value = await aiErrorMessage(err, FAILED)
    } finally {
      if (isCurrent()) {
        loading.value = false
        abort = null
      }
      reportAiOperation()
    }
  }

  /** Chooses the target language; the shown translation stays until the user translates again. */
  function setTarget (language: TargetLanguage) {
    target.value = language
  }

  /** Forgets the source and its translation and abandons a running request. */
  function reset () {
    stop()
    source.value = null
    result.value = null
    error.value = null
  }

  return { source, target, result, loading, error, translate, setTarget, reset }
})
