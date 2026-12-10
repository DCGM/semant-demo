<template>
  <q-page class="q-pa-md">
    <article class="about-content">
      <header class="row items-center no-wrap q-mb-md">
        <img :src="semantLogo" alt="" class="about-logo q-mr-md" />
        <div>
          <h1 class="text-h5 q-my-none">About semANT demo</h1>
          <div class="text-subtitle2 text-grey-7">
            Semantic exploration of digitised Czech cultural-heritage texts
          </div>
        </div>
      </header>

      <p>
        semANT demo helps you find, read and organise passages in a large corpus of digitised
        historical documents. It combines full-text and meaning-based (vector) search with
        AI-generated summaries, answers to questions and suggestions for tagging text.
      </p>

      <p>
        New to semANT? <router-link :to="{ name: 'help' }">Help</router-link> explains how to
        search, read and organise the texts step by step; it works without signing in.
      </p>

      <h2 class="text-h6 q-mb-sm">What you can do</h2>
      <ul class="about-features">
        <li>
          <strong><router-link :to="{ name: 'search' }">Document search</router-link></strong>:
          find passages by words or by meaning, filter them by metadata and, when signed in, by your
          collections, and get short summaries of the results.
        </li>
        <li>
          <strong><router-link :to="{ name: 'rag' }">Chat Assistant</router-link></strong>:
          ask questions and get answers drawn from the corpus, with citations of their sources.
        </li>
        <li>
          <strong>
            <router-link v-if="signedIn" :to="{ name: 'collections' }">Collections</router-link>
            <template v-else>Collections</template>
          </strong>:
          gather documents into your own collections and share them with other users{{ signInNote }}.
        </li>
        <li>
          <strong>Annotations</strong>: tag passages in the documents of a collection by hand or
          review the tags the AI suggests, with its reasons{{ signInNote }}.
        </li>
        <li>
          <strong><router-link :to="{ name: 'corpus' }">Corpus overview</router-link></strong>:
          see how many documents the corpus holds, by publication year, source library and language.
        </li>
      </ul>

      <h2 class="text-h6 q-mb-sm">The project</h2>
      <p>
        semANT demo is developed within the NAKI III programme project
        <strong>DH23P03OVV060</strong> by a consortium of
        <strong>Brno University of Technology</strong>, the <strong>Moravian Library</strong>
        and <strong>Masaryk University</strong>.
      </p>

      <h2 class="text-h6 q-mb-sm">More information</h2>
      <p>
        Technical details, documentation and source code are in the
        <a :href="readmeUrl" target="_blank" rel="noopener noreferrer">project README on GitHub</a>.
      </p>
      <p class="text-caption text-grey-7">Built with FastAPI · Weaviate · Vue 3 · Quasar</p>
    </article>
  </q-page>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import semantLogo from 'src/assets/semant-logo.png'
import { useUserStore } from 'src/features/auth/userStore'

const userStore = useUserStore()
// A stored session still being verified counts as signed in, as in the navigation (MainLayout).
const signedIn = computed(() => userStore.isLoggedIn || userStore.awaitingVerification)
const signInNote = computed(() => signedIn.value ? '' : ' (for signed-in users only)')

const readmeUrl = 'https://github.com/DCGM/semant-demo#readme'
</script>

<style scoped>
.about-content {
  max-width: 760px;
  margin: 0 auto;
  overflow-wrap: anywhere;
}

.about-logo {
  height: 56px;
  width: auto;
  flex-shrink: 0;
}

.about-features {
  padding-left: 1.25rem;
}

.about-features li {
  margin-bottom: 0.5rem;
}
</style>
