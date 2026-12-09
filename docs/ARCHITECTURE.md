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
  [AI suggestions](COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion),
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
| Collections, sharing and text upload | `features/user_collections/` (with `text_upload`) | `features/user_collections/`, `features/documents/upload/` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#collections), [ADR 0007](adr/0007-access-and-collaboration.md), [TEXT_UPLOAD](TEXT_UPLOAD.md) | `test_user_collection_service.py`, `test_text_upload.py`, `integration/test_user_collections_store.py`; e2e `collections`, `textUpload` |
| Tags, annotations and the annotation workspace | `features/annotations/`, `adapters/weaviate/spans.py`, `adapters/weaviate/tags.py` | `features/annotations/` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md), [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md), [ADR 0013](adr/0013-no-chunk-tag-references.md) | `test_annotation_service.py`, `test_annotation_concordance.py`, `integration/test_annotations.py`; e2e `annotationWorkspace` |
| Attributes and saved selections | `features/attributes/`, `features/saved_selections/` | `features/attributes/` | [ADR 0011](adr/0011-collection-attributes.md), [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#collection-attributes) | `test_attributes.py`, `test_saved_selections.py`, `integration/test_annotation_attributes.py`; e2e `attributes` |
| AI suggestions and span chat | `features/annotations/suggestions.py`, `features/annotations/span_chat.py`, `adapters/topicer/` | `features/annotations/` (AI Tagging, span discussion) | [ADR 0003](adr/0003-request-scoped-ai.md), [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion) | `test_suggestions.py`, `test_span_chat.py`, `test_ai_runs.py`; e2e `aiSuggestions` |
| Collection and annotation export | `features/exports/`, `features/annotations/export.py` | `features/user_collections/useCollectionExport.ts` | [EXPORT_FORMAT](EXPORT_FORMAT.md) | `test_collection_export.py`, `test_annotation_export.py`, `integration/test_collection_export.py` |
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
- **Annotation vector** — `ANNOTATION_VECTOR_CONFIG` (default `configs/annotation_vector_qwen.yaml`, empty: none): the contextual vector of span annotations ([below](COLLECTIONS_AND_ANNOTATIONS.md#derived-data-and-revisions))
- **Annotation tenants** — `ANNOTATION_TENANT_TOUCH_SECONDS` (60), `ANNOTATION_TENANT_IDLE_SECONDS` (3600) and `ANNOTATION_TENANT_DEACTIVATION_ENABLED` (false) for the recorded tenant use and the idle deactivation ([below](COLLECTIONS_AND_ANNOTATIONS.md#storage-one-tenant-per-collection))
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

#### Collections and annotations (`features/user_collections/`, `features/annotations/`, `features/attributes/`, `features/saved_selections/`, `features/exports/`)

Collection services check rights themselves (owner, shared user; outsiders get 404). Annotations
are spans of canonical text in UTF-16 offsets on their anchor chunk, stored in one Weaviate
tenant per collection, so a span id is never a credential. Each span carries derived text,
positions, sort keys and a contextual vector valid only for the revision they were computed
for, and writes are checked against edit versions. The annotation workspace evaluates one shared
annotation query for its list, ranking, statistics, selection, saved filters and exports, and
refuses rather than truncates what it cannot read completely. Contract:
[COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md); both export formats and how
they are produced: [EXPORT_FORMAT.md](EXPORT_FORMAT.md).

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
| `user_collections` | collection list and workspace tabs, collection and share dialogs, `userCollectionsStore`, `useCollectionStats`, the Overview tab's document and passage charts (opening Explore through `exploreHandoff`), `permissions.ts` (mirrors the backend's owner-only rules), collection export (`useCollectionExport`) |
| `documents` | collection documents table, library browser, the text upload dialog (`upload/`, #785), the document rights label (`documentRights.ts`, `DocumentRightsBadge`: Restricted / Access unknown, #279; on collection rows and result cards), `documentsStore`, `chunksStore`, a result's document context (`useChunkContext`), the document view (`viewer/`), document metadata panel, links to the original digitized document (`originalSource.ts`, `OriginalSourceLink`; used by search results, their context, RAG sources and the document view), the scan viewer (`scan/`, #543: `DocumentImagePane` with `ScanPageView` and `PageThumbnailStrip`; line geometry `pageLayout.ts`, transform and smart focus `viewport.ts`, manifest/layout reads and the bounded layout cache `pageAssets.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#scan-viewer-543)), the text/scan correspondence (`correspondence/`, #544: the chunk-to-line walk `layoutMap.ts`, pane synchronization `useTextScanSync`, bounded public text reads `useDocumentText` and `pageChunks.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#textscan-correspondence-544)), the document workspace (`workspace/`, #545: the split layout `DocumentWorkspace`, its views `workspaceMode.ts`/`useWorkspaceMode`/`WorkspaceModeToggle`, the public document view `PublicDocumentPage`, links to it and back `documentLink.ts`; [PAGE_LAYOUT.md](PAGE_LAYOUT.md#document-workspace-545)) |
| `annotations` | the document view's annotation layer (annotated text, gutter, selection popover, tags and AI Tagging panels, span discussion; `tagsStore`, `tagSpansStore`, `spanOffsets.ts`) and the collection's annotation workspace (`concordance/`: list, filters, ranking, statistics, selection, review, boundary editing, saved filters, export); contract: [COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md) |
| `auth` | login/register/account dialogs, `userStore`, user search |
| `attributes` | attribute definitions and their assignment (#331): `attributesStore`, the definition dialogs, the Tags & attributes tab parts, and in the workspace `attributeAssignStore`, the value picker and the assignment dialog; contract: [COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md#collection-attributes) |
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
| `/collections` | `user_collections/UserCollectionsPage` | The user's collections as tiles or a table, mine / shared with me / all; view settings remembered in the browser (#479) |
| `/collections/:cid/overview` | `user_collections/CollectionOverviewPage` | Collection summary & stats: details incl. the users it is shared with; documents, chunks, tags, confirmed annotations and unresolved AI suggestions (`…/annotations/counts`) |
| `/collections/:cid/documents` | `user_collections/CollectionDocumentsPage` | Documents inside a collection |
| `/collections/:cid/annotations` | `annotations/concordance/CollectionAnnotationsPage` | The annotation workspace: the collection's annotations as aligned lines (KWIC), filtered, sorted or ranked, with statistics, selection, review, boundary editing, attributes, saved filters and export; the open annotation in the right sidebar; links into the document view keep `?from=annotations&annotation=&chunk=&order=` and return to the same state |
| `/collections/:cid/tags` | `user_collections/CollectionTagsAttributesPage` | Tags scoped to the collection, with the attributes that apply to each (read-only); the Tags part of the Tags & attributes tab |
| `/collections/:cid/attributes` | `user_collections/CollectionTagsAttributesPage` | The Attributes part of the Tags & attributes tab: attribute definitions and their values (#331, #506) |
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
