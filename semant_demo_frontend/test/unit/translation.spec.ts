import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { Quasar } from 'quasar'

import AnnotationPopover from 'src/features/annotations/AnnotationPopover.vue'
import TranslationPanel from 'src/features/translation/TranslationPanel.vue'
import {
  MAX_TRANSLATION_CHARS, useTranslationStore, type TranslationSource
} from 'src/features/translation/translationStore'
import { onAiOperation } from 'src/shared/api'

// #349: contextual translation in the right sidebar.

const SOURCE: TranslationSource = {
  documentId: 'd1', collectionId: 'c1', chunkId: 'k1', start: 4, end: 31, text: 'Pfarrer schrieb die Chronik'
}
const OTHER: TranslationSource = { ...SOURCE, chunkId: 'k2', start: 0, end: 5, text: 'Ende.' }

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** The `TranslationResponse` body for `source` translated into `target`. */
function answerFor (source: TranslationSource, target = 'ces', overrides: Record<string, unknown> = {}) {
  return {
    document_id: source.documentId,
    collection_id: source.collectionId,
    chunk_id: source.chunkId,
    start: source.start,
    end: source.end,
    chunk_ids: [source.chunkId],
    source_text: `${source.text} (read by the server)`,
    source_language: 'deu',
    target_language: target,
    translation: `Translation of ${source.text} into ${target}`,
    ...overrides
  }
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
    document.body.innerHTML = ''
  })

  describe('store', () => {
    it('sends only the position, into Czech by default, and shows the answer with its source', async () => {
      const store = useTranslationStore()
      const ended = vi.fn()
      const stop = onAiOperation(ended)

      const done = store.translate(SOURCE)
      await flushPromises()
      expect(store.loading).toBe(true)
      expect(pending[0].body).toEqual({
        document_id: 'd1', collection_id: 'c1', chunk_id: 'k1', start: 4, end: 31, target_language: 'ces'
      })
      await answer(json(answerFor(SOURCE)))
      await done
      stop()

      expect(store.loading).toBe(false)
      expect(store.result?.translation).toBe('Translation of Pfarrer schrieb die Chronik into ces')
      expect(store.source).toEqual(SOURCE)
      expect(ended).toHaveBeenCalledTimes(1)
    })

    it('changes the target without a request and retranslates the same source on request', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await answer(json(answerFor(SOURCE)))

      store.setTarget('eng')
      await flushPromises()
      expect(pending).toHaveLength(0)
      expect(store.result?.targetLanguage).toBe('ces')

      void store.translate()
      await flushPromises()
      expect(pending[0].body).toMatchObject({ chunk_id: 'k1', start: 4, end: 31, target_language: 'eng' })
      await answer(json(answerFor(SOURCE, 'eng')))
      expect(store.result?.targetLanguage).toBe('eng')
    })

    it('drops the late answer of an earlier source and of a reset context', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await flushPromises()
      const first = pending[0]
      void store.translate(OTHER)
      await flushPromises()

      expect(first.signal?.aborted).toBe(true)
      first.answer(json(answerFor(SOURCE)))
      await flushPromises()
      pending.shift()
      expect(store.result).toBeNull()
      expect(store.loading).toBe(true)

      await answer(json(answerFor(OTHER)))
      expect(store.result?.chunkId).toBe('k2')

      void store.translate(SOURCE)
      await flushPromises()
      store.reset()
      await answer(json(answerFor(SOURCE)))
      expect(store.source).toBeNull()
      expect(store.result).toBeNull()
      expect(store.loading).toBe(false)
    })

    it('never shows an answer that names another range than the one asked for', async () => {
      const store = useTranslationStore()
      void store.translate(SOURCE)
      await answer(json(answerFor(SOURCE, 'ces', { start: 0 })))

      expect(store.result).toBeNull()
      expect(store.error).toBe('The text could not be translated.')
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
      expect(store.error).toMatch(/^Today's AI allowance has no room for this request, so nothing was generated\./)

      void store.translate(SOURCE)
      await answer(json({ detail: 'The selected text is no longer in this collection\'s part of the document.' }, 404))
      expect(store.error).toBe('The selected text is no longer in this collection\'s part of the document.')
      expect(store.result).toBeNull()
    })

    it('refuses a selection longer than the limit without a request', async () => {
      const store = useTranslationStore()
      await store.translate({ ...SOURCE, start: 0, end: MAX_TRANSLATION_CHARS + 1 })

      expect(pending).toHaveLength(0)
      expect(store.error).toMatch(/too long to translate/)
    })
  })

  describe('panel', () => {
    function mountPanel (selection: TranslationSource | null = null) {
      return mount(TranslationPanel, {
        props: { selection, scopeLabel: 'this document', emptyText: 'Select text first.' },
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
      expect(wrapper.get('[data-testid="translation-original"]').text()).toBe('Pfarrer schrieb die Chronik (read by the server)')
      expect(wrapper.get('[data-testid="translation-scope"]').text()).toBe('Selected text of this document: 27 characters')
      expect(wrapper.get('[data-testid="translation-source-language"]').text()).toBe('Document language: German')
      expect(wrapper.get('[data-testid="translation-result"]').text()).toBe('Translation of Pfarrer schrieb die Chronik into ces')
      // The translated selection is not offered again; another one is.
      expect(wrapper.find('[data-testid="translation-translate-selection"]').exists()).toBe(false)
      await wrapper.setProps({ selection: OTHER })
      expect(wrapper.get('[data-testid="translation-translate-selection"]').text()).toContain('Translate the new selection')
      expect(pending).toHaveLength(0)
    })

    it('offers to retranslate once another target language is chosen', async () => {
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
      expect(pending[0].body).toMatchObject({ target_language: 'deu' })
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
