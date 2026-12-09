import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Quasar } from 'quasar'

import AnnotationPopover from 'src/features/annotations/AnnotationPopover.vue'
import { useUserStore } from 'src/features/auth/userStore'
import { clearReaderCitation, requestedCitation } from 'src/features/documents/readerCitation'
import { rangeOrders } from 'src/features/documents/viewer/readerOffsets'
import TranslationPanel from 'src/features/translation/TranslationPanel.vue'
import {
  MAX_TRANSLATION_CHARS, TARGET_STORAGE_KEY, initialTarget, useTranslationStore, type TranslationSource
} from 'src/features/translation/translationStore'
import type { UserRead } from 'src/generated/api'
import { onAiOperation } from 'src/shared/api'

// #349: contextual translation in the right sidebar, with the translations of the reading session.

const SOURCE: TranslationSource = {
  documentId: 'd1',
  collectionId: 'c1',
  chunkId: 'k1',
  start: 4,
  end: 31,
  order: 0,
  endOrder: 1,
  text: 'Pfarrer schrieb die Chronik',
  languageHint: 'deu'
}
const OTHER: TranslationSource = { ...SOURCE, chunkId: 'k2', start: 0, end: 5, order: 2, endOrder: 2, text: 'Ende.' }
const ELSEWHERE: TranslationSource = { ...SOURCE, documentId: 'd2', text: 'In einem anderen Dokument' }

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** The `TranslationResponse` body for `source` translated into `target`. */
function answerFor (source: TranslationSource, target = 'ces', overrides: Record<string, unknown> = {}) {
  return { target_language: target, translation: `Translation of ${source.text} into ${target}`, ...overrides }
}

interface Pending { body: Record<string, unknown>, signal: AbortSignal | null | undefined, answer: (r: Response) => void }

