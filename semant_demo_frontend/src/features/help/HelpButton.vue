<template>
  <!-- A contextual link into Help (#875). Its fixed size keeps the row from moving while the
       icon font loads (the icon's name shows as wide text until then), so a tap meant for a
       neighbouring control cannot land on it. Attributes such as data-testid fall through. -->
  <q-btn
    flat
    round
    dense
    class="help-button"
    :color="color"
    icon="help_outline"
    :aria-label="label"
    :to="helpTopicRoute(topic)"
  >
    <q-tooltip>{{ tooltip ?? label }}</q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { helpTopicRoute, type HelpTopic } from './helpLinks'

withDefaults(defineProps<{
  topic: HelpTopic
  /** The accessible name; also the tooltip unless `tooltip` is given. */
  label: string
  tooltip?: string
  color?: string
}>(), { tooltip: undefined, color: 'primary' })
</script>

<style scoped>
.help-button {
  width: 36px;
  height: 36px;
  overflow: hidden;
  flex: none;
}
</style>
