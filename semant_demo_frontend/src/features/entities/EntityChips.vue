<template>
  <!-- The people of a search result (#996), as buttons that open their card. The answer holds all of
       them with their names; a long list is shown in steps. -->
  <div v-if="entities.length" class="entity-chips" role="group" :aria-label="label" data-testid="entity-chips">
    <span class="entity-chips__label text-caption text-grey-8">{{ label }}</span>
    <button
      v-for="entity in shown" :key="entity.id" type="button" class="entity-chips__chip"
      :class="{ 'entity-chips__chip--filtered': filtered.includes(entity.id) }"
      aria-haspopup="dialog" :aria-expanded="opened?.id === entity.id" data-testid="entity-chip" @click="open(entity.id, $event)"
    >
      <q-icon name="person" size="14px" aria-hidden="true" />{{ entityName(entity) }}
      <span v-if="filtered.includes(entity.id)" class="sr-only">(in the filter)</span>
    </button>
    <button v-if="hidden" type="button" class="entity-chips__more text-primary" data-testid="entity-chips-more" @click="limit += STEP">
      +{{ hidden }} more
    </button>
    <q-menu
      v-if="opened" ref="menu" :key="opened.id" :model-value="true" :target="opened.target" no-parent-event max-width="360px"
      @before-hide="opened = null"
    >
      <EntityPopover
        :entity-id="opened.id" :filtered="filtered.includes(opened.id)" class="q-pa-md"
        @filter="emit('filter', $event); opened = null" @resized="menu?.updatePosition()"
      />
    </q-menu>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { QIcon, QMenu } from 'quasar'
import type { EntityItem, EntityRef } from 'src/generated/api'
import EntityPopover from './EntityPopover.vue'
import { entityName } from './entityPresentation'

const props = withDefaults(defineProps<{
  entities: readonly EntityRef[]
  label: string
  /** The ids the search is filtered by. */
  filtered?: readonly string[]
}>(), { filtered: () => [] })
/** The search is to be filtered by this person too. */
const emit = defineEmits<{ filter: [entity: EntityItem] }>()

/** Shown at first, and added by each "+N more". */
const STEP = 10
const limit = ref(STEP)
const shown = computed(() => props.entities.slice(0, limit.value))
const hidden = computed(() => Math.max(0, props.entities.length - limit.value))

const menu = ref<InstanceType<typeof QMenu> | null>(null)
const opened = shallowRef<{ id: string, target: HTMLElement } | null>(null)
// Cleared when hiding starts: `hide` comes after the animation and would close a card reopened meanwhile.
function open (id: string, event: MouseEvent) {
  opened.value = opened.value?.id === id ? null : { id, target: event.currentTarget as HTMLElement }
}
</script>

<style scoped lang="scss">
.entity-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.entity-chips__chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  padding: 3px 10px;
  border: 1px solid #bbdefb;
  border-radius: 14px;
  background: #e3f2fd;
  color: #0d47a1;
  font: inherit;
  font-size: 0.8125rem;
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.entity-chips__chip:hover {
  background: #bbdefb;
}

.entity-chips__chip--filtered {
  border-color: var(--q-primary);
  font-weight: 600;
}

.entity-chips__more {
  padding: 3px 4px;
  border: 0;
  background: none;
  font: inherit;
  font-size: 0.8125rem;
  cursor: pointer;
}

.entity-chips__more:hover {
  text-decoration: underline;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
