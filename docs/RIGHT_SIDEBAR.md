# Right Sidebar

This document describes the application-level right sidebar of the frontend, how it works
and how to add a tool (panel) to it. It was introduced by PR #194 and integrated into the
current frontend.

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

The document view (`/collections/:cid/documents/:did/v1`) adds its tags, AI Tagging and
document tools as panels (#230); see section 6.
The collection pages add an AI Chat about the collection (#247), on every tab but
Annotations, which has its own panels; see section 6.

The AI Tagging panel shows pending suggestions for the loaded document with a viewport-
virtualized list. Its **Sort by** and **Filter by** controls apply only to pending
proposals; the tag checkboxes above remain the input to **Run AI** / **Clear unresolved**.
Confidence sorting starts highest-first, while document sorting uses numeric chunk `order`
and then span offsets (not chunk UUIDs). Creation-time sorting uses the real nullable `createdAt` provenance field from #460;
historical spans with no recorded timestamp remain undated. Select all only
selects currently matching proposals; previously selected hidden IDs remain selected,
are counted separately, and are still included in a bulk confirm/reject snapshot.
Clicking a proposal in the text clears active proposal filters if necessary so its
virtualized card can be reached. Proposal filters and sort reset on document changes.
The AI Tagging panel scrolls with the right sidebar rather than squeezing the run
options into a fixed-height panel. Pending suggestions can be collapsed independently;
sorting stays visible while the optional filters are folded, with removable chips for
active tag, minimum confidence and explanation filters. Folding does not clear filters
or selected proposals, and text navigation can reopen the suggestions list.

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
  page restoring its panel), the active panel is the one with the lowest `order`, whatever
  order the panels registered in (Vue mounts them in its own order, not in template order).
  A chosen panel stays active when other panels register; when the active panel goes, the
  lowest-ordered one left becomes the default again.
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
| `sortedPanels` | Registered panels ordered by `order` (`id`, `label`, `icon`, `order`, `busy`). |
| `hasPanels` | Whether at least one panel is registered. Controls the visibility of the sidebar. |
| `activePanelId`, `activePanel` | The currently shown panel (its rail item has `aria-current="true"`). |
| `open` | Whether the drawer is open (toggled by the button in the header). |
| `miniState` | Whether only the icon rail is shown. |
| `activate(id)` | Shows the given registered panel, opens the sidebar and leaves the mini state. |
| `select(id)` | Shows the given registered panel without opening the sidebar (a kept-alive page restoring its active panel). |
| `toggleOpen()`, `toggleMiniState()` | Toggle the open and mini states. |
| `register(panel)` (returns its removal function), `targetEl` | Used internally by `RightSidebarPanel` and `RightSidebar`. Pages should not call them. |

## 5. Context of a tool

A tool works on an explicit context its page passes in, never on a wider one it finds by
itself. On Search, AI Chat's scope is the selected results, or all the search's results (its
ranking, also those not loaded) when none is selected (`SearchPage.vue`, `searchChatScope`;
a question about more than 20 searches only within them, a summary is of the first 20, #931): it
never reruns the query or adds unselected results (a found result's neighbouring chunks may be
read as that result's context, never as results: [CHAT.md](CHAT.md#search-chat-results-evidence-context-and-citations)). Hits keep their
source references (chunk id, document id, page ids); their text is display text, not the
canonical text annotation offsets refer to. The page sends only their ids and the search; the
server reads them again for questions and summaries alike (#651). The scope, history and
API rules of the Search, collection and document chats are in
[ADR 0012](adr/0012-contextual-chat.md).

Requests belong to their context: when the page's context changes (a new search) or a new
request supersedes an old one, the old request is aborted and its late answer is dropped
(`createContextGuard()` in `src/shared/api`), so it can neither show an old result nor end
the new request's loading state.

## 6. Existing Tools

| Page | Panel id | Component | Description |
|------|----------|-----------|-------------|
| Search (`features/search/SearchPage.vue`) | `search-chat` | `features/chat/ScopedChatPanel.vue` | **AI Chat**, the default panel: summaries of and questions about the search results in one conversation (#245, ADR 0012). Suggested messages above the input: *Summarize briefly* / *Summarize in detail* (the length levels, #360), always shown, summarize exactly the chat's scope through `POST /api/search/chat` with `summarize` (#651), streamed like an answer; the summary is the conversation's answer to that message, with its citations as sources, so a follow-up question asks about it (a failed generation ends the stream with an error, a failed answer left out of the history). While the conversation is empty, two suggested questions ("What do these results have in common?", "Which people, places and dates appear in these results?") are offered too. The scope: the selected results if any are checked, otherwise all the search's results, also those not loaded (#931: a question about more than 20 searches within them and the answer says how many it used; a summary is of the first 20); the panel says which (and waits, with sending disabled, while a search loads). Loading more results keeps the scope. A new search or a selection change is a new scope: a running answer stops, the old conversation stays with a notice saying what the next question is about, and that question starts a new conversation. Signing out or another user clears it. Citations (`S1`, `S2`…) show the cited result (scrolled to and highlighted, on wide screens) and open it in the Document panel (a result not loaded only opens there); they never change the selection. Logic in `features/chat/useScopedChat.ts` (search scope). |
| Search (`features/search/SearchPage.vue`) | `search-context` | `features/documents/ChunkContextPanel.vue` | One result in its document (#244): opened by a result's *View in document* button or a double-click on the card (not on its checkbox). A header that stays at the top while the text scrolls holds the document title, year, *Open document* (the full public document view with its scans at the result, #545: `/documents/:id?chunk=&from=search`, whose back link returns to the same search) and *Focus on result*, which restores the result's page, scrolls to it and highlights it (and closes the overlay on narrow screens). Below it, a bounded passage around the hit with the hit highlighted and *Show earlier/later text*. Opening a result, also the same one again, scrolls the hit back into view. The panel is registered only once a result is opened (so AI Chat stays the default panel); a new search clears and removes it. Logic in `features/documents/useChunkContext.ts`; see below. |
| Document view (`features/documents/viewer/DocumentViewLayout.vue`) | `document-tags` | `features/annotations/DocumentTagsPanel.vue` | The collection's tags: create/edit, show/hide, step through their annotations, manual order, search. Ctrl+F focuses the search while this is the active panel (it opens a closed sidebar); otherwise the browser's find is left alone. |
| Document view | `document-ai` | `features/annotations/AiAssistPanel.vue` | AI annotation suggestions (not `fill`: it scrolls with the sidebar; `busy` while a document or selection run is under way). Auto spans are shown in the text only while this is the active panel; suggestion cards and spans highlight each other. *Suggest tags* on a text selection activates it. Leaving the view cancels running requests; saved suggestions stay. |
| Document view | `document-chat` | `features/chat/ScopedChatPanel.vue` | **AI Chat** about the current document (#248, #249, [ADR 0012](adr/0012-contextual-chat.md); `fill`, `busy` while an answer runs): the *Summarize briefly / in detail* suggested messages (always shown) and questions, in one conversation, both only about the document's chunks in the collection; while it is empty, two suggested questions about the people, places and time of the document too. The summary (the document's chat route with `summarize`, #651, streamed) is the answer to its message; a summary of only the first `chunk_limit` chunks shows the "Based on N of the M passages in the collection" notice, and a failed generation shows its error, never the server's fallback text. Questions are streamed, with citations labelled `S1`, `S2`... per conversation (a click scrolls the reader to the chunk like a summary citation), a note under answers not based on the whole document: "Based on N passages found for this question, of the M in the collection" or "… from the end of the document" when a long document's passages were chosen for the question (#843, `chatCoverage.ts`), *Stop* and *New conversation*. The reader's text selection or open annotation is shown above the input ("Asking about the selection: “…”", or the annotation with its tag) and sent with the next question as its position or span id, never its text (`features/documents/readerFocus.ts`, published by `DocumentReaderPage`; clicks in the sidebar and Escape in the chat keep the selection); × leaves it out until the selection ends, so selecting the same text again offers it again. The question then shows "The selection" / "The annotation “Tag”", and the note under a long document's answer says it was based on the selection and the passages around it. Another document or collection, or leaving the view, stops a running answer. The conversation is kept in this browser per signed-in user and document of the collection (`features/chat/chatStorage.ts`: the 20 most recently used, 30 days, removed on sign-out), so it comes back after a reload or on returning to the document and the next question continues it; *New conversation* forgets it. Logic in `features/chat/useScopedChat.ts` (`storageKey` option), owned by `DocumentViewLayout` with the scope `{ kind: 'document', collectionId, documentId }`; Search (#245) keeps its conversation in memory only. |
| Chat assistant (`features/rag/RagPage.vue`) | `chat-sources` | `features/rag/ChatSourcesPanel.vue` | All source chunks of the conversation (#246), in order of first appearance and once per chunk id, labelled `S1`, `S2`... The answers show their citations with these labels: each answer's own `[doc N]` is mapped to its `sources[N-1]` chunk and that chunk's label (`[S2]`, the same label wherever the chunk is cited again); a citation without such a source stays as written. The raw answer text, history and explanation input are unchanged. One click on a citation or a source selects it: the Sources panel opens, scrolls to it and shows its full stored text (the other sources are collapsed), and every citation of it in the conversation is marked; the conversation is not scrolled. A double click (or *View document*) opens it in the Document panel. An answer's *Sources* link shows the list at its first source. Registered once the conversation has sources. |
| Chat assistant | `chat-source-context` | `features/documents/ChunkContextPanel.vue` | The selected source highlighted in its document, with its label (`targetLabel`), the same viewer as `search-context`, with *Open document* (`?from=chat`: back to the same conversation, #545). The selection and its marks stay while the document is navigated; *Return to cited passage* brings the cited chunk back into view (reloading it if extending dropped it). Selecting another source, resetting the conversation or another account closes it. A citation in an explanation selects its source and closes the explanation (the modal would cover the sidebar). On a phone the first tap on a citation opens the Sources overlay, so the document is opened from the list there. State in `features/rag/useChatSources.ts` (by chunk id); the citation marks are set on the rendered links, so selecting does not re-render the answer under a double click. |
| Collection pages (`features/user_collections/CollectionDetailLayout.vue`: Overview, Documents & tagging, Tags & attributes, Members) | `collection-chat` | `features/chat/ScopedChatPanel.vue` | **AI Chat** about the collection (#247, [ADR 0012](adr/0012-contextual-chat.md); `fill`, `busy` while an answer runs), the default panel there, shown once the collection has loaded on this visit, kept while it reloads (the Overview tab reloads it on each visit) and hidden when a load fails (gone, no longer shared). When it appears, the sidebar starts as its rail of icons (as on the Annotations tab), so the tab's content keeps its width; choosing the panel expands it. Questions only, no summaries: the server plans once, searches the collection's passages and reads the facts the plan asks for (statistics, tags, the documents' metadata; never its members), [CHAT.md](CHAT.md). Two suggested questions while the conversation is empty ("What is this collection about?", "Which documents does it hold, and from when?"). Citations (`S1`, `S2`…) open the passage in the *Document* panel; the note under each answer names how many passages a search found, of the collection's, and the facts read (`collectionCoverageText`, `chatCoverage.ts`). One conversation per collection, the same on every tab (the layout owns it), kept in this browser per signed-in user as the document chat's (`collectionChatKey`, `chatStorage.ts`), forgotten by *New conversation* and on sign-out; another collection shows its own. Not on the Annotations tab, which keeps its annotation chat (`annotation-ai`) until a later PR of #247 joins the two; entering it stops a running answer (no Stop button there). Logic in `features/chat/useScopedChat.ts` with the scope `{ kind: 'collection', collectionId }`. |
| Collection pages | `collection-chat-context` (*Document*) | `features/documents/ChunkContextPanel.vue` | A passage the collection's AI Chat cited, in its document (read through the collection, #279), with its `S` label, *Show earlier/later text*, *Return to cited passage* and *Open document*: the collection's document view at the passage (`?chunk=&order=`). Registered once a citation is opened, so AI Chat stays the default panel; another conversation (another collection or user, *New conversation*) closes it. |
| Collection annotations (`features/annotations/concordance/CollectionAnnotationsPage.vue`) | `annotation-context` (*Annotation*) | `features/documents/ChunkContextPanel.vue` | The annotation of a concordance row in its document (#329), opened by clicking the row or Enter on it (checking its box does not open it). The header (#659) puts the annotation above its document (`documentHeading` "In the document"): first the tag as a chip in its colour whose menu changes it and whose tooltip shows the tag's definition (`TagChipMenu`), beside the row's place in the result (`‹ 3 / 50 ›`, #690: previous/next, crossing to the adjacent page at a page's end), then the review decision as a choice of state (the state in effect pressed and labelled as the state, *Confirmed* / *Rejected*, an unpressed one as its action, *Confirm* / *Reject*; neither pressed for a proposal; the two buttons share the row equally so a label change does not move them; choosing the state in effect writes nothing and goes on; after a decision the next row opens when it is a proposal, and the sidebar stays when the next row is already decided), a version conflict, the annotated text (first three lines ending in "…", unfolded smoothly by its arrow or a click), then *Edit boundaries*, *Find similar* (#664) and, apart and less prominent, *Delete…* (its tooltip, like *Reject*'s, tells rejecting from deleting), then *Attributes* (those holding values first) in a height-capped area and *Origin*, so the passage keeps room on short screens; the document title (`linkTitle`) links to the document view. The panel uses `fill` and the panel's `scrollText`: this header stays in place (a long document title takes two lines, the whole one in its tooltip) and only the passage below it scrolls (at least 160px of it; a taller header lets the sidebar scroll the whole panel). The passage takes all the room below the header, with a short fade to white at the top and/or bottom edge, shown only while there is text to scroll to in that direction (#743; click-through, it never covers the text). The exact span is marked in the passage (`highlight`, also across chunks). Scrolled away from the annotation, the passage offers *Back to annotation* on the side where it is (`backLabel`); on a narrow screen, closing the sidebar returns focus to the open row (or the first one when it left the page). Where the list is visible beside the sidebar, it follows the open row (*Next*, the advance after *Confirm* / *Reject*, #704): the row is scrolled into view minimally, clear of the fixed app header and of any header stuck at the top (`rowScroll.ts` measures them; mark a new sticky header with `data-covers-top`), smoothly unless reduced motion is asked for, and focus stays on the sidebar's button. Shortcuts while focus is outside the list's grid and any field, menu or dialog (#690, by `event.code`): Alt+C / Alt+R confirm / reject the open annotation, Alt+↓ / Alt+↑ open the next / previous one; the controls carry `aria-keyshortcuts` and a polite live region announces the result ("Confirmed. 4 / 50: …", "Last annotation."). In the list itself (#690 phase B) the status is a segmented switch ✓|⊘ of one shape in every row, centred in a fixed-width column of its own: the state in effect is the tinted half, a proposal has neither, both halves tinted orange (the rows still to decide stand out). On a desktop the halves are review buttons; hover or keyboard focus only darkens the other half, so nothing appears or moves. The buttons act on that row only (id and `editVersion`), never open or check it nor take focus, and while saving a spinner covers the switch. With a row focused, Alt+C / Alt+R confirm / reject it and move focus to the next row once saved, Alt+↓ / Alt+↑ move focus to the next / previous row and open it (across the page's end); the sidebar does not follow plain grid focus. Phones review in the sidebar only. A saved decision of one annotation (sidebar or row) adds no report or Undo line above the list, which would move it; it is changed back by choosing the other state. Batch reviews, failures (with Retry) and conflicts still report there. A review changes the list only when the query is read again: reviewed rows are read again in place (`concordanceStore.refreshRows`), rows out of the filters now stay dimmed and marked until the filters, page or sort change or *Refresh*, and the next page starts after the rows that left the result. Viewing context never changes the selection or the query. Registered once a row is opened; reopened on return from the document view. |
| Collection annotations | `annotation-ai` (*AI Chat*, the `forum` icon of the other AI chats) | `features/annotations/SpanDiscussionPanel.vue` | Asking AI about the open annotation (#679; `fill`, `busy` while an answer streams). On the rail from the start and available once a row is open, like *Annotation*. Opening a row shows *Annotation*, except while *AI Chat* is the active panel of an open, expanded sidebar (as the review shortcuts need *Annotation*, a rail or closed overlay shows it): it then stays, so the user goes from one annotation's conversation to the next. It names the annotation (tag and text) and holds one conversation about it through `POST /api/ai/discuss_span`, the same context and prompt as the document view's *Discuss with AI* dialog (both use `SpanDiscussionChat.vue` and `useSpanDiscussion`): the tag with its definition and examples, the document's metadata and the passage. Answers are Markdown, rendered without raw HTML or images, with links kept only for http(s) and mailto URLs (`shared/markdown.ts`). Opening another annotation, like *Stop*, stops a running answer: what arrived stays, marked *Stopped.*; as in the document's AI Chat, a streaming answer is followed only while the conversation is scrolled to its end, and an arrow button returns there; each annotation's conversation is kept in memory while the page is open (`spanConversations.ts`, the 20 most recently left) and continues when it is opened again; *New conversation* forgets it. An annotation no longer on the page (deleted, or an edit took it out of the filters or to another page), or whose source left the collection (*Source unavailable*), cannot be discussed; its conversation is kept and continues if it comes back. A conversation is about one version of its annotation: editing its tag or boundaries stops a running answer and starts a new conversation, with a notice that the annotation was edited (a review decision keeps it). An answer whose stream ended without its end (failed or cut off) is marked *Interrupted*; a question stopped or interrupted before any answer is marked so and not sent again. Leaving the page stops the answer and forgets them all; so do signing out and another signed-in user, whose late answers are dropped. The context, its evidence scope and the planned consolidation with the contextual chats (#938): [CHAT.md](CHAT.md). Nothing is stored in the browser or on the server. The answers explain only and propose no action. It is the workspace's only AI panel: questions over a set of annotations (#339) widen its scope rather than add another panel. The page owns the conversation (`discussion`). |
| Document view, public document view | `document-language-tools` (*Language tools*) | `features/languageTools/LanguageToolsPanel.vue`: a *Translate* view (`features/translation/TranslationPanel.vue`) and a *Read aloud* view (`features/tts/TtsPlayer.vue`, `TtsSettings.vue`) | One tool for translating and listening (#349, #350; `busy` while a translation or a segment is on its way). Switching views forgets no translation and does not stop playback; the selection action chooses the view (`languageToolsStore.show`). **Read aloud**: *Read aloud* in the reader's selection popover (an icon in the tag picker) and beside a public document's selection reads the selection (the same text Translate may use); the reader's toolbar *Read aloud* reads from the first collection passage visible in the text (on the scan page when only the scan is shown), its menu the whole document; the view has the same actions, also in the public document view (*Read from here*, *Read the whole document*). With no passage in view, *Read from here* reads nothing and says so; it never reads the whole document instead. A hosted reading from here or of the whole document, and any other estimated at 3 % of today's allowance or more, first shows its length and estimated share of the allowance and waits for *Read aloud* or *Cancel*. The player shows what plays (*Original · Selection*, *Translation · Czech*), the part, the language and the model, with pause, resume, stop and read again (a short finished reading is played again from the tab's memory, without requests); a model that cannot speak the language is never replaced: the player says so. The part being spoken is marked in the text (a CSS Custom Highlight, which leaves the text and any selection the reader makes untouched; a browser without it shows no mark in the text rather than alter it) and outlined on the scan, followed until the reader clicks or selects; a translation is never marked in the original. Folded settings: model (Qwen-Audio-3.1-TTS Flash by default, HeyGen Voice Turbo, Gemini 3.8 Flash-Lite TTS, or the browser's own voice, which is free and uses no allowance), *Source text language* (how the original is pronounced, default the document's; it never translates — the view points to *Translate*, then *Listen to translation*), the voice per model and language, and the speed (the browser's; no new audio), kept in this browser per account. Each translation entry has *Listen to original* (the document range, read by the server in the reader's access) and *Listen to translation* (its text, in its target language); the small player stays at the top of the Translate view while something plays. Leaving the document or its collection, or changing account, stops playback and forgets it, with the reading kept for *Read again*. One segment at a time, each hosted one an AI operation of the daily allowance, the next asked for only as the current one ends (`features/tts/ttsStore.ts`). **Translate**: translation of a text selection (#349). In the reader, *Translate* in the selection popover (also in the tag picker a new selection opens in) translates the selection and activates the panel; the popover closes so it does not cover the sidebar, the text stays selected, and a click on the selection (or a drag of its handles) opens the popover again. Only a selection starting in a chunk of the collection can be translated there (as for the chat's focus: the same `readerFocus`). In the public document view (anyone, signed in or not, within the daily AI allowance), *Translate* and *Read aloud* buttons appear beside a selection while it is there and in view: they follow it as the text scrolls and go when it is cleared, a click elsewhere or Escape (the panel keeps the selection after scrolling or using a button); there the panel comes after *Document*, which stays the default. The request carries the text as the page shows it, with the document's catalogue language as a hint (`POST /api/translation`, which reads no document). The panel lists the reading session's translations of this document (in this context), newest first: each labelled by its language ("Czech translation"), with its original text and the translation, *Show source* (an exact-range `citeInReader`: the page loads the passages, marks the range in the text and outlines it on the scan, until the next click or selection in the text, or Escape) and ×. Each request belongs to its entry, so an answer arriving after the selection changed is shown with its own source. A compact *Translate into* chooses the target for the next translations (remembered in this browser; first from `navigator.languages`, else Czech); each entry offers *Translate into …* the chosen language. The same source and language already translated is brought to the top, not asked for again. A selection over 4000 characters or without text is refused without a request; quota refusals and failures show their message in the entry. Kept in the tab only, at most 30 translations; another account forgets them. Logic in `features/translation/translationStore.ts` (`translate(source)`), which later entry points (Explore results #787, the document preview) reuse. |
| Document view | `document-metadata` | `features/documents/DocumentMetadataPanel.vue` | Bibliographic fields of the document. |
| Public document view (`features/documents/workspace/PublicDocumentPage.vue`, #545) | `document-metadata` | `features/documents/DocumentMetadataPanel.vue` | The same bibliographic fields; the public view has no collection tools (tags, AI Tagging, summary and chat are collection-scoped). |

**AI chat strategy (#986).** The three AI Chat panels above (Search, document, collection) show
"Strategy: *name* · Change" under their scope line (`ScopedChatPanel` props `strategy-name`,
`answered-by`, event `change-strategy`, bound by each page through `useChatStrategy()` in
`features/chat/chatStrategyStore.ts`). *Change* opens the Settings dialog (`app/SettingsDialog.vue`,
also the drawer's *Settings*, for guests too), where the app-wide strategy is chosen: *Standard* (each
chat's own) or a Chat Assistant configuration, remembered per browser (`semant.chat.strategy`). A
question then carries it (`strategy`); an answer by a configuration says "Answered by *name* from N
passages it found, of the M here", and a question about a selection or annotation, answered with
Standard although a configuration was chosen, says so. The Chat Assistant page's selector is the same
setting (#991: Standard is listed first there and is its default).

The ids of the document panels are in `features/documents/viewer/documentSidebar.ts`. The
panels get the collection and document ids through props; the annotation, tag navigation
and AI state they share with the reader stays in the annotation composables, not in the
sidebar store.

#### AI Chat citation → reader navigation (#249, #248)

`DocumentViewLayout` (the page, not the panel) owns `useScopedChat()` and wires the
panel's `summarize`/`ask`/`cite` events to it, following the usual page→tool props /
tool→page events convention; `cite` calls `citeInReader(chunkId, order, documentId, collectionId)` of
`features/documents/readerCitation.ts`, which sets its
module-scope `requestedCitation` ref (`{ documentId, collectionId, chunkId, order, token }`,
scoped so an earlier citation cannot target another document or collection; the counter lets
clicking the same citation twice re-trigger navigation; `order` is the cited chunk's position, from
the answer's source). `DocumentReaderPage.vue`, a sibling route with no
prop/event path to the panel, watches that same singleton ref (the same cross-component
pattern `useAiAssistance().highlightedAutoSpanId` uses for span highlighting).

If the cited chunk isn't in `useChunkWindow`'s currently displayed window (it loads a bounded
window of a collection's member chunks, not necessarily every chunk of the document, while a
citation can point anywhere in the whole document), the watcher calls
`chunkWindow.loadUntil(order)` first (#358 review) — it loads only the chunks between the
window and the target (extending the window at whichever edge is closer, or filling a
partial-membership gap via the existing `loadGapAll` when the target falls inside the
displayed range), never the rest of the document. Only after the chunk is available does
it set the local `citedChunkId` and call `scrollToChunk(chunkId)`. `DocumentTextPane`
adds a distinct `.is-cited-chunk` treatment to that exact chunk, underneath existing
annotation and selection styling and separate from scan text focus. Clicking another source
moves the treatment; repeated clicks refocus it. An obsolete asynchronous load cannot
restore the previous highlight. The highlight is dismissed with Escape (after annotation
selection/tag focus) or *New conversation*, and disappears on document/collection changes.
The reader still never touches `annotations`/`tagEditing` state. If the chunk cannot be
read (including unauthorized or malformed sources), nothing stale remains highlighted.
The public reader uses the same `DocumentTextPane` treatment for whole-chunk `?chunk=`
links; exact `?start=&end=` passage links keep their existing range focus. A citation
also maps its whole chunk to the scan's OCR lines across pages when layout data exists.
The persistent citation outline is separate from temporary line/selection focus: a scan
click, hover or page navigation never erases it. Scan overlays are outlines only (no tint
covering the original), with an orange outline plus contrasting white halo for citations
and a narrower blue outline for the currently focused line. Both use solid outlines:
internal exact/approximate OCR alignment does not change the visible treatment. Text and
scan highlights remain visible together, so the user can compare them directly. Mapping
still uses exact sub-line offsets when available and whole lines otherwise, without
precision warnings. When scans exist but no corresponding text can be located, the reader
reports that fact; text-only documents do not display a missing-scan notice. Dismissing a
citation or changing documents removes the scan outline along with the text highlight.

Interacting with the right sidebar at all — switching to the AI Chat panel, clicking
*Summarize document*, or clicking a citation — must not discard an open annotation popover
either (#358 review): `DocumentReaderPage.vue`'s `onClickOutside` (the handler that dismisses
the popover on a click outside the editing context)
exempts any click inside `.q-drawer--right`, the same way it already exempts the popover, the
document text and a Quasar dialog opened from the popover. This covers every panel (Tags, AI
Tagging, AI Chat, Language tools, Document), since switching to any of them is equally not
"abandoning" an edit.

### Document context (`features/documents/`)

`useChunkContext()` holds one target (`documentId`, `chunkId`). `open()` reads the public
corpus endpoint `GET /api/documents/{document_id}/chunks/{chunk_id}/window?before=&after=`
(3 chunks on each side; with the document metadata and chunk count) and increases
`focusRequest`, so the panel scrolls the hit into view on every open, also of the same
result. Within the shown document (#493) `open()` keeps the passage: a target whose chunk is
already loaded is shown without a request, otherwise the passage stays visible (with a small
spinner in the header, extension disabled) until the window around the new target replaces it;
another document, or a passage whose read failed, starts from nothing. The panel scrolls to a
target of the same document from its side, so earlier text moves up and later text down: a
target more than a screen away, or on the wrong side after the passage was replaced, is first
put about a screen away (instantly), then scrolled to smoothly (`contextScroll.ts`;
`prefers-reduced-motion` scrolls without animation). A request to show the target waits
until the panel is `visible` and laid out (the next frame), so reopening a loaded result
behind another tab or in a closed overlay still brings it into view. `extend()` reads only the neighbours of the passage's edge chunk with
`GET /api/documents/{document_id}/chunks/{chunk_id}/adjacent?direction=before|after&limit=5`
(chunks and `has_more`; no document metadata or count). Both need the chunk to belong to the
document (404 otherwise) and read at most 50 chunks per side. At most 60 chunks are kept;
extending past that drops the other end. Opening another target, `clear()` or unmounting
aborts running requests and drops their late answers. A missing chunk or document is
reported in the panel with *Retry*; no other text is shown. The panel takes everything
through props and reports `extend`, `reload` and `return` events, so it also shows the chat
assistant's sources (#246); an optional `targetLabel` (the chat's `S3`) is shown with the
highlighted chunk, Search passes none. An optional `highlight` (`chunkId`, `start`, `end` in span
coordinates) marks an exact range, continuing into the following loaded chunks while their order
is consecutive, and a `header` slot adds content at the top of the sticky header, above the document title,
which an optional `documentHeading` then introduces (the annotation workspace uses all three). With `scrollText` (in a `fill` panel) the header is not sticky but fixed above the passage, which scrolls by itself; the target is then scrolled within the passage, and `backLabel` names a way back to it shown while it is out of view (event `focus`). `linkTitle` makes the document title the `openLink` instead of an *Open document* button. `focus()` brings the target back into view after the user
scrolled the passage (and reloads it when extending dropped it). Text is the canonical stored chunk text. Reads follow the corpus document rights of #279
([ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18)):
without a collection only public documents, with one also that collection's documents.