describe('translation', () => {
  const originalFetch = globalThis.fetch
  let pending: Pending[]

  /** Answers the oldest unanswered translation request. */
  async function answer (response: Response) {
    await flushPromises()
    const next = pending.shift()
    if (!next) throw new Error('no translation request is waiting')
    next.answer(response)
    await flushPromises()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['cs-CZ', 'en-US'])
    pending = []
    globalThis.fetch = vi.fn((input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
      expect(String(input)).toMatch(/\/api\/translation$/)
      return new Promise<Response>((resolve) => {
        pending.push({ body: JSON.parse(String(init?.body)), signal: init?.signal, answer: resolve })
      })
    }) as typeof fetch
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
    vi.restoreAllMocks()
    clearReaderCitation()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  describe('target language', () => {
    it('is the one chosen in this browser, else the first supported browser language, else Czech', () => {
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['ja-JP', 'de-AT', 'en-US'])
      expect(initialTarget()).toBe('deu')
      localStorage.setItem(TARGET_STORAGE_KEY, 'pol')
      expect(initialTarget()).toBe('pol')
      localStorage.setItem(TARGET_STORAGE_KEY, 'xxx')
      vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['ja-JP'])
      expect(initialTarget()).toBe('ces')
    })

    it('is remembered in this browser when chosen, without a request', async () => {
      const store = useTranslationStore()
      store.setTarget('fra')
      await flushPromises()

      expect(pending).toHaveLength(0)
      expect(localStorage.getItem(TARGET_STORAGE_KEY)).toBe('fra')
      setActivePinia(createPinia())
      expect(useTranslationStore().target).toBe('fra')
    })
  })

  describe('store', () => {
    it('sends the text with the language hint, into the browser\'s language, and keeps the answer with its source', async () => {
      const store = useTranslationStore()
      const ended = vi.fn()
      const stop = onAiOperation(ended)

      const done = store.translate(SOURCE)
      await flushPromises()
      expect(store.loading).toBe(true)
      expect(pending[0].body).toEqual({
        text: 'Pfarrer schrieb die Chronik', target_language: 'ces', source_language_hint: 'deu'
      })
      await answer(json(answerFor(SOURCE)))
      await done
      stop()

      expect(store.loading).toBe(false)
      const [entry] = store.entries
      expect(entry.result?.translation).toBe('Translation of Pfarrer schrieb die Chronik into ces')
      expect(entry.source).toEqual(SOURCE)
      expect(ended).toHaveBeenCalledTimes(1)
    })

    it('keeps earlier translations, newest first, and asks for the same one again only after a failure', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await answer(json(answerFor(SOURCE)))
      void store.translate(SOURCE, 'eng')
      await answer(json(answerFor(SOURCE, 'eng')))
      void store.translate(OTHER)
      await answer(json({ detail: 'Busy.' }, 502))

      expect(store.entries.map(e => [e.source.chunkId, e.target])).toEqual([['k2', 'ces'], ['k1', 'eng'], ['k1', 'ces']])
      // Already translated: brought to the top, not asked for again.
      void store.translate(SOURCE)
      await flushPromises()
      expect(pending).toHaveLength(0)
      expect(store.entries.map(e => [e.source.chunkId, e.target])).toEqual([['k1', 'ces'], ['k2', 'ces'], ['k1', 'eng']])
      // Failed: asked for again, in place of the failed entry.
      void store.translate(OTHER)
      await answer(json(answerFor(OTHER)))
      expect(store.entries).toHaveLength(3)
      expect(store.entries[0].result?.translation).toBe('Translation of Ende. into ces')
    })

    it('gives a late answer to the entry it was asked for, whatever was asked since', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await flushPromises()
      const first = pending.shift()!
      void store.translate(OTHER)
      await answer(json(answerFor(OTHER)))

      expect(first.signal?.aborted).toBe(false)
      first.answer(json(answerFor(SOURCE)))
      await flushPromises()
      const [newest, older] = store.entries
      expect(newest.result?.translation).toBe('Translation of Ende. into ces')
      expect(older.source).toEqual(SOURCE)
      expect(older.result?.translation).toBe('Translation of Pfarrer schrieb die Chronik into ces')
    })

    it('lists a document\'s translations in the context they were made in', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      void store.translate(ELSEWHERE)
      void store.translate({ ...SOURCE, collectionId: null })
      await flushPromises()

      expect(store.entriesFor('d1', 'c1').map(e => e.source)).toEqual([SOURCE])
      expect(store.entriesFor('d2', 'c1').map(e => e.source)).toEqual([ELSEWHERE])
      expect(store.entriesFor('d1', null)).toHaveLength(1)
    })

    it('forgets every translation for another account, and drops their late answers', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await flushPromises()
      const signal = pending[0].signal

      useUserStore().user = { id: 'u2' } as UserRead
      await flushPromises()
      expect(signal?.aborted).toBe(true)
      await answer(json(answerFor(SOURCE)))
      expect(store.entries).toEqual([])
      expect(store.loading).toBe(false)
    })

    it('removes one translation and abandons its request', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await flushPromises()
      store.remove(store.entries[0].id)

      expect(pending[0].signal?.aborted).toBe(true)
      expect(store.entries).toEqual([])
    })

    it('never shows an answer in another language than the one asked for', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await answer(json(answerFor(SOURCE, 'eng')))

      expect(store.entries[0].result).toBeNull()
      expect(store.entries[0].error).toBe('The text could not be translated.')
    })

    it('shows a refusal for the daily allowance and the server\'s message for other failures', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await answer(json({
        detail: 'Insufficient remaining daily AI allowance.',
        code: 'llm_quota_exhausted',
        principal: 'account',
        reset_at: new Date(Date.now() + 3600_000).toISOString(),
        limit_usd: 1,
        used_usd: 1
      }, 429))
      expect(store.entries[0].error).toMatch(/^Today's AI allowance has no room for this request, so nothing was generated\./)

      void store.translate(OTHER)
      await answer(json({ detail: 'The selected text is no longer in this collection\'s part of the document.' }, 404))
      expect(store.entries[0].error).toBe('The selected text is no longer in this collection\'s part of the document.')
      expect(store.entries[0].result).toBeNull()
    })

    it('refuses a selection longer than the limit, or blank, without a request', async () => {
      const store = useTranslationStore()
      await store.translate({ ...SOURCE, text: 'x'.repeat(MAX_TRANSLATION_CHARS + 1) })
      await store.translate({ ...OTHER, text: ' \n ' })

      expect(pending).toHaveLength(0)
      expect(store.entries[1].error).toMatch(/too long to translate/)
      expect(store.entries[0].error).toBe('The selection holds no text to translate.')
    })

    it('knows the passages a source starts and ends in, to load them for Show source', () => {
      const chunks = [
        { id: 'a', order: 4, text: 'Erste ' },
        { id: 'b', order: 5, text: 'zweite.' },
        { id: 'c', order: 7, text: 'Nach der Lücke.' }
      ]
      expect(rangeOrders({ chunkId: 'a', start: 1, end: 8 }, chunks)).toEqual({ order: 4, endOrder: 5 })
      expect(rangeOrders({ chunkId: 'a', start: 0, end: 3 }, chunks)).toEqual({ order: 4, endOrder: 4 })
      expect(rangeOrders({ chunkId: 'x', start: 0, end: 3 }, chunks)).toBeNull()
    })
  })

  describe('panel', () => {
    function mountPanel (selection: TranslationSource | null = null, documentId = 'd1') {
      return mount(TranslationPanel, {
        props: { documentId, collectionId: 'c1', selection, emptyText: 'Select text first.' },
        global: { plugins: [[Quasar, {}]] }
      })
    }

    it('explains how to start, and translates the current selection only when asked', async () => {
      const empty = mountPanel()
      expect(empty.get('[data-testid="translation-empty"]').text()).toBe('Select text first.')
      expect(empty.find('[data-testid="translation-translate-selection"]').exists()).toBe(false)
      empty.unmount()

      const wrapper = mountPanel(SOURCE)
      await flushPromises()
      expect(pending).toHaveLength(0)
      await wrapper.get('[data-testid="translation-translate-selection"]').trigger('click')
      await flushPromises()
      expect(pending).toHaveLength(1)
      expect(wrapper.get('[data-testid="translation-loading"]').text()).toContain('Translating into Czech')

      await answer(json(answerFor(SOURCE)))
      expect(wrapper.get('[data-testid="translation-reference"]').text()).toBe('Czech translation')
      expect(wrapper.get('[data-testid="translation-original"]').text()).toBe('Pfarrer schrieb die Chronik')
      expect(wrapper.get('[data-testid="translation-result"]').text()).toBe('Translation of Pfarrer schrieb die Chronik into ces')
      expect(wrapper.text()).not.toMatch(/characters/)
      // The translated selection is not offered again; another one is, and the first translation stays.
      expect(wrapper.find('[data-testid="translation-translate-selection"]').exists()).toBe(false)
      await wrapper.setProps({ selection: OTHER })
      await wrapper.get('[data-testid="translation-translate-selection"]').trigger('click')
      await answer(json(answerFor(OTHER)))
      expect(wrapper.findAll('[data-testid="translation-result"]').map(r => r.text())).toEqual([
        'Translation of Ende. into ces', 'Translation of Pfarrer schrieb die Chronik into ces'
      ])
      expect(wrapper.findAll('[data-testid="translation-reference"]')[0].text()).toBe('Czech translation')
    })

    it('shows only this document\'s translations, and the exact source of one on request', async () => {
      const store = useTranslationStore()
      void store.translate(ELSEWHERE)
      void store.translate(SOURCE)
      const wrapper = mountPanel()
      await flushPromises()

      expect(wrapper.findAll('[data-testid="translation-entry"]')).toHaveLength(1)
      await wrapper.get('[data-testid="translation-show-source"]').trigger('click')
      expect(requestedCitation.value).toMatchObject({
        documentId: 'd1', collectionId: 'c1', chunkId: 'k1', order: 0, range: { start: 4, end: 31, endOrder: 1 }
      })
    })

    it('offers each translation in another target language once one is chosen', async () => {
      const store = useTranslationStore()
      const wrapper = mountPanel()
      void store.translate(SOURCE)
      await answer(json(answerFor(SOURCE)))
      expect(wrapper.find('[data-testid="translation-retranslate"]').exists()).toBe(false)

      store.setTarget('deu')
      await flushPromises()
      const retranslate = wrapper.get('[data-testid="translation-retranslate"]')
      expect(retranslate.text()).toContain('Translate into German')
      await retranslate.trigger('click')
      await flushPromises()
      expect(pending[0].body).toMatchObject({ text: 'Pfarrer schrieb die Chronik', target_language: 'deu' })
      expect(wrapper.findAll('[data-testid="translation-entry"]')).toHaveLength(2)
    })
  })

  describe('reader popover', () => {
    function mountPopover (translatable?: boolean | null) {
      return mount(AnnotationPopover, {
        props: {
          visible: true,
          tags: [],
          selection: {},
          selectedText: 'text',
          lastUsedTagId: null,
          selectedTagId: null,
          isEditing: false,
          positionChanged: false,
          editingAuto: false,
          busy: false,
          aiSelectionRunning: false,
          ...(translatable === undefined ? {} : { translatable })
        },
        global: { plugins: [[Quasar, {}]] },
        attachTo: document.body
      })
    }
    const button = () => new DOMWrapper(document.body).find('[data-testid="popover-translate"]')

    it('offers Translate for a translatable selection and disables it for one outside the collection', async () => {
      const page = mountPopover(true)
      await button().trigger('click')
      expect(page.emitted('translate')).toHaveLength(1)
      page.unmount()

      mountPopover(false)
      expect(button().attributes('disabled')).toBeDefined()
    })

    it('offers Translate in the tag picker a new selection opens in', async () => {
      const page = mountPopover(true)
      page.vm.showMode('picker')
      await flushPromises()
      expect(new DOMWrapper(document.body).find('.tag-search').exists()).toBe(true)
      await button().trigger('click')
      expect(page.emitted('translate')).toHaveLength(1)
    })

    it('has no Translate action on a page that offers none', () => {
      mountPopover()
      expect(button().exists()).toBe(false)
    })
  })
})
