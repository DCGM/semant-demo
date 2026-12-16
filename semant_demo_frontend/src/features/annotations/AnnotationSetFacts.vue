<template>
  <!-- The counts an answer about an annotation set was given (#979): computed over the whole set,
       shown under the answer so a number in it can be traced. Collapsed, as they repeat per answer. -->
  <q-expansion-item
    dense
    dense-toggle
    switch-toggle-side
    class="set-facts q-mt-xs"
    header-class="set-facts__header text-caption text-grey-8"
    :label="summary"
    data-testid="annotation-set-facts"
  >
    <div class="set-facts__body text-caption">
      <div v-for="fact in facts" :key="fact.facet" class="set-facts__fact" data-testid="annotation-set-fact">
        <div class="set-facts__name">{{ heading(fact) }}</div>
        <ul class="set-facts__values">
          <li v-for="(v, i) in fact.values" :key="i" :class="{ 'set-facts__missing': v.missing }">
            <span class="set-facts__label">{{ v.label }}</span>
            <span class="set-facts__count">{{ v.count }}</span>
          </li>
          <li v-if="fact.omitted" class="set-facts__missing">
            <span class="set-facts__label">{{ fact.omitted }} more {{ fact.facet === 'document' ? 'documents' : 'values' }}</span>
            <span class="set-facts__count">{{ fact.omitted_count ?? 0 }}</span>
          </li>
        </ul>
      </div>
    </div>
  </q-expansion-item>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { AnnotationSetFact } from './useSpanDiscussion'
import { factsSummary, factHeading } from './annotationSetFacts'

const props = defineProps<{ facts: AnnotationSetFact[] }>()

const summary = computed(() => factsSummary(props.facts))
const heading = factHeading
</script>

<style scoped>
.set-facts :deep(.set-facts__header) {
  min-height: 24px;
  padding: 0 4px 0 0;
}

.set-facts__body {
  padding: 2px 4px 4px 8px;
}

.set-facts__fact + .set-facts__fact {
  margin-top: 6px;
}

.set-facts__name {
  font-weight: 600;
}

.set-facts__values {
  list-style: none;
  margin: 0;
  padding: 0;
}

.set-facts__values li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.set-facts__label {
  overflow-wrap: anywhere;
}

.set-facts__count {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.set-facts__missing {
  font-style: italic;
  color: #616161;
}
</style>
