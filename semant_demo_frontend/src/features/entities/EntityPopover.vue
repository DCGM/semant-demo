<template>
  <!-- The card of one person, read when it is opened, and what can be done with them (#996). -->
  <div role="dialog" aria-label="Person" data-testid="entity-popover">
    <div v-if="error" role="alert">
      <template v-if="errorStatus(error) === 404">This person is no longer available.</template>
      <template v-else>
        <span class="text-negative">The person could not be loaded.</span>
        <q-btn flat dense no-caps color="primary" label="Retry" class="q-ml-sm" @click="refetch()" />
      </template>
    </div>
    <div v-else-if="!entity" role="status"><q-spinner size="20px" color="primary" class="q-mr-sm" />Loading…</div>
    <template v-else>
      <EntityCard :entity="entity" heading="h3" />
      <p v-if="figures" class="text-caption text-grey-8 q-mt-sm q-mb-none">{{ figures }}</p>
      <div class="row q-gutter-sm q-mt-xs">
        <q-btn outline dense no-caps color="primary" label="Open details" class="q-px-sm" :to="entityLink(entityId)" />
        <q-btn
          v-if="!filtered" outline dense no-caps color="primary" icon="filter_alt" label="Filter by this person" class="q-px-sm"
          @click="emit('filter', entity)"
        />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, toRef, watch } from 'vue'
import { QBtn, QSpinner } from 'quasar'
import type { EntityItem } from 'src/generated/api'
import { errorStatus } from 'src/shared/api'
import EntityCard from './EntityCard.vue'
import { entityLink } from './entityLink'
import { counted, mentionYears } from './entityPresentation'
import { useEntityDetail } from './useEntities'

const props = defineProps<{
  entityId: string
  /** The search is filtered by this person already. */
  filtered: boolean
}>()
/** `resized`: the card or an error replaced the loading line, so the popover may need another place. */
const emit = defineEmits<{ filter: [entity: EntityItem], resized: [] }>()

const { data: entity, error, refetch } = useEntityDetail(toRef(props, 'entityId'))
watch([entity, error], () => { emit('resized') }, { flush: 'post' })
const figures = computed(() => {
  const e = entity.value
  if (!e?.mentionCount) return ''
  return [`${counted(e.mentionCount, 'mention')} in the whole corpus`, mentionYears(e)].filter(Boolean).join(', ')
})
</script>
