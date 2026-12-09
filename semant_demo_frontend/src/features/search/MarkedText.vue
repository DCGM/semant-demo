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
/* Bold as well as the background: readable without colour. */
.query-match {
  background: #ffe58a;
  color: inherit;
  font-weight: 700;
  border-radius: 2px;
  padding: 0;
}
</style>
