<template>
  <!-- Text with the query's words marked (#925); the parts joined are the text unchanged.
       Kept on one line: whitespace here would show in pre-wrapped passages. -->
  <span><template v-for="(part, index) in parts" :key="index"><mark v-if="part.match" class="query-match">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></span>
</template>

<script setup lang="ts">
import type { MarkedPart } from 'src/shared/textMarks'

defineProps<{ parts: readonly MarkedPart[] }>()
</script>

<style scoped>
/* Bold only, no background: a mark does not rely on colour (#740 decision 5), and a
   transparent background overrides the browser's default yellow for <mark>. */
.query-match {
  background: transparent;
  color: inherit;
  font-weight: 700;
  padding: 0;
}
</style>
