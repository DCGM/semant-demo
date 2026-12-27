<template>
  <!-- One identity of the corpus (#948): what its source says, a summary of its mentions, and
       the ways to them. Public, no sign-in needed. -->
  <div class="entity-page">
    <BackLink :to="{ name: 'entities' }" label="Identities" aria-label="Back to identities" />

    <div v-if="notFound" role="alert" data-testid="entity-not-found">
      <h1 class="entity-page__title">Identity not available</h1>
      <p>There is no identity with this address. It may have been removed or replaced by a later import.</p>
    </div>
    <div v-else-if="error" class="entity-page__state text-negative" role="alert" data-testid="entity-error">
      <span>The identity could not be loaded.</span>
      <q-btn outline dense no-caps color="primary" icon="refresh" label="Retry" class="q-px-sm" @click="refetch()" />
    </div>
    <div v-else-if="!entity" class="entity-page__state" role="status">
      <q-spinner size="32px" color="primary" /><span>Loading the identity…</span>
    </div>

    <template v-else>
      <EntityCard :entity="entity" heading="h1" />

      <section class="entity-page__summary" aria-label="Summary of the mentions" data-testid="entity-summary">
        <p v-if="entity.mentionCount" class="q-mb-xs">
          <strong>{{ counted(entity.mentionCount, 'mention') }}</strong> in
          <strong>{{ entity.complete ? '' : 'at least ' }}{{ counted(entity.documentCount, 'document') }}</strong><template v-if="years">, {{ years }}</template>.
          <span class="text-grey-8">Counted over the whole corpus, also documents that are not public; the lists below show public ones only.</span>
        </p>
        <p v-else class="q-mb-xs">No mention of this identity is known in the corpus.</p>
        <q-btn
          v-if="entity.mentionCount && searchFilters?.entities !== false"
          outline no-caps color="primary" icon="search" label="Search with this person" class="q-my-sm"
          :to="entitySearchLink(entityId)" data-testid="entity-search"
        />
        <div v-if="entity.nameVariants.length" class="entity-page__variants" data-testid="entity-variants">
          <span class="text-grey-8">As written in the documents:</span>
          <span v-for="variant in entity.nameVariants" :key="variant.text" class="entity-page__variant">
            {{ oneLine(variant.text) }} <span class="text-grey-8">({{ variant.count }})</span>
          </span>
        </div>
      </section>

      <q-tabs
        :model-value="tab" align="left" no-caps dense active-color="primary" indicator-color="primary"
        class="q-mt-md" @update:model-value="show($event)"
      >
        <q-tab name="mentions" label="Mentions" />
        <q-tab name="documents" label="Documents" />
      </q-tabs>
      <q-separator />
      <component
        :is="tab === 'documents' ? EntityDocuments : EntityMentions" :key="`${entityId}:${tab}`"
        :entity-id="entityId" :page="page" :all-mentions="entity.mentionCount" @page="show(tab, $event)"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, toRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorStatus } from 'src/shared/api'
import BackLink from 'src/shared/ui/BackLink.vue'
import EntityCard from './EntityCard.vue'
import EntityDocuments from './EntityDocuments.vue'
import EntityMentions from './EntityMentions.vue'
import { counted, mentionYears, oneLine } from './entityPresentation'
import { useSearchFilters } from 'src/features/search/useSearchFilters'
import { entityLink, entitySearchLink, entityTab, pageOf, type EntityTab } from './entityLink'
import { useEntityDetail } from './useEntities'

const props = defineProps<{ entityId: string }>()
const route = useRoute()
const router = useRouter()

const { data: entity, error, refetch } = useEntityDetail(toRef(props, 'entityId'))
const notFound = computed(() => errorStatus(error.value) === 404)

// The tab and its page are in the URL, so browser back, a reload and the reader's back link find them.
const tab = computed(() => entityTab(route.query.tab))
const page = computed(() => pageOf(route.query.page))
function show (next: EntityTab, nextPage = 1) {
  void router.push(entityLink(props.entityId, next, nextPage))
}

const years = computed(() => entity.value ? mentionYears(entity.value) : '')

// Offered unless the server says that this corpus database cannot filter by identity.
const { data: searchFilters } = useSearchFilters()
</script>

<style scoped lang="scss">
.entity-page {
  padding: 24px;
  max-width: 1200px;
  margin: 0 auto;
}

.entity-page__title {
  font-size: 1.75rem;
  font-weight: 600;
  line-height: 1.2;
  margin: 0 0 8px;
}

.entity-page__state {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 24px 0;
}

.entity-page__summary {
  margin-top: 16px;
}

.entity-page__variants {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 12px;
}

@media (max-width: 599px) {
  .entity-page {
    padding: 16px;
  }
}
</style>
