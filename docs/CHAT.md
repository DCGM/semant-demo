# AI chats

semANT has several AI chats. They differ in what they may read (their *scope*) and in how they
choose the passages a model answers from (their *strategy*), but most share one request flow.
This page describes them together: what exists, how a request runs, where the code is and what
is planned. Decisions and their reasons are in [ADR 0012](adr/0012-contextual-chat.md)
(contextual chat) and [ADR 0006](adr/0006-context-and-text.md) (context and source text); the
details of each route are in [ARCHITECTURE.md](ARCHITECTURE.md#contextual-chat-featureschat-adr-0012),
the panels in [RIGHT_SIDEBAR.md](RIGHT_SIDEBAR.md).

## The chats

| Chat | Where | Route | Scope | Passages chosen by | Model feature |
|---|---|---|---|---|---|
| **Search chat** (#245, #931) | *AI Chat* panel on Search (Passages mode) | `POST /api/search/chat` | the selected results, or all the search's results (its ranking, not only the loaded ones) | up to 20 results: fixed, the first that fit; more: *plan once* within the results (below) | `context_chat` |
| **Search summary** (#651) | *Summarize briefly / in detail* in the same panel | the same route, `summarize` | the first 20 of the Search chat's results | fixed: the summarizer's prompt | `search_summary` |
| **Document chat** (#248, #843) | *AI Chat* panel in the document reader | `POST /api/user_collections/{cid}/documents/{did}/chat` | the document's chunks in the collection | the whole document, or *plan once* (below) | `context_chat` |
| **Document summary** (#249, #651) | *Summarize* in the same panel | the same route, `summarize` | as the document chat | fixed: the first `chunk_limit` (40) chunks | `document_summary` |
| **Span discussion** | *Discuss with AI* in an annotation's popover (document view), and the *AI Chat* panel of the collection's annotation workspace about the open annotation (#679) | `POST /api/ai/discuss_span` | one annotation, its tag and a window of text around it | fixed: the span and its surroundings | `span_chat` |
| **Annotation-set discussion** (#978) | the same *AI Chat* panel of the annotation workspace, scope *Selected* or *All filtered* | `POST /api/ai/discuss_annotations` | a fixed set of the collection's annotations: the checked ones, or every match of the query (a ranked query: its top k) | all of the set if it fits the budget, otherwise a seeded sample spread over documents (a ranked set: its most relevant), disclosed | `annotation_chat` |
| **Chat assistant** | the *Chat Assistant* page (`/rag`) | `POST /api/rag/chat` (streamed, #932), `POST /api/rag/explain` | the public corpus, with year, date and language filters | a RAG pipeline (Basic-, Adaptive- or Agentic-RAG) | `rag` |
| **Collection chat** (#247) | collection pages but Annotations (AI Chat panel; Annotations: a later PR of #247) | `POST /api/user_collections/{cid}/chat` | the collection's chunks, and its facts: statistics, tags, documents' metadata (not its members) | *plan once* within the collection, plus the facts the plan asks for (below) | `context_chat` |

Not chats, but related:

- **MCP** ([MCP.md](MCP.md)): an outside AI client searches and reads the public corpus through
  tools; semANT makes no model call. The document chat uses the same document-scoped services
  (#842), called directly.
- **`POST /api/question`**: an older one-shot answer from search results sent by the client. The
  frontend no longer calls it.

## How a contextual chat request runs

The Search chat, the document chat and their summaries (`features/chat/`) follow the same steps.
The span discussion follows the same rules with its own code; the Chat assistant differs (see
[Strategies](#strategies)).

1. **Check access and read the scope**, before anything is streamed. A denied request is 401 or
   404 (ADR 0007: a collection the user cannot read is "not found") and reads nothing else. A
   scope that no longer holds anything is 404, invalid filters 422.
2. **Admit one AI operation** against the caller's daily allowance (ADR 0003, `features/quota`).
   A refusal is 429, still before the stream.
3. **Choose the passages**, inside the operation, so a planning call is counted with the answer.
4. **Build the model input:** a system prompt, the earlier conversation and the last message
   with the passages, each labelled `[doc1]`, `[doc2]`… in this request's order, and a note on
   how they were chosen. Everything is fitted to the feature's input limit.
5. **Stream the answer** as NDJSON events (below). The citations are mapped back to chunks on the
   server.
6. **Settle the operation** with the cost of the calls made, also when the client leaves (#563).

Rules every chat follows:

- **The server reads every source.** The client sends ids, positions and the earlier
  conversation, never source text (ADR 0006). An id outside the scope is left out, never replaced.
  The Chat assistant too (#554, #932): a follow-up, an explanation and a rating name an answer's
  sources by chunk id; the server reads public chunks again, and web results (no stored chunk)
  are not carried over.
- **The scope never widens silently.** A changed scope (a new search, another selection or
  document) stops a running answer and starts a new conversation; the panel says what the next
  question is about (ADR 0012 decision 1).
- **Nothing is stored on the server.** The client keeps the conversation and sends it with each
  question.
- **Logs carry no content:** no question, history, document text, queries or answer; only counts,
  kinds and exception classes.

## Building blocks

| Part | What it does | Code |
|---|---|---|
| Scope | access check and the chunks a chat may read | `features/documents/service.py` (`document_scope`, `read_scope_index`, `read_scope_chunks`); `features/search/service.py` (`read_search_hits`, `results_scope`) |
| Retriever | search and neighbours only inside one checked scope (`PassageRetriever`); a document scope adds reads by position; chunks with text for the RAG pipelines (`ChunkRetriever`) | `PassageRetriever`, `ResultsRetriever`, `ChunkRetriever`, `PublicCorpusRetriever` in `features/search/scoped.py`; `DocumentRetriever`, `ScopedRetriever` in `features/chat/document_evidence.py` |
| Strategy contract | what a route streams: a strategy built on a checked scope, emitting the common events | `ChatStrategy`, `StreamingLlm` in `features/chat/strategy.py`; the RAG pipelines through `RagStrategy` in `features/rag/strategy.py` |
| Planning (*plan once*) | one model call that turns a question into an action; the planned searches within the scope | `parse_plan`, `plan_messages`, `plan_retrieval`, `search_hits`, `PlanOnceSettings` in `features/chat/plan_once.py`; the document's `PLAN_PROMPT`, ranges and `gather_evidence` in `document_evidence.py`; the results' `PLAN_PROMPT`, `top` and `gather_results` in `results_evidence.py` |
| Selection or annotation | the reader's selection or open annotation, read again in the scope | `features/chat/document_focus.py` |
| Framing and fitting | how passages are put before the model; fitting passages and history to the limit | `DocumentFraming`, `SearchFraming`, `ResultsFraming` (results chosen for the question, neighbours as context), `fit_request` in `features/chat/service.py` |
| Answer stream | events, citation mapping, errors, the operation | `answer_events`, `cited_sources`, `rewrite_citations` in `service.py`; events in `features/chat/schemas.py` |
| Summaries | the summarizers' prompts as a chat answer | `results_summary_input`, `summary_input` in `features/summarization/` |
| Routes | the two chat routes | `features/chat/routes.py` |
| Models and limits | tiers per feature, input and output limits, call caps, allowance reserves | `configs/llm_models.yaml`, `adapters/llm/gateway.py` |
| Frontend | the conversation, stream handling, scope changes, browser storage | `features/chat/useScopedChat.ts`, `ScopedChatPanel.vue`, `chatStorage.ts`, `chatCoverage.ts`; `features/documents/readerFocus.ts` |

## Scopes

| Scope | What may be read | Checked by | Used by |
|---|---|---|---|
| Search results | the ids the page chose, read again under the search's criteria and collection | `read_search_hits` (collection access, filters) | Search chat with up to 20 results, and summary |
| A search's results, searchable (#930) | the passages one passage search returned (its ranked ids as the page sends them, up to `SEARCH_PASSAGES_LIMIT`) or a selection of them, searched and read only under the search's criteria and collection (the ids are not checked against the text query, as for Analytics of a ranked result); no keyword fallback when the query cannot be embedded; a result's neighbours in its document are read as its context though they need not be results | `results_scope`, `search_result_passages`, `read_result_contexts` (`ResultsRetriever`) | Search chat with more than 20 results (#931) |
| Document in a collection | only the document's chunks linked to the collection, never the whole document (#279) | `document_scope` (collection read access, document in the collection) | document chat and summary |
| Public document | all chunks of a public document | `document_scope` without a collection | MCP tools |
| One annotation | the span, its tag, its document's metadata and the text around it: the span's chunks and up to two neighbouring chunks on each side, also those the collection does not link (wider than *Document in a collection*: the annotation is collection data, ADR 0007; its document is reached through the span's chunk) | `span_chat.py` (collection access, span in the collection, the span's chunk still linked to the collection: a span left on a removed document or chunk reads nothing, 404) | span discussion |
| An annotation set (#978) | the stored text, left/right context, tag with its definition, status, origin, accepted attribute values and document title/year of each annotation of the set the client sends (at most 5,000 ids, resolved when the conversation started); the source text around them is not read | `set_chat.py` (collection access; each id read from the collection's tenant; only annotations whose chunk is still linked to the collection and whose text is current; the others counted as `missing` / `unavailable`, never replaced; none readable: 404) | annotation-set discussion |
| Public corpus | public documents, narrowed by year, date and language; one search vector per answer; read by id (public chunks only) | `PublicCorpusRetriever` in `features/search/scoped.py` (a `ChunkRetriever`: returns the chunks' text, can only be narrowed, `Narrowing`) | Chat assistant |

### Search chat: results, evidence, context and citations

Five things are kept apart in the Search chat ([ADR 0006](adr/0006-context-and-text.md#search-chat---confirmed),
[ADR 0012](adr/0012-contextual-chat.md) decision 3):

1. **Allowed result set** (the scope): the selected results, or, with none selected, all the
   search's results (its whole ranking, also those not loaded). The server reads them again
   under the search's criteria and collection; it never reruns the query or adds other results.
2. **Evidence**: the results an answer is given and may cite. Up to 20 results: all of them, the
   first that fit. More: the results a planning call finds within the set, or its best-ranked
   ones (*plan once*, below). A summary: the first 20.
3. **Context neighbours**: when the plan searched, each found result comes with one neighbouring
   chunk on each side from its document, shown as its `Before:` / `After:` text (user decision,
   #930). A neighbour need not be a result nor match the search's filters, but is read only from
   the document's scope for the search (the collection's chunks of the document, or a public
   document's). It is not numbered, so a fact from it cites its result; it never joins the
   result set or the selection. Up to 20 results and the `top` action read no neighbours.
4. **Citation target**: always a result of the set (`S1`, `S2`… in the panel).
5. **UI selection and focus**: clicking a citation scrolls to and highlights its result (on wide
   screens) and opens it in the Document panel; a result not loaded only opens there. It never
   checks or unchecks a result: only the user changes the selection, and that is a scope change.

Example: a search filtered to Hungarian returns 50 ranked results, with none selected.
With the default threshold of 20, a question may trigger the `search` action within those
results. If it finds a Hungarian passage followed by a Czech chunk in the document's
scope, the Czech text may be given to the model as context. The answer cites the Hungarian
result for a fact from the Czech text; the Czech chunk does not become a result, a source
of its own or part of the selection.

## Strategies

How a chat chooses the passages it answers from.

- **Fixed set.** The scope itself is the evidence. The Search chat with up to
  `SEARCH_CHAT_WHOLE_MAX_RESULTS` (20) results sends them in result order; when they do not all
  fit, the first ones go and the answer says it is based on a part (`coverage: part`).
- **Whole document.** A document chat scope of at most `DOCUMENT_CHAT_WHOLE_MAX_CHUNKS` (100)
  chunks that fits beside the history budget goes whole (`coverage: all`).
- **Plan once** (#843, the document chat for a longer document; shared code in
  `features/chat/plan_once.py` since #931). One planning call reads the
  question, the last two exchanges and the user's selection, and replies with JSON:
  - `search`: one to three standalone queries; the hits come with one neighbour on each side,
    and the chunks the last answer cited come first, so a follow-up keeps its evidence;
  - `range`: read the beginning, middle or end of the document by order;
  - `none`: the selection and its surroundings are enough (only with a selection).

  An unusable reply searches for the question itself. The passages fill an evidence budget
  (`DOCUMENT_CHAT_EVIDENCE_TOKENS`) and the answer says how they were chosen
  (`coverage: retrieved`). At most two model calls per question.

  The Search chat with more results (#931, `results_evidence.py`) plans the same way among the
  results only: `search` (queries within the results, the last answer's cited results first,
  one neighbour on each side) or `top` (the 25 best-ranked results, no neighbours); `range` and
  `none` are not its actions. Only results are numbered; a neighbour is shown as `Before:` /
  `After:` text of its result, so citing it cites the result. Budget
  `SEARCH_CHAT_EVIDENCE_TOKENS`, history `SEARCH_CHAT_HISTORY_TOKENS`.
  The collection chat (#247, `collection_evidence.py`) plans the same way over a whole collection
  (`CollectionRetriever`: its chunks after a read check, never the rest of the corpus): `search`
  (queries within the collection, the last answer's cited chunks first, checked when read, one
  neighbour on each side) or `none`, and besides `facts` (user decision, 2026-12-07, instead of
  ADR 0012's model tools): `stats` (the collection's counts), `tags` (at most 100, by name, each
  definition cut to 300 characters) and `documents` (the 50 oldest, or newest, with title, authors,
  year, language, publisher and type, and how many match; optionally filtered by title words, an
  author's name (every word), years or languages (codes or English names, all codes of each); a
  filter that cannot be used is named in the list as not applied). The answer is told the collection's name, description and document count
  always (read after the allowance admitted the question); the facts come as one uncited block before
  the passages (statistics, documents, then tags), with all of `COLLECTION_CHAT_EVIDENCE_TOKENS` the
  passages leave (they are read within half of it), so only passages are cited. The `end` event lists the facts given
  (`facts`; a section left out for room is not listed); `retrieval` is `search` when the plan
  searched (also when nothing was found) and null when it read no passages. The members are never given to the model (ADR 0012).
- **Selection first.** With a selection or open annotation, its chunks and two neighbours on each
  side are read first; the plan fills the rest of the budget.
- **Summary.** The summarizer's configured prompt over a fixed set (Search: the chat's first 20
  results, `coverage: part` when there are more; document: the first `chunk_limit` chunks). The conversation is not given to it.
- **RAG pipelines** (the Chat assistant, `features/rag/pipelines/`), configured in YAML
  (`configs/rag/`), each with its own model tier:
  - **Basic-RAG** (`RagGenerator`): rewrite the question with the history, search once, answer;
  - **Adaptive-RAG** (`IncrementalAdaptiveRagGenerator`): widens retrieval step by step (more
    queries, HyDE), grades the passages and the answer, may fall back to web search;
  - **Agentic-RAG** (`xmartiAgentRag`): a model with tools (query expansion, decomposition,
    retrieval assessment, evidence synthesis).

  The deployed demo offers the configurations in `configs/rag/demo_configs/`; the user picks one
  on the page. `/api/rag/explain` explains a selected part of an answer with the configuration
  that gave it.

  They search only through the `ChunkRetriever` the service gives each request (#932) and never
  keep it. A follow-up's history names each answer's sources by chunk id. For the Adaptive
  pipeline, which starts a follow-up from the last answer that had sources, the service reads
  them again (`ChunkRetriever.chunks`, at most 200 per request) and keeps that answer's
  citations, renumbered to them; other citations in the history are removed, so the model never
  sees a citation of a passage it is not given. Explain gets the explained answer's sources the
  same way (#554). Both read inside the admitted operation (a refused request reads nothing; a
  store failure is an `error` event, or 503 for Explain). An earlier turn longer than 20,000
  characters is cut, not refused. The pipelines answer
  whole (not streamed). The answer leaves with `[docN]` citations (`citations.normalize_citations`) and the configuration's id
  (`strategy_id`); each configuration says whether it reads the history and explains
  (`/api/rag/configurations`: `history`, `explain`; the page hides Explain and says when the
  history is not used). `POST /api/rag/chat` streams a `features/rag/strategy.RagStrategy`, which
  runs a pipeline as a `ChatStrategy`: the whole answer as one `delta`, all the passages it was
  answered from (each with the `passage` the server read, for the page's source list; web results
  with their address) and `end` with the configuration as `strategy`. See ARCHITECTURE.md,
  *RAG System*.

## Events and citations

A contextual chat streams one JSON object per line (`features/chat/schemas.py`):

- `delta`: a piece of the answer's text;
- `sources`: the cited chunks (`citation`, `chunk_id`, `document_id`, `order`, pages), sent also
  before an error, so a partial answer keeps its citations. The Chat assistant sends every
  passage its pipeline answered from, cited or not (each with its `passage`), so the page lists
  them all and a follow-up starts from them all; a web result has `origin: web`, `url` and
  `title`;
- `end`: `coverage` (`all`, `part`, `retrieved`), `used_chunks`, `total_chunks`, how the
  passages were chosen (`retrieval`, `focus`) and, for a RAG pipeline, its configuration
  (`strategy`);
- `error`: `too_large`, `refused` or `failed`, with a message safe to show.

A stream without `end` or `error` was interrupted. `[docN]` is numbered per request; the panel
relabels cited chunks as `S1`, `S2`… for the whole conversation. Earlier answers go back with the
chunk ids their citations referred to; the server renumbers them for the new request and removes
citations of chunks it does not give the model.

The span discussion streams its own format (`SpanChatDelta`, ending with `{"done": true}`, or
`{"error": …}`). As with `end`, a span
discussion stream without `done` was interrupted: what arrived is marked *Interrupted* and the
error shown; an answer the user (or opening another annotation) stopped is marked *Stopped.*
An answer stopped or interrupted before any text stays as an empty, marked reply, so its question
does not look answered; such a question is not sent to the model again (`answeredTurns`), so the
turns stay alternating. The server checks again, as the stream starts, that the span's chunk is
still linked to the collection. The conversation is not a live region: a finished answer is
announced once to screen readers, and the streamed answer's Markdown is rendered at most every
100 ms.

The annotation-set discussion (#978, `AnnotationChatEvent`) sends first `coverage` (`requested`,
`used`, `method`: `all`, `stratified` or `ranked`, `seed`, `missing`, `unavailable`, `clipped`) with `sources`,
the labels the model may cite (`A1`, `A2`… → annotation ids), then `delta`s, then `citations`
(the labels the finished answer cited and how many citations named labels it was not given) and
`done`. Citations are read the same way on both sides: every `A<n>` inside a bracketed group
(`[A3]`, `[A3, A7]`, `[see A3]`). The panel links only labels of the answer's own `sources`
(`annotationCitations.ts`); others stay text, with a note how many (the server's count). The evidence fences each annotation's text and the block's
delimiters cannot be written inside it; the instructions say the annotations are quoted data, so
text in an annotation does not change the scope, the labels or the events.

## Conversations

- **Search chat:** in memory only; a new search or selection starts a new one.
- **Document chat:** kept in this browser per signed-in user and document of a collection (the
  20 most recently used, 30 days, removed on sign-out; `chatStorage.ts`).
- **Collection chat:** the same, one per collection (`collectionChatKey`), and the same on every
  collection tab that shows it; the 20 most recently used count the document and collection
  conversations together.
- **Span discussion and Chat assistant:** in memory, sent whole with each question; the server
  uses the last `SPAN_CHAT_HISTORY_LIMIT` or `RAG_HISTORY_LIMIT` messages. The dialog's
  conversation ends when it closes. The annotation workspace keeps one conversation per
  annotation while its page is open (the 20 most recently left, `spanConversations.ts`); editing
  the annotation's tag or boundaries starts a new one (with a notice; a review decision does
  not), and leaving the page, signing out or another signed-in user forgets them all (a late
  answer of the old session is dropped). An annotation whose source left the collection (*Source
  unavailable*) offers no conversation; its kept one continues if the source returns.
- **Annotation-set discussion:** in memory, one conversation per scope (*Selected*, *All filtered*)
  while the workspace page is open; the set (its ids, how it was resolved and the sample's seed) is
  fixed when the first question is sent and sent unchanged with every question, so a change of the
  selection or filters only offers a new conversation. Another collection, signing out or another
  user ends both; the server uses the last `ANNOTATION_CHAT_HISTORY_LIMIT` messages, at most
  `ANNOTATION_CHAT_HISTORY_CHARS` characters. An annotation edited since the set was fixed is read
  as it is now (e.g. with its new tag); one deleted or whose source left the collection is reported
  as not read.

The document chat gives the history its own budget (`DOCUMENT_CHAT_HISTORY_TOKENS`), and so does
the Search chat about many results (`SEARCH_CHAT_HISTORY_TOKENS`); with up to 20 results it gets
the room left after them. All send the newest exchanges first.

## Limits and settings

| Setting | Default | Where |
|---|---|---|
| Results sent whole in a Search chat question | 20 | `SEARCH_CHAT_WHOLE_MAX_RESULTS` |
| Results per Search chat summary | 20 | `MAX_SEARCH_CHAT_RESULTS`, `features/chat/schemas.py` |
| Results chosen per Search chat answer | 10,000 tokens | `SEARCH_CHAT_EVIDENCE_TOKENS` |
| History per Search chat question (many results) | 8,000 tokens | `SEARCH_CHAT_HISTORY_TOKENS` |
| Whole document up to | 100 chunks | `DOCUMENT_CHAT_WHOLE_MAX_CHUNKS` |
| Passages per document chat answer | 10,000 tokens | `DOCUMENT_CHAT_EVIDENCE_TOKENS` |
| History per document chat question | 8,000 tokens | `DOCUMENT_CHAT_HISTORY_TOKENS` |
| Input, output and calls per feature | e.g. `context_chat`: 48,000 in, 1,536 out, 2 calls | `configs/llm_models.yaml` |
| Chunks per document summary | 40 | `chunk_limit`, `configs/document_summarizer.yaml` |
| Span discussion | context window, history, temperature | `SPAN_CHAT_*` ([DEPLOYMENT.md](DEPLOYMENT.md)) |
| Annotation-set evidence per question | 40,000 characters, at most 150 annotations, 160 context characters per side, 4,000 characters of one annotation's text (longer: shortened with `…[clipped]`, counted as `clipped`) | `ANNOTATION_CHAT_INPUT_CHARS`, `ANNOTATION_CHAT_MAX_ANNOTATIONS`, `ANNOTATION_CHAT_CONTEXT_CHARS`, `ANNOTATION_CHAT_TEXT_CHARS` |
| History per annotation-set question | 12 messages, 24,000 characters (newest first, starting with a question) | `ANNOTATION_CHAT_HISTORY_LIMIT`, `ANNOTATION_CHAT_HISTORY_CHARS` |

## Planned

**Span discussion and contextual chat stay separate for now** (decided on #897): the annotation
workspace's *AI Chat* reuses the span discussion (its own route, stream format, prompt and
in-memory history) rather than the contextual chat's scopes, strategies and citations, so both
can stabilize without blocking each other. It answers about the open annotation, or (#978) about
the selected or all filtered annotations with their own `A` citations, and proposes no edits.
Consolidating the chat UI and infrastructure, computed statistics (#979), quality checks (#980) and workspace actions with an explicit review step
(#336) are drafted in [#938](https://github.com/DCGM/semant-demo/issues/938); a cheap
single-annotation discussion should stay possible.

[#846](https://github.com/DCGM/semant-demo/issues/846) makes choosing the passages a shared,
swappable *strategy* behind one contract, for the contextual chats and the Chat assistant. The
server fixes the scope; a strategy decides how to answer inside it and can never widen it. The
direction agreed so far (2026-12-03):

1. A scope type and a retriever limited to it, checked on the server (#930, done): a document,
   or a search's results (its whole ranked list or a selection of it), never other passages; a
   user collection (#247).
2. A strategy contract (`ChatStrategy`, done in the first PR of #931), with *plan once*
   generalized as the first strategy. A strategy produces
   the answer itself but emits the common events above (#931). The Search chat (second PR of
   #931, done) asks about all the search's results or the selection, and searches within them
   when there are more than 20.
   The Search chat exists only in Passages mode; what a chat reads in Documents mode (a ranked
   list of documents, not passages) is left for later (user decision for #931).
3. The Chat assistant's pipelines behind the same contract, its page kept working meanwhile
   (#932, done). Decided 2026-12-07: the Chat assistant keeps the public corpus (checked, through
   `PublicCorpusRetriever`); the pipelines on the scoped retriever with a common answer
   (`[docN]`, configuration id, capabilities) and `RagStrategy`, then the page on the streamed
   events with sources read by id (#554), replacing `POST /api/rag`. The sidebar chats offer no
   strategy choice yet (planned later).

Related: the annotation workspace chat (#679; to be joined with the collection chat, a later PR of
#247), authenticated MCP
(#845), summaries research (#357).
