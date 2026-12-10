<template>
  <q-page class="help-page q-pa-md">
    <div class="help-layout">
      <aside class="help-aside">
        <form role="search" class="q-mb-md" @submit.prevent>
          <q-input
            :model-value="searchText"
            type="search"
            dense
            outlined
            clearable
            autocomplete="off"
            placeholder="Search Help"
            aria-label="Search Help"
            data-testid="help-search"
            @update:model-value="onSearchInput"
          >
            <template #prepend><q-icon name="search" /></template>
          </q-input>
        </form>
        <q-expansion-item
          v-if="$q.screen.lt.md"
          v-model="chaptersOpen"
          dense
          dense-toggle
          icon="menu_book"
          label="Chapters"
          header-class="help-chapters-toggle"
          data-testid="help-chapters-toggle"
        >
          <HelpChapters :groups="manual.groups" :current-id="article?.id ?? null" />
        </q-expansion-item>
        <HelpChapters v-else :groups="manual.groups" :current-id="article?.id ?? null" />
      </aside>

      <div class="help-main">
        <!-- Search results replace the contents while the query is not empty. -->
        <template v-if="!articleId && query">
          <h1 class="help-title">Search Help</h1>
          <p role="status" class="text-grey-8" data-testid="help-search-status">{{ resultStatus }}</p>
          <ol v-if="results.length" class="help-results" data-testid="help-results">
            <li v-for="result in results" :key="`${result.article.id}#${result.section ?? ''}`">
              <router-link :to="helpRoute(result.article.id, result.section)" class="help-results__link">
                <span class="help-results__title">{{ result.heading }}</span>
                <span v-if="result.section" class="help-results__article"> — {{ result.article.title }}</span>
              </router-link>
              <p class="help-results__snippet">
                <template v-for="(part, index) in result.snippet" :key="index">
                  <mark v-if="part.match">{{ part.text }}</mark>
                  <template v-else>{{ part.text }}</template>
                </template>
              </p>
            </li>
          </ol>
          <p v-else>
            Try other or fewer words, or browse the <router-link :to="{ name: 'help' }">Help contents</router-link>.
          </p>
        </template>

        <article v-else-if="article" class="help-article" data-testid="help-article">
          <!-- Safe HTML of the bundled manual (manual.ts renderArticle); its Help links navigate in-app. -->
          <div ref="articleBody" class="help-article__body" @click="onArticleClick" v-html="html" />
          <nav v-if="previous || next" class="help-article__pager" aria-label="Previous and next articles">
            <router-link v-if="previous" :to="helpRoute(previous.id)" class="help-article__previous">
              <q-icon name="arrow_back" aria-hidden="true" /> {{ previous.title }}
            </router-link>
            <q-space />
            <router-link v-if="next" :to="helpRoute(next.id)" class="help-article__next">
              {{ next.title }} <q-icon name="arrow_forward" aria-hidden="true" />
            </router-link>
          </nav>
        </article>

        <section v-else-if="articleId" data-testid="help-not-found">
          <h1 class="help-title">Help article not found</h1>
          <p>
            There is no Help article “{{ articleId }}”. It may have been renamed or removed. Search
            Help above or open the <router-link :to="{ name: 'help' }">Help contents</router-link>.
          </p>
        </section>

        <section v-else data-testid="help-contents">
          <h1 class="help-title">Help</h1>
          <p class="help-lead">
            How to find, read and organise historical texts in semANT. Help is part of this version
            of the application: it works without signing in.
          </p>
          <section v-for="group in manual.groups" :key="group.name" class="q-mb-lg">
            <h2 class="help-contents__group">{{ group.name }}</h2>
            <ul class="help-contents__list">
              <li v-for="item in group.articles" :key="item.id">
                <router-link :to="helpRoute(item.id)" class="help-contents__link">{{ item.title }}</router-link>
                <p v-if="summaries[item.id]" class="help-contents__summary">{{ summaries[item.id] }}</p>
              </li>
            </ul>
          </section>
        </section>
      </div>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useQuasar } from 'quasar'
