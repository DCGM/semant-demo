<template>
  <q-page class="q-pt-sm">
    <div class="collection-topbar q-px-md q-pb-xs">
      <div class="collection-header">
        <BackLink :to="{ name: 'collections' }" label="Collections" aria-label="Back to collections" />
        <div class="collection-title-row">
          <button
            v-if="activeCollectionColor"
            type="button"
            class="collection-color-button"
            aria-label="Edit collection color"
            :disabled="!rights.editMetadata"
            @click="openCollectionColorPicker"
          >
            <span
              class="collection-color-dot"
              :style="{ backgroundColor: activeCollectionColor }"
              aria-label="Collection color"
            />
            <q-tooltip v-if="rights.editMetadata">Click to edit color</q-tooltip>
          </button>
          <q-dialog v-model="showColorPicker">
            <q-card>
              <q-card-section>
                <q-color v-model="tempColor" format="hex" />
              </q-card-section>
              <q-card-section align="right">
                <q-btn
                  flat
                  label="Cancel"
                  color="primary"
                  :disable="isSavingColor"
                  @click="closeColor"
                />
                <q-btn
                  unelevated
                  label="Confirm"
                  color="primary"
                  :loading="isSavingColor"
                  :disable="isSavingColor"
                  @click="submitColorEdit"
                />
              </q-card-section>
            </q-card>
          </q-dialog>
          <q-input
            v-if="isEditingName"
            v-model="editableCollectionName"
            dense
            outlined
            autofocus
            class="collection-title-input"
            :disable="isSavingName"
            @keyup.enter="submitNameEdit"
          >
            <template #append>
              <q-btn
                flat
                round
                dense
                icon="check"
                color="positive"
                :disable="isNameSaveDisabled"
                :loading="isSavingName"
                @click="submitNameEdit"
              />
              <q-btn
                flat
                round
                dense
                icon="close"
                color="negative"
                :disable="isSavingName"
                @click="cancelNameEdit"
              />
            </template>
          </q-input>
          <!-- A long name is cut off with an ellipsis (#479), so the tooltips show it whole.
               Only the owner gets a button: a disabled one would never show its tooltip. -->
          <button
            v-else-if="activeCollectionLabel && rights.editMetadata"
            type="button"
            class="collection-title-button"
            @click="startNameEdit"
          >
            <h1 class="collection-page-title">{{ activeCollectionLabel }}</h1>
            <q-tooltip>{{ activeCollectionLabel }}<br>Click to edit</q-tooltip>
          </button>
          <h1 v-else class="collection-page-title">
            {{ activeCollectionLabel }}
            <q-tooltip v-if="activeCollectionLabel">{{ activeCollectionLabel }}</q-tooltip>
          </h1>
          <!-- Its place is kept while the collection loads (hidden, not removed): appearing must
               not move the page below, whose rows may already be measured or scrolled. -->
          <q-btn
            :class="{ 'collection-explore-button--pending': !collectionLoaded }"
            :disable="!collectionLoaded"
            :aria-hidden="!collectionLoaded"
            outline
            dense
            no-caps
            color="primary"
            icon="travel_explore"
            label="Explore"
            aria-label="Explore this collection"
            class="collection-explore-button"
            data-testid="explore-collection"
            @click="exploreThisCollection"
          >
            <q-tooltip>Search, filter and chart the documents of this collection in Explore</q-tooltip>
          </q-btn>
          <q-btn
            flat
            round
            dense
            color="primary"
            icon="help_outline"
            :aria-label="collectionHelpTopic === 'annotations' ? 'Help with annotations' : 'Help with collections'"
            data-testid="collection-help"
            :to="helpTopicRoute(collectionHelpTopic)"
          >
            <q-tooltip>{{ collectionHelpTopic === 'annotations' ? 'Annotate and compare evidence' : 'Build and share a collection' }}</q-tooltip>
          </q-btn>
        </div>
      </div>

      <q-tabs
        indicator-color="primary"
        active-class="active-tab text-primary"
        narrow-indicator
        inline-label
        outside-arrows
        class="collection-tabs"
        align="justify"
        >
        <q-route-tab
          name="overview"
          label="Overview"
          icon="dashboard"
          :to="{ name: 'collectionOverview' }"
        />
        <q-separator vertical size="1.8px" inset />
        <q-route-tab
          name="documents_tagging"
          label="Documents & tagging"
          icon="library_books"
          :to="{ name: 'collectionDocumentsTagging' }"
        />
        <q-separator vertical size="1.8px" inset />
        <q-route-tab
          name="annotations"
          label="Annotations"
          icon="format_quote"
          :to="{ name: 'collectionAnnotations' }"
        />
        <q-separator vertical size="1.8px" inset />
        <!-- Leads to the part shown, so the tab stays active on either of its routes; from another tab it opens Tags. -->
        <q-route-tab
          name="tags"
          label="Tags & attributes"
          icon="label"
          :to="{ name: $route.name === 'collectionAttributes' ? 'collectionAttributes' : 'collectionTags' }"
        />
        <q-separator vertical size="1.8px" inset />
        <q-route-tab
          name="members"
          label="Members"
          icon="people"
          :to="{ name: 'collectionMembers' }"
        />
      </q-tabs>
    </div>

    <q-separator spaced="sm" size="1.7px" />
    <router-view />

    <!-- AI Chat about the collection (#247), on every tab but Annotations, which has its own
         annotation chat until the two are joined. fill: the conversation scrolls; the
         controls and the question input stay in view. -->
    <RightSidebarPanel
      v-if="collectionChatShown"
      :id="COLLECTION_CHAT_PANEL_ID"
      label="AI Chat"
      icon="forum"
      :busy="collectionChat.streaming.value"
      fill
    >
      <!-- keyed: another collection gets a fresh panel, so a typed question is not asked about it -->
      <ScopedChatPanel
        v-bind="chatStrategy.panel.value"
        :key="collectionId"
        :messages="collectionChat.messages.value"
        :streaming="collectionChat.streaming.value"
        scope-label="Asking about this collection"
        empty-text="Ask about this collection: what its documents say, or its documents, tags and statistics. Answers cite passages as S1, S2…; click one to open it in the Document panel."
        input-label="Ask about this collection"
        :suggested-questions="COLLECTION_CHAT_QUESTIONS"
        :coverage-text="collectionCoverageText"
        @ask="(question: string) => collectionChat.ask(question)"
        @stop="collectionChat.stop"
        @cite="showChatSource"
        @new-conversation="collectionChat.reset"
      />
    </RightSidebarPanel>

    <!-- A cited passage in its document; registered once a citation is opened, so AI Chat stays the default panel. -->
    <RightSidebarPanel
      v-if="collectionChatShown && chatSource"
      :id="COLLECTION_CONTEXT_PANEL_ID"
      label="Document"
      icon="menu_book"
      :order="1"
      v-slot="{ visible }"
    >
      <ChunkContextPanel
        :visible="visible"
        :target-chunk-id="chunkContext.target?.chunkId ?? null"
        :document="chunkContext.document"
        :chunks="chunkContext.chunks"
        :has-before="chunkContext.hasBefore"
        :has-after="chunkContext.hasAfter"
        :focus-request="chunkContext.focusRequest"
        :loading="chunkContext.loading"
        :extending="chunkContext.extending"
        :error="chunkContext.error"
        :open-link="chatSourceLink"
        :target-label="`S${chatSource.label}`"
        return-label="Return to cited passage"
        @extend="chunkContext.extend"
        @reload="chunkContext.load"
        @return="chunkContext.focus"
      />
    </RightSidebarPanel>
  </q-page>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { useQuasar } from 'quasar'
import { useUserStore } from 'src/features/auth/userStore'
import { collectionExploreLocation, exploreCollection } from 'src/features/explore/exploreHandoff'
import { useUserCollectionsStore } from './userCollectionsStore'
import useColorPicker from 'src/shared/useColorPicker'
import { collectionRights } from './permissions'
import BackLink from 'src/shared/ui/BackLink.vue'
import { overlayOpen } from 'src/shared/overlays'
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'
import ScopedChatPanel from 'src/features/chat/ScopedChatPanel.vue'
import { useChatStrategy } from 'src/features/chat/chatStrategyStore'
import useScopedChat, { type ChatSource, type CollectionChatScope } from 'src/features/chat/useScopedChat'
import { collectionChatKey } from 'src/features/chat/chatStorage'
import { collectionCoverageText } from 'src/features/chat/chatCoverage'
import ChunkContextPanel from 'src/features/documents/ChunkContextPanel.vue'
import { useChunkContext } from 'src/features/documents/useChunkContext'
import { helpTopicRoute, type HelpTopic } from 'src/features/help/helpLinks'

const $route = useRoute()
const collectionHelpTopic = computed<HelpTopic>(() =>
  ['collectionAnnotations', 'collectionTags', 'collectionAttributes'].includes(String($route.name))
    ? 'annotations'
    : 'collections'
)
const collectionsStore = useUserCollectionsStore()
const { activeCollection, loadedCollectionId, loading: collectionLoading } = storeToRefs(collectionsStore)
const { fetchCollection, updateCollection } = collectionsStore

const isEditingName = ref(false)
const isSavingName = ref(false)
const isSavingColor = ref(false)
const editableCollectionName = ref('')

const {
  currentColor,
  tempColor,
  showColorPicker,
  openColorPicker,
  confirmColor,
  closeColor
} = useColorPicker('#1976d2')

const collectionId = computed(() => {
  const value = $route.params.collectionId
  return typeof value === 'string' ? value : ''
})

const activeCollectionLabel = computed(() =>
  activeCollection.value?.id === collectionId.value
    ? activeCollection.value.name
    : ''
)

const activeCollectionColor = computed(() =>
  activeCollection.value?.id === collectionId.value
    ? activeCollection.value.color
    : null
)

// Loaded means its latest load succeeded, as on the Overview tab: no Explore button for a
// collection that is gone or no longer shared.
const collectionLoaded = computed(() =>
  loadedCollectionId.value === collectionId.value && activeCollection.value?.id === collectionId.value
)

// "Explore this collection" (#795): Explore's Documents results with this collection as the
// scope and no other criteria; the collection is handed over, never put in the URL.
const $router = useRouter()
const userStore = useUserStore()
function exploreThisCollection () {
  const userId = userStore.getUserId
  if (!userId) return
  void exploreCollection($router, { userId: String(userId), collectionId: collectionId.value, location: collectionExploreLocation() })
}

// Name and color are owner-only metadata (ADR 0007).
const rights = computed(() =>
  collectionRights(activeCollection.value?.id === collectionId.value ? activeCollection.value : null)
)

const normalizedEditedName = computed(() => editableCollectionName.value.trim())

// An unchanged name may be confirmed too; it just closes the editor.
const isNameSaveDisabled = computed(() => isSavingName.value || !normalizedEditedName.value)

const startNameEdit = () => {
  if (!activeCollectionLabel.value || !rights.value.editMetadata) return
  editableCollectionName.value = activeCollectionLabel.value
  isEditingName.value = true
}

// A save already sent cannot be taken back, so the editor stays until it is answered.
const cancelNameEdit = () => {
  if (isSavingName.value) return
  isEditingName.value = false
  editableCollectionName.value = activeCollectionLabel.value
}

const submitNameEdit = async () => {
  if (!collectionId.value || isNameSaveDisabled.value) return

  const updatedName = normalizedEditedName.value
  if (updatedName === activeCollectionLabel.value) {
    isEditingName.value = false
    return
  }
  isSavingName.value = true
  try {
    // The store keeps the saved collection; a failed rename keeps the editor open with the
    // typed name (the store reports the error).
    if (await updateCollection(collectionId.value, { name: updatedName })) isEditingName.value = false
  } finally {
    isSavingName.value = false
  }
}

// Escape cancels the name edit also when the focus left the input, but not when it is
// meant for another field (e.g. a search box) or closes a dialog or menu (the color picker).
const OTHER_FIELD = 'input, textarea, select, [contenteditable=""], [contenteditable="true"], [role="combobox"]'
const onEditKeydown = (e: KeyboardEvent) => {
  if (e.key !== 'Escape' || e.defaultPrevented || e.isComposing || overlayOpen()) return
  const target = e.target
  if (target instanceof Element && target.closest(OTHER_FIELD) && !target.closest('.collection-title-input')) return
  cancelNameEdit()
}
watch(isEditingName, (editing) => {
  if (editing) window.addEventListener('keydown', onEditKeydown)
  else window.removeEventListener('keydown', onEditKeydown)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onEditKeydown))

const openCollectionColorPicker = () => {
  if (!activeCollectionColor.value || !rights.value.editMetadata) return
  currentColor.value = activeCollectionColor.value
  openColorPicker()
}

const submitColorEdit = async () => {
  confirmColor()

  if (currentColor.value === activeCollectionColor.value) {
    return
  }

  isSavingColor.value = true
  await updateCollection(collectionId.value, { color: currentColor.value })
  isSavingColor.value = false

  closeColor()
}

// AI Chat about the collection (#247): its passages, searched for each question, and the facts
// the server's plan asks for. One conversation per collection, kept in this browser for the
// signed-in user like the document chat (ADR 0012 decision 1); *New conversation* forgets it.
// Shown once the collection has loaded (its access is checked again on every request). The
// Annotations tab keeps its own annotation chat for now (#247: joined in a later PR).
const COLLECTION_CHAT_PANEL_ID = 'collection-chat'
const COLLECTION_CONTEXT_PANEL_ID = 'collection-chat-context'
const COLLECTION_CHAT_QUESTIONS = [
  'What is this collection about?',
  'Which documents does it hold, and from when?'
]
// The collection whose chat is shown: set when a load of this visit has finished (never from the
// store's state of an earlier visit), cleared when one fails (gone, no longer shared), and kept
// while it reloads (the Overview tab reloads it on each visit), so the panel, a typed question
// and an open passage stay.
const chatCollectionId = ref<string | null>(null)
watch(collectionLoading, (loading) => {
  if (!loading) chatCollectionId.value = collectionLoaded.value ? collectionId.value : null
})
const onAnnotations = computed(() => $route.name === 'collectionAnnotations')
const collectionChatShown = computed(() => chatCollectionId.value === collectionId.value && !onAnnotations.value)
const chatStrategy = useChatStrategy()
const collectionChat = useScopedChat((): CollectionChatScope | null =>
  collectionId.value ? { kind: 'collection', collectionId: collectionId.value } : null, {
  storageKey: (scope) => userStore.getUserId ? collectionChatKey(String(userStore.getUserId), scope.collectionId) : null,
  strategy: chatStrategy.requestStrategy
})

// The tab's content is the task: when the panel appears, the sidebar the shell opens for it is
// reduced to its rail of icons (as on the Annotations tab); choosing the panel expands it.
const $q = useQuasar()
const rightSidebar = useRightSidebarStore()
watch(collectionChatShown, async (shown) => {
  if (!shown) return
  await nextTick() // after the shell's own open-on-first-panel
  if (rightSidebar.open && !$q.screen.lt.md) rightSidebar.miniState = true
}, { flush: 'post' })
// The Annotations tab has no collection chat panel, so no Stop: a running answer stops there.
watch(onAnnotations, (annotations) => { if (annotations) collectionChat.stop() })

// A citation opens its passage in the Document panel, read through the collection (a document
// that is not public is readable only through it, #279).
const chunkContext = reactive(useChunkContext())
const chatSource = shallowRef<ChatSource | null>(null)
async function showChatSource (source: ChatSource) {
  chatSource.value = source
  const opening = chunkContext.open({ documentId: source.documentId, chunkId: source.chunkId, collectionId: collectionId.value })
  await nextTick() // the panel registers when the first citation is opened
  rightSidebar.activate(COLLECTION_CONTEXT_PANEL_ID)
  await opening
}
// The collection's document view at the cited passage.
const chatSourceLink = computed((): RouteLocationRaw | null => {
  const source = chatSource.value
  if (!source) return null
  return {
    name: 'documentDetailV1',
    params: { collectionId: collectionId.value, documentId: source.documentId },
    query: { chunk: source.chunkId, ...(source.order != null ? { order: String(source.order) } : {}) }
  }
})
// A passage belongs to its conversation: another one (another collection or user, *New
// conversation*, a restored one) closes it. A question adds to the same conversation.
watch(() => collectionChat.messages.value, () => {
  chunkContext.clear()
  chatSource.value = null
})

onMounted(async () => {
  await fetchCollection(collectionId.value)
})
</script>

<style scoped lang="scss">
.active-tab {
  background-color: #e8f0fe;
  border-radius: 5px;
}

.collection-topbar {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  // The tabs keep their place; a long name shrinks and ends in an ellipsis (#479).
  flex-wrap: nowrap;
}

.collection-header {
  padding: 2px 0;
  // Shrinks (to its ellipsis) long before the tabs do; see .collection-tabs.
  flex: 0 100 auto;
  min-width: 12rem;
}

.collection-title-row {
  display: flex;
  align-items: center;
  // One line whatever the width: a long name shrinks and ends in an ellipsis. Wrapping would
  // make the header taller once the name arrives and move the page below it.
  gap: 8px;
}

.collection-title-button {
  min-width: 0;
  border: 0;
  padding: 0;
  background: transparent;
  cursor: text;
  text-align: left;
}

.collection-explore-button {
  flex: 0 0 auto;
  margin-left: 4px;
}

.collection-explore-button--pending {
  visibility: hidden;
}

.collection-title-input {
  width: min(350px, 65vw);
}

.collection-color-button {
  border: 0;
  padding: 0;
  background: transparent;
  display: inline-flex;
  align-items: center;
}

.collection-color-dot {
  width: 16px;
  height: 16px;
  border-radius: 999px;
  border: 1px solid rgba(0, 0, 0, 0.2);
  box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.9);
  flex: 0 0 auto;
  cursor: pointer;
}

.collection-page-title {
  min-width: 0;
  margin: 0;
  font-size: clamp(1.18rem, 1.08rem + 0.7vw, 1.6rem);
  font-weight: 700;
  line-height: 1.15;
  color: #1f2a37;
  max-width: 36ch;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.collection-tabs {
  // Shrinks with scroll arrows when the tabs do not fit, rather than overflowing the page;
  // the arrows sit outside the tabs (outside-arrows), so they never cover the last one (#489).
  // A fixed basis (about the tabs' natural width), not auto: an auto basis includes the
  // arrows, which appear and disappear as the title shrinks, so at some widths the two resized
  // each other for ever (#838). The header's far larger shrink factor (below) makes the name
  // give way first (#479); only then do the tabs shrink and scroll.
  flex: 1 1 56rem;
  min-width: 0;
  // A margin, not q-pl-md: outside-arrows sets the tabs' own padding.
  margin-left: 16px;
}

@media (max-width: 900px) {
  .collection-topbar {
    flex-wrap: wrap;
  }

  .collection-tabs {
    min-width: 0;
    width: calc(100% - 16px);
  }
}
</style>
