# Document reader

How a document is shown and read: the two document views, the text pane and its positions,
bounded text reads, the document context panel, citations into the reader and how the language
tools act on the text. Elsewhere:

- canonical text and its offsets: [ADR 0006](adr/0006-context-and-text.md); span coordinates:
  [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#coordinates);
- page files, anchors, the page asset store, the scan viewer and the text/scan
  correspondence: [PAGE_LAYOUT](PAGE_LAYOUT.md);
- document rights (#279): [ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18);
- the right sidebar shell: [RIGHT_SIDEBAR](RIGHT_SIDEBAR.md); the chat panels and their
  focus on a selection or annotation: [CHAT](CHAT.md);
- translation and speech on the server, metering and providers:
  [AI_SERVICES](AI_SERVICES.md#ai-features-outside-the-chats).

Code: backend `features/documents/` (corpus and collection reads), `adapters/filesystem/page_assets.py`;
frontend `features/documents/` (`viewer/` the collection reader, `workspace/` the split layout and
the public view, `scan/`, `correspondence/`, `useChunkContext.ts`, `readerCitation.ts`,
`readerFocus.ts`), `features/languageTools/`, `features/translation/`, `features/tts/`.

## Two views

| | Collection document view | Public document view |
|---|---|---|
| Route | `/collections/:cid/documents/:did/v1` | `/documents/:did` |
| Who | owner and shared users of the collection | anyone for a public document; with `?collection=` a user who can read that collection, for a document it holds |
| Text | the collection's chunks of the document, with gaps | bounded windows of the whole document |
| Annotations, tags, AI Tagging | yes | none read or shown |
| AI Chat (document chat, `viewer/DocumentChatPanel.vue`) | about the collection's chunks of the document; a selection or open annotation as focus | about the whole public document, also for guests (#1022), a text selection as focus; with `?collection=` the collection's chat and conversation |
| Sidebar | Tags, AI Tagging, AI Chat, Language tools, Document | Document (default), AI Chat, Language tools |

Both put the text and the scan side by side with the same components and correspondence
(`DocumentWorkspace`); a document without a page manifest is text only. A collection the user
cannot read is reported in the collection view with a link to the public view. The
`?collection=` of the public view is the collection a restricted or access-unknown document is
read through; links from collection-scoped results keep it.

**Links are contracts.** `?page=<page id>` opens a page and its text; `?chunk=<id>&start=&end=`
(public view) an exact passage in UTF-16 offsets of the chunk; `?chunk=&order=` and
`?annotation=` (collection view) a chunk or an annotation; `?view=split|text|scan` the view;
`?from=search|chat|annotations|entity` the back link (`entity` with `?entity=<id>`, `&entity_tab=` and
`&entity_page=`: the identity and the list the document was opened from, #948). Another target in the same document and access
context is followed without reading the document again. The access context is part of the
document's identity: changing `?collection=` in the public view reads the document again and
drops the loaded text, even for the same document id, so text read through one collection is
never shown under another. Page changes the reader makes in the scan viewer
are written to the URL as `?page=`, replacing the target they supersede, so a reload opens the
page the reader moved to; pages opened *for* the text (a click, a selection, a linked target)
leave the link as it was. Back links go to a fixed parent route, never browser history.

**Returning.** Search and Chat are kept alive while a document opened from them is shown
(`router/keptPages.ts`), so their back link finds the same results, opened result and scroll
position. The state is in memory only: after a reload of the document the back link leads to
an empty search or conversation (#584).

## Text and positions

`DocumentTextPane` shows chunks with their stored text and whitespace unchanged. Every position
it reports or accepts is canonical: `(chunkId, UTF-16 offset)`, the coordinates of annotations,
citations, translations and speech ranges alike. Page marks from the scan are elements outside
the text, so they are neither selected nor copied and change no offset. The pane uses no store
and makes no request; without its `annotation` prop it is read-only (native selection and
copying, no spans), which is how the public view reuses it. Everything collection-specific is
the reader's (`DocumentReaderPage`), which turns selections into annotation selections.

Search hits and other display text are not canonical text: features that need offsets read the
chunks again, never the text a card showed.

## Bounded reads

No view reads a whole long document to show part of it.

- **Public view** (`useDocumentText`): the chunks around a linked chunk (`/window`), those of an
  opened page (`/chunks/by_page`), and on request the next ones (`/adjacent`); never all earlier
  pages.
- **Collection view** (`useChunkWindow`): the initial load shows all the collection's chunks of
  the document. A gap between them of at most `GAP_PRELOAD_LIMIT` (100) chunks is read as hidden
  chunks, so annotations crossing it are shown and edited across it; a larger gap is not read,
  and an annotation running into it is reported in the gap's row rather than cut silently. A
  page opened in the scan shows that page's chunks only (`pageChunks.ts`), leaving a gap to the
  text already shown, with the same gap rule.
- **Citations.** The public view reads a bounded window around the cited chunk. The collection
  view extends its loaded text toward the cited chunk, or fills the gap that contains it
  (`loadUntil(order)`); an exact-range citation loads through the order its range ends in.
  Neither reads the rest of the document.

## Document context panel

`ChunkContextPanel` with `useChunkContext` shows one passage in its document inside the right
sidebar: a Search result, a chat source, a collection chat citation, the open annotation of the
workspace. It is the light, in-page view; *Open document* leads to the full view at the passage.

- Reads: `GET /api/documents/{id}/chunks/{chunk}/window` (3 chunks each side, with the document
  metadata) and `…/adjacent` (5 at a time); both need the chunk to belong to the document and
  follow the document rights, with a collection only that collection's documents. At most 50
  chunks are read per side and at most `MAX_CONTEXT_CHUNKS` (60) kept; extending past that
  drops the other end.
- A new target in the same document **and collection** keeps the passage while the window
  around it loads; another document, another collection or a failed window read starts from
  nothing. A failed extension keeps the passage and reports its error. Opening another target, clearing or
  unmounting aborts running reads and drops their late answers. A missing chunk or document is
  reported with *Retry*; no other text is shown.
- A request to bring the target into view waits until the panel is visible and laid out, since
  hidden content does not scroll. Opening the same target again scrolls it back into view.
- An exact `highlight` (span coordinates) continues into following loaded chunks while their
  order is consecutive, like a span.

## Citations into the reader

A chat panel's citation, a summary citation and a translation's *Show source* move the reader
through `citeInReader` (`readerCitation.ts`): a module-level request with the document and
collection it targets and a counter, so a citation cannot reach another document's reader and
clicking the same one twice navigates again. The reader loads up to the chunk if needed, scrolls
to it and marks it; an obsolete load cannot restore an earlier mark, and a chunk that cannot be
read leaves nothing marked.

- **Evidence citations** (a chat or summary citation of a whole chunk) stay marked
  independently of transient focus: a click or selection in the text, a scan click, hover or
  page change never erases them.
- **Exact-range citations** (a translation's *Show source*) mark the range in the text and its
  lines on the scan until the next click or selection in the text, or Escape. On the scan it is an outline of the chunk's lines across pages (orange with a
  halo; the focused line a narrower blue outline, never a tint over the original). Text and scan
  marks stay visible together.
- Escape (after annotation focus), *New conversation*, another document or collection remove
  an evidence citation from text and scan. A citation belongs to its document and collection
  and never moves another reader.
- The reader never changes annotation or tag state for a citation, and clicks anywhere in the
  right sidebar do not dismiss an open annotation popover.

What the user does while a document or a citation is still loading wins over the link or
citation: see the precedence rules in
[PAGE_LAYOUT](PAGE_LAYOUT.md#textscan-correspondence-544).

## Language tools in the reader

The right sidebar's *Language tools* (`LanguageToolsPanel`) has a *Translate* and a *Read aloud*
view over two independent features; switching views forgets no translation and does not stop
playback. In the collection reader both act on a selection that starts in a chunk of the
collection (the same `readerFocus` as the chat's focus); in the public view on the selection the
page shows, available within the daily allowance to guests too.

**Translation** (`translationStore`):
- The request carries the text as the page shows it, with the document's language as a hint;
  the server reads no document. More than 4000 UTF-16 units, or no text, is refused without a
  request.
- Each entry keeps its source, the text sent and the document range it came from, so its answer
  stays with it whatever the selection does meanwhile. The same source and language again is
  brought to the top, not asked again.
- Entries are kept in the tab only (at most 30, newest first) and forgotten when the account
  changes. *Show source* is an exact-range citation.

**Read aloud** (`ttsStore`, the one player):
- Sources: the selection, *from here* (the first collection passage in view, on the scan page
  when only the scan is shown; with no passage in view it reads nothing and says so, never the
  whole document), the whole document, a translation entry's original range or its translated
  text. Ranges of the document are read by the server in the reader's access; translated text
  is sent as text. With a collection, a document reading speaks only the collection's included
  passages, even where the reader shows surrounding text
  ([AI_SERVICES](AI_SERVICES.md#speech-read-aloud)).
- Read segment by segment; hosted audio of the next segment is asked for only near the end of
  the current one. A hosted reading *from here* or of
  the whole document, and any other estimated at `CONFIRM_PERCENT` (3 %) of today's allowance or
  more, shows its length and share first and waits for confirmation.
- The chosen model is never replaced: a model that cannot speak the language is reported. The
  browser's own voice is free and uses no allowance. Settings apply from the next segment,
  speed at once; they are kept in this browser per principal.
- The part being spoken is marked with a CSS Custom Highlight, which leaves the text and the
  reader's selection untouched (a browser without it shows no mark rather than alter the text),
  and outlined on the scan; a translation is never marked in the original.
- **Replay.** A completed hosted reading of at most 4,000 characters is kept in memory for 30
  minutes (`REPLAY_MAX_CHARACTERS`, `REPLAY_TTL_MS`); *Read again* plays it without requests
  only for the same source and the same model, voice and language.
- **Lifecycle.** Leaving a document (or its collection) stops a reading of its original text and
  forgets its replay (`leave()`); a translation's text, which was supplied as text, is not
  stopped by navigation. Changing account stops and forgets either.
