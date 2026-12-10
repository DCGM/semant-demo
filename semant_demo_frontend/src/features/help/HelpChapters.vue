<template>
  <nav aria-label="Help chapters" class="help-chapters" data-testid="help-chapters">
    <router-link
      :to="{ name: 'help' }"
      class="help-chapters__home"
      :aria-current="!currentId ? 'page' : undefined"
    >Help contents</router-link>
    <div v-for="group in groups" :key="group.name" class="help-chapters__group">
      <div :id="groupLabelId(group.name)" class="help-chapters__group-name">{{ group.name }}</div>
      <ul :aria-labelledby="groupLabelId(group.name)">
        <li v-for="article in group.articles" :key="article.id">
          <router-link
            :to="{ name: 'help', params: { articleId: article.id } }"
            class="help-chapters__link"
            :aria-current="article.id === currentId ? 'page' : undefined"
          >{{ article.title }}</router-link>
        </li>
      </ul>
    </div>
  </nav>
</template>

<script setup lang="ts">
import type { HelpGroup } from './manual'

defineProps<{
  groups: HelpGroup[]
  /** The article shown, for `aria-current`. */
  currentId: string | null
}>()

const groupLabelId = (name: string) => `help-group-${name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
</script>

<style scoped>
.help-chapters ul {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
}

.help-chapters__group-name {
  margin: 12px 0 4px;
  color: #5f6368;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.help-chapters__home,
.help-chapters__link {
  display: block;
  padding: 6px 10px;
  border-radius: 4px;
  color: #3c4043;
  text-decoration: none;
}

.help-chapters__home {
  font-weight: 500;
}

.help-chapters__home:hover,
.help-chapters__link:hover {
  background: #f1f3f4;
}

.help-chapters__home:focus-visible,
.help-chapters__link:focus-visible {
  outline: 2px solid #1a73e8;
  outline-offset: 1px;
}

.help-chapters [aria-current='page'] {
  background: #e8f0fe;
  color: #1a73e8;
  font-weight: 600;
}
</style>
