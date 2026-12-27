<template>
  <!-- Chooses people of the corpus by typing a name (#996). The model is their ids; the names of
       those already chosen come from the page, which may hold them by id only. -->
  <q-select
    ref="field"
    :model-value="chosen" :options="options" :label="label" outlined dense multiple use-chips use-input
    option-value="id" option-label="name" input-debounce="300" :max-values="MAX_IDS"
    data-testid="entity-select" @filter="search" @update:model-value="choose"
  >
    <template #prepend><q-icon name="person_search" /></template>
    <template #before-options>
      <q-item-label v-if="options.length" header class="q-py-xs text-caption" data-testid="entity-select-scope">
        Mentions are counted over the whole corpus.
      </q-item-label>
    </template>
    <template #option="{ itemProps, opt }">
      <q-item v-bind="itemProps" data-testid="entity-option">
        <q-item-section>
          <q-item-label>{{ opt.name }}</q-item-label>
          <q-item-label v-if="opt.entity.description" caption lines="2">{{ opt.entity.description }}</q-item-label>
          <q-item-label caption>{{ figures(opt.entity) }}</q-item-label>
        </q-item-section>
      </q-item>
    </template>
    <template #after-options>
      <!-- People of one name cannot be narrowed by it, so the rest can be read too. -->
      <q-item v-if="more" clickable :disable="loadingMore" data-testid="entity-select-more" @click="showMore">
        <q-item-section>
          <q-item-label class="text-primary">Show more ({{ counted(more, 'more person', 'more people') }})</q-item-label>
          <q-item-label caption :class="{ 'text-negative': moreError }">
            {{ moreError || 'Or type more of the name, or a word of the description.' }}
          </q-item-label>
        </q-item-section>
      </q-item>
    </template>
    <template #no-option>
      <q-item>
        <q-item-section :class="error ? 'text-negative' : 'text-grey-8'" data-testid="entity-select-note">{{ note }}</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { useQueryClient } from '@tanstack/vue-query'
import { QSelect } from 'quasar'
import type { EntityItem } from 'src/generated/api'
import { apiErrorMessage, useApi } from 'src/shared/api'
import { SHARED_QUERY } from 'src/shared/query'
import { counted, mentionYears, nameWithYears } from './entityPresentation'
import { MAX_IDS } from './usePeople'

const props = withDefaults(defineProps<{
  modelValue: readonly string[]
  /** The name of a chosen id, as far as it is known. */
  nameOf:(id: string) => string
  label?: string
}>(), { label: 'People' })
/** `chosen`: what is known of a chosen identity, before its id is in the model. */
const emit = defineEmits<{ 'update:modelValue': [ids: string[]], chosen: [entity: EntityItem] }>()

/** Candidates read at once. */
const SHOWN = 20
const MIN_LETTERS = 2

interface Option { id: string, name: string, entity?: EntityItem }

const field = ref<InstanceType<typeof QSelect> | null>(null)
const options = shallowRef<Option[]>([])
const more = ref(0)
const loadingMore = ref(false)
const moreError = ref('')
const error = ref('')
const typed = ref('')
const chosen = computed<Option[]>(() => props.modelValue.map(id => ({ id, name: props.nameOf(id) })))
const note = computed(() => {
  if (error.value) return error.value
  if (typed.value.length < MIN_LETTERS) return 'Type at least 2 letters of a name.'
  return `No person matches “${typed.value}”.`
})

const api = useApi().default
const client = useQueryClient()

const candidates = (words: string, offset: number) => client.fetchQuery({
  queryKey: ['entities', 'candidates', words, offset],
  queryFn: ({ signal }) => api.listEntitiesApiEntitiesGet(
    { q: words, type: 'person', prefix: true, figures: true, limit: SHOWN, offset }, { signal }),
  meta: SHARED_QUERY
})
const optionOf = (entity: EntityItem): Option => ({ id: entity.id, name: nameWithYears(entity), entity })

// Quasar ignores the `update` of a search that a later one has replaced.
async function search (text: string, update: (callback: () => void) => void) {
  const words = text.trim()
  let found: { items: EntityItem[], total: number } = { items: [], total: 0 }
  let failed = ''
  if (words.length >= MIN_LETTERS) {
    try {
      found = await candidates(words, 0)
    } catch (e) {
      failed = await apiErrorMessage(e, 'People could not be searched. Type again to retry.')
    }
  }
  update(() => {
    typed.value = words
    error.value = failed
    more.value = found.total - found.items.length
    moreError.value = ''
    options.value = found.items.map(optionOf)
  })
}

async function showMore () {
  const shown = options.value
  loadingMore.value = true
  moreError.value = ''
  try {
    const next = await candidates(typed.value, shown.length)
    if (options.value !== shown) return // another name was typed meanwhile
    options.value = [...shown, ...next.items.map(optionOf)]
    more.value = next.items.length ? Math.max(0, next.total - options.value.length) : 0
  } catch (e) {
    const failed = await apiErrorMessage(e, 'More people could not be loaded. Click to retry.')
    if (options.value === shown) moreError.value = failed
  } finally {
    loadingMore.value = false
  }
}

/** "13 mentions, published 1851–1860": what tells people of the same name apart. */
function figures (entity: EntityItem): string {
  return [counted(entity.mentionCount ?? 0, 'mention'), mentionYears(entity)].filter(Boolean).join(', ')
}

function choose (selected: Option[] | null) {
  const list = selected ?? []
  for (const option of list) if (option.entity) emit('chosen', option.entity)
  if (list.length > props.modelValue.length) field.value?.updateInputValue('')
  emit('update:modelValue', list.map(option => option.id))
}
</script>
