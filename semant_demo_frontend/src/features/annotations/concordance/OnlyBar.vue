<template>
  <div
    v-if="filters.only"
    class="only-bar q-pa-xs q-mb-sm"
    role="region"
    aria-label="Listed annotations"
    data-testid="only-bar"
  >
    <q-icon name="filter_center_focus" size="sm" class="only-bar__icon" />
    <div class="only-bar__text">
      <span class="text-weight-medium">Only:</span>
      <span class="only-bar__label" data-testid="only-bar-label">{{ filters.only.label }}</span>
      <span class="text-grey-8" data-testid="only-bar-note">· {{ note }}</span>
    </div>
    <q-btn
      v-if="filters.only.returnTo"
      flat
      dense
      no-caps
      color="primary"
      icon="arrow_back"
      label="Back to comparison"
      data-testid="only-bar-back"
      @click="emit('back')"
    />
    <q-btn
      flat
      dense
      no-caps
      color="primary"
      icon="filter_alt"
      label="Back to your filters"
      data-testid="only-bar-restore"
      @click="emit('restore')"
    >
      <q-tooltip>List the annotations of the filters you had before, without this restriction</q-tooltip>
    </q-btn>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { QBtn, QIcon, QTooltip } from 'quasar'
import type { ConcordanceFilters } from './concordanceStore'

/** The fixed set of annotations the list is restricted to (#821), pinned above the results: what it is,
 * whether it follows the selection, and the way back to the comparison and the filters it replaced. */
const props = defineProps<{ filters: ConcordanceFilters }>()

const emit = defineEmits<{
  back: []
  restore: []
}>()

const note = computed(() => {
  const only = props.filters.only
  if (!only) return ''
  const count = `${only.ids.length} ${only.ids.length === 1 ? 'annotation' : 'annotations'}`
  return only.live
    ? `${count}, follows the selection`
    : `${count}, fixed when listed`
})
</script>

<style scoped>
.only-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
  border: 1px solid var(--q-primary, #1976d2);
  border-left-width: 4px;
  border-radius: 4px;
  background: #eef4fb;
}
.only-bar__text { flex: 1 1 14rem; min-width: 0; overflow-wrap: anywhere; }
.only-bar__label { margin: 0 6px; }
</style>
