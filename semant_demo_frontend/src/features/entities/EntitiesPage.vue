<template>
  <!-- A minimal way to an identity (#948), linked from no menu until the identity selector of
       Explore (#996) exists. -->
  <div class="entities-page">
    <h1 class="entities-page__title">Identities</h1>
    <p class="entities-page__scope">People recognised in the texts of the corpus and told apart from others of the same name.</p>
    <form role="search" class="entities-page__search" @submit.prevent="find">
      <q-input
        v-model="typed" class="col" outlined dense clearable label="Name, alias or description" maxlength="200"
        hint="Whole words; case and diacritics do not matter" data-testid="entity-search" @clear="open('')"
      />
      <!-- Not in the field's slot: Quasar cancels clicks there, and with them the submit. -->
      <q-btn type="submit" unelevated no-caps color="primary" label="Find" class="entities-page__find" />
    </form>

    <PagedList
      class="q-mt-md" :page="page" :total="data?.total ?? null" :shown="data?.items.length ?? 0" :limit="limit"
      :loading="isFetching && isPlaceholderData" :error="message" @page="open(words, $event)" @retry="refetch()"
    >
      <template #empty>{{ words ? `No identity matches “${words}”.` : 'This corpus has no identities yet.' }}</template>
      <template #total>{{ total }}, {{ words ? 'best match first' : 'by name' }}.</template>
      <ul class="entities" data-testid="entities">
        <li v-for="entity in data?.items" :key="entity.id">
          <EntityCard :entity="entity" :to="entityLink(entity.id)" />
        </li>
      </ul>
    </PagedList>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiErrorMessage, errorStatus } from 'src/shared/api'
import EntityCard from './EntityCard.vue'
import PagedList from './PagedList.vue'
import { MAX_FOUND, MAX_ROWS, entityLink, pageOf } from './entityLink'
import { useEntitySearch } from './useEntities'

const route = useRoute()
const router = useRouter()

// The search is in the URL: a reload and browser back from an identity find it again.
const words = computed(() => typeof route.query.q === 'string' ? route.query.q.trim() : '')
const limit = computed(() => words.value ? MAX_FOUND : MAX_ROWS)
const page = computed(() => pageOf(route.query.page, limit.value))
const typed = ref(words.value)
watch(words, (value) => { typed.value = value })

const { data, error, isFetching, isPlaceholderData, refetch } = useEntitySearch(words, page)
const total = computed(() => {
  const n = data.value?.total ?? 0
  return `${new Intl.NumberFormat('en').format(n)} ${n === 1 ? 'identity' : 'identities'}`
})

const FAILED = 'The identities could not be loaded.'
const message = ref('')
watch(error, async (failure) => {
  message.value = failure ? FAILED : ''
  if (errorStatus(failure) !== 400) return // a refused search says why
  const detail = await apiErrorMessage(failure, FAILED)
  if (error.value === failure) message.value = detail
}, { immediate: true })

function open (q: string, nextPage = 1) {
  void router.push({ name: 'entities', query: { ...(q ? { q } : {}), ...(nextPage > 1 ? { page: String(nextPage) } : {}) } })
}
const find = () => open((typed.value ?? '').trim())
</script>

<style scoped lang="scss">
.entities-page {
  padding: 24px;
  max-width: 1000px;
  margin: 0 auto;
}

.entities-page__title {
  font-size: 1.75rem;
  font-weight: 600;
  line-height: 1.2;
  margin: 0 0 8px;
}

.entities-page__scope {
  color: #4a5568;
}

.entities-page__search {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.entities-page__find {
  height: 40px;
}

.entities {
  list-style: none;
  margin: 0;
  padding: 0;
}

.entities > li {
  padding: 12px 8px;
  border-bottom: 1px solid rgba(0, 0, 0, 0.12);
}

@media (max-width: 599px) {
  .entities-page {
    padding: 16px;
  }
}
</style>