import { useRoute, useRouter } from 'vue-router'
import HelpChapters from './HelpChapters.vue'
import { articleHtml, manual } from './content'
import { helpRoute } from './helpLinks'
import { searchHelp } from './helpSearch'
import { findArticle } from './manual'
import { SECTION_OFFSET } from 'src/router/keptPages'
import { plural } from 'src/shared/plural'

const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const articleBody = ref<HTMLElement | null>(null)

// On a phone the chapters fold away again once one is chosen, so the article is in view.
const chaptersOpen = ref(false)

const articleId = computed(() => typeof route.params.articleId === 'string' ? route.params.articleId : '')
const article = computed(() => articleId.value ? findArticle(manual, articleId.value) : undefined)
const html = computed(() => article.value ? articleHtml(article.value) : '')
const position = computed(() => article.value ? manual.articles.indexOf(article.value) : -1)
const previous = computed(() => position.value > 0 ? manual.articles[position.value - 1] : undefined)
const next = computed(() => position.value >= 0 ? manual.articles[position.value + 1] : undefined)

// A former id (alias) opens the article under its current id, keeping the section.
watch(article, (found) => {
  if (found && found.id !== articleId.value) {
    void router.replace({ name: 'help', params: { articleId: found.id }, hash: route.hash })
  }
}, { immediate: true })

const query = computed(() => typeof route.query.q === 'string' ? route.query.q.trim() : '')
const searchText = ref(typeof route.query.q === 'string' ? route.query.q : '')
watch(() => route.query.q, (q) => {
  const value = typeof q === 'string' ? q : ''
  if (value.trim() !== searchText.value.trim()) searchText.value = value
})
const results = computed(() => searchHelp(manual.articles, query.value))
const resultStatus = computed(() => results.value.length
  ? `${plural(results.value.length, 'section')} ${results.value.length === 1 ? 'matches' : 'match'} “${query.value}”.`
  : `No Help section matches “${query.value}”.`)

// Typing searches at once: on the contents its query replaces the last one, from an article
// it opens the results as a new history entry (Back returns to the article).
function onSearchInput (value: string | number | null) {
  searchText.value = value === null ? '' : String(value)
  const q = searchText.value.trim()
  if (!articleId.value) void router.replace({ name: 'help', query: q ? { q: searchText.value } : {} })
  else if (q) void router.push({ name: 'help', query: { q: searchText.value } })
}

/** The first paragraph of each article, for the contents. */
const summaries = computed<Record<string, string>>(() => Object.fromEntries(manual.articles.map((item) => {
  const opening = item.sections[0]?.id === null ? item.sections[0].text : ''
  return [item.id, opening.length > 180 ? `${opening.slice(0, opening.lastIndexOf(' ', 180))} …` : opening]
})))

/** The article's heading `hash` names (the router's decoded fragment), or its title without one. */
function targetOf (hash: string): HTMLElement | null {
  const body = articleBody.value
  if (!body) return null
  if (!hash) return body.querySelector('h1')
  const id = hash.slice(1).toLowerCase()
  return Array.from(body.querySelectorAll<HTMLElement>('[id]')).find((element) => element.id === id) ?? null
}

function scrollToSection (element: HTMLElement) {
  window.scrollTo({ top: element.getBoundingClientRect().top + window.scrollY - SECTION_OFFSET })
}

// Arriving at an article or a section moves the focus to its heading (without scrolling: the
// router's scroll behavior places it), so keyboard and screen-reader users continue there.
watch(() => [articleId.value, route.hash], async () => {
  chaptersOpen.value = false
  await nextTick()
  targetOf(route.hash)?.focus({ preventScroll: true })
})

// A direct link or a reload: the section did not exist yet when the router scrolled.
onMounted(async () => {
  await nextTick()
  const target = route.hash ? targetOf(route.hash) : null
  if (target) scrollToSection(target)
})

