<template>
  <q-expansion-item
    dense
    dense-toggle
    icon="tune"
    label="Voice, language and speed"
    :caption="summary"
    header-class="tts-settings-header"
    data-testid="tts-settings"
  >
    <div class="q-pt-xs q-gutter-y-sm">
      <q-select
        :model-value="modelId"
        :options="modelOptions"
        emit-value map-options dense outlined options-dense
        label="Speech model"
        data-testid="tts-model"
        @update:model-value="tts.setModel"
      >
        <template #option="scope">
          <q-item v-bind="scope.itemProps">
            <q-item-section>
              <q-item-label>{{ scope.opt.label }}</q-item-label>
              <q-item-label v-if="scope.opt.note" caption>{{ scope.opt.note }}</q-item-label>
            </q-item-section>
          </q-item>
        </template>
      </q-select>
      <div v-if="unsupported" class="text-caption text-grey-8" data-testid="tts-model-note">{{ unsupported }}</div>
      <q-select
        :model-value="tts.preferences.originalLanguage"
        :options="languageOptions"
        emit-value map-options dense outlined options-dense
        label="Source text language"
        data-testid="tts-language"
        @update:model-value="tts.setOriginalLanguage"
      />
      <div class="text-caption text-grey-7" data-testid="tts-language-note">
        How the original text is pronounced. It is not translated: to hear another language,
        translate the text and choose Listen to translation.
      </div>
      <q-select
        v-if="voiceOptions.length"
        :model-value="voice"
        :options="voiceOptions"
        emit-value map-options dense outlined options-dense
        :label="`Voice (${languageLabel})`"
        data-testid="tts-voice"
        @update:model-value="setVoice"
      />
      <q-select
        :model-value="tts.preferences.rate"
        :options="rateOptions"
        emit-value map-options dense outlined options-dense
        label="Speed"
        data-testid="tts-rate"
        @update:model-value="tts.setRate"
      />
      <div class="text-caption text-grey-7">
        Changes apply from the next part read. Hosted models use today's AI allowance; the browser
        voice is free and speaks on this device, with the voices your system offers.
      </div>
    </div>
  </q-expansion-item>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RATES, speechLanguageName } from './ttsPreferences'
import { useTtsStore } from './ttsStore'

// Read aloud settings (#350), compact and folded by default: the speech model (hosted, using the
// AI allowance, or the browser's own voices), the language source text is pronounced in, the
// voice and the speed, kept in this browser. Models that cannot speak the current language stay
// listed with a note; another model is never used instead.
const props = withDefaults(defineProps<{
  /** The shown document's language metadata, for the voices offered before anything plays. */
  languageHint?: string | null
}>(), { languageHint: null })

const tts = useTtsStore()

/** The language the voices are for: the current item's, else the language source text is pronounced in. */
const language = computed(() => {
  if (tts.item) return tts.languageOf(tts.item)
  return tts.originalLanguage(props.languageHint)
})
const languageLabel = computed(() => speechLanguageName(language.value))

const modelId = computed(() => tts.model?.id ?? null)

const modelOptions = computed(() => tts.models.map(model => ({
  label: model.label,
  value: model.id,
  note: [
    model.hosted ? 'Uses the AI allowance' : 'Free, on this device',
    model.languages[language.value]?.length ? null : `no ${languageLabel.value} voice`
  ].filter(Boolean).join(' · ')
})))

const unsupported = computed(() => tts.model && !tts.choose(language.value)
  ? tts.unavailableReason(language.value)
  : null)

const choice = computed(() => tts.choose(language.value))
const voice = computed(() => choice.value?.voice ?? null)
const voiceOptions = computed(() =>
  (choice.value?.model.languages[language.value] ?? []).map(v => ({ label: v.label, value: v.id })))

function setVoice (id: string) {
  if (choice.value) tts.setVoice(choice.value.model.id, language.value, id)
}

const languageOptions = computed(() => [
  { label: 'The document\'s language (automatic)', value: null },
  ...tts.languages.map(code => ({ label: speechLanguageName(code), value: code }))
])

const rateOptions = RATES.map(rate => ({ label: `${rate}×`, value: rate }))

const summary = computed(() => [tts.model?.label, `${tts.preferences.rate}×`].filter(Boolean).join(' · '))
</script>

<style scoped>
:deep(.tts-settings-header) {
  padding-left: 0;
  padding-right: 0;
}
</style>
