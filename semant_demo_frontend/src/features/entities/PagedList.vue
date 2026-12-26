<template>
  <!-- The states of one page of rows: loading, failed, empty, shown with its pages. -->
  <div :aria-busy="loading">
    <div v-if="error" class="paged-list__state text-negative" role="alert" data-testid="list-error">
      <span>{{ error }}</span>
      <q-btn outline dense no-caps color="primary" icon="refresh" label="Retry" class="q-px-sm" @click="emit('retry')" />
    </div>
    <!-- While other rows load, those before stay (dimmed); that there were none says nothing about them. -->
    <div v-else-if="total === null || (loading && total === 0)" class="paged-list__state" role="status">
      <q-spinner size="24px" color="primary" /><span>Loading…</span>
    </div>
    <p v-else-if="total === 0" class="paged-list__state" data-testid="list-empty"><slot name="empty" /></p>
    <template v-else>
      <p class="paged-list__total" :class="{ 'paged-list__total--stale': loading }" data-testid="list-total">
        <slot name="total" />
        <template v-if="total > limit"> Only the first {{ format(limit) }} can be opened here.</template>
      </p>
      <div :class="{ 'paged-list__rows--stale': loading }"><slot /></div>
      <p v-if="missing && !loading" class="paged-list__total" data-testid="list-missing">
        {{ page > pages ? 'There is no such page.' : missingText }}
      </p>
      <q-pagination
        v-if="pages > 1 || page > 1"
        :model-value="page" :max="Math.max(pages, page)" :max-pages="$q.screen.lt.sm ? 3 : 7"
        boundary-numbers direction-links color="primary" class="q-mt-md" data-testid="list-pages"
        @update:model-value="emit('page', $event)"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useQuasar } from 'quasar'
import { MAX_ROWS, PAGE_SIZE, pageCount } from './entityLink'

const props = withDefaults(defineProps<{
  page: number
  /** All rows on the server; null while the first page loads. */
  total: number | null
  /** The rows shown on this page. */
  shown: number
  loading: boolean
  error: string
  /** Why a page may have fewer rows than its share of the total. */
  missingText?: string
  /** The rows the server pages through. */
  limit?: number
}>(), { missingText: '', limit: MAX_ROWS })
const emit = defineEmits<{ page: [page: number], retry: [] }>()

const $q = useQuasar()
const pages = computed(() => pageCount(props.total ?? 0, props.limit))
const missing = computed(() => {
  const expected = Math.min(PAGE_SIZE, Math.min(props.total ?? 0, props.limit) - (props.page - 1) * PAGE_SIZE)
  return props.page > pages.value || (props.shown < expected && props.missingText !== '')
})
const format = (n: number) => new Intl.NumberFormat('en').format(n)
</script>

<style scoped lang="scss">
.paged-list__state {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 16px 0;
  margin: 0;
}

.paged-list__total {
  color: #4a5568;
  margin: 12px 0 8px;
}

.paged-list__rows--stale {
  opacity: 0.5;
}

/* The words around the old number are already those of the new search. */
.paged-list__total--stale {
  visibility: hidden;
}
</style>
