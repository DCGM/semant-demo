<template>
  <div
    v-if="(tts.item || (tts.status === 'error' && !compact)) && (tts.status !== 'idle' || !compact)"
    class="tts-player"
    :class="{ 'tts-player--compact': compact }"
    role="region"
    aria-label="Read aloud player"
    data-testid="tts-player"
  >
    <div class="row items-center no-wrap q-gutter-x-xs">
      <q-icon name="volume_up" color="primary" size="18px" class="q-mr-xs" />
      <div class="col tts-player__text">
        <div class="text-body2 text-weight-medium ellipsis" data-testid="tts-playing-label">{{ label }}</div>
        <div v-if="!compact" class="text-caption text-grey-8" aria-live="polite" data-testid="tts-status">{{ statusText }}</div>
      </div>
      <q-spinner v-if="tts.status === 'loading'" size="18px" color="primary" />
      <q-btn
        v-if="tts.status === 'playing'"
        flat dense round size="sm" icon="pause" color="primary" aria-label="Pause"
        data-testid="tts-pause"
        @click="tts.pause()"
      />
      <q-btn
        v-else-if="tts.status === 'paused'"
        flat dense round size="sm" icon="play_arrow" color="primary" aria-label="Resume"
        data-testid="tts-resume"
        @click="tts.resume()"
      />
      <q-btn
        v-else-if="!tts.active && tts.status !== 'confirm' && tts.item"
        flat dense round size="sm" icon="replay" color="primary" :aria-label="`Read again: ${label}`"
        data-testid="tts-replay"
        @click="tts.replayItem()"
      >
        <q-tooltip>{{ replayHint }}</q-tooltip>
      </q-btn>
      <q-btn
        v-if="tts.active || tts.status === 'confirm'"
        flat dense round size="sm" icon="stop" color="grey-8" aria-label="Stop reading aloud"
        data-testid="tts-stop"
        @click="tts.stop()"
      />
    </div>
    <!-- A long playback states its estimated allowance use first and waits for a confirmation. -->
    <div v-if="tts.status === 'confirm' && tts.estimate" class="q-mt-xs" role="alert" data-testid="tts-confirm">
      <div class="text-caption text-grey-9" data-testid="tts-estimate">{{ estimateText }}</div>
      <div class="row q-gutter-x-sm q-mt-xs">
        <q-btn
          dense unelevated no-caps color="primary" icon="play_arrow" label="Read aloud" class="q-px-sm"
          data-testid="tts-confirm-play"
          @click="tts.confirm()"
        />
        <q-btn
          dense flat no-caps color="grey-8" label="Cancel" class="q-px-sm"
          data-testid="tts-confirm-cancel"
          @click="tts.stop()"
        />
      </div>
    </div>
    <q-linear-progress
      v-if="tts.textProgress !== null && tts.active"
      :value="tts.textProgress"
      size="3px"
      color="primary"
      class="q-mt-xs"
      data-testid="tts-progress"
    />
    <q-banner v-if="tts.status === 'error' && !compact" dense rounded class="bg-red-1 text-grey-9 q-mt-xs" role="alert" data-testid="tts-error">
      {{ tts.error }}
    </q-banner>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { languageName } from 'src/features/translation/translationStore'
import { speechLanguageName } from './ttsPreferences'
import { useTtsStore } from './ttsStore'

// The read aloud player (#350): what is playing (the original, or a translation and its language),
// its state and its controls. `compact` is the small status shown while browsing translations.
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })

const tts = useTtsStore()

const label = computed(() => {
  const item = tts.item
  if (!item) return 'Read aloud'
  if (item.kind === 'translation') return `Translation · ${languageName(item.language) ?? item.language}`
  return `Original · ${item.scope}`
})

const statusText = computed(() => {
  const spoken = tts.choice ? ` · ${speechLanguageName(tts.choice.language)}, ${tts.choice.model.label}` : ''
  const again = tts.replaying ? ' (again, from memory)' : ''
  switch (tts.status) {
    case 'confirm': return 'Waiting for your confirmation.'
    case 'loading': return tts.segment ? `Preparing part ${tts.segment + 1}…` : 'Preparing the audio…'
    case 'playing': return `Reading part ${tts.segment}${spoken}${again}`
    case 'paused': return `Paused at part ${tts.segment}${spoken}`
    case 'ended': return 'Finished.'
    case 'error': return 'Stopped.'
    default: return 'Stopped.'
  }
})

const replayHint = computed(() => tts.item && tts.canReplay(tts.item)
  ? 'Play again from this tab\'s memory: no new AI request.'
  : 'Read again.')

const percent = (value: number) => value < 1 ? 'less than 1 %' : `about ${Math.round(value)} %`

/** The estimate of a long playback: its length and its share of today's AI allowance. */
const estimateText = computed(() => {
  const e = tts.estimate
  if (!e) return ''
  const length = `${e.complete ? '' : 'More than '}${e.characters.toLocaleString('en')} characters`
  if (e.percent === null) return `${length} with ${e.modelLabel}. Each part read uses some of today's AI allowance.`
  const left = e.leftPercent === null ? '' : ` (${Math.round(e.leftPercent)} % left)`
  const short = e.leftPercent !== null && e.percent > e.leftPercent
    ? ' That is more than is left today: reading stops when the allowance runs out.'
    : ''
  return `${length} with ${e.modelLabel}: ${percent(e.percent)} of today's AI allowance${left}. ` +
    `Only the parts you listen to are charged.${short}`
})
</script>

<style scoped>
.tts-player {
  padding: 8px 10px;
  border: 1px solid #d7e0ea;
  border-radius: 8px;
  background: #f7f9fc;
}

.tts-player__text {
  min-width: 0;
  line-height: 1.3;
}

.tts-player--compact {
  padding: 4px 8px;
}
</style>
