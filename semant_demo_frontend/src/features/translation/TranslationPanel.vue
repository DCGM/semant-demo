<template>
  <div class="translation-panel q-pa-md" data-testid="translation-panel">
    <div class="row items-center no-wrap q-gutter-x-xs">
      <span class="text-body2 text-grey-8">Translate into</span>
      <q-select
        :model-value="store.target"
        :options="TARGET_LANGUAGES"
        emit-value
        map-options
        dense
        borderless
        options-dense
        class="translation-target"
        aria-label="Translate into"
        data-testid="translation-target"
        @update:model-value="store.setTarget"
      />
    </div>

    <!-- The page's selection, unless it is already translated into the chosen language. -->
    <q-btn
      v-if="selection && !translated(selection, store.target)"
      class="full-width q-mt-xs"
      no-caps
      unelevated
      color="primary"
      icon="translate"
      label="Translate the selection"
      data-testid="translation-translate-selection"
      @click="store.translate(selection)"
    />

    <div v-if="!entries.length" class="text-body2 text-grey-8 q-mt-md" data-testid="translation-empty">
      {{ emptyText }}
    </div>

    <template v-else>
      <ol class="translation-list q-mt-md" aria-label="Translations of this reading session, newest first">
        <li
          v-for="entry in entries"
          :key="entry.id"
          class="translation-entry"
          data-testid="translation-entry"
          :aria-busy="entry.loading"
        >
          <div class="row items-center no-wrap">
            <div class="col text-caption text-grey-8 ellipsis" data-testid="translation-reference">
              {{ reference(entry) }}
            </div>
            <q-btn
              flat dense no-caps size="sm" color="primary" icon="my_location" label="Show source"
              data-testid="translation-show-source"
              @click="showSource(entry)"
            />
            <q-btn
              flat dense round size="sm" icon="close" color="grey-7"
              :aria-label="`Remove this translation into ${languageName(entry.target)}`"
              data-testid="translation-remove"
              @click="store.remove(entry.id)"
            />
          </div>
          <!-- pre-wrap: no whitespace around the text -->
          <blockquote class="translation-original" data-testid="translation-original">{{ entry.source.text }}</blockquote>
          <q-btn
            flat dense no-caps size="sm" color="primary"
            :icon="tts.playingEntry(entry.id, 'original') ? 'stop' : 'volume_up'"
            :label="tts.playingEntry(entry.id, 'original') ? 'Stop' : 'Listen to original'"
            class="q-mb-xs"
            data-testid="translation-listen-original"
            @click="toggleOriginal(entry)"
          />
          <div aria-live="polite">
            <div v-if="entry.loading" class="row items-center q-gutter-sm text-grey-8" data-testid="translation-loading">
              <q-spinner size="18px" color="primary" />
              <span>Translating into {{ languageName(entry.target) }}…</span>
            </div>
            <q-banner
              v-else-if="entry.error"
              dense
              rounded
              class="bg-red-1 text-grey-9"
              role="alert"
              data-testid="translation-error"
            >
              {{ entry.error }}
            </q-banner>
            <template v-else-if="entry.result">
              <div class="translation-result" :lang="langTag(entry.target)" data-testid="translation-result">{{ entry.result.translation }}</div>
              <q-btn
                flat dense no-caps size="sm" color="primary"
                :icon="tts.playingEntry(entry.id, 'translation') ? 'stop' : 'volume_up'"
                :label="tts.playingEntry(entry.id, 'translation') ? 'Stop' : `Listen to translation (${languageName(entry.target) ?? entry.target})`"
                data-testid="translation-listen-translation"
                @click="toggleTranslation(entry)"
              />
            </template>
          </div>
          <q-btn
            v-if="!entry.loading && !translated(entry.source, store.target)"
            flat dense no-caps size="sm" color="primary" icon="translate"
            :label="`Translate into ${languageName(store.target)}`"
            class="q-mt-xs"
            data-testid="translation-retranslate"
            @click="store.translate(entry.source)"
          />
        </li>
      </ol>
      <div class="text-caption text-grey-7 q-mt-sm">
        Machine translation by AI; it may contain errors. The original is the source. Kept only in this browser tab.
        Listening with a hosted voice sends the original or the translation to an AI speech service;
        the translation is read in its own language.
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { citeInReader } from 'src/features/documents/readerCitation'
import { useTtsStore } from 'src/features/tts/ttsStore'
import {
  TARGET_LANGUAGES, languageName, sameSource, useTranslationStore,
  type TargetLanguage, type TranslationEntry, type TranslationSource
} from './translationStore'

