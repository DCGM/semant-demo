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
        label="Read originals in"
        data-testid="tts-language"
        @update:model-value="tts.setOriginalLanguage"
      />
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
        Changes apply from the next part read; the speed applies at once.
      </div>
    </div>
  </q-expansion-item>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RATES, speechLanguageName } from './ttsPreferences'
import { useTtsStore } from './ttsStore'

// Read aloud settings (#350), compact and folded by default: the speech model, the language
// originals are read in, the voice and the speed, kept in this browser. Models that cannot speak
// the current language stay listed with a note; reading then falls back visibly to one that can.
const props = withDefaults(defineProps<{
  /** The shown document's language metadata, for the voices offered before anything plays. */
  languageHint?: string | null
}>(), { languageHint: null })

const tts = useTtsStore()

/** The language the voices are for: the current item's, else the language originals are read in. */
const language = computed(() => {
  if (tts.item) return tts.languageOf(tts.item)
  return tts.originalLanguage(props.languageHint)
})
const languageLabel = computed(() => speechLanguageName(language.value))

const modelId = computed(() => {
  const caps = tts.capabilities
  if (!caps) return null
  return caps.models.some(m => m.id === tts.preferences.model) ? tts.preferences.model : caps.defaultModel
})

const modelOptions = computed(() => (tts.capabilities?.models ?? []).map(model => ({
  label: model.label,
  value: model.id,
  note: model.languages.some(l => l.code === language.value)
    ? null
    : `No ${languageLabel.value} voice`
})))

const unsupported = computed(() => {
  const option = modelOptions.value.find(o => o.value === modelId.value)
  return option?.note ? `${option.label} has no ${languageLabel.value} voice: another model reads ${languageLabel.value}.` : null
})

const choice = computed(() => tts.choose(language.value))
const voice = computed(() => choice.value?.voice ?? null)
const voiceOptions = computed(() => {
  const model = choice.value?.model
  return (model?.languages.find(l => l.code === language.value)?.voices ?? []).map(v => ({ label: v.label, value: v.id }))
})

function setVoice (id: string) {
  if (choice.value) tts.setVoice(choice.value.model.id, language.value, id)
}

const languageOptions = computed(() => [
  { label: 'The document\'s language', value: null },
  ...tts.languages.map(code => ({ label: speechLanguageName(code), value: code }))
])

const rateOptions = RATES.map(rate => ({ label: `${rate}×`, value: rate }))

const summary = computed(() => {
  const model = tts.capabilities?.models.find(m => m.id === modelId.value)
  return [model?.label, `${tts.preferences.rate}×`].filter(Boolean).join(' · ')
})
</script>

<style scoped>
:deep(.tts-settings-header) {
  padding-left: 0;
  padding-right: 0;
}
</style>
