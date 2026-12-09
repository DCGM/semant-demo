<template>
  <q-dialog v-model="strategy.settingsOpen" @show="strategy.load()">
    <q-card style="width: 480px; max-width: 95vw" data-testid="settings-dialog">
      <q-card-section class="row items-center q-pb-none">
        <div class="text-h6">Settings</div>
        <q-space />
        <q-btn icon="close" flat round dense v-close-popup aria-label="Close" />
      </q-card-section>

      <q-card-section>
        <div class="text-subtitle2">AI chat strategy</div>
        <div class="text-caption text-grey-8 q-mb-sm">
          How the AI Chat panels (Search, a document, a collection) answer a question.
          Answers stay within the panel's results, document or collection.
        </div>
        <q-select
          v-model="strategy.selected"
          :options="options"
          option-value="id"
          option-label="name"
          emit-value
          map-options
          outlined
          dense
          label="Strategy"
          :loading="!strategy.loaded && !strategy.failed"
          data-testid="settings-chat-strategy"
        >
          <template #option="scope">
            <q-item v-bind="scope.itemProps">
              <q-item-section>
                <q-item-label>{{ scope.opt.name }}</q-item-label>
                <q-item-label caption>{{ scope.opt.description }}</q-item-label>
              </q-item-section>
            </q-item>
          </template>
        </q-select>
        <div class="text-caption text-grey-8 q-mt-sm" data-testid="settings-chat-strategy-notes">
          <div>{{ selectedDescription }}</div>
          <div v-if="strategy.selected !== STANDARD" class="q-mt-xs">
            <q-icon name="info" size="14px" class="q-mr-xs" />Summaries, and questions about a text selection
            or an open annotation, are answered with Standard.
          </div>
          <div v-if="strategy.selectedConfig?.webSearch" class="q-mt-xs">
            <q-icon name="public_off" size="14px" class="q-mr-xs" />Web search is off in the AI Chat panels.
          </div>
        </div>
        <div v-if="strategy.failed" class="text-caption text-negative q-mt-sm" role="alert">
          The strategies could not be loaded; Standard is used.
        </div>
      </q-card-section>

      <template v-if="userStore.isLoggedIn">
        <q-separator />
        <q-card-actions align="left">
          <q-btn
            flat no-caps
            icon="manage_accounts"
            label="Account…"
            data-testid="settings-account"
            @click="openAccount"
          />
        </q-card-actions>
      </template>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useUserStore } from 'src/features/auth/userStore'
import {
  STANDARD, STANDARD_DESCRIPTION, STANDARD_NAME, useChatStrategyStore
} from 'src/features/chat/chatStrategyStore'

// The app's settings (#986): the AI chat strategy, kept per browser, so also for guests; the
// account's own settings stay in the account dialog.
const emit = defineEmits<{ account: [] }>()

const strategy = useChatStrategyStore()
const userStore = useUserStore()

const options = computed(() => [
  { id: STANDARD, name: STANDARD_NAME, description: STANDARD_DESCRIPTION },
  ...strategy.configs.map(config => ({ id: config.id, name: config.name, description: config.description }))
])

const selectedDescription = computed(() => options.value.find(o => o.id === strategy.selected)?.description ?? '')

function openAccount () {
  strategy.settingsOpen = false
  emit('account')
}
</script>