// The Translation tool of the right sidebar (#349): the chosen target language and this reading
// session's translations of the document shown, newest first, each with its source, which the
// page shows again on request (`citeInReader`). The page passes its current selection, which can
// be translated from here; a translation is never requested just because the selection changed.
const props = withDefaults(defineProps<{
  /** The document shown, and the collection it is read through (null: the public document). */
  documentId: string
  collectionId?: string | null
  /** The page's current selection, if one can be translated. */
  selection?: TranslationSource | null
  emptyText?: string
}>(), {
  collectionId: null,
  selection: null,
  emptyText: 'Select text, then choose Translate to see it here in another language.'
})

const store = useTranslationStore()

const entries = computed(() => store.entriesFor(props.documentId, props.collectionId))

/** Whether this session has `source` in `language` (done or on its way). */
function translated (source: TranslationSource, language: TargetLanguage): boolean {
  return entries.value.some(e => sameSource(e.source, source) && e.target === language && !e.error)
}

/** What the entry is: "Czech translation". Its source is shown by *Show source*, not described. */
function reference (entry: TranslationEntry): string {
  return `${languageName(entry.target)} translation`
}

// Read aloud (#350): an entry's original is read from the document (the server reads it, in the
// reader's access); its translation is read as the text shown, in its target language. A second
// click on the playing one stops it.
const tts = useTtsStore()

function toggleOriginal (entry: TranslationEntry) {
  if (tts.playingEntry(entry.id, 'original')) return tts.stop()
  const { source } = entry
  void tts.start({
    kind: 'original',
    documentId: source.documentId,
    collectionId: source.collectionId,
    chunkId: source.chunkId,
    start: source.start,
    end: source.end,
    languageHint: source.languageHint ?? null,
    scope: 'Translated passage',
    entryId: entry.id,
    characters: source.text.length
  })
}

function toggleTranslation (entry: TranslationEntry) {
  if (tts.playingEntry(entry.id, 'translation')) return tts.stop()
  if (!entry.result) return
  void tts.start({ kind: 'translation', text: entry.result.translation, language: entry.target, entryId: entry.id })
}

/** The page shows the exact source range again, loading its passages if needed. */
function showSource ({ source }: TranslationEntry) {
  citeInReader(source.chunkId, source.order, source.documentId, source.collectionId,
    { start: source.start, end: source.end, endOrder: source.endOrder })
}

/** The BCP 47 tag of a target language, for the browser's hyphenation and screen readers. */
const LANG_TAGS: Record<TargetLanguage, string> = { ces: 'cs', slk: 'sk', eng: 'en', deu: 'de', pol: 'pl', fra: 'fr' }
const langTag = (language: TargetLanguage) => LANG_TAGS[language]
</script>

<style scoped>
.translation-target {
  min-width: 7.5rem;
  font-weight: 600;
}

.translation-list {
  margin-bottom: 0;
  padding: 0;
  list-style: none;
}

.translation-entry + .translation-entry {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #e3e8ef;
}

.translation-original {
  margin: 2px 0 6px;
  padding: 2px 8px;
  max-height: 6rem;
  overflow-y: auto;
  border-left: 3px solid var(--q-primary);
  background: #f3f6fa;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 0.8rem;
  color: #3b4654;
}

.translation-result {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 0.95rem;
  line-height: 1.5;
}
</style>
