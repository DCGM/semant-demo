<template>
  <div class="translation-panel q-pa-md" data-testid="translation-panel">
    <q-select
      :model-value="store.target"
      :options="TARGET_LANGUAGES"
      emit-value
      map-options
      dense
      outlined
      label="Translate into"
      data-testid="translation-target"
      @update:model-value="store.setTarget"
    />

    <!-- A reader selection other than the translated source can be translated from here too. -->
    <q-btn
      v-if="selection && !sameSource(selection, store.source)"
      class="full-width q-mt-sm"
      no-caps
      unelevated
      color="primary"
      icon="translate"
      :label="store.source ? 'Translate the new selection' : 'Translate the selection'"
      data-testid="translation-translate-selection"
      @click="store.translate(selection)"
    />

    <div v-if="!store.source" class="text-body2 text-grey-8 q-mt-md" data-testid="translation-empty">
      {{ emptyText }}
    </div>

    <template v-else>
      <section class="q-mt-md" aria-labelledby="translation-original-heading">
        <div class="row items-baseline no-wrap">
          <h3 id="translation-original-heading" class="translation-heading col">Original</h3>
          <span v-if="sourceLanguage" class="text-caption text-grey-7" data-testid="translation-source-language">
            {{ sourceLanguage }}
          </span>
        </div>
        <div class="text-caption text-grey-7" data-testid="translation-scope">{{ scopeText }}</div>
        <blockquote class="translation-original q-mt-xs" data-testid="translation-original">{{ originalText }}</blockquote>
      </section>

      <q-btn
        v-if="!store.loading && (store.error || !translatedInto(store.target))"
        class="full-width q-mt-sm"
        no-caps
        outline
        color="primary"
        icon="translate"
        :label="`Translate into ${languageName(store.target)}`"
        data-testid="translation-retranslate"
        @click="store.translate()"
      />

      <section class="q-mt-md" aria-labelledby="translation-result-heading" aria-live="polite" :aria-busy="store.loading">
        <h3 id="translation-result-heading" class="translation-heading">
          Translation<template v-if="store.result"> · {{ languageName(store.result.targetLanguage) }}</template>
        </h3>
        <div v-if="store.loading" class="row items-center q-gutter-sm text-grey-8" data-testid="translation-loading">
          <q-spinner size="18px" color="primary" />
          <span>Translating into {{ languageName(store.target) }}…</span>
        </div>
        <q-banner
          v-else-if="store.error"
          dense
          rounded
          class="bg-red-1 text-grey-9"
          role="alert"
          data-testid="translation-error"
        >
          {{ store.error }}
        </q-banner>
        <template v-else-if="store.result">
          <div class="translation-result" data-testid="translation-result">{{ store.result.translation }}</div>
          <div class="text-caption text-grey-7 q-mt-xs">
            Machine translation by AI; it may contain errors. The original is the source. Not saved.
          </div>
        </template>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  TARGET_LANGUAGES, languageName, sameSource, useTranslationStore, type TargetLanguage, type TranslationSource
} from './translationStore'

// The Translation tool of the right sidebar (#349): the chosen target language, the source text and
// its translation from the translation store. The page passes the text currently selected, which can
// be translated from here; a translation is never requested just because the selection changed.
const props = withDefaults(defineProps<{
  /** The page's current selection, if one can be translated. */
  selection?: TranslationSource | null
  /** Where the source is, e.g. "this document's passages in the collection". */
  scopeLabel?: string
  emptyText?: string
}>(), {
  selection: null,
  scopeLabel: '',
  emptyText: 'Select text, then choose Translate to see it here in another language.'
})

const store = useTranslationStore()

const originalText = computed(() => store.result?.sourceText ?? store.source?.text ?? '')
const sourceLanguage = computed(() => {
  const name = languageName(store.result?.sourceLanguage)
  return name ? `Document language: ${name}` : ''
})
const scopeText = computed(() => {
  const source = store.source
  if (!source) return ''
  const length = source.end - source.start
  const passages = store.result && store.result.chunkIds.length > 1 ? ` across ${store.result.chunkIds.length} passages` : ''
  const where = props.scopeLabel ? ` of ${props.scopeLabel}` : ''
  return `Selected text${where}: ${length} characters${passages}`
})

function translatedInto (language: TargetLanguage): boolean {
  return store.result?.targetLanguage === language
}
</script>

<style scoped>
.translation-heading {
  margin: 0;
  font-size: 0.85rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: normal;
  color: #1f2a37;
}

.translation-original {
  margin: 4px 0 0;
  padding: 4px 8px;
  max-height: 14rem;
  overflow-y: auto;
  border-left: 3px solid var(--q-primary);
  background: #f3f6fa;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 0.875rem;
}

.translation-result {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 0.95rem;
  line-height: 1.5;
}
</style>
