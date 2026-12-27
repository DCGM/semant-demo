# AI chats

semANT has several AI chats. They differ in what they may read (their *scope*) and in how they
choose the passages a model answers from (their *strategy*), but most share one request flow.
This page describes them together: what exists, how a request runs, where the code is and which
directions are open. Decisions and their reasons are in [ADR 0012](adr/0012-contextual-chat.md)
(contextual chat) and [ADR 0006](adr/0006-context-and-text.md) (context and source text); the
rules of each route are under [Route rules](#route-rules), the panels' place in the app in
[RIGHT_SIDEBAR.md](RIGHT_SIDEBAR.md#6-existing-tools). Models, limits, the daily allowance and cost accounting
are in [AI_SERVICES.md](AI_SERVICES.md).

## The chats

| Chat | Where | Route | Scope | Passages chosen by | Model feature |
|---|---|---|---|---|---|
| **Search chat** (#245, #931) | *AI Chat* panel on Search (Passages mode) | `POST /api/search/chat` | the selected results, or all the search's results (its ranking, not only the loaded ones) | up to 20 results: fixed, the first that fit; more: *plan once* within the results (below) | `context_chat` |
| **Search summary** (#651) | *Summarize briefly / in detail* in the same panel | the same route, `summarize` | the first 20 still-readable Search chat results, in result order | fixed: the summarizer's prompt | `search_summary` |
| **Document chat** (#248, #843, #1022) | *AI Chat* panel in the document reader, and in the public document view | `POST /api/user_collections/{cid}/documents/{did}/chat`; in the public view `POST /api/documents/{did}/chat` (also for guests), or the collection route when the view was opened through a collection (`?collection=`) | the document's chunks in the collection; all chunks of a public document | the whole document, or *plan once* (below) | `context_chat` |
| **Document summary** (#249, #651) | *Summarize* in the same panel | the same route, `summarize` | as the document chat | fixed: the first `chunk_limit` (40) chunks | `document_summary` |
| **Span discussion** | *Discuss with AI* in an annotation's popover (document view), and the *AI Chat* panel of the collection's annotation workspace about the open annotation (#679) | `POST /api/ai/discuss_span` | one annotation, its tag and a window of text around it | fixed: the span and its surroundings | `span_chat` |
| **Annotation-set discussion** (#978) | the same *AI Chat* panel of the annotation workspace, scope *Selected* or *All filtered* | `POST /api/ai/discuss_annotations` | a fixed set of the collection's annotations: the checked ones, or every match of the query (a ranked query: its top k) | all of the set if it fits the budget, otherwise a seeded sample spread over documents (a ranked set: its most relevant), disclosed | `annotation_chat` |
| **Chat assistant** | the *Chat Assistant* page (`/rag`) | `POST /api/rag/chat` (streamed, #932), `POST /api/rag/explain` | the public documents (also for a signed-in user); a pipeline may narrow by year and language | *Standard* (the default, #991): *plan once* over the public documents (below); or a RAG pipeline (Basic-, Adaptive- or Agentic-RAG) | `context_chat` (Standard), `rag` (pipelines) |
| **Collection chat** (#247) | collection pages but Annotations (AI Chat panel; the annotation workspace keeps its own chat, #679, #978) | `POST /api/user_collections/{cid}/chat` | the collection's chunks, and its facts: statistics, tags, documents' metadata (not its members) | *plan once* within the collection, plus the facts the plan asks for (below) | `context_chat` |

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

1. **Check access and prepare the scope**, before anything is streamed. A denied request is 401 or
   404 (ADR 0007: a collection the user cannot read is "not found") and reads nothing else;
   invalid filters are 422. When source availability is checked depends on the strategy
   ([Search chat requests](#search-chat-requests)).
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
  kinds and exception classes. Each answer logs one `Chat answer finished` line with its chat,
  strategy, outcome, times, citations and model cost (#846,
  [OBSERVABILITY.md](OBSERVABILITY.md#llm-calls)).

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
| Frontend | the conversation, stream handling, scope changes, browser storage | `features/chat/useScopedChat.ts`, `ScopedChatPanel.vue`, `chatStorage.ts`, `chatCoverage.ts`; `features/documents/readerFocus.ts`, `features/documents/viewer/DocumentChatPanel.vue` (the document chat panel of both document views) |

## Scopes

| Scope | What may be read | Checked by | Used by |
|---|---|---|---|
| Search results | the ids the page chose, read again under the search's criteria and collection | `read_search_hits` (collection access, filters) | Search chat with up to 20 results, and summary |
| A search's results, searchable (#930) | the passages one passage search returned (its ranked ids as the page sends them, up to `SEARCH_PASSAGES_LIMIT`) or a selection of them, searched and read only under the search's criteria and collection (the ids are not checked against the text query, as for Analytics of a ranked result); no keyword fallback when the query cannot be embedded; a result's neighbours in its document are read as its context though they need not be results | `results_scope`, `search_result_passages`, `read_result_contexts` (`ResultsRetriever`) | Search chat with more than 20 results (#931) |
| Document in a collection | only the document's chunks linked to the collection, never the whole document (#279) | `document_scope` (collection read access, document in the collection) | document chat and summary |
| Public document | all chunks of a public document | `document_scope` without a collection | MCP tools, the public document view's chat and summary (#1022) |
| One annotation | the span, its tag, its document's metadata and the text around it: the span's chunks and up to two neighbouring chunks on each side, also those the collection does not link (wider than *Document in a collection*: the annotation is collection data, ADR 0007; its document is reached through the span's chunk) | `span_chat.py` (collection access, span in the collection, the span's chunk still linked to the collection: a span left on a removed document or chunk reads nothing, 404) | span discussion |
| An annotation set (#978) | the stored text, left/right context, tag with its definition, status, origin, accepted attribute values and document title/year of each annotation of the set the client sends (at most 5,000 ids, resolved when the conversation started); the source text around them is not read | `set_chat.py` (collection access; each id read from the collection's tenant; only annotations whose chunk is still linked to the collection and whose text is current; the others counted as `missing` / `unavailable`, never replaced; none readable: 404) | annotation-set discussion |
| Public corpus | public documents, narrowed by year and language; one search vector per answer; read by id (public chunks only) | `PublicCorpusRetriever` in `features/search/scoped.py` (a `ChunkRetriever`: returns the chunks' text, can only be narrowed, `Narrowing`) | Chat assistant's pipelines |
| Public documents, searchable (#991) | public documents' chunks, searched and read by id without the caller's rights (a signed-in user reads what a guest reads); a hit's neighbours from its public document | `public_scope`, `search_scope_passages`, `read_scope_contexts` (`ScopeRetriever.of_public`; the same functions and retriever as a collection's) | Chat assistant's Standard |

### Search chat: results, evidence, context and citations

Five things are kept apart in the Search chat ([ADR 0006](adr/0006-context-and-text.md#search-chat---confirmed),
[ADR 0012](adr/0012-contextual-chat.md) decision 3):

1. **Allowed result set** (the scope): the selected results, or, with none selected, all the
   search's results (its whole ranking, also those not loaded). The server reads them again
   under the search's criteria and collection; it never reruns the query or adds other results.
2. **Evidence**: the results an answer is given and may cite. Up to 20 results: all of them, the
   first that fit. More: the results a planning call finds within the set, or its best-ranked
   ones (*plan once*, below). A summary: the first 20 still-readable results.
3. **Context neighbours**: when the plan searched, each found result comes with one neighbouring
   chunk on each side from its document, shown as its `Before:` / `After:` text (user decision,
   #930). A neighbour need not be a result nor match the search's filters, but is read only from
   the document's scope for the search (the collection's chunks of the document, or a public
   document's). It is not numbered, so a fact from it cites its result; it never joins the
   result set or the selection. Up to 20 results and the `top` action read no neighbours.
4. **Citation target**: always a result of the set (`S1`, `S2`… in the panel, in the order of
   first citation, not result numbers). A citation's hover text and the Document panel's heading
   name the result's position in the ranking (`S1 · result 57`, *Result 57*; #1021), known also
   for a result not loaded.
5. **UI selection and focus**: clicking a citation scrolls to and highlights its result (on wide
   screens) and opens it in the Document panel. A result not loaded yet is loaded first, with
   the results before it, in Load more's pages (#1021), with a notice while it loads. A failed
   load says why in a notice and leaves the Document panel open. A later request to show a result
   (another citation, a card's *View context*, *Focus on result*) or a new search stops the
   loading before its next page and scrolls to nothing stale. Below the `md` breakpoint the
   sidebar covers the results, so only the Document panel shows the result and nothing is loaded.
   *Focus on result* in the Document panel loads the results up to the shown one in the same way. A citation never checks or unchecks a
   result: only the user changes the selection, and that is a scope change.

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
  (`ScopeRetriever.of_collection`: its chunks after a read check, never the rest of the corpus): `search`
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
  The Chat assistant's *Standard* (#991, `corpus_evidence.py`) plans the same way over the public
  documents (`ScopeRetriever.of_public`): `search` only (one to three queries, a query in Czech added for a
  question in another language; the cited chunks of the last answer with sources first, checked when
  read, one neighbour on each side). An answer that used no passages is shown as the model wrote it. The passages are framed as the collection chat's. The library's size
  is not counted, so `total_chunks` is the passages given (as for the pipelines). The cited
  passages are read again by id after the answer (`read_public_chunks`) and sent with their
  `passage`, which the page lists; one no longer public goes without it. Budget
  `ASSISTANT_CHAT_EVIDENCE_TOKENS`, history `ASSISTANT_CHAT_HISTORY_TOKENS`; one `context_chat`
  operation, as in the side chats (user decision for #991: the same model and limits wherever
  Standard answers).
- **Selection first.** With a selection or open annotation, its chunks and two neighbours on each
  side are read first; the plan fills the rest of the budget.
- **Summary.** The summarizer's configured prompt over a fixed set (Search: the chat's first 20
  still-readable results, `coverage: part` when more ids were sent; document: the first
  `chunk_limit` chunks). The conversation is not given to it.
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
  with their address) and `end` with the configuration as `strategy`. See
  [RAG pipelines](#rag-pipelines).
- **A chosen configuration in a side-panel chat** (#986). A Search, document or collection chat
  question may name a configuration (`strategy`, an id of `/api/rag/configurations`); its pipeline
  then answers instead of the chat's own strategy, within the same checked scope. The route checks
  the scope first (an outsider gets 401/404 whatever it names), then refuses an unknown
  configuration (400). The pipeline gets a `ScopedChunkRetriever` (`features/search/scoped.py`): it
  searches and reads by id only under the scope's authorized query (the search's results, the
  collection's chunks, the document's chunks in the collection; only chunks with a position), with display
  text; a narrowing (years, language) only adds conditions, HyDE embeds the query as a document, a
  blank query finds nothing and a longer one is cut to the search's limit. Search results of which
  none can be read any more are 404 before admission (looked up without their text), as for the
  chat's fixed-set path and summaries; Standard over a larger set reads its sources later
  ([Search chat requests](#search-chat-requests)). A search that is unavailable fails the answer
  with its own message. It does not
  search the web (`RagRequest.web_search_allowed`; `/api/rag/configurations` says which
  configurations could, `web_search`), and only the cited passages are sent, as the chats' own
  strategies send them. The previous answer's sources are read again through the same retriever,
  so only those still in the scope. One operation of the `rag` feature (its tiers and call
  limit). Summaries, and a document question with a selection or open annotation (`focus`), keep
  the chat's own strategy (the `end` event's `strategy` is then null); the collection's facts are
  given only by its own strategy. A chosen configuration's `end` event follows the side-panel rules:
  `coverage: retrieved`, `retrieval: search`, `used_chunks` the passages it read, `total_chunks` the
  scope's (the document's chunks with an order, the readable results, the collection's chunks).
  Every scope leaves out chunks without an order, so a citation can always be opened in the reader.
  The choice is one app-wide setting, made in *Settings* (also by a guest) or from a panel's
  *Change* and remembered in this browser (`chatStrategyStore.ts`, key `semant.chat.strategy`);
  the Chat Assistant page's selector is the same setting. The panels name the chosen strategy under their scope line, an answer by a configuration says
  so ("Answered by *name* from N passages it found, of the M here"), and a focused question
  answered with the chat's own strategy although a configuration was chosen says that too.

## Events and citations

A contextual chat streams one JSON object per line (`features/chat/schemas.py`):

- `delta`: a piece of the answer's text;
- `sources`: the cited chunks (`citation`, `chunk_id`, `document_id`, `order`, pages), sent also
  before an error, so a partial answer keeps its citations. The Chat assistant's pipelines send
  every passage they answered from, cited or not (each with its `passage`), so the page lists
  them all and a follow-up starts from them all; a web result has `origin: web`, `url` and
  `title`. Its Standard sends the cited ones, each with its `passage` (#991);
- `end`: `coverage` (`all`, `part`, `retrieved`), `used_chunks`, `total_chunks`, how the
  passages were chosen (`retrieval`, `focus`) and, for a RAG pipeline, its configuration
  (`strategy`);
- `error`: `too_large`, `refused` or `failed`, with a message safe to show.

A stream without `end` or `error` was interrupted. `[docN]` is numbered per request; the panel
relabels cited chunks as `S1`, `S2`… for the whole conversation. In the Chat assistant, selecting
a citation or source shows the source and marks every citation of it without scrolling the
conversation; opening its document is a separate action. Earlier answers go back with the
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
the labels the model may cite (`A1`, `A2`… → annotation ids; a label is the annotation's place in the
conversation's fixed set, so it means the same annotation in every turn and one not given leaves a gap), then `delta`s, then `citations`
(the labels the finished answer cited and how many citations named labels it was not given) and
`done`. With `citations` comes `facts` (#979): the statistics the answer was given, computed over the
whole readable set (`AnnotationSetFact`: the facet, its name, the annotations counted, each value's
label and count, the annotations without a value as their own `missing` line, and the values not
listed); the panel shows them collapsed under the answer. Citations are read the same way on both sides: every `A<n>` inside a bracketed group
(`[A3]`, `[A3, A7]`, `[see A3]`). The panel links only labels of the answer's own `sources`
(`annotationCitations.ts`); others stay text, with a note how many (the server's count). The evidence fences each annotation's text; every `<` and `>` of quoted text
(texts, contexts, names, titles, tag definitions) is replaced, so no part of the block's delimiters can be
written inside it. The tag definitions are inside the block, and the instructions say all of it is quoted data, so
text in an annotation does not change the scope, the labels or the events.

## Conversations

- **Search chat:** in memory only; a new search or selection starts a new one.
- **Document chat:** kept in this browser per signed-in user and document of a collection, or
  public document (#1022: a key apart from the collection ones; the public view opened through a
  collection shows that collection's conversation) (the 20 most recently used, 30 days, removed
  on sign-out; `chatStorage.ts`). A guest's public document chat is kept in memory only.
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
| Annotation-set evidence per question | 40,000 characters, at most 150 annotations, 160 context characters per side, 4,000 characters of one annotation's text (longer: shortened with `…[clipped]`, counted as `clipped`); of the 40,000, the set's statistics (#979) take at most 8,000 (a distribution that does not fit is left out whole; status, tag and attributes first, documents last) | `ANNOTATION_CHAT_INPUT_CHARS`, `ANNOTATION_CHAT_MAX_ANNOTATIONS`, `ANNOTATION_CHAT_CONTEXT_CHARS`, `ANNOTATION_CHAT_TEXT_CHARS`, `ANNOTATION_CHAT_FACTS_CHARS` |
| History per annotation-set question | 12 messages, 24,000 characters (newest first, starting with a question) | `ANNOTATION_CHAT_HISTORY_LIMIT`, `ANNOTATION_CHAT_HISTORY_CHARS` |

## Route rules

What each route guarantees beyond the common flow above. Request and event fields are in the
OpenAPI schema and `features/chat/schemas.py`.

### Document-scoped reads (#842)

`features.documents.service.document_scope` checks access once and returns the scope: a public
document (all its chunks) or a document in a collection the caller can read, of which only the
chunks linked to that collection count (never the whole document, #279). On a scope, passages
are searched (text, vector or hybrid, optionally within an order range), read as consecutive
orders from any point (a collection scope may return fewer than asked, and says whether the
document continues), and read around hits: requested chunks with neighbours, merged into
passages of consecutive orders, each chunk once, stopping at the scope's gaps, under a character
budget that serves requested chunks first, then neighbours by distance. Orders are always listed
(`contains_any`), never compared or sorted, so the end of a very long document costs no more
than its start (#376). The document chat uses these directly, and the MCP tools adapt them for
public documents ([MCP.md](MCP.md)).

### Document chat

- **Scope.** The chat first reads the scope's chunk orders only, no text. A chunk without an
  order is left out, and the answer reports `coverage: part` and the model is told; a scope with
  no ordered chunk is 404, and one of 10,000 chunks or more, which one filtered read cannot
  reach, is 400.
- **Whole or planned.** A scope of at most `DOCUMENT_CHAT_WHOLE_MAX_CHUNKS` chunks whose text
  fits beside the history budget is sent whole. Otherwise *plan once* chooses passages inside
  the answer's operation: the planned queries run at once (one failing cancels the others), up
  to five chunks the last answer cited come first, then the hits by rank (at most 25), each with
  one neighbour on each side; a range is read from its anchor, and an anchor chunk alone over the
  budget is kept, cut. The model gets them in document order, `[…]` marking left-out text, with
  a note on how they were chosen; a search that found nothing sends the question alone.
- **No silent downgrade.** An embedding service that cannot be reached or answers unusably ends
  the stream with an `error`, not a weaker keyword search.
- **Focus** (#843): the reader's selection (UTF-16 offsets as a span's, possibly running into
  later chunks) or open annotation is resolved before the stream (`document_focus.py`). The
  anchor chunk must be in the scope, and the covered chunks are read while their orders follow
  each other and fit the evidence budget; beyond that the selection is cut and the model told.
  A focus that is no longer there is 404 with a message saying so; a start past its chunk's text
  is 400. The selection is marked `<<<SELECTED>>>…<<<END_SELECTED>>>` and described before the
  question (an annotation with its tag name and definition). A long document reads the focus
  with two neighbours on each side first; the plan may then answer `none`, and a focus that
  fills the budget skips the plan. When the input limit cuts the focus's chunks, the selection
  is neither marked nor described, the model is told the passages were chosen around a
  selection, and `end.focus` is null.
- **Public document** (#1022): `POST /api/documents/{did}/chat` takes the same request and gives
  the same events and strategies, over all chunks of a public document, for anyone under the
  daily AI allowance. A document that is not public is 404 before anything is read or a model
  called, also for a member of a collection that holds it (a restricted document is read only
  through a collection, #279). The focus is only a text selection: an annotation is 400.
- **History.** The newest question and answer exchanges that fit
  `DOCUMENT_CHAT_HISTORY_TOKENS`; an exchange with a turn left empty by removed citations is not
  sent.
- **Failures.** Too large an input or a refused planning call ends the stream with an `error`
  event; a partial answer still gets its `sources` before the `error`.

### Search chat requests

- The client sends the chosen results' ids (the selection, or the search's whole ranking, up to
  `SEARCH_PASSAGES_LIMIT`) with the search's criteria, collection and vector. They are read
  again under the search's own restrictions, shared with the search's Load more
  (`read_search_hits`): each id is checked against access and the criteria sent with it, not
  against the original ranking or its text query; ids that do not pass are left out and never
  replaced by results outside the supplied set. The original search is never rerun; an
  unavailable filter is 422.
- **Source availability.** A Standard question with up to `SEARCH_CHAT_WHOLE_MAX_RESULTS` distinct ids,
  a summary, or a chosen configuration refuses an entirely unreadable set with 404 before
  admission. Standard above that threshold (also for a selection) checks access, filters and
  vector first, but does not check whether any supplied id remains readable until retrieval
  inside the admitted operation. If no evidence is found, including when all those results have
  become unreadable, it can answer without passages (`coverage: retrieved`, `used_chunks: 0`).
  It never expands the result set; the operation can still use the caller's allowance.
- Each result goes to the model with its document's title and year. With more than
  `SEARCH_CHAT_WHOLE_MAX_RESULTS` results the planning reply is not trusted: an action it may not
  take falls back to searching the question.
- **Summaries** (`summarize` instead of a question, #651) are checked and read as a question;
  the summarizer is loaded only after the access check. They read the supplied result ids in
  order, skipping unavailable ones, until 20 still-readable results are found or the list ends.
  The history is not given to a summary, and a failed generation is an `error` event, never the
  summarizer's configured fallback text.
  The client keeps the summary as the answer to that message, so a follow-up sends its
  citations back like any earlier answer.

### Collection chat

- Sign-in and read access are checked before anything is read (401, 404, 400 for an unknown
  vector), and nothing else is read before the allowance admits the answer. A collection has no
  summary (`summarize` is 422).
- The facts the plan asks for are read even when its search part is unusable (the question is
  then searched), and while the queries run (one failing cancels the other). A section that does
  not fit is cut by whole lines and later ones are left out; `end.facts` lists only the sections
  given. A filter value that cannot be used is named in the list's heading as not applied, so
  the model never takes an unfiltered list for a filtered one.

## RAG pipelines

The Chat assistant's configurations are YAML files loaded at startup by a registry
(`features/rag/registry.py`; the classes in `features/rag/pipelines/` register themselves). The
default `RAG_CONFIGS_PATH` is `configs/rag/demo_configs/`, the configurations of the deployed
demo; `configs/rag/configs/` holds further variants for development and `run_demo`. A test loads
both sets, so every shipped configuration names an existing class and a permitted tier
([AI_SERVICES](AI_SERVICES.md#execution-contract)). `rag_id` `standard` is not a configuration:
it answers with the side chats' own strategy over the public documents (#991).

- **Shared instances.** Pipeline instances are shared between requests, so each uses the
  retriever passed with its request and never keeps it (the adaptive pipeline passes it to its
  graph nodes in the run's `configurable`). Pipelines contain no vector logic and cannot widen
  their scope; they may only narrow a search by year or language (date bounds are accepted but
  not applied, as for the legacy search fields).
- **Adaptive-RAG** is a LangGraph state machine: it detects the question's language (Czech or
  English prompts), rewrites a follow-up into a standalone question, reuses the previous
  answer's sources when a sufficiency check passes, and otherwise retrieves in up to three
  iterations (the query, then several query variants, then a HyDE search; metadata filters are
  inferred only in the second, when allowed). It grades the passages and the answer and may
  retry or fall back to web search.
- **Sources and citations** (#370). An answer cites its own sources by position; every form a
  model writes (`[doc 1, doc 2]`, `[dokument 3]`) leaves the service as `[docN]`. Each pipeline
  numbers the passages it shows the model in the order of the sources it returns; the agent
  numbers the chunks of all its searches once per answer (a chunk found again keeps its number)
  and, when its last search found nothing, synthesizes from the earlier ones. A citation without
  a source is logged (counts only) and left as written, never moved to another source. A web
  result is a source of its own, with no corpus document to open.
- Answer feedback stores sources by chunk id and web results by address, never their text.

## Open directions

- **Span discussion stays separate from the contextual chats** (decided on #897): the
  annotation workspace's *AI Chat* keeps its own routes, stream formats, prompts and in-memory
  history, so both can stabilize independently, and a cheap single-annotation discussion stays
  possible. It answers about the open annotation, or (#978) about the selected or all filtered
  annotations with their own `A` citations, and proposes no edits. An answer about a set also gets its exact statistics (#979,
  counted from the set's annotations, `set_facts.py`); quality checks (#980) are a separate issue. Whether and how to consolidate them, and workspace actions with an explicit review
  step (#336), are an undecided design discussion in
  [#938](https://github.com/DCGM/semant-demo/issues/938).
- **Search chat in Documents mode.** The Search chat exists only in Passages mode; what it
  should read for a ranked list of documents is undecided (user decision on #931).
- Related open work: authenticated MCP (#845) and summaries research (#357).
