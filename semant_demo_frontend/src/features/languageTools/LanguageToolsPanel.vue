<template>
  <div class="language-tools" data-testid="language-tools">
    <q-tabs
      :model-value="tools.view"
      dense
      no-caps
      align="justify"
      active-color="primary"
      indicator-color="primary"
      class="text-grey-8"
      @update:model-value="tools.show"
    >
      <q-tab name="translate" icon="translate" label="Translate" data-testid="language-tools-translate" />
      <q-tab name="listen" icon="volume_up" label="Read aloud" data-testid="language-tools-listen" />
    </q-tabs>
    <q-separator />

    <!-- Translate: the session's translations; a small player while something is read aloud. -->
    <div v-show="tools.view === 'translate'">
      <div v-if="tts.status !== 'idle'" class="q-px-md q-pt-sm">
        <TtsPlayer compact />
      </div>
      <TranslationPanel
        :document-id="documentId"
        :collection-id="collectionId"
        :selection="selection"
        :empty-text="translateEmptyText"
      />
    </div>

    <!-- Read aloud: the player first, then what to read, then the folded settings. -->
    <div v-show="tools.view === 'listen'" class="q-pa-md" data-testid="tts-view">
      <q-banner
        v-if="tts.capabilities && !tts.capabilities.available"
        dense rounded class="bg-grey-2 text-grey-9 q-mb-sm" data-testid="tts-unavailable"
      >
        Read aloud is not set up on this server.
      </q-banner>
      <TtsPlayer v-if="tts.item" class="q-mb-sm" />
      <div v-else class="text-body2 text-grey-8 q-mb-sm" data-testid="tts-empty">
        {{ listenEmptyText }}
      </div>

      <div class="column q-gutter-y-xs">
        <q-btn
          v-if="selection"
          no-caps unelevated color="primary" icon="record_voice_over" label="Read the selection"
          data-testid="tts-read-selection"
          @click="readSelection"
        />
        <template v-if="canReadDocument">
          <q-btn
            no-caps outline color="primary" icon="play_arrow" label="Read from here"
            data-testid="tts-read-here"
            @click="tools.requestReading('here', documentId, collectionId)"
          >
            <q-tooltip>Read aloud from the first passage you see</q-tooltip>
          </q-btn>
          <q-btn
            no-caps flat color="primary" icon="article" label="Read the whole document"
            data-testid="tts-read-document"
            @click="tools.requestReading('document', documentId, collectionId)"
          />
        </template>
      </div>

      <TtsSettings class="q-mt-sm" :language-hint="languageHint" />
      <div class="text-caption text-grey-7 q-mt-sm" data-testid="tts-disclosure">
        Read aloud by an AI speech service: the text being read (the original passage, or a translation)
        is sent to the provider of the chosen model through OpenRouter. The audio plays in this tab only
        and is not saved.
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import TranslationPanel from 'src/features/translation/TranslationPanel.vue'
import type { TranslationSource } from 'src/features/translation/translationStore'
import TtsPlayer from 'src/features/tts/TtsPlayer.vue'
import TtsSettings from 'src/features/tts/TtsSettings.vue'
import { useTtsStore } from 'src/features/tts/ttsStore'
import { useLanguageToolsStore } from './languageToolsStore'

// Language tools (#350): one right-sidebar tool with two views. Translate keeps the reading
// session's translations (#349), each of which can be listened to in its original and its
// translation; Read aloud has the player, what to read and the folded voice settings. Switching
// views forgets nothing and does not stop playback. Translation and speech stay separate
// features; this panel only puts them side by side.
const props = withDefaults(defineProps<{
  documentId: string
  collectionId?: string | null
  /** The page's current selection, if it can be translated or read. */
  selection?: TranslationSource | null
  /** The shown document's language metadata (the default spoken language of originals). */
  languageHint?: string | null
  /** Whether the page can read aloud from its reading position (the full reader). */
  canReadDocument?: boolean
  translateEmptyText?: string
  listenEmptyText?: string
}>(), {
  collectionId: null,
  selection: null,
  languageHint: null,
  canReadDocument: false,
  translateEmptyText: undefined,
  listenEmptyText: 'Select text and choose Read aloud, or listen to a translation from the Translate view.'
})

const tools = useLanguageToolsStore()
const tts = useTtsStore()

onMounted(() => { void tts.loadCapabilities() })

function readSelection () {
  const source = props.selection
  if (!source) return
  void tts.play({
    kind: 'original',
    documentId: source.documentId,
    collectionId: source.collectionId,
    chunkId: source.chunkId,
    start: source.start,
    end: source.end,
    languageHint: source.languageHint ?? props.languageHint,
    scope: 'Selection'
  })
}
</script>
