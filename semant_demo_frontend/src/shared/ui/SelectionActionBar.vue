<template>
  <Teleport to="body">
    <!-- Mounted while the bar is hidden too: screen readers announce only changes to an
         existing live region, so the first selection is read out as well. -->
    <span class="selection-action-bar__announcement" aria-live="polite" data-testid="selection-action-announcement">{{ count > 0 ? `${count} selected` : '' }}</span>
    <Transition name="selection-action">
      <q-card
        v-if="count > 0"
        bordered
        class="selection-action-bar q-pa-sm shadow-8"
        :class="$q.dark.isActive ? 'bg-grey-9 text-white' : 'bg-white text-dark'"
        role="group"
        aria-label="Selection actions"
        data-testid="selection-action-bar"
      >
        <div class="selection-action-bar__content">
          <span class="selection-action-bar__count" data-testid="selection-action-count">{{ count }} selected</span>
          <div class="selection-action-bar__actions"><slot /></div>
          <q-btn
            flat dense round
            icon="close"
            size="md"
            :color="$q.dark.isActive ? 'grey-4' : 'grey-7'"
            aria-label="Clear selection"
            title="Clear selection"
            data-testid="selection-action-clear"
            @click="emit('clear')"
          />
        </div>
        <div v-if="$slots.hint" class="selection-action-bar__hint"><slot name="hint" /></div>
      </q-card>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
// The parent owns selection state, permissions, and the action handlers.
// This shared component only provides a consistent floating presentation.
defineProps<{ count: number }>()

const emit = defineEmits<{ clear: [] }>()
</script>

<style scoped>
.selection-action-bar {
  position: fixed;
  left: 50%;
  bottom: max(16px, env(safe-area-inset-bottom));
  transform: translateX(-50%);
  width: max-content;
  max-width: calc(100vw - 24px);
  /* Above drawers (3000), below annotation popovers (5000) and dialogs (6000). */
  z-index: 4000;
}

.selection-action-bar__content {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px;
}

.selection-action-bar__count {
  padding: 0 8px;
  white-space: nowrap;
  font-weight: 600;
}

.selection-action-bar__actions {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
}

.selection-action-bar__actions :deep(.q-btn) {
  flex-shrink: 0;
}

.selection-action-bar__announcement {
  /* Fixed, not absolute: an element in the body's flow would add to the page's height. */
  position: fixed;
  top: 0;
  left: 0;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

.selection-action-bar__hint {
  padding: 4px 8px 0;
  font-size: 0.8rem;
}

.selection-action-enter-active,
.selection-action-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.selection-action-enter-from,
.selection-action-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(10px);
}

@media (prefers-reduced-motion: reduce) {
  .selection-action-enter-active,
  .selection-action-leave-active {
    transition: none;
  }
}
</style>
