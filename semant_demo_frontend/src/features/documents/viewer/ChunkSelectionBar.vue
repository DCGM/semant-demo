<template>
  <SelectionActionBar :count="count" @clear="emit('clear')">
    <q-btn
      v-if="canAdd"
      flat dense no-caps
      icon="add_circle_outline"
      label="Add"
      color="positive"
      :loading="loading"
      title="Add selected chunks to collection"
      @click="emit('add')"
    />
    <q-btn
      v-if="canRemove"
      flat dense no-caps
      icon="remove_circle_outline"
      label="Remove"
      color="negative"
      :loading="loading"
      title="Remove selected chunks from collection"
      @click="emit('remove')"
    />
    <q-btn
      flat dense no-caps
      label="All visible"
      size="md"
      :color="$q.dark.isActive ? 'grey-4' : 'grey-7'"
      title="Select all visible chunks"
      @click="emit('selectVisible')"
    />
    <q-btn
      flat dense no-caps
      label="Not in collection"
      size="md"
      :color="$q.dark.isActive ? 'grey-4' : 'grey-7'"
      title="Select all chunks not yet in the collection"
      @click="emit('selectNotInCollection')"
    />
  </SelectionActionBar>
</template>

<script setup lang="ts">
import SelectionActionBar from 'src/shared/ui/SelectionActionBar.vue'

// Actions for the chunks selected in the chunk gutter, shown while any is selected.
// Add/Remove come first: on a phone the actions strip scrolls and later buttons are off-screen.
defineProps<{
  count: number
  canAdd: boolean
  canRemove: boolean
  loading: boolean
}>()

const emit = defineEmits<{
  selectVisible: []
  selectNotInCollection: []
  add: []
  remove: []
  clear: []
}>()
</script>