// The article's links to Help navigate in-app; a modified click (new tab) is left to the browser.
function onArticleClick (event: MouseEvent) {
  const link = (event.target as HTMLElement | null)?.closest('a[data-help-link]')
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  const target = router.resolve((link.getAttribute('href') ?? '').replace(/^#/, ''))
  if (target.fullPath !== route.fullPath) {
    void router.push(target)
    return
  }
  // The same section again: the router does not navigate, so scroll and focus here.
  const element = targetOf(route.hash)
  if (element) {
    scrollToSection(element)
    element.focus({ preventScroll: true })
  }
}
</script>

<style scoped>
.help-layout {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 40px;
  max-width: 1200px;
  margin: 0 auto;
}

.help-aside {
  position: sticky;
  top: 80px;
  align-self: start;
  max-height: calc(100vh - 96px);
  overflow-y: auto;
}

.help-main {
  max-width: 760px;
  min-width: 0;
  line-height: 1.6;
}

.help-title {
  font-size: 2rem;
  line-height: 1.25;
  font-weight: 500;
  margin: 0 0 16px;
}

.help-lead {
  font-size: 1.1rem;
  color: #3c4043;
}

.help-contents__group {
  font-size: 1.25rem;
  font-weight: 500;
  line-height: 1.4;
  margin: 24px 0 8px;
}

.help-contents__list,
.help-results {
  list-style: none;
  margin: 0;
  padding: 0;
}

.help-contents__list li,
.help-results li {
  margin-bottom: 16px;
}

.help-contents__link,
.help-results__link {
  font-size: 1.05rem;
  font-weight: 500;
}

.help-contents__summary,
.help-results__snippet {
  margin: 2px 0 0;
  color: #5f6368;
}

.help-results__article {
  color: #5f6368;
  font-weight: 400;
}

.help-results mark {
  background: #fde293;
  color: inherit;
}

.help-article__body :deep(h1) {
  font-size: 2rem;
  line-height: 1.25;
  font-weight: 500;
  margin: 0 0 16px;
}

.help-article__body :deep(h2) {
  font-size: 1.5rem;
  line-height: 1.3;
  font-weight: 500;
  margin: 32px 0 8px;
}

.help-article__body :deep(h3) {
  font-size: 1.2rem;
  line-height: 1.35;
  font-weight: 500;
  margin: 24px 0 8px;
}

.help-article__body :deep(h1),
.help-article__body :deep(h2),
.help-article__body :deep(h3),
.help-article__body :deep(h4) {
  letter-spacing: normal;
  scroll-margin-top: 80px;
}

.help-article__body :deep(p) {
  margin: 0 0 12px;
}

.help-article__body :deep(ul),
.help-article__body :deep(ol) {
  margin: 0 0 16px;
  padding-left: 1.5em;
}

.help-article__body :deep(li) {
  margin-bottom: 4px;
}

.help-main :deep(a) {
  color: #1a73e8;
}

.help-article__body :deep(img) {
  max-width: 100%;
  height: auto;
  border: 1px solid #dadce0;
}

.help-article__body :deep(code) {
  background: #f1f3f4;
  padding: 0 4px;
  border-radius: 3px;
}

.help-article__body :deep(table) {
  border-collapse: collapse;
  display: block;
  overflow-x: auto;
}

.help-article__body :deep(th),
.help-article__body :deep(td) {
  border: 1px solid #dadce0;
  padding: 4px 8px;
  text-align: left;
}

.help-article__body :deep(blockquote) {
  margin: 16px 0;
  padding: 4px 16px;
  border-left: 4px solid #1a73e8;
  background: #f8f9fa;
}

.help-article__pager {
  display: flex;
  gap: 16px;
  margin-top: 40px;
  padding-top: 16px;
  border-top: 1px solid #dadce0;
}

.help-main :deep(a:focus-visible) {
  outline: 2px solid #1a73e8;
  outline-offset: 2px;
}

@media (max-width: 1023px) {
  .help-layout {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }

  .help-aside {
    position: static;
    max-height: none;
    overflow: visible;
  }

  .help-title,
  .help-article__body :deep(h1) {
    font-size: 1.6rem;
  }
}
</style>
