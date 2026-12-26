<template>
  <!-- What the source says about an identity; a missing field is normal and left out. -->
  <div class="entity-card" data-testid="entity-card">
    <component :is="heading" class="entity-card__name">
      <router-link v-if="to" :to="to">{{ entityName(entity) }}</router-link>
      <template v-else>{{ entityName(entity) }}</template>
    </component>
    <div v-if="facts" class="entity-card__facts" data-testid="entity-facts">{{ facts }}</div>
    <div v-if="aliases.length" class="entity-card__aliases" data-testid="entity-aliases">Also: {{ aliases.join(', ') }}</div>
    <p v-if="entity.description" class="entity-card__description" data-testid="entity-description">{{ entity.description }}</p>
    <div v-if="links.length" class="entity-card__links" data-testid="entity-authorities">
      <a v-for="link in links" :key="link.label" :href="link.href" target="_blank" rel="noopener noreferrer">
        {{ link.label }}: {{ link.id }}<q-icon name="open_in_new" size="14px" class="q-ml-xs" aria-hidden="true" />
        <span class="sr-only">(opens in a new tab)</span>
      </a>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import type { EntityItem } from 'src/generated/api'
import { authorityLinks, entityName, lifeYears, typeLabel } from './entityPresentation'

const props = withDefaults(defineProps<{
  entity: EntityItem
  /** Where the name leads; plain text without it. */
  to?: RouteLocationRaw | null
  heading?: 'h1' | 'h2' | 'h3'
}>(), { to: null, heading: 'h2' })

const facts = computed(() => [typeLabel(props.entity.type), lifeYears(props.entity)].filter(Boolean).join(' · '))
const aliases = computed(() => props.entity.aliases ?? [])
const links = computed(() => authorityLinks(props.entity))
</script>

<style scoped lang="scss">
.entity-card__name {
  margin: 0;
  font-size: 1.1rem;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: normal;
  overflow-wrap: anywhere;
}

h1.entity-card__name {
  font-size: 1.75rem;
}

.entity-card__name a,
.entity-card__links a {
  color: var(--q-primary);
}

.entity-card__facts,
.entity-card__aliases {
  color: #4a5568;
}

.entity-card__description {
  margin: 4px 0 0;
  max-width: 80ch;
}

.entity-card__links {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin-top: 4px;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
