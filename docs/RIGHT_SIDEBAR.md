# Right Sidebar

The application-level right sidebar of the frontend: its lifecycle, how a page adds a tool
(panel) to it and which tools exist. What each tool does is in its feature's guide (the
table in [section 6](#6-existing-tools)).

## Overview

The right sidebar is the place for page-specific tools, such as the summary of search
results on the search page. It is defined once in the main layout; every page decides
which tools (if any) it shows there.

- **Content switches with the page.** A page registers its tools while it is mounted. When
  the user navigates away, the tools are removed automatically.
- **Hidden without content.** When the current page provides no tool, the sidebar and its
  toggle button in the header are not shown.
- **Multiple tools.** A page can provide several tools. Each one has an icon in the rail on
  the edge of the sidebar; the user switches between them by clicking the icons.
- **Pages kept alive.** Search and Chat stay alive while a document opened from them is shown
  (#545, `router/keptPages.ts`). Their panels leave the sidebar while the page is hidden and
  return when it is shown again, the one that was active active again; their content is
  rendered anew, so a tool's state belongs to the page's composables, not to the component.
- **Explicit context.** A tool works only on what its page passes to it through props
  (e.g. the search summary gets the current search results and the selected result ids).
  It does not read feature state from the sidebar or from unrelated global stores, and it
  reports user actions back to the page through events (a citation in the summary moves
  the user to the cited result).
- **Behaves like the left drawer.** It pushes the page content on wide screens, becomes an
  overlay on narrow screens (below 1024 px) and has a mini state that shows only the
  narrow (48 px) icon rail. The open and mini states are not remembered between pages.
  It is 420 px wide, or the screen width on a narrower phone. As an overlay it covers the
  header's toggle on a phone, so it then has its own *Close sidebar* button next to the
  panel title.

## 1. Files

All files are in `semant_demo_frontend/src`.

| File | Purpose |
|------|---------|
| `app/sidebar/RightSidebar.vue` | The sidebar shell (`q-drawer`). Placed once in `app/MainLayout.vue`. Knows nothing about the individual pages. |
| `app/sidebar/RightSidebarPanel.vue` | Wrapper a page uses to add a tool to the sidebar. |
| `app/sidebar/rightSidebarStore.ts` | Pinia store with the shell state only: registered panels, active panel, open and mini states, the element panels render into. |
| `features/<feature>/` | The tools themselves, next to the feature they belong to, e.g. `features/chat/ScopedChatPanel.vue`. |

The store holds no feature or business state (results, summaries, documents). That state
stays with the page and its feature composables.

## 2. How It Works

1. `RightSidebar.vue` renders the icon rail, the title of the active panel and an empty
   container. When mounted, it stores the container element in `rightSidebarStore.targetEl`.
2. A page renders `<RightSidebarPanel>`. On mount it registers itself (`id`, `label`,
   `icon`, `order`) in the store; on unmount it removes the registration it made.
3. `RightSidebarPanel` moves its slot content into the sidebar container using Vue's
   `<Teleport>`. Only the DOM is moved; in the component tree the content is still a child
   of the page, so the page passes props to it and listens to its events directly.
4. The sidebar is shown whenever at least one panel is registered (`hasPanels`).

Notes on the implementation:

- Until a panel is chosen (`select`/`activate`: a click on the rail, the page, or a kept-alive
  page restoring its panel), the active panel is the **enabled** one with the lowest `order`,
  whatever order the panels registered in (Vue mounts them in its own order, not in template
  order), or none when every panel is disabled. A chosen panel stays active when other panels
  register; when the active panel goes or becomes disabled, the lowest-ordered enabled one left
  becomes the default again. A disabled panel is never active: `activate` and `select` ignore
  it.
- The rail marks a panel as active (highlighted, `aria-current="true"`, `markedPanelId`)
  only once it was chosen or shown (#898): while the sidebar is collapsed to its rail and no
  panel was chosen (e.g. the annotation workspace and collection pages start so), no icon is
  marked, so the first click reads as "open this panel". While the sidebar is expanded its
  panel is marked. When the user expands or collapses it (the double chevron, the header's
  toggle) on the default panel, they saw that panel, so it stays marked from then on (also on
  pages that start expanded, such as Search). A sidebar that starts expanded and is collapsed
  by the page does not count.
- `register()` returns the function that removes exactly that registration. A second panel
  with an id that is already registered is refused with a warning, and removing it does
  not remove the first one.
- The teleport targets the element itself, not a CSS selector. During the first load a
  page can mount before the layout is attached to the document, and a selector would not
  be found (Vue 3.3 has no `<Teleport defer>`).
- Inactive panels are hidden with `v-show`, not destroyed, so a tool keeps its state when
  the user switches to another one and back.
- The sidebar does not scroll with the page; the panels are in its own scroller. This
  requires the right drawer to be fixed in the layout, i.e. the uppercase `R` in
  `<q-layout view="hHh LpR fff">` in `MainLayout.vue`. The scroller is a plain scrolling
  flex column, not `q-scroll-area`, so a `fill` panel gets exactly its height.
- `q-drawer` re-creates its content when it switches between pushing the page and the
  overlay mode (e.g. on a narrow window right after load). The shell therefore follows its
  container element, and the teleported panels move to the new one with their state.
- The drawer does not use the `mini` slot of `q-drawer`, as that would recreate the
  content and destroy the teleport target. The mini state is handled with `v-show`.

## 3. Adding a Tool to a Page

### Step 1: Create the tool component

Put the component in the feature it belongs to (`features/<feature>/`). It should not know
that it is displayed in a sidebar. It gets its data through props and reports user actions
through events, so it can be reused on any page.

```vue
<!-- features/notes/NotesPanel.vue -->
<template>
  <q-input
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    type="textarea"
    outlined
  />
  <q-btn label="Save" color="primary" class="q-mt-sm" @click="emit('save')" />
</template>

<script setup lang="ts">
defineProps<{
  modelValue: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  save: []
}>()
</script>
```

Keep larger logic (API calls, state) in a composable of the feature, as done for the
contextual chat in `features/chat/useScopedChat.ts`. Network calls go through the
shared transport (`src/shared/api`: generated client via `useApi()`, NDJSON streams via
`postNdjson()`); do not configure another client. Give the work the context it belongs to
and drop answers that arrive after the context changed (see section 5).

### Step 2: Use it in the page

Wrap the tool in `RightSidebarPanel`. Anywhere in the page template is fine; the content
ends up in the sidebar.

```vue
<template>
  <q-page>
    <!-- page content -->

    <RightSidebarPanel id="my-page-notes" label="Notes" icon="edit_note" :order="1">
      <NotesPanel v-model="notes" @save="saveNotes" />
    </RightSidebarPanel>
  </q-page>
</template>

<script setup lang="ts">
import RightSidebarPanel from 'src/app/sidebar/RightSidebarPanel.vue'
import NotesPanel from 'src/features/notes/NotesPanel.vue'
// ...
</script>
```

`RightSidebarPanel` props:

| Prop | Type | Description |
|------|------|-------------|
| `id` | `string` | Unique identifier of the panel among the panels shown at the same time. |
| `label` | `string` | Title shown in the sidebar header and in the tooltip (and accessible name) of the rail icon. |
| `icon` | `string` | Icon in the rail ([Material icon](https://fonts.google.com/icons) name). |
| `order` | `number` | Optional, default `0`. Panels are sorted in ascending order. |
| `busy` | `boolean` | Optional. Shows a small spinner (and `aria-busy`) on the rail icon while work of the tool is under way, so it is seen from other panels too. |
| `disabled` | `boolean` | Optional. The icon stays on the rail, greyed, and the panel cannot be activated (a tool that needs something the page has not chosen yet, such as an open annotation). |
| `notDefault` | `boolean` | Optional. The panel is not the default (shown while none was chosen) as long as another enabled panel can be; chosen, it is shown. The annotation workspace's *AI Chat* uses it while no row is open, so *Statistics* stays the default (#978). |
| `fill` | `boolean` | Optional. The content gets exactly the sidebar's height and is not scrolled by the sidebar; for a tool that scrolls parts of itself (the document's AI Chat keeps its controls and question input in view and scrolls only the conversation). |

`label`, `icon`, `order` and `busy` follow the props; `id` is fixed when the panel mounts.

The default slot gets `visible`: whether the content can be seen now (its page is shown, it
is the active panel and the sidebar is open, not a rail). A tool that does layout work such
as scrolling waits for it, as hidden content does not scroll (`v-slot="{ visible }"`, passed to
`ChunkContextPanel`).

To show a tool only in some situations, use `v-if` on `RightSidebarPanel`. For example,
the search page shows AI Chat only while there are results or a search is running:

```vue
<RightSidebarPanel v-if="results.length || loading" id="search-chat" label="AI Chat" icon="forum">
```

If no panel remains registered, the whole sidebar is hidden.

### Communication

| Direction | How |
|-----------|-----|
| page → tool | Props of the tool component (its context). They are reactive, as in any other component. |
| tool → page | Events of the tool component, handled by the page. |
| page → sidebar | `useRightSidebarStore()`, e.g. `activate(id)` to switch to a panel and make sure the sidebar is open and expanded. |

Bringing a panel to front from the page:

```ts
import { useRightSidebarStore } from 'src/app/sidebar/rightSidebarStore'

const rightSidebar = useRightSidebarStore()
rightSidebar.activate('search-chat')
```

## 4. Store API

`useRightSidebarStore()` in `app/sidebar/rightSidebarStore.ts`:

| Member | Description |
|--------|-------------|
| `sortedPanels` | Registered panels ordered by `order` (`id`, `label`, `icon`, `order`, `busy`, `disabled`). |
| `hasPanels` | Whether at least one panel is registered. Controls the visibility of the sidebar. |
| `activePanelId`, `activePanel` | The panel an expanded sidebar shows (the default one until a panel is chosen). |
| `markedPanelId` | The panel the rail marks active (`aria-current="true"`): `activePanelId` while expanded, once chosen, or once the user toggled the sidebar on the default panel; otherwise `null`. |
| `open` | Whether the drawer is open (toggled by the button in the header). |
| `miniState` | Whether only the icon rail is shown. |
| `activate(id)` | Shows the given registered, enabled panel, opens the sidebar and leaves the mini state. |
| `select(id)` | Shows the given registered, enabled panel without opening the sidebar (a kept-alive page restoring its active panel). |
| `toggleOpen()`, `toggleMiniState()` | Toggle the open and mini states. |
| `register(panel)` (returns its removal function), `targetEl` | Used internally by `RightSidebarPanel` and `RightSidebar`. Pages should not call them. |

## 5. Context of a tool

A tool works on an explicit context its page passes in, never on a wider one it finds by
itself: the Search chat gets the selected results or the search's results, never a rerun query; the
document panels get the collection and document ids; the context panel gets one target. The
scopes of the chats are in [CHAT.md](CHAT.md#scopes) and
[ADR 0012](adr/0012-contextual-chat.md).

Requests belong to their context: when the page's context changes (a new search, another
document) or a new request supersedes an old one, the old request is aborted and its late
answer is dropped (`createContextGuard()` in `src/shared/api`), so it can neither show an old
result nor end the new request's loading state.

State a tool shares with its page stays in the feature's composables or stores, never in the
sidebar store: panels are rendered anew when a kept-alive page returns, and a panel and its
page can live in different components (the document view's panels and the reader are
siblings; they share annotation, tag navigation and AI state through the annotation
composables, and citations through `readerCitation.ts`).

## 6. Existing Tools

| Page | Panels (id) | Behaviour |
|------|-------------|-----------|
| Search | `search-chat` (AI Chat, default), `search-context` (one result in its document, registered once a result is opened, removed by a new search) | [CHAT](CHAT.md#search-chat-results-evidence-context-and-citations), [DOCUMENT_READER](DOCUMENT_READER.md#document-context-panel) |
| Collection document view (`documents/viewer/DocumentViewLayout.vue`; ids in `documentSidebar.ts`) | `document-tags`, `document-ai` (AI Tagging; proposals are shown in the text only while it is active), `document-chat`, `document-language-tools`, `document-metadata` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion), [CHAT](CHAT.md#document-chat), [DOCUMENT_READER](DOCUMENT_READER.md#language-tools-in-the-reader) |
| Public document view (`documents/workspace/PublicDocumentPage.vue`) | `document-metadata` (default), `document-chat` (#1022), `document-language-tools` | [DOCUMENT_READER](DOCUMENT_READER.md#two-views), [CHAT](CHAT.md#document-chat) |
| Chat assistant (`rag/RagPage.vue`) | `chat-sources` (registered once the conversation has sources), `chat-source-context` | [CHAT](CHAT.md#events-and-citations), [DOCUMENT_READER](DOCUMENT_READER.md#document-context-panel) |
| Collection pages except Annotations (`user_collections/CollectionDetailLayout.vue`) | `collection-chat` (default, once the collection has loaded), `collection-chat-context` (a cited passage, once one is opened) | [CHAT](CHAT.md#collection-chat) |
| Collection annotations (`annotations/concordance/CollectionAnnotationsPage.vue`) | always registered: `annotation-context` (the open annotation) and `annotation-ai` (AI Chat with *Ask*: the open annotation, the selected or all filtered annotations, #978, with the card of a session-only quality check, #980, above the conversation; available once a row is open or checked, the query matches anything, a set conversation or a check exists, and `notDefault`), `annotation-context` disabled until an annotation is open; `annotation-statistics`, `annotation-export` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#frontend-state), [CHAT](CHAT.md#conversations) |
