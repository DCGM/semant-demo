<template>
  <q-btn
    flat dense no-caps color="primary" icon="table_chart" label="Break down"
    class="breakdown-menu" :data-testid="`statistics-breakdown-${dimension}`"
  >
    <q-tooltip>Count these annotations by a second dimension at once, for example tag by publication year</q-tooltip>
    <q-menu anchor="bottom left" self="top left">
      <q-list dense style="min-width: 200px">
        <q-item-label header>Break {{ label.toLowerCase() }} down by</q-item-label>
        <q-item
          v-for="c in choices" :key="c.value" v-close-popup clickable
          :data-testid="`statistics-breakdown-${dimension}-by-${c.value}`" @click="emit('select', c.value)"
        >
          <q-item-section>{{ c.label }}</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
</template>

<script setup lang="ts">
/**
 * The *Break down* action of a distribution (#820): the other dimensions it can be cross-tabulated
 * by; choosing one opens the distribution in full, broken down by it.
 */
import { computed } from 'vue'
import { ClosePopup, QBtn, QItem, QItemLabel, QItemSection, QList, QMenu, QTooltip } from 'quasar'
import type { Attribute } from 'src/generated/api'
import { crosstabChoices, dimensionLabel, type CrosstabDimension } from './crosstab'

const props = defineProps<{ dimension: CrosstabDimension, attributes: Attribute[] }>()
const emit = defineEmits<{ select: [by: CrosstabDimension] }>()
const vClosePopup = ClosePopup

const label = computed(() => dimensionLabel(props.dimension, props.attributes))
const choices = computed(() => crosstabChoices(props.attributes).filter(c => c.value !== props.dimension))
</script>

<style scoped>
.breakdown-menu {
  margin-left: -6px;
}
</style>
