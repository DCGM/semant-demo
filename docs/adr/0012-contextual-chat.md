# ADR 0012 - Contextual chat in the right sidebar

Status: accepted (proposed with #243; product decisions made by a maintainer on 2026-11-02,
later amendments dated below). Implementation:

| Part | State |
|---|---|
| Document chat and summary (#248, #843, #651) | implemented |
| Search chat and summary (#245, #931, #651) | implemented |
| Collection chat (#247) | implemented (plan once, not model tools) on the collection pages except Annotations, which keeps its span discussion (decided on #897; consolidation drafted in #938) |
| A strategy the user chooses for these chats (#846, #986) | implemented: one app-wide setting; a Chat assistant configuration answers within the chat's scope, without web search |

The current behaviour is described in [CHAT.md](../CHAT.md); where this ADR's technical
contract below differs from it (it was written as the target before delivery), CHAT.md and
the code are current.

Date: 2026-11-02. Parent: #104. Refines ADR 0003 (request-scoped AI) and ADR 0006 (search
chat scope) without changing the confirmed Q3 decision; implemented by #245 (Search),
#247 (collection) and #248 (document).

How the chats work today, together with the other AI chats: [CHAT.md](../CHAT.md).

## Context

Three pages get a Chat tool in the shared right sidebar: Search (#245), a user collection
(#247) and a document in a collection (#248). Each must answer only from what its page is
about, and the three must not invent incompatible rules for scope, history, citations and
the backend. Already in place:

- The sidebar shell and panel registration, with page-owned state and `createContextGuard()`
  for stale requests (`docs/RIGHT_SIDEBAR.md`, sections 2-5).
- Source navigation: conversation-wide `S1`, `S2`... labels, the Sources panel and the
  Document panel with *Return to cited passage* (#246, #244), and summary citations that
  scroll the reader (#249).
- ADR 0006 (confirmed): search chat uses the retrieved results or an explicitly selected
  subset, never a wider set; a new search or selection is a new context; chat history
  persistence (Q6) is deferred.
- Backend: `POST /api/rag` (corpus Chat assistant; it took source text from the client,
  which ADR 0006 does not allow for new chats; replaced by the streamed `POST /api/rag/chat`
  with sources by id in #932/#554), `POST /api/summarize/{type}` and the
  document summary route (#249; both removed in #651, when the chat routes took over the
  summaries), the streamed span discussion `POST /api/ai/discuss_span`,
  the agentic RAG pipeline with tool calls, `count_annotations`, and the daily AI allowance
  (#396, #408).

## Product decisions (maintainer, 2026-11-02)

1. **History lives in memory, one conversation per scope.** Nothing is stored on the
   server; Q6 stays deferred. A reload or leaving the page loses a Search conversation.
   Document chat keeps its conversation in the browser (maintainer, 2026-11-12): one per
   document of a collection and signed-in user, its latest, so it comes back after a reload
   or on returning to the document and the next question continues it; *New conversation*
   forgets it. A user keeps the 20 most recently used ones, each for 30 days after its last
   answer; signing out removes them (an expired session keeps them). When the scope changes
   (another search, selection, document or collection), the same thing happens everywhere:
   - an answer still streaming is stopped;
   - the old conversation stays visible, marked with a notice that says what the next
     question will be about;
   - the next question starts a new conversation and the old one is dropped.

   Another document or collection page is a new page, so its chat starts empty, or with
   that document's kept conversation.
2. **Which chat a page shows.** Search: Search chat. Collection pages (overview,
   documents, tags...): Collection chat. A document page inside a collection: Document chat
   only, not Collection chat.
3. **Search chat (#245)**
   - Scope: the selected results if any are checked, otherwise all retrieved results of the
     current search. The panel always says which ("Asking about 3 selected results",
     "Asking about all 600 results").
   - "All results" are the search's whole ranking, also the results not loaded yet (#846,
     #931, maintainer, 2026-12-03; this replaces "the results loaded on the page, at most the
     first 20", 2026-11-11). Up to 20 results are given to the model whole; a question about
     more searches only within them (one planning call: queries within the results, or their
     best-ranked ones) and the answer says how many it used. A summary is of the first 20
     (2026-12-04). *Load more* does not change the scope.
   - A question that searches within the results may show a found result with its
     neighbouring chunks as that result's context, not as further results (ADR 0006
     amendment, #930); see [CHAT.md](../CHAT.md#search-chat-results-evidence-context-and-citations).
   - A citation shows its result and opens it in the Document panel; it never selects the
     result, which would change the scope.
   - Any selection change is a scope change (decision 1), including unchecking the last
     selected result: the notice then says the next question is about all results. The
     scope never changes without that notice and a new conversation, so nothing widens
     silently (ADR 0006).
   - **Summary is part of the chat** (maintainer, 2026-11-11; this replaces "the Summary
     panel stays a separate tool" with a *Discuss in chat* action). One *AI Chat* panel on
     Search and in the document reader: the suggested messages *Summarize briefly* and
     *Summarize in detail* (always shown) summarize the chat's scope (bounded: a search
     summary reads its first 20 results, a document summary the document's first
     `chunk_limit` chunks in the collection, each saying when it covers only part), and the
     summary is the conversation's answer to that message, its citations the answer's
     sources, so follow-up questions ask about it. Each page also suggests a few questions
     of its own while the conversation is empty. The summary scopes Focused/Broader/Extensive are gone; the document summary
     covers only the document's chunks in the collection, as the chat does (ADR 0006).
     Since #651 the chat routes make the summaries too (a request with `summarize` instead of
     a question), streamed like an answer with the summarizer's prompts and its own model
     tier, so the client sends no source text and citations are mapped once, on the server.
   - Signed-out users may use it under the daily AI allowance and its warnings, like Summary
     and the Chat assistant.
4. **Document chat (#248)**
   - The document is only the chunks of it that are in the collection (ADR 0006: collection
     document context is limited to the included content); other chunks are never read or
     cited.
   - These chunks go to the model whole when there are at most 100 of them and they fit the
     feature's input limit beside the history budget. Otherwise each question gets passages
     chosen for it, and the answer says so (#843, decided with the maintainer 2026-11-29/30):
     one planning call turns the question and the end of the conversation into either one
     to three standalone search queries within the document or a position (beginning,
     middle, end) read by order; search hits come with one neighbour on each side. The
     chat calls the shared document-scoped services (#842) directly, not through MCP, behind
     a small retriever interface that #846's strategies can reuse. Budgets (configurable):
     about 10,000 tokens of passages, 8,000 of history (newest exchanges first), at most two
     model calls per question.
   - A question may be about the reader's text selection or the annotation open in its
     popover (#843, decided with the maintainer 2026-11-30): the request names it (`focus`:
     a chunk id and UTF-16 offsets, or a span id) and the server reads its text, and an
     annotation's tag name and definition, within the scope. The selection is marked in the
     passages and described before the question. A long document's answer reads it with two
     neighbouring chunks on each side first (selections longer than the evidence budget are
     cut and the answer told so); the planning call still runs, sees the selection and may
     answer `none` when it and its surroundings are enough, so a document-wide question asked
     while text is selected still searches. A focus that is no longer there (the annotation
     deleted, its chunk out of the collection) is refused (404) rather than ignored.
   - The span discussion (*Discuss with AI* in an annotation's popover,
     `POST /api/ai/discuss_span`) stays a separate chat about one annotation and its tag.
     Document chat does not replace it.
5. **Collection chat (#247)**
   - It starts with the collection's name, description and document count.
   - More information is fetched by the model, per question, through read-only tools limited
     to the collection: search the collection's text; tags with approved / unresolved
     suggestion / rejected counts (overall or per document); list documents (title, year,
     annotation counts); annotated passages of a tag.
   - Members are not given to the model.
   - #339 stays the tool for explicit annotation-set analysis and inconsistency review; the
     passages tool returns a bounded sample, not a whole annotation set.
   - *Changed 2026-12-07 (user, #247):* no model tools. One planning call (*plan once*, as the
     other sidebar chats since #843/#931) chooses a search within the collection and the facts to
     read: statistics, tags with their definitions, and documents with their metadata (at most 50,
     optionally filtered). Two calls per question on the small tier instead of a tool loop on a
     tools-capable one. Members stay excluded. Annotations as facts come later; on the Annotations
     tab the collection chat is to take the open annotation as focus (a later PR of #247).

## Technical contract (proposed)

### Backend

- **One feature, three routes.** A new `features/chat/` with one service; the routes name
  their scope in the path, so access checks reuse the existing collection/document rules:

  | Route | Scope | Access |
  |---|---|---|
  | `POST /api/search/chat` | `chunk_ids`: the result set the page chose | optional sign-in; allowance |
  | `POST /api/user_collections/{cid}/chat` | the collection | sign-in, collection read access; allowance |
  | `POST /api/user_collections/{cid}/documents/{did}/chat` | the document's chunks in the collection; the document must belong to it | sign-in, collection read access; allowance |
  | `POST /api/documents/{did}/chat` (added in #1022) | all chunks of a public document | optional sign-in; the document must be public; allowance |

  Sign-in and read access follow the document summary route
  (`POST /api/user_collections/{cid}/documents/{did}/summary`, replaced by this route's
  `summarize` in #651); the allowance is the daily AI
  allowance of the caller (`get_allowance_budget`).

- **Request:** `question`, `history`, for Search `chunk_ids` (bounded by the search
  result limit), and for a document optionally `focus` (`{"kind": "selection", "chunk_id",
  "start", "end"}` or `{"kind": "annotation", "span_id"}`, #843). Instead of `question`, a
  request may send `summarize` (`short` | `detailed`, #651): exactly one of the two; a summary
  takes no `focus` and is not given the history. History is the earlier turns (bounded like `RAG_HISTORY_LIMIT`): each has
  its role and text, and an assistant turn also has the chunk IDs its citations referred to,
  in citation order.
- **Sources are loaded on the server.** It loads every source by ID and rechecks access on
  each request; the client never sends source text. History never adds sources: the chunks
  an earlier answer cited are reloaded only when they are inside the current scope.
- **One numbering per request.** The server numbers every chunk it gives the model
  (`[doc1]`, `[doc2]`...) once per request, the current turn's and the earlier answers'
  together, and rewrites the citations in the history text to these numbers before sending
  it. A citation in the history to a chunk that is no longer in scope is removed, so an old
  number can never point to another chunk.
- **Response:** an NDJSON stream (one JSON object per line, as `postNdjson()` reads),
  with its own event format; it is not the span discussion's `SpanChatDelta`:
  - `{"event": "progress", "step": "search_collection"}` while a tool runs (collection and
    long document chat);
  - `{"event": "delta", "text": ...}`;
  - `{"event": "sources", "sources": [{"citation": N, "chunk_id", "document_id", "order",
    "from_page", "to_page"}]}`;
  - a final `{"event": "end", "coverage": "all" | "part" | "retrieved", "used_chunks",
    "total_chunks", "retrieval", "focus"}` (`retrieved`: a document chat chose `used_chunks`
    of the document's `total_chunks` for the question; `retrieval` says how: `search`,
    `beginning`, `middle` or `end`; `focus`: `selection` or `annotation` when the answer was
    given one, and a retrieved answer with a focus but no `retrieval` read only it and its
    surroundings) or `{"event": "error", "code", "message"}`. No `end`
    means interrupted.
  - `code` is `too_large` (the input went over the limit after the stream started, e.g. by
    a tool result), `refused` (the allowance or a call limit refused a further model call)
    or `failed`. Refusals before the stream starts stay HTTP errors (429, 413).
- **Citations:** the model cites `[docN]` as in Summary and RAG; the server maps N to a
  chunk it gave the model and drops citations it cannot map, so the client never gets a
  chunk outside the scope.
- **Tools** (collection chat; document chat uses only its in-document search): the
  collection id and user come from the route, never from the model's arguments; at most 4
  tool calls per question; every tool result is bounded (rows and characters) so that it
  fits the input limit. Tool output and document text are data, not instructions.
- **Limits and cost:** one LLM feature `context_chat` in the model catalog with its own
  `FeatureLimits`: input and output tokens, `max_calls` (the tool rounds plus the answer,
  5 at most) and a `reserve_usd` sized for that many calls. One AI operation per question
  reserves `reserve_usd` before the stream (429 when refused) and is settled with the cost
  of the calls actually made when it ends or the client disconnects (ADR 0003), as the
  agentic RAG's multi-call operations are.
- **Fitting the input:** before the first call the server drops the oldest history turns
  until the request fits the input limit (the current question and the scope's chunks
  first). A request that cannot fit even without history is 413 before the stream, as in
  the document summary; growth during the stream ends it with `too_large`.
- **Errors** are content-free in logs (questions and document text are user content).

### Frontend

- `features/chat/`: one composable `useScopedChat(scope)` and one `ScopedChatPanel.vue`,
  used by all three pages. The page owns the scope (Search: the chosen results' ids with the
  search's criteria and collection; `collectionId`; `collectionId` + `documentId`) and passes
  it in.
- A scope change, a new question replacing a running one, or unmount aborts the request
  through `createContextGuard()`; a late event cannot reach the new conversation. After a
  scope change the panel keeps the old messages with the notice of decision 1.
- Citations use the conversation-wide `S` labels of #246. Search: a citation scrolls to and
  highlights its result and opens it in the Document panel (#244); it never changes the
  selection, which would change the scope (decision 3). Collection: the Document panel, with a
  link to open the document in the reader. Document: the reader scrolls to the chunk and
  highlights it, as summary citations do (#249), without touching an open annotation or
  selection.
- The panel shows the scope above the input, the coverage notice for a partial document,
  the allowance warnings, errors, and a *New conversation* action.

## Delivery

1. **Prototype: document chat (#248), first version.** The Chat panel in the document's
   sidebar, the document route with server-side loading and access checks, streamed answers,
   `[S1]` citations that scroll the reader, in-memory history. Only the document's chunks in
   the collection are used. A document that does not fit the input limit is cut to its first
   chunks with a "based on the first N passages" note, as the document summary does.
   Replaced by retrieval within the document (#843, decision 4).
2. **Feedback** from users on test-main; this ADR is updated with what changes.
3. Then the rest of document chat, Search chat (#245) and collection chat (#247).

## Consequences

- Each child issue implements its route, page wiring and tests on top of the shared
  service and panel; the first one (planned: #248) also adds them.
- The existing Chat assistant (`/api/rag`) is not changed by this ADR. Its client-supplied
  source text and history stay as they are until it is aligned in a separate issue
  (done in #932/#554: `POST /api/rag/chat` with the common events and sources by id).
- Persistent or shared history, passage scope in document chat, and annotation-set analysis
  (#339) are separate decisions.

## Verification

- Backend: denial for a collection or document without access (including after sharing is
  revoked), a document not in the collection, `chunk_ids` the user may not read, history or
  tool arguments trying to reach another collection, citations outside the scope dropped,
  tool-call and result bounds, allowance admit/settle on success, error and disconnect.
- Search chat (ADR 0006): full retrieved set, selected subset, empty selection, missing or
  revoked sources, no fallback to broader retrieval, selection change starting a new
  conversation.
- Document chat: only the document's chunks in the collection (a collection holding part
  of a document), whole chunks vs. retrieval with the coverage notice.
- History: an earlier answer's citation keeps pointing to its chunk after renumbering; one
  to a chunk no longer in scope is removed; the oldest turns are dropped to fit the input.
- Stream errors: `too_large`, `refused` and `failed` after the stream started; 413 and 429
  before it.
- Frontend: scope change and route leave during a stream, a late answer after a new
  question, citation navigation per page, annotation state preserved in the reader.
