<template>
  <section v-if="findings.length" class="check-finding" aria-label="Review suggested" data-testid="check-finding-notice">
    <div class="row items-center no-wrap">
      <q-icon name="fact_check" size="16px" class="q-mr-xs" aria-hidden="true" />
      <div class="col text-caption text-weight-medium">
        Review suggested by the check
        <q-badge v-if="changed" color="positive" outline label="Changed since check" class="q-ml-xs" data-testid="check-finding-changed" />
      </div>
      <q-btn flat dense no-caps size="sm" color="primary" icon="list" label="Findings" data-testid="check-finding-back" @click="emit('back')" />
      <q-btn flat dense no-caps size="sm" color="primary" icon="skip_next" label="Next" :disable="!hasNext" data-testid="check-finding-next" @click="emit('next')" />
    </div>
    <div v-for="finding in findings" :key="finding.key" class="row items-start no-wrap q-mt-xs">
      <div class="col text-caption">
        <span v-if="finding.attribute_id" class="text-weight-medium">{{ attributeName(finding.attribute_id) }} ({{ finding.values?.join(', ') || 'no value' }}): </span>
        {{ finding.reason }}
        <span v-if="finding.suggestion"> Might fit better: <span class="text-weight-medium">{{ finding.suggestion }}</span>.</span>
      </div>
      <q-btn flat round dense size="xs" icon="close" aria-label="Dismiss for this session" data-testid="check-finding-dismiss" @click="emit('dismiss', finding.key)">
        <q-tooltip>Dismiss for this session</q-tooltip>
      </q-btn>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { Attribute } from 'src/generated/api'
import type { QueuedFinding } from './useAnnotationCheck'

/**
 * The quality check's findings about the open annotation (#980), above its controls in the
 * *Annotation* panel: why a review is suggested, and steps through the queue. The user acts with
 * the controls below; nothing here changes the annotation.
 */
const props = defineProps<{
  findings: QueuedFinding[]
  changed: boolean
  /** Another annotation has a finding left to review. */
  hasNext: boolean
  attributes: Attribute[]
}>()

const emit = defineEmits<{
  dismiss: [key: string]
  next: []
  back: []
}>()

const attributeName = (id: string) => props.attributes.find(a => a.id === id)?.name ?? 'Attribute'
</script>

<style scoped>
.check-finding {
  background: #fff8e1;
  border-left: 3px solid #f2a900;
  border-radius: 4px;
  padding: 4px 8px;
  margin-bottom: 8px;
}
</style>
