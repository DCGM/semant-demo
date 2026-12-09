# Architecture

This document describes the implemented system: its components, who owns which data, how a
request flows through it, the [design principles](#design-principles) it keeps and a
[feature map](#feature-map) from each feature to its code, tests and contract. For a task,
read the overview and principles, then the feature map row of the feature you are changing
and the contract it links; do not read every section. The implementation-independent
research concepts are in [CONCEPTS.md](CONCEPTS.md) and the project goals in
[VISION.md](VISION.md). Adopted decisions and their reasons are in the [ADRs](adr/README.md),
and outstanding work is in [TODO.md](TODO.md) and the issues. Historical design and delivery
records are [archived](archive/refactor-2026/README.md), including the original
[target architecture](archive/refactor-2026/TARGET_ARCHITECTURE.md) of the 2026 refactor.

## System Overview

One FastAPI backend and one Vue/Quasar frontend. The backend owns application-request access
to the durable stores and calls separately deployed services and external AI APIs; offline
maintenance commands also write the corpus, and the browser keeps its own state:

```mermaid
flowchart TB
    Browser["Browser - Vue/Quasar SPA"]
    MCPC["MCP clients (optional)"]

    subgraph App["Application"]
        BE["Backend API<br/>(FastAPI)"]
    end

    subgraph Stores["Durable state (owned by the backend)"]
        WV["Weaviate<br/>documents, chunks, vectors, tags,<br/>user collections, annotation tenants"]
        SQL["SQL database (SQLite tasks.db)<br/>users, feedback, LLM allowance ledger,<br/>AI run history, attributes, saved filters"]
        PAGES["Page assets (files)<br/>scans, layout files, thumbnails"]
    end

    subgraph Services["Separately deployed services"]
        EMB["Embedder<br/>(OpenAI-compatible; deployed: Qwen3 on vLLM)"]
        TOP["Topicer<br/>(AI span suggestions)"]
        OLLAMA["Ollama (optional LLM tiers)"]
    end

    subgraph External["External APIs"]
        LLM["LLM APIs<br/>(OpenAI-compatible: OpenRouter, also speech;<br/>Google Gemini)"]
        DDG["DuckDuckGo - web search (RAG)"]
    end

    Browser -- "REST / NDJSON /api/*" --> BE
    MCPC -- "/mcp (read-only, public corpus)" --> BE
    BE --> WV
    BE --> SQL
    BE -- "reads" --> PAGES
    BE -- "embeddings" --> EMB
    BE -- "suggestions" --> TOP
    BE -- "chat / generate" --> OLLAMA
    BE -- "chat / generate / speech" --> LLM
    BE -- "search" --> DDG
```

Which store holds what: [DATABASE.md](DATABASE.md). Deployed endpoints, ports and the optional
legacy Gemma embedding service (`embedding_service/`, below): [DEPLOYMENT.md](DEPLOYMENT.md). The
Kramerius metadata mirror (external PostgreSQL) is read only by maintenance commands
([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)), not by the running application.

### Component responsibilities

| Component | Responsible for | Not responsible for |
|---|---|---|
| Frontend SPA (`semant_demo_frontend/`) | pages per feature, view state partitioned by user, collection, document and search; rejecting late answers; the session and its end; conversations, recent searches and preferences kept in the browser | authorization (it mirrors owner-only controls for convenience; the backend decides) |
| Backend API (`semant_demo_backend/semant_demo/`) | authentication, resource-level authorization in the feature services, the stores' reads and writes made by application requests, scoped retrieval, request-scoped AI operations with their daily allowance, write outcomes | long-running jobs, durable job queues, corpus ingestion |
| Maintenance commands (`semant_demo/maintenance/`), `data_tools/` | offline, reviewed corpus work: ingestion, metadata sync, embeddings, classification, page assets and anchors, data repairs | anything triggered by application requests |
| Weaviate | corpus documents and chunks with their vectors, user collections, tags and annotations (one tenant per collection) | users, allowances, attributes, run history |
| SQL database | accounts and application records listed below | corpus text or vectors |
| Embedder, Topicer, LLM and speech providers | query/document embeddings, span proposals, chat and generation, speech | access checks, storage (the backend sends them only text the caller may read) |

### Persistent data ownership

| Data | Store | Written by | Contract |
|---|---|---|---|
| Corpus documents and chunks: metadata, canonical text, chunk order, vectors, classifications, document chunk-value summaries, `public` flags | Weaviate `Documents`, `Chunks` | offline ingestion and maintenance commands; private text uploads (owner, into one collection) | [DATABASE](DATABASE.md#weaviate-schema), [INGESTION_RUNBOOK](INGESTION_RUNBOOK.md), [DATA_MAINTENANCE](DATA_MAINTENANCE.md), [TEXT_UPLOAD](TEXT_UPLOAD.md) |
| User collections, their documents and included passages, sharing | Weaviate `UserCollection` and references from `Documents`/`Chunks` | collection service (owner rights, [ADR 0007](adr/0007-access-and-collaboration.md)) | [DATABASE](DATABASE.md#collection-usercollection) |
| Tags and annotations (spans with provenance, derived text and vector) | Weaviate `Tag`; `Annotation`, one tenant per collection | annotation and suggestion services | [DATABASE](DATABASE.md#collection-annotation-multi-tenant-327), [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md), [ADR 0013](adr/0013-no-chunk-tag-references.md) |
| Accounts, RAG answer feedback, the daily AI allowance ledger, AI suggestion run history, annotation tenant activity, collection attributes and their change records, saved selections, speech telemetry | SQL (`SQL_DB_URL`, SQLite `tasks.db` by default); tables created at startup, never altered by it | the owning feature's `adapters/sql/` module | [DATABASE](DATABASE.md#sqlite-schema) |
| Page scans, layout files, thumbnails, manifests | files under `PAGE_ASSETS_DIR`, read-only to the application | offline `page_layout`/`page_import` commands | [PAGE_LAYOUT](PAGE_LAYOUT.md#page-asset-store-and-reads-541) |
| Session token, chat conversations, recent searches, reader and speech preferences | browser storage, per user | frontend only; the server stores no conversation | [Frontend](#3-frontend-semant_demo_frontend), [CHAT](CHAT.md#conversations) |

Fixture and test stores are separate: automated tests create disposable Weaviate and SQL
stores, and the seeded local application has its own development store with fake AI
providers ([DEVELOPMENT.md](DEVELOPMENT.md#1-quick-start-the-seeded-local-application)).

### Repository layout

| Directory | Contents |
|---|---|
| `semant_demo_backend/` | the FastAPI application (`semant_demo/`, [module map](#module-map)), its maintenance commands (`semant_demo/maintenance/`, [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)) and tests (`tests/`, `tests/integration/`) |
| `semant_demo_frontend/` | the Vue/Quasar SPA ([Frontend](#3-frontend-semant_demo_frontend)); `src/generated/` is the generated API client |
| `data_tools/` | offline corpus tools run by maintainers: `embedder/` (chunk vectors) and `meta_data_enrichment/` (chunk classification) |
| `deploy/` | Docker Compose stacks, Dockerfiles and environment templates ([deploy/README.md](../deploy/README.md)) |
| `embedding_service/` | the former Gemma embedding service, not deployed ([below](#1-embedding-service-embedding_service)) |
| `weaviate_utils/` | older standalone Weaviate scripts, some destructive ([below](#4-weaviate--utilities-repository-root-weaviate_utils)) |
| `scripts/` | development and CI helpers: the throwaway test Weaviate, lock and dependency checks, the documentation link check |
| `docs/` | the guides; `docs/adr/` the decisions, `docs/archive/` historical records |

### Following one feature through the code: Search

Every feature has the same shape: backend `features/<feature>/`, frontend
`src/features/<feature>/`, external clients in backend `adapters/`. Authentication lives in
backend `users/`, and request dependency providers in `routes/dependencies.py`. For Search:

1. The page is `semant_demo_frontend/src/features/search/SearchPage.vue`; navigation is in
   `src/router/routes.ts`.
2. Requests go through `src/shared/api/` and the generated TypeScript client
   (`src/generated/api/`, regenerated with `make api-generate`, **never edited by hand**). The
   backend's OpenAPI schema (`/docs` on a running backend) is the authoritative API description.
3. `main.py` creates the FastAPI application; `routes/__init__.py` registers
   `features/search/routes.py`.
4. `features/search/service.py` checks access and coordinates retrieval; the Weaviate adapter
   `adapters/weaviate/search.py` runs the queries ([EXPLORATION.md](EXPLORATION.md#results-and-retrieval)).
5. Tests: start with `tests/test_search_service.py`; real-store tests are under
   `tests/integration/`, browser tests under `semant_demo_frontend/test/e2e/`. Which to run:
   the [testing contract](../CONTRIBUTING.md#4-testing-contract).

## Representative flows

### Request, access and storage

1. The browser calls the backend only through `src/shared/api` (one origin, the bearer token,
   cookies on every request, the generated client or `postNdjson()` for streams).
2. A route authenticates (`current_active_user`, or `current_active_optional_user` for public
   reads) and calls one service function; it does not authorize.
3. The service authorizes against the resource: collection rights through
   `features/user_collections/access.py` (owner or shared user; there is no administrator
   bypass), corpus documents by
   `Documents.public` or through a collection the caller can read
   ([ADR 0007](adr/0007-access-and-collaboration.md)). Without a collection, every reader,
   signed in or not, sees public documents only; an unreadable collection is 404, not an empty
   answer.
4. Adapters read and write the stores; SDK objects never leave `adapters/`. Domain errors map
   to fixed HTTP answers in `main.py` (`core/errors.py`): 404, 400, and 500 for an incomplete
   write.
5. Ids that come back from a client (a ranking's next page, cited chunks, a selection) are
   untrusted: when they are read, access and the criteria sent with them are checked again,
   and ids that do not pass are left out, never replaced. This does not prove that an id was
   in the original ranking or matches its text query.

Details: [Authentication](#authentication-users), [Application resources](#application-resources-bootstrappy-routesdependenciespy).

### Retrieval

Search, document browsing and Analytics share one definition of what is filtered,
`SearchCriteria` ([EXPLORATION.md](EXPLORATION.md#shared-criteria-and-matching)).
A search with a text query ranks once, within a configured limit, and later pages read the
ranked ids; that ranking is the population its charts count. Without a text query, documents
are browsed and counted as the whole matching population
([EXPLORATION.md](EXPLORATION.md#visualizations-and-counts)). Queries are embedded
with a configured search vector. Chats and RAG retrieve only through the scoped retrievers of
`features/search/scoped.py`, bound to a checked scope (a document in a collection, a
collection, a search's results or the public corpus): a pipeline may narrow a search but never
widen it. Bounded neighbouring context of a result, read under the same access, is the one
explicit exception to a results scope ([ADR 0006](adr/0006-context-and-text.md),
[CHAT.md](CHAT.md#scopes)).

### AI generation and write outcomes

- **AI work is request-scoped and bounded.** It runs within the request that asked for it,
  after the access check, with bounded work (calls, input, units). Metered work is admitted
  against the caller's daily allowance before the metered operation starts, so a refused
  operation makes no metered provider call; work admitted in units, such as an AI suggestion
  run, can be refused at a later unit and keeps what it already produced. Each admitted
  operation is settled however it ends, including a client that leaves. How each feature
  admits, streams and settles is in its own contract
  ([LLM gateway](AI_SERVICES.md#operations-and-limits),
  [Daily LLM allowances](AI_SERVICES.md#daily-allowance),
  [AI Assistance](#ai-assistance-featuresannotationssuggestionspy-suggestion_routespy-span_chatpy-span_chat_routespy-adapterstopicer-adaptersllm),
  [Read aloud](AI_SERVICES.md#speech-read-aloud)). Chats,
  summaries and document read-aloud read their source text on the server in the caller's
  scope; only `/api/question`, translation and read-aloud of a shown text take text from the
  client, and they claim no document scope. Retrieved text and model output are data, never
  instructions or authorization.
- **The browser keeps answers in their context.** Collection, document, search and
  conversation state drops answers that arrive after its context changed; a change of user
  clears user-scoped state ([Frontend](#3-frontend-semant_demo_frontend)).
- **Writes report what happened.** A multi-step write (a span and its derived data, an upload's
  chunks and vectors) answers *partial* with the failed steps rather than success or a rollback
  ([ADR 0002](adr/0002-best-effort-writes.md)); concurrent annotation edits are detected by
  revision ([ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md)).

## Design principles

These principles describe established architectural constraints. Do not change confirmed
architectural decisions incidentally in a feature PR. Resolve material changes with a
maintainer and update the applicable decisions and documentation.

- **One feature-oriented application.** One FastAPI application organized by feature, with
  explicit request dependencies and application-lifespan resources; storage and external
  provider calls belong in `adapters/`. Add layers or interfaces only for a demonstrated problem
  ([ADR 0001](adr/0001-simple-feature-monolith.md)).
- **Clear service boundaries.** Features reuse other features' services rather than their
  storage: access goes through the user collections access functions and retrieval through
  Search's scoped retrievers. Avoid import cycles, and keep SDK objects inside `adapters/`, so
  no service reaches a raw Weaviate or provider client ([module map](#module-map)).
- **Services authorize.** Services enforce collection- and resource-level rights; routes do not
  ([ADR 0007](adr/0007-access-and-collaboration.md) defines what shared users may change).
- **Annotations are spans.** Annotations are stored in Weaviate as spans only, in one tenant per
  collection; chunks hold no tag projection ([ADR 0013](adr/0013-no-chunk-tag-references.md)).
- **Partial writes are reported, not rolled back.** A write whose later steps (derived data,
  vectors) fail is answered as **partial**, not as a success
  ([ADR 0002](adr/0002-best-effort-writes.md)).
- **AI work is request-scoped.** Proposal generation streams progressive results and can be
  cancelled; there is no implicit durable job system
  ([ADR 0003](adr/0003-request-scoped-ai.md); durable bulk jobs were not planned,
  [#43](https://github.com/DCGM/semant-demo/issues/43)). Suggestion runs keep a persistent
  history, not a job queue ([ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md)).
  Concurrency across several AI requests is an accepted limit
  ([#227](https://github.com/DCGM/semant-demo/issues/227), [TODO.md](TODO.md)).
- **Source text is canonical.** Corpus text, document ids and UTF-16 span coordinates are
  preserved. Line-level text-to-scan correspondence comes from stored PAGE-derived layout files
  and chunk anchors ([PAGE_LAYOUT.md](PAGE_LAYOUT.md)); stored polygons or other geometry are
  future work ([ADR 0006](adr/0006-context-and-text.md)).
- **Frontend state is partitioned.** State is kept per user, collection and document, and late
  responses are rejected. The Search chat's scope is decision Q3 of the
  [ADR index](adr/README.md#confirmed-decisions).
- **Data repair is reviewed maintenance.** Data and index repairs are explicit, reviewed
  maintenance commands ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)), not application behavior.
- **Tests and CI gate `main`.** Deterministic offline fast tests, real-store integration tests
  and small browser smoke tests; passing CI and the generated API client drift check are
  required before merging to protected `main` ([CONTRIBUTING](../CONTRIBUTING.md)).

## Feature map

Where each feature lives and which document holds its contract. Backend paths are under
`semant_demo_backend/semant_demo/`, backend tests under `semant_demo_backend/tests/`
(`integration/`: real Weaviate), frontend paths under `semant_demo_frontend/src/` and browser
tests under `semant_demo_frontend/test/e2e/`. The listed tests are where to start, not all of
them; frontend unit tests are under `semant_demo_frontend/test/unit/`.

| Feature | Backend | Frontend | Contract | Tests to start with |
|---|---|---|---|---|
| Accounts and access | `users/`, `features/user_collections/access.py` | `features/auth/`, `app/session.ts`, `router/authGuard.ts` | [ADR 0007](adr/0007-access-and-collaboration.md), [Authentication](#authentication-users) | `test_auth/`, `test_user_collection_access.py`, `integration/test_access.py`; e2e `permissions`, `sessionRestore` |
| Search and Explore | `features/search/`, `features/documents/criteria.py`, `adapters/weaviate/search.py`, `adapters/weaviate/criteria.py` | `features/search/`, `features/explore/` | [EXPLORATION](EXPLORATION.md), [SEARCH_FILTERS](SEARCH_FILTERS.md) | `test_search_service.py`, `test_search_criteria.py`, `integration/test_search.py`, `integration/test_document_search.py`; e2e `searchExplore` |
| Corpus and result counts | `features/analytics/`, `adapters/weaviate/analytics.py` | `features/analytics/`, Explore Visualizations | [EXPLORATION](EXPLORATION.md#visualizations-and-counts) | `test_corpus_analytics.py`, `integration/test_corpus_analytics.py`, `integration/test_ranked_result_analytics.py`; e2e `corpusOverview`, `searchVisualizations` |
| AI chats, RAG and summaries | `features/chat/`, `features/rag/`, `features/summarization/` | `features/chat/`, `features/rag/` | [CHAT](CHAT.md), [ADR 0012](adr/0012-contextual-chat.md) | `test_chat/`, `test_rag_routes.py`, `test_summarization/`; e2e `documentChat`, `searchChat`, `collectionChat` |
| LLM gateway, daily allowances and AI providers | `adapters/llm/`, `features/quota/`, `adapters/topicer/`, `adapters/tts/` | `features/quota/` | [AI_SERVICES](AI_SERVICES.md), [OBSERVABILITY](OBSERVABILITY.md#llm-calls) | `test_llm/`, `test_quota/`; e2e `quota` |
| Collections, sharing and text upload | `features/user_collections/` (with `text_upload`) | `features/user_collections/`, `features/documents/upload/` | [ADR 0007](adr/0007-access-and-collaboration.md), [TEXT_UPLOAD](TEXT_UPLOAD.md) | `test_user_collection_service.py`, `test_text_upload.py`, `integration/test_user_collections_store.py`; e2e `collections`, `textUpload` |
| Tags, annotations and the annotation workspace | `features/annotations/`, `adapters/weaviate/spans.py`, `adapters/weaviate/tags.py` | `features/annotations/` | [Tags and Tag Spans](#tags-and-tag-spans-featuresannotations-adaptersweaviatespanspy-adaptersweaviatetagspy), [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md), [ADR 0013](adr/0013-no-chunk-tag-references.md) | `test_annotation_service.py`, `test_annotation_concordance.py`, `integration/test_annotations.py`; e2e `annotationWorkspace` |
| Attributes and saved selections | `features/attributes/`, `features/saved_selections/` | `features/attributes/` | [ADR 0011](adr/0011-collection-attributes.md), [Collection attributes](#collection-attributes-331-adr-0011), [Saved live filters](#saved-live-filters-824-parent-335) | `test_attributes.py`, `test_saved_selections.py`, `integration/test_annotation_attributes.py`; e2e `attributes` |
| AI suggestions and span chat | `features/annotations/suggestions.py`, `features/annotations/span_chat.py`, `adapters/topicer/` | `features/annotations/` (AI Tagging, span discussion) | [ADR 0003](adr/0003-request-scoped-ai.md), [AI Assistance](#ai-assistance-featuresannotationssuggestionspy-suggestion_routespy-span_chatpy-span_chat_routespy-adapterstopicer-adaptersllm) | `test_suggestions.py`, `test_span_chat.py`, `test_ai_runs.py`; e2e `aiSuggestions` |
| Collection and annotation export | `features/exports/`, `features/annotations/export.py` | `features/user_collections/useCollectionExport.ts` | [EXPORT_FORMAT](EXPORT_FORMAT.md), [Collection export](#collection-export-featuresexports-656), [Annotation CSV export](#annotation-csv-export-719) | `test_collection_export.py`, `test_annotation_export.py`, `integration/test_collection_export.py` |
| Document reader, pages and scans | `features/documents/`, `adapters/filesystem/page_assets.py` | `features/documents/` (`viewer/`, `scan/`, `correspondence/`, `workspace/`) | [PAGE_LAYOUT](PAGE_LAYOUT.md), [ADR 0006](adr/0006-context-and-text.md), [Frontend](#3-frontend-semant_demo_frontend) | `test_document_service.py`, `test_page_assets.py`, `integration/test_document_retrieval.py`; e2e `documentViewer`, `documentWorkspace`, `scanViewer` |
| Right sidebar and language tools (translation, read aloud) | `features/translation/`, `features/tts/`, `adapters/tts/` | `app/sidebar/`, `features/languageTools/`, `features/translation/`, `features/tts/` | [RIGHT_SIDEBAR](RIGHT_SIDEBAR.md), [AI_SERVICES](AI_SERVICES.md#speech-read-aloud) | `test_translation.py`, `test_tts.py`; e2e `sidebar`, `translation`, `readAloud` |
| MCP endpoint | `mcp/` | — | [MCP](MCP.md) | `test_mcp.py`, `integration/test_mcp.py` |
| Application shell, configuration and telemetry | `main.py`, `bootstrap.py`, `config.py`, `routes/`, `opentelemetry.py` | `app/`, `shared/`, `router/` | [Configuration](#configuration-configpy), [Application resources](#application-resources-bootstrappy-routesdependenciespy), [OBSERVABILITY](OBSERVABILITY.md) | `test_app/`, `test_config.py`; e2e `smoke`, `navigation` |
| Stores, ingestion and maintenance | `adapters/weaviate/`, `adapters/sql/`, `maintenance/` | — | [DATABASE](DATABASE.md), [DATA_MAINTENANCE](DATA_MAINTENANCE.md), [INGESTION_RUNBOOK](INGESTION_RUNBOOK.md), [DEPLOYMENT](DEPLOYMENT.md) | `integration/test_store_ownership.py`, `integration/test_partial_writes.py`, the command's own `test_<command>.py` |

## Component Details

The sections below are the detailed reference of each component. They are being moved into
the focused contracts the [feature map](#feature-map) links, one domain at a time
([#962](https://github.com/DCGM/semant-demo/issues/962)); a section that has moved leaves a short
summary and a link here.

### 1. Embedding Service (`embedding_service/`)

The **former** embedding service: a FastAPI server wrapping `BAAI/bge-multilingual-gemma2` via `sentence-transformers`. It is no longer deployed. The deployed embedder is `Qwen/Qwen3-Embedding-0.6B` on vLLM (`deploy/docker-compose.embedder.yml`, #385), which the backend queries through an `openai` search vector (`configs/search_vectors_qwen.yaml`, the default; see [Search vectors](EXPLORATION.md#rank-once-then-read-by-id)). `configs/search_vectors_gemma.yaml` and `configs/annotation_vector_gemma.yaml` still target this service.

| Endpoint | Input | Output |
|---|---|---|
| `POST /embed_query` | `{"query": "..."}` | `{"embedding": [float…]}` |
| `POST /embed_documents` | `{"texts": ["...", ...]}` | `{"embeddings": [[float…], ...]}` |

The query endpoint prepends an instruction prefix for asymmetric retrieval. Document embeddings use no prefix.

### 2. Backend API (`semant_demo_backend/`)

The main application server. Built with FastAPI, it handles:

#### Module Map

The backend is one application organized by feature ([ADR 0001](adr/0001-simple-feature-monolith.md)).
Routes parse HTTP and call one service function; services check access and coordinate work;
concrete storage and provider clients live in `adapters/` and are built by `bootstrap.py`.

```text
semant_demo_backend/semant_demo/
  main.py                 create_app, router registration, lifespan, error mapping
  bootstrap.py            AppResources: SQL engine, Weaviate repositories, providers (per app)
  config.py               Config (read once from the environment or an explicit mapping)
  opentelemetry.py        OTLP logs/traces/metrics (off unless OTEL_ENABLED), request logging middleware
  core/errors.py          NotFoundError (404), InvalidRequestError (400), IncompleteWriteError (500)
  core/outcomes.py        WriteResult, StepFailure, WriteOutcome (best-effort multi-write results, ADR 0002)
  features/
    user_collections/     routes, service, access (rights checks, ADR 0007), schemas (incl. CollectionChunk);
                          every collection-scoped route is under /api/user_collections/{collection_id}/...;
                          text_upload (private .txt documents into a collection: validation, CSV
                          metadata, chunking, embedding, write order; #785, TEXT_UPLOAD.md)
    documents/            routes, service, schemas (Document, DocumentChunk, DocumentViewChunk, ...):
                          corpus reads (/api/document(s)/...; public documents, or any through an
                          optional collection_id, #279: readable_document, asset_access) and the collection's
                          document view (GET /api/user_collections/{collection_id}/documents/{document_id});
                          positions (the chunk position calculator and word rule, #463);
                          criteria (the shared search criteria: SearchCriteria, DocumentFilters,
                          ChunkFilters, their validation and predicates, #526);
                          pages (page manifest, page assets and the chunks of a page, #541;
                          [PAGE_LAYOUT.md](PAGE_LAYOUT.md#page-asset-store-and-reads-541))
    annotations/          tags and spans (routes, service, offsets, schemas incl. internal AnnotationChunk),
                          derived annotation data (derivation, source, enrichment, backfill; #328, #463),
                          AI suggestions (suggestions, suggestion_routes), span chat (span_chat, span_chat_routes),
                          CSV export (export, #719)
    attributes/           collection attributes (#331): routes, service (definitions, accepted assignments),
                          schemas; the stored `<attribute id>:<value id>` form is annotations/attribute_codec (ADR 0011)
    search/               routes, service, filters, schemas (incl. SearchResultChunk, SummaryRequestBase,
                          PassageSearchRequest/Response: POST /api/search/passages, #605;
                          PassageReadRequest/Response: .../passages/read, #611;
                          DocumentSearchRequest/Response: POST /api/search/documents, #606, #607;
                          DocumentReadRequest/Response: .../documents/read, #607);
                          scoped (PassageRetriever, ResultsRetriever: retrieval limited to a
                          checked scope, a search's results or a document, #930)
    rag/                  routes, service (answer, explain, answer feedback), registry (BaseRag,
                          class registration, YAML factory), schemas, pipelines/ (RagGenerator,
                          IncrementalAdaptiveRagGenerator, xmartiAgentRag, TestRag), run_demo
    summarization/        routes and service (question), base and templated (search summarizer),
                          document (document summary prompt), schemas (SummaryLength, SummaryResponse)
    chat/                 contextual sidebar chat (ADR 0012): routes, service, schemas (NDJSON events);
                          document chat (#248) and Search chat (#245)
    translation/          text translation (#349): routes (POST /api/translation), service (the text the page
                          shows, one `translation` call; reads no document), prompts, schemas (target languages)
    tts/                  read aloud (#350): routes (GET /api/tts/capabilities, POST /api/tts/segment, /text,
                          /length), service (one segment per request: a document range read in the caller's
                          scope or a supplied text; synthesized, metered and recorded, or only its text for the
                          browser's own voice; the length for the estimate), segments (cutting, speech text),
                          catalog (allowed models, voices, languages, prices; configs/tts_models.yaml), schemas
    exports/              collection export (#656): routes (ticket, ZIP download), service (ExportRegistry,
                          streamed ZIP of JSON), schemas; format in [EXPORT_FORMAT.md](EXPORT_FORMAT.md)
    saved_selections/     saved research selections (#824): routes, service (collection-scoped live filters;
                          creator and owner edit), schemas (LiveQuery: AnnotationFilters, sort, shown columns)
    feedback/             app feedback: routes, service (feedback log, webhook), schemas
    analytics/            corpus overview and ranked-result counts (#619): routes, service (counting and filter rules, overview cache), schemas
    quota/                daily LLM allowances: principal (account or guest cookie), service
                          (status, admission, settlement), routes (GET /api/quota), schemas
  adapters/
    weaviate/             one repository per concern: user_collections, documents, tags, spans,
                          search, analytics (document aggregates); layout_anchors (the
                          Chunks.layoutStart declaration, #541); criteria (Weaviate filters
                          of the search criteria predicates); text_upload (the upload's inserts,
                          readbacks and final collection link, #785); client, paging, writes (best-effort cascades),
                          names (CollectionNames: configured Weaviate collection names)
    filesystem/           page_assets (PageAssetStore: page scans, layout files, thumbnails and
                          manifests under PAGE_ASSETS_DIR, #541)
    sql/                  base (declarative Base), tables (create_tables), users (UserLookup), feedback,
                          quota (QuotaLedger: daily allowance ledger), attributes (AttributeRepository: attribute
                          definitions and assignment change records, #331), saved_selections
                          (SavedSelectionRepository, #824), tts_events (speech telemetry, #350)
    tts/openrouter.py     OpenRouter speech endpoint (raw audio; not a chat call, so not the LLM gateway)
    embeddings/gemma.py   embedding service client
    topicer/client.py     Topicer client
    llm/                  the one gateway for backend LLM calls: models (tier catalog and
                          feature policy), gateway (metered LangChain chat models, complete,
                          stream, FeatureChat), usage (token/cost records)
  mcp/                    public read-only MCP endpoint at /mcp (#635, [MCP.md](MCP.md)): server (seven tools
                          adapting the search and document services as an anonymous user; mount, lifespan),
                          schemas (the tools' citation-oriented answers); off unless MCP_ENABLED
  routes/                 dependencies.py (DI from AppResources), streaming.py (streamed AI replies,
                          closed and settled however the response ends), router registration
  configs/                YAML: llm_models, tts_models, search_summarizer, document_summarizer, search_filters, rag/ (RAG configurations)
  users/                  FastAPI Users: model, manager, auth routers, schemas; routes (user search)
  maintenance/            metadata_sync (reviewed report and apply, or single-pass sync),
                          document_cleanup (audit, then gated delete of documents without chunks),
                          chunk_year, chunk_titles (generated chunk titles through the LLM gateway, #575),
                          chunk_summary_schema and chunk_summaries (documents' chunk-value
                          summaries, #529), classification_provenance_schema (chunks' classification
                          status, #590), import_status (read-only per-stage coverage of an import's documents, #884),
                          db_benchmark (read-only Weaviate inventory and query benchmark, #374),
                          page_order (read-only export of documents' ordered page lists from the Kramerius mirror, #571),
                          page_layout (offline PAGE XML -> page layout files and chunk-start anchors, #540;
                          [PAGE_LAYOUT.md](PAGE_LAYOUT.md)),
                          page_import (existing-corpus page assets and chunk anchors, #542)
```

```mermaid
flowchart LR
    Routes["features/*/routes.py<br/>users/routes.py"] --> Services["features/*/service.py<br/>suggestions.py, span_chat.py"]
    Services --> Access["features/user_collections/access.py"]
    Services --> Adapters["adapters/weaviate, adapters/sql"]
    Services --> Providers["adapters/embeddings, topicer, llm"]
    RAG["features/rag"] --> Search["features/search/service.retrieve"]
    Bootstrap["bootstrap.py"] -. builds .-> Adapters
    Bootstrap -. builds .-> Providers
    Adapters --> Stores[("Weaviate, SQLite")]
```

Documents, Search and Annotations use the user collections access functions; RAG and the
contextual chats retrieve through Search's scoped retrievers. Chat and RAG share one chat
infrastructure: RAG streams the chats' events and uses their schemas, and the chat routes call
the RAG service and registry when a question names a Chat assistant strategy (#986). Summarization reads
Search's schemas; Search calls the summarizer only through its `Summarizer` protocol, which
the search route receives from `get_summarizer`. The document summary (#249) calls
Documents' `read_chunks_in_collection` for access and chunk data instead of a new Weaviate
read. No service reaches
a raw Weaviate or OpenAI client: SDK objects stay inside `adapters/`.

#### Configuration (`config.py`)

A `Config` class that reads settings once, at construction, from the process environment or from an explicit mapping (`Config(environ={...})`, used by tests). `create_app(config)` stores it on `app.state.config`; routes and bootstrap read it through the `get_config` dependency. The process-wide `config` instance is only the entry-point configuration: `semant_demo.main:app`, `run.py` and the standalone scripts (`create_default_configurations.py`, `features/rag/run_demo.py`) read it; application code uses the app's `Config`. Key groups:

- **Weaviate connection** — host, REST port, gRPC port
- **LLM providers** — `OPENAI_API_KEY` / `OPENAI_API_URL` (any OpenAI-compatible endpoint, OpenRouter by default), `OLLAMA_URLS` (only the first is used), `GOOGLE_API_KEY`, and `LLM_MODELS_CONFIG`, the tier catalog ([AI_SERVICES](AI_SERVICES.md#providers-and-tiers)). There are no per-feature model settings.
- **Application** — port, CORS origin, static file path, `LOG_LEVEL`, `PAGE_ASSETS_DIR` (page asset store, #541)
- **Observability** — `OTEL_ENABLED` (default off) and the `OTEL_*` / `DEPLOYMENT_ENVIRONMENT` export settings; see [OBSERVABILITY.md](OBSERVABILITY.md)
- **Database** — `SQL_DB_URL` (default `sqlite+aiosqlite:///tasks.db`, relative to the working directory) for user accounts and RAG answer feedback (the file name `tasks.db` is historical; deployments keep it in a mounted host directory together with its rollback journal, so it is kept)
- **Auth** — `JWT_SECRET` (override in production with a long random string); tokens are valid for 7 days (`users/auth.py`)
- **Passage search** — `SEARCH_PASSAGES_LIMIT` (1000, at most 9999: a search ranks one more, within Weaviate's `QUERY_MAXIMUM_RESULTS` of 10000): the most ranked passages one search retrieves ([EXPLORATION](EXPLORATION.md#rank-once-then-read-by-id))
- **Document search by text** — `SEARCH_DOCUMENTS_METADATA_LIMIT` (1000) and `SEARCH_DOCUMENTS_CHUNK_LIMIT` (2000), each at most 9999 for the same reason: the most metadata matches, and the most chunks ranked to find the documents matching by text, one text-query document search retrieves (#607, [EXPLORATION](EXPLORATION.md#documents))
- **Document chat** — `DOCUMENT_CHAT_WHOLE_MAX_CHUNKS` (100, 0 to 200), `DOCUMENT_CHAT_EVIDENCE_TOKENS` (10000, 1000 to 40000) and `DOCUMENT_CHAT_HISTORY_TOKENS` (8000, 0 to 40000): when a document is sent whole, how many tokens of passages are chosen for a question otherwise, and the history budget ([CHAT](CHAT.md#document-chat), #843)
- **Search vectors** — `SEARCH_VECTORS_CONFIG` (the configured Weaviate named vectors and their query embedding; [EXPLORATION](EXPLORATION.md#rank-once-then-read-by-id)) and `EMBEDDING_API_KEY` (bearer key of OpenAI-compatible embedding endpoints; empty sends none); `EMBEDDING_SERVICE_HOST` / `_PORT` locate the embedding service
- **RAG** — config directory path
- **Annotation vector** — `ANNOTATION_VECTOR_CONFIG` (default `configs/annotation_vector_qwen.yaml`, empty: none): the contextual vector of span annotations ([below](#annotation-derived-data-328-463))
- **Annotation tenants** — `ANNOTATION_TENANT_TOUCH_SECONDS` (60), `ANNOTATION_TENANT_IDLE_SECONDS` (3600) and `ANNOTATION_TENANT_DEACTIVATION_ENABLED` (false) for the recorded tenant use and the idle deactivation ([below](#annotation-storage-one-tenant-per-collection-327))
- **AI assistance** — `TOPICER_URL` / `TOPICER_CONFIG_NAME` / `TOPICER_TIMEOUT` for the external Topicer span-proposal service, `TOPICER_MAX_CHUNKS_PER_TAG` (40) and `TOPICER_RESERVE_USD_PER_CHUNK` ($0.005) for its per-tag limit and daily-allowance reservations ([AI_SERVICES](AI_SERVICES.md#daily-allowance)); `SPAN_CHAT_TEMPERATURE`, `SPAN_CHAT_MAX_TOKENS`, `SPAN_CHAT_CONTEXT_CHARS`, `SPAN_CHAT_HISTORY_LIMIT` for the "discuss this span" chat (its model is the `span_chat` tier)

#### Application resources (`bootstrap.py`, `routes/dependencies.py`)

`bootstrap.AppResources` holds the application-scoped resources of one running app. The lifespan creates it, stores it on `app.state.resources`, and closes it at shutdown. At startup it opens the one Weaviate client of the app (`adapters/weaviate/client.connect_weaviate`, which also checks readiness); startup fails if Weaviate cannot be reached. `create_app(config, weaviate_connector=...)` replaces the connector in tests. The dependency functions in `routes/dependencies.py` read from it:

| Dependency | Manages | Lifetime |
|---|---|---|
| `get_config()` | The app's `Config` | App lifetime |
| `get_async_session()` | Database sessions for individual requests | Per-request |
| `get_user_lookup()` | SQL user lookups (`adapters/sql/users.UserLookup`) on a request session | Per-request |
| `get_documents()`, `get_tags()`, `get_user_collections()` | Weaviate repositories (`adapters/weaviate/`) | Startup → shutdown |
| `get_annotation_store()` | The repositories the Annotations service uses (collections, tags, spans, documents), the tenant activity record (`adapters/sql/tenant_activity.TenantActivity`) and the annotation enrichment decided at startup (`AppResources.annotation_enrichment`, #328) | Startup → shutdown |
| `get_corpus_analytics()`, `get_corpus_overview_cache()` | Document and included-passage aggregates (`adapters/weaviate/analytics.py`); the app's last corpus overview | Startup → shutdown |
| `get_search_backends()` | Search adapter, collection/tag repositories and the configured search vectors (each with its query embedder) for the search service and RAG retrieval | Startup → shutdown |
| `get_search_vectors()` | The configured search vectors (`features/search/vectors.SearchVectors`) | Startup → shutdown |
| `get_topicer()`, `get_span_chat()` | Topicer client; the span chat's `FeatureChat` | Startup → shutdown |
| `get_llm()` | The `LlmGateway` (model tiers, metered chat models) | Startup → shutdown |
| `get_quota_ledger()`, `get_quota_policy()` | The daily LLM allowance ledger (`adapters/sql/quota.QuotaLedger`, short transactions of its own) and the allowance settings | Startup → shutdown |
| `get_summarizer()` | Search result summarization engine | First access → shutdown |
| `get_document_summarizer()` | Whole-document summarization engine (#249) | First access → shutdown |
| `get_rag_registry()` | Configured RAG instances | Startup → shutdown |

Requests that need these resources while the lifespan is not running get HTTP 503.

**Example** (the route only parses HTTP; the service checks access before any read):
```python
@exp_router.get("/api/user_collections/{collection_id}/documents/{document_id}", response_model=DocumentDetail)
async def fetch_collection_document(collection_id: str, document_id: str,
                                    documents: DocumentRepository = Depends(get_documents),
                                    collections: UserCollectionRepository = Depends(get_user_collections),
                                    current_user: User = Depends(current_active_user)) -> DocumentDetail:
    return await service.read_chunks_in_collection(documents, collections, current_user, document_id, collection_id)
```

#### Application Startup & Shutdown

The FastAPI `@asynccontextmanager` lifespan handler orchestrates:

1. **Startup** (`main.py` lifespan):
   - Create `AppResources` (SQLAlchemy engine and session factory, provider clients and the LLM gateway; nothing external is contacted; an invalid tier catalog or invalid quota settings fail startup)
   - Create missing SQL tables (`user`, `rag_user_feedback`, `llm_quota_day`, `llm_quota_operation`, `llm_quota_call`, `tts_segment_event` and the others of `adapters/sql/tables.py`; `adapters/sql/tables.create_tables` never drops or alters existing tables)
   - Open the Weaviate client and build the repositories (startup fails if Weaviate is not ready)
   - Load RAG configurations from YAML and instantiate RAG engines via `rag_factory()` (each gets its chat models from the gateway; a configuration naming a model or an unpermitted tier is skipped with an error log)

2. **Request handling** — dependency injection provides fresh database sessions and reuses long-lived connections (Weaviate, summarizer)

3. **Shutdown** (also after a failed startup):
   - `AppResources.close()` closes the Weaviate client if one was opened, disposes of the database engine, and drops cached resources, so the same app can be started again.
   - When telemetry is enabled, the providers are flushed and the instrumentation removed.

`create_app()` and `app.openapi()` do not connect to Weaviate, SQL, or AI providers; `export_openapi.py` relies on this. With `OTEL_ENABLED=true`, `create_app()` also sets up the process-wide OpenTelemetry providers and exporters (export runs in the background; an unreachable collector does not fail requests), so a process should create one such app.

#### Authentication (`users/`)

User accounts are managed with [FastAPI Users](https://fastapi-users.github.io/fastapi-users/) using JWT Bearer tokens. User records are stored in the SQL database at `SQL_DB_URL` (SQLite by default), next to the RAG feedback table.

| Module | Responsibility |
|---|---|
| `users/models.py` | SQLAlchemy `User` table (on `adapters/sql/base.Base`) — UUID PK, email, hashed password, active/superuser/verified flags, plus `username` (unique, indexed), `name`, `institution` |
| `users/schemas.py` | Pydantic `UserRead` / `UserCreate` / `UserUpdate` schemas (all include the extra fields as optional) |
| `users/manager.py` | `UserManager` — overrides `authenticate()` to accept **email or username** at login; lifecycle hooks (`on_after_register`, etc.) |
| `users/auth.py` | JWT strategy, `FastAPIUsers` instance, exported routers; exports `current_active_user` (mandatory) and `current_active_optional_user` (optional) dependency shortcuts |
| `users/routes.py` | `GET /api/users/search` (signed-in users; username substring of at least 3 characters, at most 4 matches) through `adapters/sql/users.UserLookup` |

**API endpoints:**

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/register` | Create a new account (email, password, username, name, institution) |
| `POST` | `/api/auth/jwt/login` | Login with **email or username** — returns `access_token` |
| `POST` | `/api/auth/jwt/logout` | Logout (client discards token) |
| `GET` | `/api/users/me` | Current user info (requires Bearer token) |
| `PATCH` | `/api/users/me` | Update current user (email / password / name / institution) |
| `GET` | `/api/users/search?q=` | Find users by username substring (for sharing a collection) |

**Route-level authentication:**

Routes authenticate; services authorize ([ADR 0007](adr/0007-access-and-collaboration.md)). Two dependencies are used:

| Dependency | Behaviour | Applied to |
|---|---|---|
| `current_active_user` | Mandatory — returns `401` if no valid token | Collection, tag, span, AI suggestion, span chat, collection-scoped document reads, user search |
| `current_active_optional_user` | Optional — `None` when unauthenticated | Public corpus reads and search, RAG, summaries (these services refuse collection- or tag-scoped requests from anonymous users) |

Resource rights (owner, shared user) are checked by the feature services through
`features/user_collections/access.py`: shared users may read and annotate (spans, tag definitions)
but not change membership, metadata or sharing. There is no administrator bypass; the one
admin-only action is changing a collection's owner
(`PATCH /api/user_collections/{collection_id}/owner`, `require_admin`, `is_superuser`). Public corpus reads (`GET /api/document/{id}`,
`/api/documents/browse` without a collection, `/api/documents/{id}/chunks/count`,
`/api/documents/{id}/chunks/{chunk_id}/window` and `/adjacent` (a bounded passage around a
chunk and its extension), search
without collection and tags, the corpus overview `/api/analytics/corpus/overview`,
`/api/analytics/corpus/distributions` and `/corpus/library-years` without a collection, and
`/api/analytics/results/distributions` without a collection) need no login, and so do the seven
read-only tools of the MCP endpoint `/mcp`, which call the same services anonymously
([MCP.md](MCP.md), off unless `MCP_ENABLED`). Without a collection, all of these cover public
documents only (`Documents.public` true), for signed-in users too; the document reads, page
manifest and page chunks take an optional `collection_id` through which a restricted or unknown
document of that collection is read, and the manifest then gives signed asset URLs, valid while
the user can read the collection and it holds the document
([ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18), #279).
Documents a collection owner uploads as text (`POST /api/user_collections/{id}/text_documents`,
[TEXT_UPLOAD.md](TEXT_UPLOAD.md), #785) are created private (`public` false) and text-only: their
chunks have no page fields, which every chunk projection therefore leaves optional.
The asset URLs are signed with a key derived from `JWT_SECRET`. RAG and
`/api/question` are public too and call LLM providers with client-supplied text, within the
caller's daily AI allowance (guest or account, [AI_SERVICES](AI_SERVICES.md#daily-allowance)).

The JWT secret is configured via the `JWT_SECRET` environment variable (default is a placeholder — **must be overridden in production**).

#### Search, Explore and counts (`features/search/`, `features/analytics/`)

Search, document browsing, Analytics and the MCP tools share one definition of what is
filtered, `SearchCriteria` (`features/documents/criteria.py`). A search with a text query
ranks once within a configured limit; later pages and the charts of that search read the
ranked ids, with access and criteria checked again. Counts are native Weaviate aggregates that
share one filter, so they add up, and an unavailable property is reported as unavailable,
never as zero. `POST /api/search` remains as an API for existing clients, with the configured
filters and optional AI titles and summaries ([AI_SERVICES](AI_SERVICES.md#search-titles-and-summaries));
RAG uses its retrieval implementation in process through the scoped retrievers, not the route.
The contract (views, results modes, retrieval and ranking, counted populations, and the
measured Weaviate behaviour behind them) is [EXPLORATION.md](EXPLORATION.md); the configured
filters and exactly how each filter matches are in [SEARCH_FILTERS.md](SEARCH_FILTERS.md).

#### AI features (`features/chat/`, `features/rag/`, `features/summarization/`, `features/translation/`, `features/tts/`, `features/quota/`, `adapters/llm/`)

Every backend-owned model call goes through one LLM gateway (`adapters/llm/`) with tiers chosen
by the server per feature. AI work is metered in bounded operations, each admitted against the
caller's daily allowance (`features/quota/`) before it starts and settled however it ends; a
suggestion run or a speech playback consists of several separately admitted operations, and
Topicer and speech are metered without the gateway. The chats (Search, document,
collection, the Chat assistant and its RAG pipelines) read their sources on the server inside a
checked scope and stream common NDJSON events. Contracts: [CHAT.md](CHAT.md) for the chats,
their scopes, strategies, citations and RAG pipelines; [AI_SERVICES.md](AI_SERVICES.md) for
providers, the gateway and its limits, the daily allowance, cost accounting, search summaries,
the question endpoint, translation and speech.

#### Collection export (`features/exports/`, #656)

`POST /api/exports/collections` (`collection_ids`, signed in) checks read access to each collection (`require_collection_read`: 401, or 404 for one the user cannot read) and returns a one-time `download_path` valid for 60 s. `GET /api/exports/collections/{token}` needs no sign-in header, because the path is the credential. It lets the browser's download manager save the file to disk (the token lives in storage, not a cookie). It checks access again and streams `application/zip` with `Content-Disposition: attachment`. `ExportRegistry` keeps the tickets and the users whose export is running in the process (the backend runs as one uvicorn process). A user has one ticket and one running export: a new request replaces the unused ticket and ends the running export (`RunningExport.cancel`, or `ended` when its response has not started yet; a paused or stalled download never locks the user out). The inner generators are closed explicitly (`contextlib.aclosing`), so the tenant heartbeat and the cursor end with the export. `_ExportResponse` runs the response in its own task, and closes the stream and releases the export however it ends, including a client that went away.

The ZIP is written with stdlib `zipfile` to a non-seekable sink (ZIP64, deflate in a worker thread) and streamed as it grows, so memory stays flat. Per collection, tags and attributes come first. Then annotations are read through the tenant's cursor (`SpanRepository.iterate_stored`: stored fields, no derived text; `revision` only on a store with the derived properties) while the collection's tenant is kept in use (`TenantActivity.in_use`). Then come the chunks, per document of the collection (`read_chunk_texts_in_collection`: id, order and text, no server sort; Weaviate's 10,000-result limit applies per document), plus the chunks annotations start on outside the collection (read by id in batches, `read_chunk_texts`; for spans without `documentId` only their documents first, `read_chunk_documents`) and the following chunks they continue into (`ChunkSource.covering` and `run_after`, the span checks' rules; an end past a gap or a duplicate order is counted in the manifest as `broken_continuations`), with `in_collection: false`. Last come the people named in the file. `manifest.json` is written last. The format and its consistency (not a snapshot) are in [EXPORT_FORMAT.md](EXPORT_FORMAT.md). Frontend: `useCollectionExport` (Collections page: tile and table row actions, table selection bar) and `shared/api/download.ts` (a hidden frame, so an error answer never replaces the app).

#### Tags and Tag Spans (`features/annotations/`, `adapters/weaviate/spans.py`, `adapters/weaviate/tags.py`)

`GET /api/user_collections/{id}/tags` lists a collection's tags by name (case-insensitive, then id; #348), because Weaviate returns them in no defined order. The document tags panel sorts its tags by name, or by number of confirmed annotations in the document with ties by name (taken when chosen and when the spans load, not while annotating), or as the user dragged them; the choice of name or count is remembered in the browser (#479). Clicking a tag there focuses it: the reader fades the other tags' spans and tags each new selection with it without the popover, until Escape, its ✕ in the reader toolbar, or leaving the document.

Tags can additionally be anchored to specific character ranges inside a chunk: span annotations, stored in the multi-tenant `Annotation` collection ([below](#annotation-storage-one-tenant-per-collection-327)). Three span types coexist:

- `pos` — manually confirmed positive span (created by a human reviewer).
- `neg` — manually rejected span (negative example, useful for AI training/filtering).
- `auto` — AI-proposed span; carries optional `reason` (LLM justification) and `confidence` ∈ `[0, 1]`.

##### Annotation storage: one tenant per collection (#327)

Spans live in one multi-tenant Weaviate collection, `Annotation` (`adapters/weaviate/spans.py`, created by the migration, never by the application). Its tenant is the **user collection's UUID** (`tenant_name`), not a user id: sharing reads and writes the same tenant, renaming or transferring a collection keeps it, and no data is copied. A span keeps its UUID, tag, anchor chunk, UTF-16 offsets and type; `tagId`, `chunkId` and `documentId` are plain UUID properties, filtered directly (Weaviate 1.40 can filter on, but not return, references from a multi-tenant object to a collection without tenants), and a `text_chunk` reference serves only the statistics' "anchor chunk still in the collection" filter. `reason`/`confidence` are part of the schema. The vector config holds an unused `default` (flat index) and the contextual vector of #328 (below).

Every repository method takes the collection whose tenant it uses, and the service passes only a collection it has authorized. Span ids are therefore never credentials: `PATCH`/`DELETE /api/tag_spans/{id}` take a required `collection_id` query parameter, `POST /bulk_update` and `POST /api/ai/discuss_span` a required `collection_id` field, and a span id of another collection is "not found" (also for a user who can read both). Creating a span names its tag, whose collection is the scope; a mixed batch is refused before any write. Nothing scans tenants to locate a span.

Tenants are created lazily by the first span write of a collection (`ensure_tenant`; idempotent in Weaviate, also for concurrent workers, then cached per process — measured ~60–150 ms once per collection and process); reading a collection that has no tenant returns nothing and creates none (a "tenant not found" error is confirmed by a lookup before it is read as empty). A write whose cached tenant was removed meanwhile creates it again. The collection activates inactive tenants on access (`auto_tenant_activation`). Deleting a tag deletes its spans in its collection's tenant (`delete_many`); deleting a collection removes its tenant (step `delete_annotation_tenant`, after its tags) and counts it as removed only when a lookup no longer finds it — Weaviate also acknowledges the removal of a tenant that does not exist.

Idle deactivation: each use of a tenant is recorded in the SQL table `annotation_tenant_activity` (`TenantActivity`, shared by workers and commands): requests touch it at most once per `ANNOTATION_TENANT_TOUCH_SECONDS` per process, AI suggestion runs and the migration hold it "in use" with a heartbeat. `python -m semant_demo.maintenance.annotation_tenants deactivate-idle` deactivates active tenants unused for `ANNOTATION_TENANT_IDLE_SECONDS`; it is refused unless `ANNOTATION_TENANT_DEACTIVATION_ENABLED` — off until the active/inactive backup and restore have been rehearsed on the deployed version (see [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-tenants-annotation_tenants-327)). A failed activity write is logged and never fails a request. Startup logs an error when `Annotation` does not exist.

##### Annotation derived data (#328, #463)

Each span also stores derived, searchable data on its `Annotation` object, so concordance (KWIC) rows and similarity search read annotations only, never their source chunks ([DATABASE.md](DATABASE.md#collection-annotation-multi-tenant-327) lists the properties). The anchor chunk, tag and UTF-16 offsets stay authoritative; everything else is derived from them and the document's canonical chunk text (`features/annotations/derivation.py`), reading only the chunks around the span (below):

- **Text and context.** `text` is exactly what the offsets select (cross-chunk spans are joined with the canonical ordering; no display normalization). `leftContext`/`rightContext` hold up to `CONTEXT_CHARS` (200) code points around it, not ending inside a word, independent of any display width.
- **Positions.** A document's text is all its chunks concatenated in `order` without separators, including chunks outside the collection; its orders are consecutive (the first may be any integer). Positions are absolute in that text, so two annotations of a document are comparable (#333 proximity reads the stored intervals, never chunk text): `documentStartChar`/`EndChar` are UTF-16 units, `documentStartWord`/`EndWord` a half-open word range that includes partially covered words (`documentStartWord` = words ending at or before the start, `documentEndWord` = words starting before the end; a span without word characters gets the empty range at the next word). Words are runs of letters, marks, digits and format characters; whitespace, punctuation (also hyphens and apostrophes) and symbols separate them; a word split only by a chunk boundary is one word. They are not model token counts. The legacy `positionSegment` of #328 is neither written nor read.
- **Chunk positions.** Every chunk stores where it starts: `Chunks.startChar` (UTF-16 units of the preceding chunks), `startWord` (words started in them) and `wordOpenAtStart` (whether the preceding text ends inside a word), computed by the one calculator `features/documents/positions.py` (`next_position`) — for existing chunks by the operator backfill `python -m semant_demo.maintenance.chunk_positions` ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#chunk-positions-chunk_positions-463)), for new chunks in the insert that creates them (the append-only chunk import of [#313](https://github.com/DCGM/semant-demo/issues/313) and the test/development seed). Existing chunks never change; an append continues from the stored tail and leaves existing annotations as they are. The properties belong to the canonical `Chunks` schema of [#128](https://github.com/DCGM/semant-demo/issues/128).
- **Bounded reads.** A span reads its anchor by id and the chunks next to it by narrow order lists of its document (`DocumentRepository.read_chunk_texts_in_range`: `order` equal to one of a few values, no server-side sort; a `>=`/`<=` range without a range index is evaluated over every chunk on either side of the bound and grew with the document): those it covers and as many before and after as its context needs (`features/annotations/source.py`, `NEIGHBOR_PAGE` orders per query). `startChar` 0 marks the document start; fewer chunks than orders after the span mark its end. The work does not depend on the document's length (measured for documents of 10, 500 and 7,000 chunks: `tests/integration/test_chunk_position_benchmark.py`). A `ChunkSource` keeps what it read, bounded, so an AI suggestion run or a backfill reads shared chunks once. A chunk without a stored position (or one that does not follow from its predecessor), and chunk orders around the span with a gap or a duplicate, fail the derivation (`derive_annotation`); the whole document is never read instead. The backend reads the positions only when `Chunks` declares them (`bootstrap.detect_chunk_positions` at startup, which otherwise logs an error).
- **Sort keys (#666).** `leftSortKey`, `rightSortKey` and `textSortKey` hold the hex-encoded ICU sort key (PyICU against the system ICU, `cs` locale: `č` after `c`, `ch` after `h`, case and diacritics deciding only ties) of the nearest 5 words of the left context from the annotation outwards, the first 5 of the right context and the first 10 of the text, joined by a space, by the word rule above; punctuation is not part of a key (`features/annotations/collation.py`). Hex keeps the ICU byte order under Weaviate's code-point sort, so Weaviate sorts them in Czech dictionary order (the Czech rules also apply to occasional text in other languages). They are written with the text, cleared (`""`) with it, `sortKeyVersion` names the policy and the ICU version and tailoring they were computed with and `sortKeyRevision` the span revision (a release before #666 changes text without its keys); keys of another version or revision are not current and the backfill recomputes them from the stored text and contexts (no chunk read, no embedding). They are tracked apart from `derivationVersion`, so adding them, or an ICU upgrade, never makes existing text unsearchable. The backend writes them only when the collection holds them (`bootstrap.detect_enrichment` sets `Enrichment.sort_keys` and `SpanRepository.sort_keys`).
- **Contextual vector.** One named vector (`contextual`, self-provided, flat index per tenant) embeds the configured template — default `{left}<<<{text}>>>{right}`, marking the span within its neighborhood — with the embedder of `ANNOTATION_VECTOR_CONFIG` (`features/annotations/enrichment.py`; default and production: the Qwen embedder, `annotation_vector_qwen.yaml`; the local development and browser-test profiles: the fake embedding service with `annotation_vector_gemma.yaml`). Tag, type and AI metadata are not embedded. The config `id` is stored with each vector; queries use the same model's query embedding.

Writes (`service.py`): a create or an offset change reads the chunks around the span and stores the span with its derived fields and `revision` (1, then +1 per offset change) in one write, then embeds and stores the vector. Type, tag and AI-metadata changes keep the revision and call no embedder. Failures keep the span change: a failed read stores `enrichmentStatus: failed` (step `derive_annotation`) and clears the stored `text` and contexts, so text of an earlier revision is never searched or sorted by, a failed embedding `vectorStatus: failed` (step `embed_annotation`); the write result is `partial` and the document view says what was not updated. Saving the same offsets again re-derives what is not current. A vector is stored only if the span still has the revision it was computed for (checked under a per-span lock, `SpanRepository.lock`, so within one process a late embedding cannot overwrite a newer edit), and derived data counts only for the revision and derivation policy it names (`enrichedRevision`, `derivationVersion`, `vectorRevision`, `vectorConfig`; a vector also only while the text is current, and every re-derivation marks it pending): across processes a stale write is detectable, never trusted. AI suggestion runs count such failures as `enrichment_failures`.

Reads: `service.list_annotation_rows` (a page of a collection's annotations, optionally of some tags or one document, with the document's title and year joined per page; derived fields that are not current are `None`; collection read access first; unspecified order) serves the backfill and tests; the concordance reads its rows through `query_annotations`, which also ranks by the contextual vector ([below](#ranked-retrieval-664)).

The backend writes derived properties only when the collection has them (`bootstrap.detect_enrichment` at startup; otherwise it logs an error and writes spans as before), so Weaviate's auto-schema never adds them. `python -m semant_demo.maintenance.annotation_enrichment` adds them to an existing collection, reports per-tenant counts and backfills incomplete spans in bounded runs, with every backend and other writer of the store stopped ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-derived-data-annotation_enrichment-328)).

##### Concordance (KWIC) queries (#329)

`GET /api/user_collections/{id}/annotations` (`service.query_annotations`, collection read access) returns one page of the collection's annotations as concordance rows (`AnnotationListRow`: id, tag, type, anchor chunk and offsets, revision, `textStatus`, stored `text`/`leftContext`/`rightContext` when current, document title/year/availability) and `total`, the number of all matches. `limit` is at most 200. Rows are read from the annotations only, never from chunks.

**The annotation query (#663).** One model, `AnnotationFilters` (`features/annotations/schemas.py`), defines which annotations match; the concordance page, `annotations/ids` (its subclass `AnnotationIdsRequest` adds `within`) and `annotations/documents` all take it, so the same filters select the same annotations, and later statistics, export, saved selections and proximity (#334, #335, #333) consume it too. Its GET form is built from query parameters by `routes.annotation_filters`. Different filters combine with AND, the values of one with OR:

- `tag_ids` (`tag_id`), `types` (`type`; default `pos` and `auto`, `neg` only when asked), `document_ids` (`document_id`), attribute values and "not assigned" (#331, below).
- `q` with `text_scope`: each word must occur inside a word of the scope's fields, ignoring case, not diacritics: `annotation` (`text`, the default), `context` (`leftContext` or `rightContext`) or `both`; each word may match in another field. Weaviate `like` on the word-tokenized properties, only of spans whose `enrichmentStatus` is `ready` under the current `derivationVersion`; query words are runs of letters and digits, split at everything else including underscores, as Weaviate's `word` tokenization splits the stored text; at most 10 words; the query is composed to NFC first, as corpus text is stored (production sampled 2026-11-14: no decomposed text). Word containment, not a phrase or substring search; text stored decomposed (a letter and a combining mark) is split at the mark by Weaviate and cannot be searched by that letter. The workspace marks the matched words in the searched fields (`concordance/textMatches.ts`, the same word rule), apart from the annotation's own highlight.
- `document_filters`: the shared `DocumentFilters` of Search, document browsing and Analytics ([SEARCH_FILTERS](SEARCH_FILTERS.md#5-matching-the-shared-criteria); GET: `year_min`, `year_max`, `title_contains`, `libraries`, `languages`), with their validation and predicates (`criteria.document_conditions`). They replace the former `year_from`/`year_to`; unknown fields are refused (422), never ignored. Document metadata is joined per query, not copied onto annotations (ADR 0009): the matching annotations are counted per document (below) and one `Documents` query with the shared predicates over those ids (`DocumentRepository.read_eligible`) keeps the documents that match; a document without a year never matches a year range, one deleted from the corpus matches no document filter, and a predicate the corpus store cannot evaluate answers 422 (`UnavailableFilter`). Measured on production (read-only, 2026-11-14): the largest tenant, 28.1k annotations, lies in 18 documents (count 79 ms, documents 8 ms).
- `annotation_id` (GET only, repeatable): only these annotations.
- `near` (#333; GET: `near_relation` enables it, with `near_tag_id`, `near_type`, `near_attribute`, `near_distance`, `near_unit`, `near_direction`, `near_absent`): only annotations with (or, `absent`, without) a neighbor annotation B of the same document matching B's own tags, types and attribute values, in a relation: `within` a gap of at most N words or characters (`max(0, sB - eA, sA - eB)` between span boundaries, so adjacent and overlapping spans are 0 apart; `direction` `before`/`after` by characters excludes overlapping neighbors), `overlaps`, `contains`, `contained_by` or `same_document`. It compares the stored document-relative intervals (#463), never chunk text, so text outside the user collection counts. `features/annotations/proximity.py`: the service counts the neighbors per document (one aggregation), reads the projected positions of the neighbors and of the annotations matching the other filters in those documents only (at most 10,000 each, `SpanRepository.query_positions`; more is refused, never truncated), matches them per document by a window over the neighbors sorted by start (at most 5,000,000 comparisons), and restricts the query to the matching ids (`absent`: those proven without a neighbor; it reads the annotations of every document, not only of those with a neighbor (with document filters only of the documents they select: counted per document and checked with `read_eligible` before the limit), within the same limit, so one without current positions is unknown even in a document without any neighbor) before counting, paging, resolving ids, the source list and export. An annotation is never its own neighbor and is listed once. Annotations without current positions (not derived for their revision, or of a document with malformed chunk order) never match and never prove absence; `AnnotationPage.proximity` reports them, and each row's `neighbors` names its nearest matching neighbors (at most 3) with their tag and UTF-16 offsets from the annotation's start: the stored contexts are the exact document text next to the annotation, so the workspace underlines a neighbor in the row's text in its tag's color where the context shows it (`textMatches.markNeighbors`), and the row menu opens it in the sidebar. The form's *Swap with listed tags* button exchanges the listed and neighbor tags and mirrors the relation (before/after, inside/containing).

Every order ends with the annotation id (Weaviate sorts by `_id`), so it is total and pages neither overlap nor skip while the annotations do not change: `document` — document title (missing last, case-insensitive), year, document id, then `documentStartChar`, `documentEndChar`; `year` — year (missing last), title, document id, then position; `text`, `left`, `right` (#666) — Czech dictionary order of the annotated text, of the left context from its nearest word outwards and of the right context, by their sort keys (above); on a store without the sort keys `text` falls back to Weaviate's own order of `text` (case-insensitive code points) and `left`/`right` answer 503. Rows without a key — no word on that side (document start or end), text not derived for the current revision, or keys not yet backfilled — take Weaviate's placement of missing values, observed on 1.40.1 for an absent property and `""` alike: first ascending, last descending (`tests/integration/test_annotation_sorting.py`); the page reports `unsortable`, the rows of the result without current keys (one more count), and the workspace says how many and where; `attribute` (#666, with `sort_attribute`) — below. `descending=true` (#665) reverses the title, year, text or context; missing titles and years stay last, rows of one document stay in reading order and ties stay by id ascending.

The attribute sort orders by the values of one attribute of the collection (its definition, read after authorization through `service.AttributeDefinitions`, implemented by `adapters/sql/attributes.py`): active values in definition order, then retired ones, then the annotations without a value of the attribute (also those holding only values of other attributes, and every non-approved annotation, which shows none), each group in document order. An annotation holding several values appears once, under its first value in that order, so totals stay annotation counts. `descending` reverses the active and the retired values; retired values stay after active ones and the annotations without a value last. Implemented by partitioning (`service._rows_by_attribute`): partition *i* holds the approved annotations with value *i* and none of the values before it (`AnnotationQuery.holds_value`, `holds_none_of`), the last one the rest; every partition is counted per document (one aggregation each, at most 16 at a time, bounded by the attribute's value count, at most 200), then only the partitions the page touches are read, in document order, as above. Title and year are not stored on annotations (ADR 0009) and Weaviate cannot sort by a UUID property, so document order and document filters first count the matching annotations per document (one `group_by documentId` aggregation, restricted to the `document_id` filter, at most 10,000 documents, otherwise 400) and read those documents' metadata once; the page is then read with at most three queries: documents the page contains entirely in one (partitioned by document, keeping Weaviate's position order) and the documents it cuts at its start and end each with their own offset. Text order without document filters is one sorted query plus a count. Weaviate does not page beyond 10,000 rows, so a text-ordered page past that (or past it within one document) is refused with 400. `GET .../annotations/documents` lists the documents with annotations matching the annotation query (its `document_id` is not applied: it is what is being chosen) with their counts, by title (`AnnotatedDocument`, with the stored `library` and `language`; the source, library and language filters' choices; the workspace asks with its tags and types only, so these choices do not narrow with other filters).

##### Ranked retrieval (#664)

`AnnotationFilters.q` is always the lexical words filter and `ranking_query` (#716) the separate text to rank by. `AnnotationRanking` (GET: `mode`, `k`, `similar_to`, `include_source`; `annotations/ids`: `ranking`) chooses how the annotation query retrieves: `lexical` (default) lists every match as above (`AnnotationPage.result.kind` `complete`, `total` exact); `semantic` ranks by the query embedding of `ranking_query` against the stored `contextual` vector; `hybrid` by Weaviate hybrid of that vector and BM25 of `ranking_query` on the annotated text and both contexts (`HYBRID_FIELDS`, whatever `text_scope` the words filter has), with the fixed `HYBRID_ALPHA` 0.5 (relative-score fusion, as passage search); `similar` by the stored vector of the annotation `similar_to` (no provider call; refused with 400 when it has no current vector, 404 when it is no annotation of this collection), excluding it unless `include_source`. In `semantic` and `hybrid`, `ranking_query` is the ranked text (required; it filters nothing); `similar` and `lexical` refuse it (400, never silently turned into another query); `q` filters in every mode, before ranking, so the ranked population is the words-filtered one. `text_scope` belongs to `q` alone: it never changes the ranking's BM25 fields, so a list page and the `annotations/ids` resolution of the same query rank identically (#716). A ranked export (`scope: filters` with `ranking_query`) is refused, as a bounded top-k is not the complete matching set. Ranked modes return at most `k` (default 100, at most 500) annotations, `kind` `top_k` with `k`, `truncated` (more could have been ranked) and `coverage` (`matching` the filters, `with_vector`: of them, with a vector of the configured model for their current revision). `total` is the number returned; pages are slices of one ranking, by relevance, then id; `sort` is refused (400).

**Facet counts (#667).** `POST /api/user_collections/{id}/annotations/facets` (`features/annotations/facets.py`, collection read access) takes the annotation query (`AnnotationFacetsRequest`: the filters of `AnnotationFilters`, `ranking`) and `facets`: `tag`, `type`, `document`, `year`, `library`, `language`, `attribute:<attribute id>`. Each returns its values with counts, `missing` (annotations without a value: no year, no value of the attribute, ...) and `total` (the annotations the facet counted). Lexical queries count the whole filtered population exactly (`population: filtered`), each facet with the query's filter on that same facet removed (`self_exclusion`: the tag facet ignores the tag filter, the year facet the year range, the attribute facet that attribute's values and *not assigned*, the type facet the type filter, so it also counts rejected annotations), so the other choices of an active filter stay visible; every other filter applies as in the list, the proximity filter (#333) included (applied to each facet's own query before counting, so it costs one proximity match per facet; a facet whose match is refused as too large is left out). Ranked queries count exactly the returned top `k` (`population: top_k`, `k`), as they are: re-ranking per facet would change which annotations are counted, so no filter is removed. Only aggregations are read, no rows: `group_by` (`SpanRepository.count_by_property`) for `tagId` and `type`; document, year, library and language from the per-document counts of `_annotated_documents` plus one read of those documents (at most 10,000, as the filters, otherwise those facets are left out of the answer and the others still counted; the document facet returns the 500 documents with most annotations and says when it truncated (the menu then shows no count for a document it left out)); an attribute value is one filtered count (`holds_value`, approved annotations as the attribute filter matches, at most 16 at a time, not `group_by` on the `attributeValues` array, which was not verified on Weaviate 1.40), so a multi-valued attribute counts an annotation once per value it holds and the value counts may exceed `total`. `inapplicable` marks, of an attribute value's count, annotations whose current tag the attribute no longer applies to (#500). An attribute facet lists every active value of the attribute (also with 0) and retired ones only with annotations. With `self_exclusion: false` a lexical query's facets all count the query's own population instead (the statistics, below); that population is read once before any facet, and a refusal of it (proximity match or document filters over their limits) fails the request with 400 rather than leaving every facet out, which would read as zero annotations. Only a facet whose own distribution cannot be counted is left out. Order: authorization, validation (each self-excluded query, ranking, attributes: 404 for an unknown attribute, 503 on a store without attribute properties, as the filters), then the reads; a semantic or hybrid ranking calls the embedding provider last. A ranked query's counts say so in the count itself, in bold ("7 in top 100"), and their menus are wider; a lexical query's are plain numbers, and no line of text is added to the layout. The workspace (`concordanceStore.loadFacets`, started with every query change except a sort change and once after every review, undo, retry, attribute assignment or boundary edit that changed (or may have changed) annotations, whether or not they are on the page; never awaited by the list) shows the counts in the tag, status, source, library, language and attribute menus and a year hint; a failed read leaves the menus without counts. Measured (`tests/integration/test_annotation_facets_benchmark.py`, `-m benchmark`; a throwaway Weaviate 1.40, 28,000 synthetic annotations in 18 documents as production's largest tenant, a 12-value multi-valued attribute; an Intel Core i3-8145U laptop, 2 cores / 4 threads, 7.6 GiB, Podman, so a slow machine; median / maximum of 5 runs, in ms) for all six menu facets and the attribute facet of one query: no filters 553 / 592 (26,609 annotations), a year range 541 / 557, one tag 224 / 286, one document 133 / 138, one attribute value 102 / 148, words 69 / 108, tag + words + years 68 / 93. Unfiltered and year-range queries are the slowest (the document, year, library and language facets read the per-document counts of the whole tenant); times are a record, not limits.

**Annotation statistics (#334, phases #818, #819).** The *Annotations* tab has two views of the same query, *List* and *Statistics* (`?view=statistics`; `features/annotations/statistics/AnnotationStatisticsPanel`), switched by a pill toggle placed first in its summary row, so it never moves with what each view adds after it (the selection bar above it is shown in both views). The statistics are read again after a review, undo, boundary edit or assignment made in the workspace; while a new query is counted the old counts are dimmed and offer no drill-down (they are not of the new filters). The toolbar and filter chips stay above both, so the statistics count exactly what the list lists and are scoped with the same controls. The page reads the statistics only while the view is shown (`useAnnotationStatistics`) and puts their summary line (total, distinct source documents, the statuses counted, the denominator) beside the toggle; it reads the facets of #667 with `self_exclusion: false`, so every distribution (status, tag, year, source document, library, language) counts the same population, read once on the server. The denominator is the query's matches, or a ranked query's retrieved top `k`, said to be not the whole collection; the distinct source documents are the document facet's `distinct`. The distributions fill up to three columns top to bottom in a fixed order (CSS columns: never stretched by a neighbour), each a card with its first 8 rows, one line each (label, shortened when long, then a bar scaled to the largest, count and share; annotations without a value as an explicit Missing row) and *All N rows*, which opens that distribution in full in the same view (`&dimension=`, *All statistics* returns), ordered by count or by value; cards never grow with the number of values. A category's label narrows the shared query to exactly that value (`statistics.drillChange`: the dimension's own filter replaced by the value it already included) and switches to the list, so the list counts the same annotations; Missing rows have no such filter and ranked scopes offer no drill-down (a narrower query would rank again). A distribution the server leaves out (more than 10,000 documents) is shown as not available, a failed read as an error with Retry, never as zero. **Accepted attribute values (#819).** Under the distributions, one card per non-retired attribute (`AttributeDistributionCard`) counts the *confirmed* annotations of the query whose current tag the attribute applies to (`Facet.eligible`: the denominator of every share), per value: the annotations holding it, an annotation with several values once under each, so a multi-valued attribute's values can add up to more than its annotations. The card also gives the annotations with at least one value (`with_value`) and the applicable assignments (`assignments`) side by side, and *Not assigned* (`eligible - with_value`) as a row. Values kept after the attribute stopped applying to the annotation's tag (#500) are no current classification: the default counts leave them out (`count - inapplicable` of the facet value), and the card's *Include N retained* checkbox adds them as a different population (stored holders, as the exact-value filter of #500 matches; its tooltip says so, and neither shares nor the Not assigned row are shown then, as they are of the applicable population). These three fields are computed only with `self_exclusion: false` (`facets._by_attribute(statistics=True)`), the menus do not pay for them. A value or Not assigned row lists exactly the annotations it counted: the query narrowed to *confirmed*, the value (or `unassigned`) and the attribute's tags within the query's own tag filter (`statistics.attributeDrillChange`), no new server filter; when the query's own filter on that attribute excludes the value (values of one attribute match any, so the query AND the value is no single filter) or no applicable tag remains, the row is not a link. #509's usage counts reuse these counts. **Statistics sidebar panel (#680).** The annotation workspace's right sidebar also has a *Statistics* panel (`bar_chart`, order 2, after *Annotation*; always registered; `AnnotationStatisticsSidebar`). It uses the same request (`statisticsRequest` via `useAnnotationStatistics`, `self_exclusion: false`), counting and rows (`DistributionTable`) as the view, cut to each distribution's 5 most frequent values and the Missing row, and the accepted attribute values of #819 (the same attributes, `countedAttributeIds`, and counts, `attributeDistribution`, without the retained-value toggle) cut the same way; *All N rows*, *All N values* and *Open statistics* switch the main area to the view (`?view=statistics[&dimension=]`; *All N values* also scrolls it to that attribute's card). A value's label narrows the shared filter (`drillChange`) without leaving the current main view. Where the sidebar covers the page (narrow screens), these actions close it, so their result is seen. It reads only while the panel is the shown tab of an open sidebar, again on every return, query change and after a review, undo, boundary edit or assignment (`countsChanged`); top-k, unavailable and error states are as in the view. Both panels are on the rail from the start: *Annotation* is disabled (`RightSidebarPanel disabled`: shown greyed, not selectable, never active, so no panel is shown while all are disabled) until a row is open, and the sidebar starts as the rail of icons only (`miniState`, where the shell opens it at all), so the list keeps its width; choosing *Statistics* or opening an annotation expands it. Not yet (#334 phases): cross-tabulation (#820), subset and selection comparison (#821), word-normalized frequencies (#822).

Every filter of the annotation query applies before ranking (`SpanRepository.rank`: Weaviate's filtered `near_vector`/`hybrid` with the `_query_filter` plus `vectorStatus` `ready`, `vectorConfig`, text `ready` under the current `derivationVersion`; document filters as the documents `_annotated_documents` selects). Whether a vector belongs to the current revision cannot be filtered in Weaviate: `service._rank` reads `k + 1` candidates with the properties `vector_current` needs, skips stale ones, counts them as uncovered and reads more (doubling, at most 2,004) until `k + 1` current ones are found; then the page's rows by id. Production had none such (read-only, 2026-11-14: 0 of 42,742 `ready` vectors). Order: authorization, validation, then the provider: a ranked mode without a configured vector answers 503; an embedding call that fails, 503 with a fixed message (lexical search and Find similar still work). `annotations/ids` in a ranked mode resolves exactly the top `k` (by relevance; `within` intersects it), with `result`. Measured read-only on production (2026-11-14; largest tenant, 28.1k annotations, 22.4k rankable under the default types; query vector a stored one, so without the embedding call): semantic, hybrid and similar top 100 and top 500, first or last page, 133–159 ms median; with a year filter 179–244 ms; peak memory < 2 MB; resolving a top 500, 105 ms.

The workspace has two independent inputs, *Contains words* (with its scope) and *Similar meaning* (#716); the mode is derived (`concordanceStore.withMode`: a Find similar source, else a similarity text = `hybrid`, else lexical), with no mode selector; the top-k limit `k` is the default (no control), and the ranked result summary states the effective limit; *Find similar* (sidebar, row context menu) enters `similar` with the open annotation, keeping the other filters, words included (a similarity text is replaced, as is the source when a similarity text is typed), and its reference chip ("Similar to: '…'") opens the source and, removed, leaves the mode. Ranked rows show their rank; the sort is disabled ("Relevance"); the summary names the top `k`, how many were found and how many matching annotations have no vector yet (`filterChips.rankedLabel`); *Select these top N* selects the ranked ids only. On narrow screens the sidebar closes after *Find similar*, so the list is seen.

##### Workspace selection and review (#459)

`POST /api/user_collections/{id}/annotations/ids` (`service.resolve_annotation_ids`, collection read access) resolves the concordance filters to the ids of every matching annotation at that moment, by id; with `within` only among those ids (which members of a selection the filters show). At most 5,000 (`MAX_RESOLVED_IDS`): a query matching more is refused with 400, never truncated. `POST .../annotations/review` (`service.review_annotations`, annotation-edit access) applies one action — `approve` (`pos`), `reject` (`neg`, kept as a negative example), `retag` (a tag of the same collection, type kept) or `delete` — to at most 200 ids, each on its own: an id that is no annotation of the collection is reported as `find_annotation` and not changed; the others go through the same span update/delete as `bulk_update` and the scoped deletes, reported per item (`update_span` / `delete_span`, `uncertain` on a timeout). Nothing is rolled back. Type and tag changes never re-embed (#328).

The frontend keeps the selection in `annotationSelectionStore` (explicit ids and the focused occurrence of one collection, at most 5,000; cleared with the session), which later statistics and cluster views read too. *Select all N matches* adds the ids resolved at that moment, so later filters never widen it; after a filter change the concordance asks which selected ids the filters still show and offers to deselect the hidden ones. `annotationReviewStore` sends a review's fixed targets in parts of 200, keeps the per-item report (saved, failed, uncertain, missing, search pairs not updated); a retry sends only failed and uncertain items and then repairs the pairs. Any change of the selection's members (`captureMembership`) stops further parts, which are reported as not sent and not retried; leaving the collection or signing out stops further parts and drops the report. A filter change ends a running *select all* without adding its answer.

##### Provenance and edit conflicts (#460, [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md))

Once the `Annotation` collection holds the provenance properties (`annotation_provenance add-schema`; `bootstrap.detect_provenance` sets `SpanRepository.provenance` at startup), every create records `origin` (`ai` with the run's `aiRunId` for suggestion runs, `suggestions._run_actor`; else `manual`), `createdBy` and `createdAt`; every span write increments `editVersion` and records `lastEditedBy`/`At`, an approve or reject also `reviewedBy`/`At` (`service.Actor`, `_created`, `_edited`). `origin`, `aiRunId`, `reason` and `confidence` are never rewritten. Writes that name the version their client knows (`expected_version` on `PATCH`/`DELETE /api/tag_spans/{id}`, `expected_versions` in `bulk_update` and — required for every item — in `annotations/review`) read the span under its lock and are refused when it was written since (the written span is also read back under the lock, so a write returns the version it saved, not a later writer's): `EditConflictError` → 409 with the current span, per item `edit_conflict` in batches (bulk updates also return the current spans as `conflicts`, reviews the versions as `versions`). A write that finds the span already as it asks counts as done without writing, so a retry of an uncertain write that landed is no conflict. Deletes are checked; the document-wide cleanups (`in_document/delete`, AI suggestion deletion) are not. Rows (`AnnotationListRow`) carry `editVersion` and `provenance`; `annotations/ids` returns the versions with the ids. `GET /api/user_collections/{id}/people` names the owner and members (`features/user_collections/service.list_people`).

In the workspace the selection keeps each member's version from when it was added (`annotationSelectionStore.add`/`versionOf`); this user's saved writes move it on (`noteVersions`), nothing else does. The review report lists conflicts apart (`conflicts`, never retried); *Show changed* selects them at their current versions (`replace`). A conflict of the focused row shows in the sidebar with *Apply to current version*; when the change took the row out of the filters, the page read again no longer lists it and the sidebar reads it by id (`concordanceStore.readFocused`, `annotation_id` with every type) instead of reporting it gone; the sidebar shows the row's provenance (`ProvenanceSummary.vue`, names from `concordanceStore.people`). The document view sends the loaded `editVersion` with span updates, deletions and the AI panel's approve/reject all (`tagSpansStore`); on 409 it shows the span as it is now and closes the edited selection, on 404 removes it. Provenance is not shown in the document view (#467).

##### Boundary editing in the workspace and undo (#461)

The sidebar's *Edit boundaries* edits the open annotation in its loaded source passage (`concordance/BoundaryEditor.vue`, `boundaryEdit.ts`): the start or end moves by a word or a character (buttons, so the keyboard reaches them; Escape cancels), or the range becomes the text selected in the passage (`ChunkContextPanel.textSelection`), within the loaded chunks of consecutive order (an end past the loaded text is kept when the start moves, and moves only once its text is shown). Ranges use the document view's coordinates: they are anchored on the chunk where they start (`spanOffsets.anchorAtStart`, shared with `useAnnotations`), so a start moved into another chunk is the move of #436. The edit is the document view's `PATCH /api/tag_spans/{id}` with the row's `expected_version`: a new revision derived again (#328), a write warning when derived data or search was not updated, and on 409 the sidebar's conflict with *Apply to current version*. The page is read again afterwards; the open annotation stays open also when the edit took it out of the filters, and its passage follows it to another chunk.

The last approve, reject, retag or boundary edit of at most 200 annotations can be undone once (`annotationReviewStore.undoable`, in memory only: lost on reload, another collection or sign-out). Reviews return each changed annotation's previous type or tag as `previous`, only for annotations the request itself wrote (none for one already as the action asked, also when another writer made the same change after the review read it: `_update_and_read` reports `written`); for a boundary edit the browser records the range it had at the version it saved. `POST .../annotations/restore` (`service.restore_annotations`, annotation-edit access, at most 200 items) puts these values back, each only while the annotation still has the version the change left: an ordinary checked edit by the user undoing it (a new version and last edit, a restored range a new revision, a type back to `auto` clears `reviewedBy`/`At`), reported per item like a review (`edit_conflict`, `find_annotation`, `check_range` for a range that no longer fits), with the review report's retry and *Show changed*. Without provenance (no versions) it is refused. A deletion has no undo: its dialog and the undo line say so, as does a change of more than 200 annotations.

##### Collection attributes (#331, [ADR 0011](adr/0011-collection-attributes.md))

Researchers define categorical attributes (`speaker_type`, `topic`) per collection and assign values to approved annotations (`features/attributes/`). **Definitions** (attribute: name, description, `single`/`multi`, applicable tags, retired; value: label, description, examples, kind `value`/`unknown`/`not_applicable`, retired) are SQL rows with stable UUIDs (`adapters/sql/attributes.py`; owner and shared users edit them, like tags); renaming, describing or retiring never touches an annotation. **Accepted assignments** are the array `attributeValues` on the annotation, elements `<attribute id>:<value id>` (`features/annotations/attribute_codec.py`), with an `attributeVersion` of its own. The concordance reads (`GET .../annotations?attribute=<attribute id>:<value id>&unassigned=<attribute id>`, `AnnotationIdsRequest.attribute_values`/`attribute_unassigned`) filter on the array exactly: any of an attribute's values, all attributes, and "no value of A" as the negation of the prefix `A:*`; rows and the resolved selection carry `attributes` and the versions an assignment expects (`attributeVersion`, `attribute_versions`).

`POST /api/user_collections/{id}/annotations/attributes/assign` (`service.assign_attributes`, annotation-edit access) adds, removes, replaces or clears (`clear`: every value held, without naming them, so no attribute's vocabulary has to be listed) the values of one attribute on at most 200 annotations, each on its own and reported per item (ADR 0002): `source: ai_assisted` is refused until attribute proposals exist (#338), the annotation must be approved (`pos`), the tag one the attribute applies to (all tags with `all_tags`, otherwise one of `tag_ids`; none when that list is empty, #522), retired values are not assigned again, a single-valued attribute takes one value, Unknown/Not applicable stand alone, and an annotation whose `attributeVersion` differs from the expected one is reported `edit_conflict` and not changed (an annotation already as asked counts as done, so retrying a lost answer is safe; it is in `succeeded` and also in `unchanged`: not written again, its version not counted up and no change recorded, #569). Definition routes under `/api/user_collections/{id}/attributes` refuse to delete a used attribute or value with 409 and the number of annotations affected (retire instead), and a narrowing of an attribute's tags that makes held values stop applying (All tags to selected tags or none, and leaving out selected tags, the last one too) answers 409 with `affected` (annotations whose current tag the attribute would no longer apply to; values that already do not apply are not counted, `count_attribute_use` `outside_tags` / `within_tags`) and `confirm: narrowing` (`ConfirmationRequiredError`) until it is sent again with `confirm_affected` equal to the number counted then; it changes only the definition, the values are kept as inapplicable (#568). Rows show `attributes` only for approved annotations and `?attribute=` matches only those (values stay stored on a rejected annotation). `PATCH` of an attribute changes `cardinality` only from `single` to `multi` (no annotation is rewritten; `multi` to `single` answers 400, #498). On an annotation retagged to a tag an attribute does not apply to, its values are kept and still match their filter; adding one is refused (`check_applicable`), removing (`remove`, `clear`, or, for an attribute that is not retired, a `replace` that only leaves values out) is allowed (`service.applies`, derived from the current tag, ADR 0011, #500). Spans (`TagSpan`) carry no values. Attribute filters answer 503 on a store without the attribute properties, and deleting or narrowing answers 503 when the usage cannot be counted. Deleting a collection deletes the collection first and its definitions and change records afterwards. At most 16 annotations of a request are written at a time. Every saved change appends a change record (`GET .../annotations/{id}/attribute-changes`: actor, time, the attribute name and the previous and new values (ids with their labels and kinds) as defined at that time, so renaming or deleting definitions later does not change the history (descriptions and examples are not kept, #502), manual or AI-assisted with the run id, the annotation's `editVersion` and the attribute's revision); a record is written right after each annotation's write, and a failed one is reported as `record_attribute_changes` for that annotation and does not undo the assignment. Without the attribute properties on the `Annotation` collection (`annotation_attributes add-schema`, detected at startup) definitions work and assignments answer 503. Tag, type and attribute changes never re-embed (ADR 0009). The definitions are edited in the Attributes part of the collection's Tags & attributes tab (frontend `features/attributes/`, #506): attribute cards show their values as a bounded line of chips, and the Edit dialog manages the values, each change saved at once through the value routes while its Save sends only the attribute's own fields. A name another attribute of the collection has, or a label another value of the attribute has (retired ones included, ignoring case and surrounding spaces), is refused at its field before anything is sent; a refusal of the server for a name or label taken meanwhile is shown there too, other refusals in the dialog's message, scrolled into view. The UI retires and restores attributes and values and never deletes them (the delete routes stay for exceptional cleanup); Unknown and Not applicable are fixed toggles, withdrawn by retiring their value and offered again by restoring it (a new one only when the attribute never had one); *Allow multiple values per annotation* can be switched on in Edit Attribute for a single-valued attribute, with a warning that it is kept and cannot be reversed, and is read-only once on (#498); All tags is the explicit `all_tags` flag (#522): the dialog sends it, Selected tags may have no tag (shown as No tags, and such an attribute takes no values), and an empty `tag_ids` never means All tags. Deleting a tag removes it from the attributes that select it (#508); an id left over anyway (the removal failed, or a deletion before #508) is shown as a deleted tag that must be removed before the tags are changed. The Tags part lists each tag's current attributes. Create/Edit Tag (`TagsDialog`, which saves the tag and then its attribute changes itself and closes only when all are saved, #516; closed before that, a created tag stays and is listed, but `useTagEditing` does not go on with it, so the document reader tags no text with it) switches Selected tags attributes for that tag (`add_tag_ids`/`remove_tag_ids`) and shows All tags ones on and locked; Edit Attribute sends only added or removed tags while it stays on Selected tags, and every change of an attribute (also of only its name, description or retired flag) is written only on the `revision` it was read at, so concurrent changes of different tags are all kept and repeated races answer 409, never 500. A narrowing waiting for confirmation is shown, with its number of annotations and what happens to their values, at the tags in Edit Attribute and at each attribute in Create/Edit Tag; Save becomes *Confirm and save*, which sends the number, and changing the tags (switching the attribute back on) withdraws it (`AttributeWriteError.toConfirm`, `attributeForm.narrowingWarning`).

In the annotation workspace (`concordance/`, `features/attributes/`) values are assigned and filtered by. *Show attributes* adds a column for each chosen attribute with its values, as chips on one line, after the right context, in the collection's attribute order (none by default; `concordanceStore.shownAttributeIds`, a view setting kept with the workspace and cleared for another collection, not a filter; #537). With attribute columns the annotation, context and value columns have minimum widths, and a list narrower than them scrolls sideways with the checkbox and annotation columns sticky; cells are not tab stops, the sidebar edits by keyboard. Each cell opens a picker (`AttributeValuePicker`: radio buttons for a single-valued attribute, checkboxes for a multi-valued one, *Clear*) on rows that can take values (confirmed, a tag the attribute applies to, the attribute not retired), saved at once; a single-valued attribute's picker closes once the choice is saved (and stays open on a failure), a multi-valued one stays open. Values kept on an annotation whose tag the attribute no longer applies to (#500) are greyed and marked as not applying, in the column and in the sidebar. The sidebar (`AnnotationAttributes`) shows every attribute that applies to the open annotation's tag with the same picker, and values it holds of retired or no longer applicable attributes, which it can remove (`clear`). A pick is an `add` or `remove`, a `replace` for a single-valued attribute, and a `replace` when Unknown / Not applicable is chosen or held (`assignment.pickChange`). *Assign attribute…* of the selection (`AssignAttributeDialog`) chooses the attribute, Add / Remove / Replace / Clear (Set / Clear for a single-valued one) and the values, names the target count and what will happen, runs the assignment and closes when it is done; a refusal of the whole request keeps it open with the reason. `attributeAssignStore` sends parts of 200, each annotation with the `attributeVersion` it was seen at: a row's from the page, a selection member's from when it was selected (`annotationSelectionStore.attributeVersionOf`, from rows and `annotations/ids`; only this user's saved assignments move it on, independent of `editVersion`). At most one assignment per annotation is under way at a time (`pending`; its controls wait, and a batch waits for a row's), and every answer's `versions`/`values` replace the rows' and the open annotation's copy (`concordanceStore.applyAssignment`), also for annotations refused for a conflict. The selection's result line counts the annotations actually changed (those that may have been written, uncertain or *saved or already matched*, as "(N uncertain)") and separates those that already had the values (*already matched*; after a retry of an uncertain write, *saved or already matched*, since the lost write may have landed; such a write stays uncertain through retries that fail otherwise; #569), failed or uncertain (*Retry*), changed by someone else (*Show changed* selects them at their current versions), not changed by a rule (not confirmed, tag not applicable, value, cardinality), no longer existing and change history not recorded; a row's problem is a notification. Assignments cannot be undone: one that changed something replaces the undo of the last review (one that found every annotation already as asked does not; one whose writes are uncertain does, as they may have landed). The *Attributes* filter selects values (`attribute`, any value of one attribute, all attributes) and *not assigned* (`unassigned`), also when resolving all matches. Not yet: value merging, AI-proposed values, the change history in the sidebar (#507), usage counts (#509), attributes in the document view and in statistics.

##### Annotation CSV export (#719)

`POST /api/user_collections/{id}/annotations/export` (`features/annotations/export.py`, collection read access) streams a UTF-8 CSV (with a byte order mark, CRLF records, conventional quoting) of one collection's annotations, one row per annotation, cross-chunk ones included, in no particular order. `scope` is `selection` (`annotation_ids`, at most 5,000, every status, whatever the filters; ids that are no annotation of the collection are counted in `X-Export-Missing`), `filters` (every match of an `AnnotationFilters`, lexical only: ranked: with `ranking` the exact top k, JSON only because a CSV has no manifest to say so, #826) or `collection` (the chosen `types`, no other filter; at least one). `X-Export-Count` is the number of rows. The workspace's *Export* sidebar panel (`AnnotationExportPanel`, third after *Annotation* and *Statistics*; the summary line's *Export* button opens it; opening a row keeps it only while a file is being written and the panel is in view, otherwise it shows the row's context, which the review shortcuts need; its rail icon shows it busy while a file is written. The options and the file being written live in the page (`useAnnotationExport`, provided to the panel), so leaving the kept-alive page does not cancel an export, and the last result gives way to the preview of the next export as soon as the options, filters or selection change) offers the three scopes with their counts, the format (CSV or JSON; the separator slides in under the format only for CSV; a ranked top list only as JSON), keeps the chosen scope while it can be exported, and names the scope, count and missing ids of the saved file; a ranked result exports as its exact top k (`ranking`).

Two phases. Before the first byte, the ids of the annotations to export are resolved with the concordance's annotation query (`export._resolve`; the selection: its members that exist): id queries with a limit and no offset, so concurrent edits cannot make them skip or repeat annotations; up to 10,000 matches (Weaviate's per-query maximum) in one query, more in batches of whole documents (`count_by_document`). What cannot be resolved completely is refused (400), never truncated: more than 10,000 annotated documents or 10,000 matches in one document, or, beyond 10,000 matches, annotations without a recorded document. The file holds exactly the resolved annotations (`X-Export-Count`); one created later is not in it. Then the rows are read by id (`read_rows_by_id`) in pages of 500, with their values at that moment; tag names and attribute definitions once, the documents, anchor chunks' metadata (`DocumentRepository.read_chunk_metadata`, only declared properties) and AI metadata once per page. When a resolved annotation was deleted meanwhile or a read fails, the response is aborted: the browser saves nothing and reports an interrupted download. There is no snapshot of values; the JSON format below adds the manifest.

**JSON with manifest (#826).** `format: json` streams one UTF-8 JSON document (`application/json`) from the same resolution, scopes and paging: `{"manifest": …, "annotations": [ … ], "completion": …}`. Values are exact (no spreadsheet protection, no CSV joining); missing metadata is `null`. `manifest`: `schema`/`schema_version` (1), `exported_at`, `collection_id`, `result_kind` (`selection`, `complete_filter_matches`, `all_of_statuses` or `top_k`), `snapshot` (resolved ids, values read per page, not transactional), `query` (scope, filters or statuses, requested/not found ids, the ranking's mode, `k`, `truncated` and vector coverage), `record_count`, `categories`, `fields`, position units, `tags` and `attributes` with their value definitions (so ids are interpretable without display names), `classifications` and, for a ranked export, the `embedding` configuration (id, target vector, template, model; never the endpoint or key). A record has `annotation_id`, `revision`, `edit_version`, `tag`, `status`, `text_status`, `text` and contexts (null unless `ready`), `position` (chunk and UTF-16 document offsets), `document` (id, `available`, `library`, `url` as stored, never a built link, and the bibliographic fields with `document_metadata`) and `attributes`: accepted values only (`attribute_id`, `value_ids`; none for proposals and rejected annotations, nor for an attribute not applying to the tag). With `audit` the values kept anyway are listed apart in `retained_attribute_values` (`accepted: false`, `reason` `inapplicable_to_tag`, `annotation_proposal` or `annotation_rejected`); without it they are not exported. `chunk` and `provenance` follow their toggles; a ranked export adds each record's `rank`. `ranking` (scope `filters` with a ranked mode) resolves exactly the top k through `service.resolve_annotation_ids`, the same query as the workspace's ids. The manifest's `query.filters` is the effective query with every default spelled out (`types` omitted means confirmed and proposals). The file name's date is the server's local date; the manifest's times are UTC. `completion` is written last: `complete`, `expected_count`, `written_count`, `status_counts` (the written records per status), `missing_ids` (annotations deleted during the export; they are skipped, not hidden, and `complete` is then false). A failed read aborts the response, so a cancelled or interrupted file has no `completion` and is not valid JSON; the frontend rejects such a file (`jsonCompletion`) and saves nothing. There is no durable job: a durable export would be a new issue (#311 §7). Pending proposals are annotations of status `proposal` (`origin` in provenance), exported as the results hold them: when their status is in the scope (the workspace's status filter, the collection scope's *Proposals*, or selected), never by a separate option (#826 decision). After a JSON export the panel's result names the proposals in the file (`status_counts`).

Columns: `annotation_id`, `tag_id`, `tag_name`, `status` (`confirmed` = `pos`, `proposal` = `auto`, `rejected` = `neg`), `text_status`; `text`, `left_context`, `right_context`, `document_start_char`, `document_end_char` only when `text_status` is `ready` (empty otherwise, never computed at export), the positions half-open UTF-16 code units in the whole document's text (#463); `document_id` always. Then `attribute: <name>` per attribute of the collection: labels of the accepted values in the attribute's value order, several joined by ` | ` (empty: no value; *Unknown* and *Not applicable* are values with their own labels); only confirmed annotations have accepted values; values of an attribute that no longer applies to the annotation's tag (#500) go to `inapplicable_attribute_values` (`<attribute>: <labels>`, joined by ` || `). Optional groups: `chunk_metadata` — `chunk_language` and `chunk_<classification>` of the configured classifications (`TASK_CLASSES` in the search filter configuration) of the anchor chunk, the chunk the annotation starts on, also for an annotation spanning several chunks; `document_metadata` (default on) — `document_available` and the bibliographic fields (`document_language` is the document's language, not the chunk's); `provenance` — origin, creator, reviewer, last editor (id, and name while the person still has access), times, `revision`, `edit_version`, `ai_run_id`, `ai_confidence`, `ai_reason`. `delimiter` `semicolon` suits spreadsheets with a decimal comma (Czech Excel). Text cells starting with `=`, `+`, `-`, `@`, tab or carriage return are prefixed with `'` against formula injection (OWASP), including headers; the stored text is unchanged.

##### Saved live filters (#824, parent #335)

`/api/user_collections/{id}/saved-selections` (`features/saved_selections/`, SQL table `saved_selection` in `adapters/sql/saved_selections.py`) keeps named **live filters** of the annotation workspace: `LiveQuery` holds the annotation query (`AnnotationFilters`, so the same validation as every other annotation query), `sort`/`sort_attribute`/`descending` and the shown attribute columns. A Find similar source is not kept; a similarity text is (`ranking_query`), so opening ranks again. Nothing is resolved or copied when saving: opening evaluates the query again, so the result follows later annotation changes. Fixed selections of annotation identities are #825 (`kind` stays `live` until then).

Access is the collection's (ADR 0007): owner and shared users list, open and create; the creator and the collection owner rename (`PATCH name`), replace the query (`PATCH query`) and delete (403 otherwise); `can_edit` tells the client. Every request checks the collection first, so revoked sharing denies the saved filters at once; another collection's id is 404. Names are unique per collection ignoring case (400), at most 200 per collection. A stored query that no longer validates against the current model is listed with `unreadable` and `query` null instead of failing the list. Deleting the collection deletes its saved filters after its attribute definitions (`step: delete_saved_selections` when that fails). Tags, attributes and documents named by a saved query are not checked on the server: deleted ones simply match nothing, and the workspace warns (`savedFilters.missingReferences`).

In the workspace, `savedFiltersStore` (cleared with the session and for another collection) backs two parts. A bookmark icon grouped with *More filters* (`SavedFiltersMenu.vue`) lists the collection's saved filters: one opens, the open one clicked again closes (back to the default filters and columns), *Save current filters…* saves, and rename and delete are on the items; its tooltip says unsaved filters last for this session only. While a saved filter is open, a header line above the toolbar (`SavedFilterHeader.vue`, slides in) names it, says whether the filters changed since it was saved (orange *Unsaved changes* or *Filters saved*, with *Save* and *Discard*, left of the name so that the name stays above the icon), warns about deleted references, and offers *Save* (creator and owner), *Discard*, *Save as new…* and close. The current, unsaved filters stay in `concordanceStore` as before; nothing is kept in browser storage.

The legacy single-tenant `Span` collection (references `tag`, `text_chunk`) is read only by the operator-run migration (`maintenance/annotation_migration.py`) and kept unchanged for rollback.

The Annotations feature (`features/annotations/service.py`) owns tag and span use cases: access checks (read: collection read; spans: annotation edit; tags: tag-definition edit — owner and shared users), offset validation, span writes with their derived data, and partial outcomes. Routes only parse HTTP; `adapters/weaviate/spans.py` and `tags.py` only read and write. AI suggestions (`suggestions.py`, below) save validated proposals and delete suggestions through the same service.

Coordinates (`features/annotations/offsets.py`, frontend twin `src/features/annotations/spanOffsets.ts`, shared cases in `semant_demo_backend/tests/fixtures/text_offsets.json`): a span is stored on the chunk where it starts; `start`/`end` are half-open UTF-16 code-unit offsets (the browser's `String.length`) from the start of that chunk's text. `end` may exceed the chunk: the span continues into the following chunks of the document while their `order` is consecutive, whether or not they are in the collection. Span creation and offset changes are rejected with 400 when `start` is negative or not inside the anchor chunk, the span is empty, it crosses a gap in chunk order, or it ends after the document's text. Changes that do not touch offsets (approve, reject, retag) do not re-check stored offsets. A start moved into another chunk moves the span there in place (#436): `PATCH /api/tag_spans/{id}` with `chunkId` and both offsets counted from that chunk, which must be a chunk of the collection and of the span's document (bulk updates refuse `chunkId`). The span keeps its id, provenance and AI metadata; the write is a boundary change (new `revision`, re-derived text and vector) and re-derives the old and the new (chunk, tag) pair. The `text_chunk` reference is then replaced in a second, best-effort write, still under the span's lock so that overlapping moves leave it at the chunk the span is on (a merge update would add the new chunk to the old one): its failure is step `update_chunk_reference`, and saving the move again repeats it. The document view sends this one request when a boundary drag moves the start (`useAnnotations.updateSpanPosition`; the selection keeps the chunk the span is stored on as `spanChunkId`).

Tag creation inserts the tag and then links it to its collection; when the link fails the new tag is deleted again and the request fails with 500 (`step: link_collection`; if that deletion fails too, `step: delete_unlinked_tag` and the detail says an unreachable tag may remain). Tag and collection deletion keep 204 on success; when a step fails they answer 500 with `detail`, `step`, `completed` (counts of completed steps) and `uncertain`, keep the completed deletions, and deleting again continues. Tag deletion deletes the spans and the tag, and last removes the tag's id from the `tag_ids` of the collection's attributes (`AttributeRepository.remove_tag` through the `TagReferences` interface, #508); when only that last step fails (`step: remove_from_attributes`) the tag is gone, deleting again finds nothing, and the id stays listed as a deleted tag.

REST surface (all under `/api/tag_spans`): `POST`, `GET` (filter by chunk/collection), `POST /batch`, `PATCH /{id}?collection_id=` (also moves a span to another chunk), `DELETE /{id}?collection_id=`, `POST /bulk_update` (with `collection_id`; at most `SPAN_UPDATE_CONCURRENCY` = 8 span writes of one request run at a time, and the AI panel sends large selections in sequential batches of 100 with progress, keeping unsaved ones selected for retry, #464), `POST /in_document/delete` (delete spans for given tags inside a single document).

Chunks hold no tag references derived from the spans and there is no tag-filtered chunk search ([ADR 0013](adr/0013-no-chunk-tag-references.md), #733): a span write is the only annotation write, with no follow-up chunk write and no `update_chunk_tags` step. Existing stores still have the legacy `automaticTag` / `positiveTag` / `negativeTag` chunk references; they are inert (never read or written, left in place when a tag is deleted) and are not cleaned up.

#### AI Assistance (`features/annotations/suggestions.py`, `suggestion_routes.py`, `span_chat.py`, `span_chat_routes.py`, `adapters/topicer/`, `adapters/llm/`)

External AI integrations that produce or critique spans. All streaming endpoints use NDJSON (`application/x-ndjson`) so the frontend can render partial results incrementally.

**Topicer span proposal.** `adapters/topicer/client.py` (`TopicerClient`, built by bootstrap from `TOPICER_URL` — default `http://topicer:8089` — `TOPICER_CONFIG_NAME`, `TOPICER_TIMEOUT` and `TOPICER_MAX_CHUNKS_PER_TAG`) is an async `httpx` client for the Topicer service. Topicer returns proposed `(tag, start, end, reason, confidence)` per chunk and, since DCGM/topicer#81, the usage of its provider attempts (parsed into `TopicerUsage`; missing or malformed usage is unknown, never zero). semANT sends Topicer only text, so Topicer reads no database and one Topicer serves every instance (#792). Each run is charged to the account's daily AI allowance call by call ([AI_SERVICES](AI_SERVICES.md#daily-allowance)). The workflow (`features/annotations/suggestions.py`) is request-scoped (ADR 0003): a `prepare_*` function checks annotation-edit access and the tag/document/chunk scope and loads tags and chunks before the stream starts (a denied request makes no provider call); iterating the run calls Topicer (at most 10 calls of a run at a time), validates each proposal (its tag must be a requested tag, its chunk a chunk of the document in the collection, its offsets `0 <= start < end <= len(text sent)`, read as code points and stored as UTF-16 units; invalid proposals are rejected, not clamped), saves each valid one as an `auto` span, and yields a `result` event after the write. The route only encodes events as NDJSON. Each stream ends with an `end` event (`outcome` complete / partial / failed, counts of saved, rejected, failed saves, enrichment failures and provider failures, units processed of the total, a `stop_reason` and, in optimized mode, `max_chunks_per_tag` and the `tag_limits` reached); a stream without it was interrupted. Failures do not stop the run and nothing is rolled back. On client disconnect the route closes the run: running Topicer calls are cancelled and awaited, a span write in progress finishes first, saved spans remain. Running again stores duplicate `auto` spans for identical proposals (no comparison with stored spans).

| Route | Topicer call | Behaviour |
|---|---|---|
| `POST /api/ai/suggest_spans/thorough` | `POST /v1/tags/propose/texts` (per chunk) | One call per chunk of the document in the collection with all requested tags; one `result` line per chunk in completion order. Slower but resilient to per-chunk failures. |
| `POST /api/ai/suggest_spans/optimized` | `POST /v1/tags/propose/texts` (per candidate chunk, with one tag) | For each tag (at most 4 searches at a time), semANT ranks the document's chunks in the collection (`features/annotations/candidates.py`, #792: hybrid search, `alpha` 0.5, keyword part = the tag name, vector part = the query embedding of name, definition and examples with the default search vector; Topicer's former distance cut of 1.0 is left out) and sends at most `TOPICER_MAX_CHUNKS_PER_TAG` (default 40, at most 200, backend policy, never a caller's value) of them, each with that tag alone; one `result` line per call in completion order, tags queued one after another. A failed call fails its chunk; a failed candidate search (e.g. the embedder is down) is one `result` line with an empty `chunk_id` for that tag. A tag whose candidates reached the limit is listed in `tag_limits` (`candidates_truncated` when more candidates existed). |
| `POST /api/ai/suggest_spans/selection` | `POST /v1/tags/propose/texts` (once) | The user's selection (UTF-16 offsets over the selected chunks' concatenated text); one `result` line per proposal. Spans are anchored on the chunk where they start; their end counts the document's chunks in between, also those outside the collection. |
| `GET /api/ai/topicer_configs` | `GET /v1/configs` | The Topicer configurations (AI models) Topicer has loaded and the server default (`TOPICER_CONFIG_NAME`), for the model picker in the AI Tagging panel (#189). 503 when Topicer cannot be asked. |
| `POST /api/ai/auto_spans/delete` | — | Cleanup endpoint: deletes the `auto` spans of the given tags in one document of the collection. |

The three suggestion requests take an optional `config_name`. Without it, or with the default, the run uses `TOPICER_CONFIG_NAME`. Any other name must be listed by Topicer's `GET /v1/configs`, which the backend asks after the access checks (with a 10 s timeout, one request shared by concurrent callers, and reusing a list read in the last 60 s): an unknown name is 400, an unreadable list 503, and no proposal call is made. The frontend (`topicerModelStore`) always offers the server default, remembers the choice per browser (`semant.topicerConfig`), uses the default when the remembered name is no longer listed, sends the remembered name while no list has been read yet (the backend checks it; the panel says when the list could not be read), reads the list again when it is older than 5 minutes (on panel mount and before each run, without waiting for it) and at once after a request was refused with 400 "Unknown AI model" (the user is told that the default is now selected). Every configuration that answers `/texts` serves all three modes (#792). A request Topicer refuses before inference (404 unknown configuration, 409 method not supported, 422) is charged nothing; other calls are charged as reported.

Reviewers then approve (`pos`) or reject (`neg`) suggestions through the standard span endpoints.

The AI Tagging panel asks for confirmation (Cancel / Start tagging) before a document run that may evaluate more than 50 chunks: thorough mode over more than 50 chunks of the document in the collection, optimized mode when the selected tags × `TOPICER_MAX_CHUNKS_PER_TAG` exceed 50. Both numbers come from `GET .../documents/{document_id}/stats` (`chunks_in_collection`, `ai_max_chunks_per_tag`), so the frontend has no copy of the limit. It is a confirmation, not a backend cap. After a run the panel shows which tags reached the limit and says that additional candidates were excluded only when the candidate search found more.

The frontend (`src/features/annotations/useAiAssistance.ts`) reads the stream with `postNdjson` (`src/shared/api/ndjson.ts`), shows saved suggestions as they arrive and reports partial, failed and interrupted runs. Each run carries a token; changing document or collection aborts it and its late events no longer change the store, errors or loading state.

**Span discussion chat.** `features/annotations/span_chat.py` checks read access to the request's `collection_id`, that the span is one of its spans and that the span's chunk is still linked to the collection (a span left on a removed document or chunk is 404, ADR 0007) before the stream starts (a denied request reads no context and makes no provider call), then reads the context through the repositories and builds a system prompt around the span — tag definition + examples, host document metadata, the span's text with `<<<SPAN>>>`/`<<<END_SPAN>>>` markers, and a window of surrounding context (`SPAN_CHAT_CONTEXT_CHARS` characters from the same and neighbouring chunks of the document; a cross-chunk span is assembled from the following chunks) — and streams the reply from the `span_chat` model tier (`adapters/llm/gateway.FeatureChat`, built by bootstrap with `SPAN_CHAT_TEMPERATURE`/`SPAN_CHAT_MAX_TOKENS`). The route `POST /api/ai/discuss_span` returns `SpanChatDelta` NDJSON lines ending with `{"done": true}`, or with `{"error": "The assistant reply failed."}` when reading the context or the provider failed after the stream started (only the exception class is logged). Optional context that cannot be read (tag, document, neighbouring chunks) is left out of the prompt. Nothing is stored; the client sends the whole history each turn (the last `SPAN_CHAT_HISTORY_LIMIT` messages are used).

### 3. Frontend (`semant_demo_frontend/`)

Vue 3 + Quasar 2 SPA with TypeScript. Code is grouped by feature under `src/features/`:
each feature owns its pages, components, Pinia stores, composables and repository wrappers
over the generated client. `app/` is the application shell (main layout, right sidebar, session
scope, about and not-found pages), `shared/` holds code without a feature owner (`api/`,
`ui/` buttons and error display, notifications, write outcomes, pagination, color picker,
`searchHistory/`: recent searches kept in the browser for a search input (#558; list,
storage and validation in `history.ts`, the input's dropdown state and keys in
`useSearchHistory`, the list in `SearchHistoryDropdown`; one `localStorage` key per
signed-in user and one for signed-out use, never merged, kept after sign-out, at most 50
entries of which 10 are shown, the query saved as typed and not saved over 1000 characters,
stored entries validated when read and shown as plain text; opened on focus or click the list shows the whole recent history, only typing narrows it (the input may still hold the last query); the module never reads the
criteria: a search input's `HistoryCriteria` validates them and compares them by key; the
stored list names its own format (`version`) and its criteria's (`criteriaVersion`, the
input's), and every write stores the current ones; older criteria are converted or left out
by the input; a list of a newer format is neither read nor written over, and the dropdown asks
the user to reload the page or, when that does not help (e.g. after a rollback), to clear it),
`visualization/VegaChart.vue`: draws a Vega-Lite or Vega specification with vega-embed,
loaded on demand, fitted to its container width and disposed of on unmount; each redraw is
made in a detached element and only the newest is shown, so overlapping redraws cannot
overwrite one another),
and `router/` the routes, the sign-in guard and the kept-alive pages (`keptPages.ts`: Search and Chat stay alive while a document opened from them is shown, with their scroll position and their last URL, `keptLocation`, which the drawer and the document view's back link use, so they return to the same search, #605).

| Feature | Contents |
|---|---|
| `search` | the Search page (Explore's Results and Visualizations views), result cards and their classifications, the configured filters as editors of the shared criteria (`searchFilters.ts`), the AI Chat panel's scope (`searchChatScope`) and what recent-search history keeps of a search (`searchHistoryCriteria.ts`); behaviour: [EXPLORATION.md](EXPLORATION.md#views-and-interaction) |
| `explore` | Explore state: criteria and their URL form (`criteria.ts`), the applied location (`useExploreLocation`), the collection hand-off (`exploreHandoff`), passage and document retrieval (`usePassageSearch`, `useDocumentSearch`), the Visualizations view (`ExploreVisualizations`, `useExploreCharts`, `useResultCharts`); contract: [EXPLORATION.md](EXPLORATION.md) |
| `rag` | RAG chat page, the conversation's sources panel and its source registry/selection (`useChatSources`) |
| `user_collections` | collection list, collection workspace and its tabs, collection/share dialogs, `userCollectionsStore`, `useCollectionStats` (Vue Query), the Overview tab's document charts of the whole collection (#795, `useCollectionDocumentCharts`: the unfiltered distributions with `user_collection_id`, loaded as the statistics are, keyed under them so a deleted collection forgets both, shown only for an answer whose scope is this collection, an answer of another scope reported as an error to retry; a click opens Explore with the collection and that filter), the header's "Explore this collection" (both through `exploreHandoff`), the Overview tab's passage charts (#807, `CollectionPassageCharts`, `useCollectionPassageCharts`, `passageCharts.ts`: the included passages' total and detected language, read once per visit, and one classification picked in a selector of the classifications the search filters configure (`useSearchFilters`, `subject_domain` first), read when picked, so another classification asks for that one alone; both keyed under the statistics; bars of passages, not clickable, configured values no passage holds counted in "k of n values occur" instead of shown, values outside the vocabulary marked "(not configured)", every label distinct (bars are drawn per label), "Without a value" last; the classification's filter is the last one configured for it, as on the backend; a failed classification leaves the language chart; only answers of this collection are shown), `permissions.ts`, collection export (`useCollectionExport`, #656) |
| `documents` | collection documents table, library browser, the text upload dialog (`upload/`, #785), the document rights label (`documentRights.ts`, `DocumentRightsBadge`: Restricted / Access unknown, #279; on collection rows and result cards), `documentsStore`, `chunksStore`, a result's document context (`useChunkContext`), the document view (`viewer/`), document metadata panel, links to the original digitized document (`originalSource.ts`, `OriginalSourceLink`; used by search results, their context, RAG sources and the document view), the scan viewer (`scan/`, #543: `DocumentImagePane` with `ScanPageView` and `PageThumbnailStrip`; line geometry `pageLayout.ts`, transform and smart focus `viewport.ts`, manifest/layout reads and the bounded layout cache `pageAssets.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#scan-viewer-543)), the text/scan correspondence (`correspondence/`, #544: the chunk-to-line walk `layoutMap.ts`, pane synchronization `useTextScanSync`, bounded public text reads `useDocumentText` and `pageChunks.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#textscan-correspondence-544)), the document workspace (`workspace/`, #545: the split layout `DocumentWorkspace`, its views `workspaceMode.ts`/`useWorkspaceMode`/`WorkspaceModeToggle`, the public document view `PublicDocumentPage`, links to it and back `documentLink.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#document-workspace-545)) |
| `annotations` | tags table and dialog, span discussion, annotation/AI-suggestion/tag-navigation composables, `tagsStore`, `tagSpansStore`, span offsets; in the document view: the annotated chunk text, span gutter, selection popover, tags panel and AI Tagging panel; the collection's annotation workspace (`concordance/`, #329: KWIC table, filters, `concordanceStore`; #459: selection bar, review actions, `annotationReviewStore`; #461: sidebar boundary editor, undo) and its selection (`annotationSelectionStore`) |
| `auth` | login/register/account dialogs, `userStore`, user search |
| `attributes` | collection attribute definitions and their assignment (#331, #506): `attributesStore` (per collection, cleared on sign-out; an answer never replaces a newer `revision`, and a list read before a write answered keeps what the write brought; `setSpecialValue` retires or restores Unknown / Not applicable), `attributeSearch` (matches first, retired matches hidden by the toggle are counted), the definition list, the attribute dialog with its values section and the value dialog, `TagsAttributesTable` (the Tags part with each tag's attributes) and `TagApplicableAttributes` (the attributes section of Create/Edit Tag); in the annotation workspace `attributeAssignStore`, `assignment.ts` (what a pick means, report text), `AttributeValueChips`, `AttributeValuePicker` and `AssignAttributeDialog` |
| `quota` | the daily AI allowance: `quotaStore`, `useQuotaScope`, header indicator and near-limit/used-up banner ([AI_SERVICES](AI_SERVICES.md#daily-allowance)) |
| `tts` | read aloud (#350): `ttsStore` (the one player: `start()` is the one entry, with an estimate to `confirm()` before a long hosted reading, and `readDocument()` for the readers' *from here* / *whole document*; a document range or a translation's text read segment by segment, hosted audio from `POST /api/tts/segment` with the next one asked for only near the current one's end, or the browser's voice with text from `POST /api/tts/text`; pause, resume, stop, which settles the wait for the part playing; settings applied from the next segment, speed at once; never another model than the chosen one; a short finished reading kept in memory for *Read again*; `spokenRange` for the reader to mark and outline; `leave()` forgets the reading when its document, collection or account is left), `ttsPreferences` (model, voice per model and language, source text language, speed; in this browser per principal), `TtsPlayer`, `TtsSettings` |
| `languageTools` | the right-sidebar *Language tools* (#350): `LanguageToolsPanel` (Translate and Read aloud views over the `translation` and `tts` features, which stay independent) and `languageToolsStore` (the view shown; the reader's "read from here / the whole document" requests) |
| `translation` | text translation (#349): `translationStore` (the reading session's translations, newest first, in this tab only; each entry keeps its source, the text sent and the document range it came from, so its answer stays with it whatever the selection does; forgotten when the account changes; target language from this browser's last choice, then `navigator.languages`, then Czech; `translate(source)` is the entry point of the reader and the public document view, later of Explore results #787) and the right-sidebar `TranslationPanel`, whose *Show source* is an exact-range `citeInReader` (`documents/readerCitation.ts`: the reusable way to show exact text in the reader or the public view, for later features such as read aloud #350 too); see [RIGHT_SIDEBAR.md](RIGHT_SIDEBAR.md) |
| `feedback` | feedback page and its schema |
| `analytics` | the corpus overview page and its filter form, the publication timeline and library heatmap, its request (`useCorpusOverview`), and the chart components of one distributions answer shared with Explore Visualizations and the collection Overview tab (`DocumentDistributions`, `ScopedDocumentCharts`) and the chart-click filter (`withChartFilter`, `corpusOverview.ts`); counting rules: [EXPLORATION.md](EXPLORATION.md#visualizations-and-counts) |

The document view (`features/documents/viewer/`) is `DocumentViewLayout` (header; the tags,
AI Tagging and document tools as panels of the app's right sidebar; loads the document,
collection and tags; a collection the user cannot read is reported with a link to the public
document view) around the reader page `DocumentReaderPage`, whose text is the left side of the
document workspace (#545) with the page scan beside it (`useReaderScanSync`). The reader composes the displayed chunks
(`useChunkWindow`: collection chunks, previews and hidden gap chunks), chunk membership
(`useChunkMembership`), gutter measurement (`useReaderGutters`), the offset helpers
(`readerOffsets.ts`, on top of `annotations/spanOffsets.ts`), and the annotation components
`ChunkAnnotator`, `AnnotationGutter` and `AnnotationPopover`. The text itself is
`DocumentTextPane` (#539): the given chunks in paragraphs with their stored text and
whitespace unchanged, slots at gaps and before each chunk, an optional highlighted active
passage (marked when its place is approximate), page marks from the scan (`pageMarks`: page
starts and the part on the page shown, #544), `scrollToChunk`/`scrollToRange`, the smart
`revealRange` (scrolls only when the target is not visible enough, `textReveal.ts`), and
`select`/`textClick` events in canonical
`(chunkId, UTF-16 offset)` positions. It uses no store and makes no request; without its
`annotation` prop it is read-only (native selection and copying, no spans or handles), so a
document view outside a collection can reuse it. The reader passes the annotation display,
turns its selections into annotation selections and owns everything collection-specific.
The panels and the reader share
the annotation, tag navigation and AI suggestion state through their composables.
Components use stores directly (`storeToRefs` for state); composables exist where they add
behavior (AI runs, span discussion, annotation editing, chunk loading, dialogs).

| Route | Page | Description |
|---|---|---|
| `/search` | `search/SearchPage` | Explore: search with filters, Documents and Passages results, Visualizations, summaries, a result in its document context and recent searches; the applied search is in the URL ([EXPLORATION.md](EXPLORATION.md#views-and-interaction)) |
| `/rag` | `rag/RagPage` | Multi-turn RAG chat with source citations (`[S1]`...); the conversation's sources and one of them in its document in the right sidebar |
| `/corpus` | `analytics/CorpusOverviewPage` | Corpus overview: public documents by publication year, library and language, filtered by year, title, library and language (no sign-in) |
| `/collections` | `user_collections/UserCollectionsPage` | List user collections: tiles (size slider, 5 snapped sizes) or table (sortable, resizable columns via `shared/useResizableColumns`); My / Shared with me / All by `isSharedWithMe`; view, filter, tile size and column widths remembered in the browser (#479) |
| `/collections/:cid/overview` | `user_collections/CollectionOverviewPage` | Collection summary & stats: details incl. the users it is shared with; documents, chunks, tags, confirmed annotations and unresolved AI suggestions (`…/annotations/counts`) |
| `/collections/:cid/documents` | `user_collections/CollectionDocumentsPage` | Documents inside a collection |
| `/collections/:cid/annotations` | `annotations/concordance/CollectionAnnotationsPage` | The collection's annotations as one aligned line each (KWIC, #329): server-paged, filtered and sorted; checkboxes separate from opening an annotation in its document (right sidebar); an explicit selection (rows, page, or all matches resolved to ids) with a count of selected annotations the filters hide, and single (sidebar) or batch confirm/reject/retag/delete with per-item results and retry (#459); boundary editing in the sidebar and undo of the last change (#461); attribute values in an optional column and the sidebar, assigned there and to the selection, and attribute filters (#331); text search in the annotation, its context or both with the matched words marked, the shared document filters (years, title, library and language, with sources and attributes, in the inline *More filters* panel; the toolbar's primary row keeps text search, tags and the segmented status control; a phone closes the whole form behind a *Filters* summary; the active-filter chips keep to two rows with *+N more*), and every active filter as a removable chip with *Reset filters* (`ConcordanceFilterChips`, #663); a *Similar meaning* text (hybrid ranking of the words-filtered set) or *Find similar* from an annotation as a ranked top k with ranks, vector coverage and a reference chip (#664); each row one continuous run of text under the three logical headers *Left context*, *Annotation* and *Right context*: a flex row per text cell with the annotation centered between two context boxes of equal width, the contexts running right up to it and cut at their outer ends; an annotation longer than 60 % of the width stays on one line, cut in the middle (its start and its end shown, `textMatches.splitParts`), and column headers that sort (annotation text, source, year; ascending, then descending, with `aria-sort`; context and attribute headers are not sortable until #666) and bring up exactly their column's filter in the toolbar (`KwicHeaderControls`, #665); each row's menu (right click, the context menu key or Shift+F10, or its menu button on hover and focus; on a phone a long press, which opens it as wide as its content (never wider than the list) at the row's right edge, under or above it, not at the finger, so it never scrolls sideways, and whose release neither opens the row nor chooses an item; Firefox also shows its own context menu on Shift+F10, which a page cannot prevent; the row whose menu is open is marked) offers filters from its displayed values: *Only this* and *Clear* for its source, year (a one-year range), tag and shown attribute values (a value replaces that attribute's other accepted values; a row without one offers *not assigned*), also *Exclude this* for its status (the statuses are an included set, so no `exclude_*` query fields), and, opened on words selected in the row's text, a filter by those words in the field they were selected in, with #663's matching rules (added to a text filter of the same field, otherwise replacing it); they change the query like the toolbar, show as its chips and are separate from opening, checking and selecting text: a click that ends a text selection opens no row (`cellFilters`, #665); on narrow lists Source and Year give way first, while the annotation, tag, status and shown attribute values stay; copying from a row gives the source text, also of a cut annotation (`ConcordanceTable.onCopy`), and assistive technology reads a cut annotation as one text; where the sidebar covers the list (narrow screens), Escape closes it and returns the keyboard to the open row; filters, page, selection, open annotation and scroll position kept while a document is visited (`concordanceStore`, per collection, cleared on sign-out). The sidebar's document title links to the document view with `?from=annotations&annotation=&chunk=&order=`: the reader loads up to that chunk (resolving `order` from the chunk when the link has none) and marks the annotation even when its tag is hidden or it is a proposal outside AI Tagging, and its back link returns to the workspace; on return the open annotation is updated from the refreshed page, or reported as gone when it left that page |
| `/collections/:cid/tags` | `user_collections/CollectionTagsAttributesPage` | Tags scoped to the collection, with the attributes that apply to each (read-only); the Tags part of the Tags & attributes tab |
| `/collections/:cid/attributes` | `user_collections/CollectionTagsAttributesPage` | The Attributes part of the Tags & attributes tab, attribute definitions (#331, #506): create, rename, describe, retire and restore attributes and their values, allow Unknown / Not applicable and choose All tags or selected tags (possibly none: No tags); search over names and values; a narrowing of the tags that makes held values stop applying shows their number of annotations at the tags field and is saved only on *Confirm and save* (#568) |
| `/collections/:cid/members` | `user_collections/CollectionMembersPage` | Collection sharing / role management |
| `/collections/:cid/documents/:did/v1` | `documents/viewer/DocumentReaderPage` | Document view (text, annotations, AI suggestions, span chat; the scan beside the text, #545; `?page=`, `?chunk=&order=`, `?view=`) |
| `/collections/:cid/documents/:did/v2` | — | Redirects to the document view (the retired V2 variant) |
| `/feedback` | `feedback/FeedbackPage` | In-app feedback form |
| `/about` | `app/AboutPage` | Project information |
| `/documents/:did` | `documents/workspace/PublicDocumentPage` | Public document view (#545, no sign-in for a public document): the text and its scans side by side with their correspondence, read-only, no annotation data, metadata in the right sidebar; `?page=`, `?chunk=&start=&end=`, `?view=split\|text\|scan`, `?from=search\|chat` (back link), `?collection=` (#279: the collection a restricted or unknown document is read through, kept by links from collection-scoped results) |
| `/preview/scan/:did` | `documents/scan/ScanPreviewPage` | The scan viewer on its own, the harness of its browser tests, only in builds with `SEMANT_PREVIEW_ROUTES=1` (dev server, browser tests; `router/previewRoutes.ts`) |

All network calls go through `src/shared/api`: one backend origin (`BACKEND_URL`), one bearer-token source, credentials (cookies) on every request, the OpenAPI-generated TypeScript client (`src/generated/`, via `useApi()`, used directly or through a feature's repository wrapper) and `postNdjson()` for the NDJSON streams (span suggestions, span discussion), which sends the same token and turns a refused request into an `ApiError` with the backend's `detail`. There is no other HTTP client. Some reads are cached with TanStack Vue Query (#630; a trial, so far the Search page's search vectors, #631, and collection statistics, #632): one client (`shared/query.ts`, registered by `boot/query.ts`) with no retries, no refetch on focus or reconnect, no polling, and requests sent also while the browser reports being offline (a paused request would never settle); the query function still calls `useApi()`, and keys and composables stay in the feature (`features/search/useSearchVectors.ts`: one answer per tab until a reload; the kept-alive Search page asks once, as before; `useSearchFilters.ts` likewise for the configured search filters, which the collection passage charts read (#807). `features/user_collections/useCollectionStats.ts`: keyed by user and collection, asked once the collection has loaded and again on every visit to the Overview tab, its only page, so writes made elsewhere, also by other members, show without invalidation; a deleted collection's entry is removed). On every change of user, signing in from no user included, `forgetUserQueries` (`shared/query.ts`, called from `app/session.ts`) treats every query not marked `meta: SHARED_QUERY` (configuration that is the same for everyone) as user-scoped. It drops those nobody shows, with answers still under way, and resets those still shown: they lose the old answer at once and are asked again under the new session. Finished mutations are dropped too. A query whose answer depends on the user builds its key reactively from `userScopedKey(userId, …)`, so a page kept open through an account switch asks under the new key. State that belongs to a context (collection, document, search, conversation) drops answers that arrive after the context changed (`createContextGuard`/`createScope`); signing out, an expired session or another account clears user-scoped stores (`app/session.ts`) and page state that belongs to the user (account dialog, chat conversation, search results of their collections), and a 401 answer to a request sent with the current token signs the user out locally (expired or revoked session). Availability is not authentication: only a 401 (or an explicit sign-out) ends a session; network errors and 5xx answers never change a verified session's identity, navigation, route, token or user data, the failed operation reports its error. A stored session whose account cannot be read on page load (server unreachable or failing) *awaits verification* (`userStore.awaitingVerification`/`restoreFailed`): neither signed-in nor signed-out navigation, no user data, a layout banner with Retry and Sign out (which ends it locally without a server request), and retries when the tab regains focus or the browser is back online (no polling). A protected link opened meanwhile waits on `/session-pending?redirect=…` and opens once the session is verified; it goes to search if the session ends there or another account's token arrives. A sign-in whose account cannot be read afterwards is dropped and reported as a server problem, not as wrong credentials. Open tabs follow each other through the `auth_token` storage event: a sign-out or another account's token ends the session in every tab, a new token of the same user (signed in again; renewal, #319) keeps it. Ending a session (logout, 401) removes the stored token only while it is still that session's; a restore that fails for another reason ends nothing, the session awaits verification, so a newer token stored by another tab meanwhile survives and is adopted. Only the session is cleared, never other localStorage preferences. Signing out ends the local session at once (token, user and user-scoped state), before and whatever the server answers; the server logout is then sent best effort with the old token named explicitly, so a hanging request never keeps the old session on screen and a late answer cannot touch a newer session. When that request fails the user is told the server did not confirm it (the JWT logout revokes nothing anyway; revocation is #319). The `/collections` routes need a signed-in user (`meta.requiresAuth`, `router/authGuard.ts`): a direct link waits for a stored session to be restored, otherwise goes to search, and signing out on such a route leaves it. The navigation drawer follows the session (Collections, Settings — the account dialog — and Sign out when signed in; Log in and Register otherwise). Back links (`shared/ui/BackLink`, a small text link above the page title, #479: collection workspace → collection list, document view → collection documents or annotations) go to a fixed parent route rather than browser history and never change drawer state; drawer collapse uses the separate neutral `MiniStateButton`. These are UI conveniences; the backend authorizes every request. The app-level right sidebar (`app/sidebar/`) hosts page tools such as the search summary, the document context of a search result and the sources of a chat answer; see [RIGHT_SIDEBAR.md](RIGHT_SIDEBAR.md). Owner-only collection controls are hidden for shared users (`features/user_collections/permissions.ts`, mirroring the backend rules).

### 4. Weaviate + Utilities (repository root `weaviate_utils/`)

Weaviate runs via Docker Compose with persistent storage. Standalone maintenance scripts (not
part of the backend package; several delete or rewrite data — check the endpoint first, see
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)):

| Script | Purpose |
|---|---|
| `inspect_chunks.py` | Dump chunks (pretty or JSON) |
| `inspect_documents.py` | Dump documents (pretty or JSON) |
| `inspect_all.py` | Inspect all collections |

Document metadata from the Kramerius PostgreSQL mirror is synchronized by the backend
command `python -m semant_demo.maintenance.metadata_sync` (read-only report, then explicit
apply, or a checkpointed single-pass `--sync`; source library only — see
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md) and [DATABASE.md](DATABASE.md)). Documents without
chunks are audited, and on explicit request deleted, by
`python -m semant_demo.maintenance.document_cleanup` (#281). The document year that the
search filters on is copied to the chunks, and checked, by
`python -m semant_demo.maintenance.chunk_year` (#153). Chunk titles are generated, on
explicit request and with an explicitly given model catalog, by
`python -m semant_demo.maintenance.chunk_titles` (#575), the only maintenance command that
calls a language model (through the LLM gateway, without a user budget). The documents' chunk-value summaries
used by document-level chunk filters are declared by
`python -m semant_demo.maintenance.chunk_summary_schema` and recomputed for the whole
database, or for listed documents (`--document-ids`, #909), by
`python -m semant_demo.maintenance.chunk_summaries` (#529). The chunks'
classification status (`classification_provenance`, `UNPROCESSED` on imported chunks) is
declared by `python -m semant_demo.maintenance.classification_provenance_schema` (#590);
the offline classifier `data_tools/meta_data_enrichment` classifies only `UNPROCESSED` chunks
and sets the status, reading the schema only.

## Historical material

The old SQL-tracked background tagging tasks (`tagging/`, `Task` model, `/api/tag/task*`
polling) are retired; AI suggestions are request-scoped
([ADR 0003](adr/0003-request-scoped-ai.md)). The [span storage benchmark](archive/TagSpans_benchmark.md)
is a historical measurement, not a description of current behavior; the chunk tag reference
benchmark (`weaviate_benchmarks/`) was removed with the references (#733, ADR 0013).
