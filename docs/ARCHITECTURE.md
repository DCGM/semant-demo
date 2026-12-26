# Architecture

This document describes the implemented system: its components, who owns which data, how a
request flows through it, the [design principles](#design-principles) it keeps and a
[feature map](#feature-map) from each feature to its code, tests and contract. For a task,
read the overview and principles, then the feature map row of the feature you are changing
and the contract it links; do not read every section. The implementation-independent
research concepts are in [CONCEPTS.md](CONCEPTS.md) and the project goals in
[VISION.md](VISION.md). Adopted decisions and their reasons are in the [ADRs](adr/README.md),
open work is on GitHub issues, and known limitations are stated in the guide of the feature
they affect. Historical design and delivery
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
| Weaviate | corpus documents and chunks with their vectors, user collections, tags and annotations (one tenant per collection) with their attribute assignments and versions | users, allowances, attribute definitions and their change history, run history |
| SQL database | accounts and application records listed below | corpus text or vectors |
| Embedder, Topicer, LLM and speech providers | query/document embeddings, span proposals, chat and generation, speech | access checks, storage (the backend sends them only text the caller may read) |

### Persistent data ownership

| Data | Store | Written by | Contract |
|---|---|---|---|
| Corpus documents and chunks: metadata, canonical text, chunk order, vectors, classifications, document chunk-value summaries, `public` flags | Weaviate `Documents`, `Chunks` | offline ingestion and maintenance commands; private text uploads (owner, into one collection) | [DATABASE](DATABASE.md#weaviate-schema), [INGESTION_RUNBOOK](INGESTION_RUNBOOK.md), [DATA_MAINTENANCE](DATA_MAINTENANCE.md), [TEXT_UPLOAD](TEXT_UPLOAD.md) |
| User collections, their documents and included passages, sharing | Weaviate `UserCollection` and references from `Documents`/`Chunks` | collection service (owner rights, [ADR 0007](adr/0007-access-and-collaboration.md)) | [DATABASE](DATABASE.md#collection-usercollection) |
| Tags and annotations (spans with provenance, derived text and vector, accepted attribute values and `attributeVersion`) | Weaviate `Tag`; `Annotation`, one tenant per collection | annotation and suggestion services | [DATABASE](DATABASE.md#collection-annotation-multi-tenant-327), [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md), [ADR 0013](adr/0013-no-chunk-tag-references.md) |
| Accounts, RAG answer feedback, the daily AI allowance ledger, AI suggestion run history, annotation tenant activity, collection attribute and value definitions and their change records, saved selections, speech telemetry | SQL (`SQL_DB_URL`, SQLite `tasks.db` by default); tables created at startup, never altered by it | the owning feature's `adapters/sql/` module | [DATABASE](DATABASE.md#sqlite-schema) |
| Page scans, layout files, thumbnails, manifests | files under `PAGE_ASSETS_DIR`, read-only to the application | offline `page_layout`/`page_import` commands | [PAGE_LAYOUT](PAGE_LAYOUT.md#page-asset-store-and-reads-541) |
| Session token, chat conversations, recent searches, reader and speech preferences | browser storage, per user | frontend only; the server stores no conversation | [Frontend](#frontend-semant_demo_frontend), [CHAT](CHAT.md#conversations) |

Fixture and test stores are separate: automated tests create disposable Weaviate and SQL
stores, and the seeded local application has its own development store with fake AI
providers ([DEVELOPMENT.md](DEVELOPMENT.md#1-quick-start-the-seeded-local-application)).

### Repository layout

| Directory | Contents |
|---|---|
| `semant_demo_backend/` | the FastAPI application (`semant_demo/`, [module map](#module-map)), its maintenance commands (`semant_demo/maintenance/`, [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)) and tests (`tests/`, `tests/integration/`) |
| `semant_demo_frontend/` | the Vue/Quasar SPA ([Frontend](#frontend-semant_demo_frontend)); `src/generated/` is the generated API client |
| `data_tools/` | offline corpus tools run by maintainers: `embedder/` (chunk vectors) and `meta_data_enrichment/` (chunk classification) |
| `deploy/` | Docker Compose stacks, Dockerfiles and environment templates ([deploy/README.md](../deploy/README.md)) |
| `embedding_service/` | the former Gemma embedding service, not deployed ([below](#stores-services-and-maintenance)) |
| `weaviate_utils/` | older standalone Weaviate scripts, some destructive ([below](#stores-services-and-maintenance)) |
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

Details: [Authentication](#authentication), [Application resources](#application-resources-and-lifecycle).

### Retrieval

Search, document browsing and Analytics share one definition of what is filtered,
`SearchCriteria` ([EXPLORATION.md](EXPLORATION.md#shared-criteria-and-matching)).
A search with a text query ranks once, within a configured limit, and later pages read the
ranked ids; that ranking is the population its charts count. Without a text query, documents
are browsed and counted as the whole matching population
([EXPLORATION.md](EXPLORATION.md#visualizations-and-counts)). Queries are embedded
with a configured search vector; hybrid passage and document search and the MCP search tools
weight it by `SEARCH_HYBRID_ALPHA` unless a request gives its own alpha
([EXPLORATION.md](EXPLORATION.md#rank-once-then-read-by-id)). Chats and RAG retrieve only through the scoped retrievers of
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
  clears user-scoped state ([Frontend](#frontend-semant_demo_frontend)).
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
  ([#227](https://github.com/DCGM/semant-demo/issues/227)).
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
| Accounts and access | `users/`, `features/user_collections/access.py` | `features/auth/`, `app/session.ts`, `router/authGuard.ts` | [ADR 0007](adr/0007-access-and-collaboration.md), [Authentication](#authentication) | `test_auth/`, `test_user_collection_access.py`, `integration/test_access.py`; e2e `permissions`, `sessionRestore` |
| Search and Explore | `features/search/`, `features/documents/criteria.py`, `adapters/weaviate/search.py`, `adapters/weaviate/criteria.py` | `features/search/`, `features/explore/` | [EXPLORATION](EXPLORATION.md), [SEARCH_FILTERS](SEARCH_FILTERS.md) | `test_search_service.py`, `test_search_criteria.py`, `integration/test_search.py`, `integration/test_document_search.py`; e2e `searchExplore` |
| Corpus and result counts | `features/analytics/`, `adapters/weaviate/analytics.py` | `features/analytics/`, Explore Visualizations | [EXPLORATION](EXPLORATION.md#visualizations-and-counts) | `test_corpus_analytics.py`, `integration/test_corpus_analytics.py`, `integration/test_ranked_result_analytics.py`; e2e `corpusOverview`, `searchVisualizations` |
| AI chats, RAG and summaries | `features/chat/`, `features/rag/`, `features/summarization/` | `features/chat/`, `features/rag/` | [CHAT](CHAT.md), [ADR 0012](adr/0012-contextual-chat.md) | `test_chat/`, `test_rag_routes.py`, `test_summarization/`; e2e `documentChat`, `searchChat`, `collectionChat` |
| LLM gateway, daily allowances and AI providers | `adapters/llm/`, `features/quota/`, `adapters/topicer/`, `adapters/tts/` | `features/quota/` | [AI_SERVICES](AI_SERVICES.md), [OBSERVABILITY](OBSERVABILITY.md#llm-calls) | `test_llm/`, `test_quota/`; e2e `quota` |
| Collections, sharing and text upload | `features/user_collections/` (with `text_upload`) | `features/user_collections/`, `features/documents/upload/` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#collections), [ADR 0007](adr/0007-access-and-collaboration.md), [TEXT_UPLOAD](TEXT_UPLOAD.md) | `test_user_collection_service.py`, `test_text_upload.py`, `integration/test_user_collections_store.py`; e2e `collections`, `textUpload` |
| Tags, annotations and the annotation workspace | `features/annotations/`, `adapters/weaviate/spans.py`, `adapters/weaviate/tags.py` | `features/annotations/` | [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md), [ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md), [ADR 0013](adr/0013-no-chunk-tag-references.md) | `test_annotation_service.py`, `test_annotation_concordance.py`, `integration/test_annotations.py`; e2e `annotationWorkspace` |
| Attributes and saved selections | `features/attributes/`, `features/saved_selections/` | `features/attributes/` | [ADR 0011](adr/0011-collection-attributes.md), [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#collection-attributes) | `test_attributes.py`, `test_saved_selections.py`, `integration/test_annotation_attributes.py`; e2e `attributes` |
| AI suggestions and span chat | `features/annotations/suggestions.py`, `features/annotations/span_chat.py`, `features/annotations/set_chat.py`, `adapters/topicer/` | `features/annotations/` (AI Tagging, span and annotation-set discussion, #978) | [ADR 0003](adr/0003-request-scoped-ai.md), [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion) | `test_suggestions.py`, `test_span_chat.py`, `test_set_chat.py`, `integration/test_set_chat.py`, `test_ai_runs.py`; unit `annotationSetChat`; e2e `aiSuggestions`, `annotationWorkspace` |
| Collection and annotation export | `features/exports/`, `features/annotations/export.py` | `features/user_collections/useCollectionExport.ts` | [EXPORT_FORMAT](EXPORT_FORMAT.md) | `test_collection_export.py`, `test_annotation_export.py`, `integration/test_collection_export.py` |
| Document reader, pages and scans | `features/documents/`, `adapters/filesystem/page_assets.py` | `features/documents/` (`viewer/`, `scan/`, `correspondence/`, `workspace/`) | [DOCUMENT_READER](DOCUMENT_READER.md), [PAGE_LAYOUT](PAGE_LAYOUT.md), [ADR 0006](adr/0006-context-and-text.md) | `test_document_service.py`, `test_page_assets.py`, `integration/test_document_retrieval.py`; e2e `documentViewer`, `documentWorkspace`, `scanViewer` |
| Right sidebar and language tools (translation, read aloud) | `features/translation/`, `features/tts/`, `adapters/tts/` | `app/sidebar/`, `features/languageTools/`, `features/translation/`, `features/tts/` | [RIGHT_SIDEBAR](RIGHT_SIDEBAR.md), [DOCUMENT_READER](DOCUMENT_READER.md#language-tools-in-the-reader), [AI_SERVICES](AI_SERVICES.md#speech-read-aloud) | `test_translation.py`, `test_tts.py`; e2e `sidebar`, `translation`, `readAloud` |
| Built-in Help (user manual) | — | `features/help/`; the articles in `docs/user/`; their screenshots captured at deployment (`test/manual/`, `scripts/manualImages.mjs`) | [docs/user/README.md](user/README.md) | `helpManual.spec.ts`, `manualImages.spec.ts` (`make check-manual`); e2e `help`; `test_deploy_manual_images.py` |
| Identities and located mentions (#944; pages `/entities` and `/entities/:id`, in no menu yet, #948) | `features/entities/`, `adapters/weaviate/entities.py`, `adapters/weaviate/entity_lists.py` (the lists for filtering, #995) | `features/entities/` (`EntityCard.vue` is the shared presentation) | [DATABASE](DATABASE.md#collections-entity-and-mention-944) | `test_entity_service.py`, `test_entity_membership.py`, `integration/test_entities.py`, `integration/test_entity_ids.py`; unit `entities`; e2e `entities` |
| MCP endpoint | `mcp/` | — | [MCP](MCP.md) | `test_mcp.py`, `integration/test_mcp.py` |
| Application shell, configuration and telemetry | `main.py`, `bootstrap.py`, `config.py`, `routes/`, `opentelemetry.py` | `app/`, `shared/`, `router/` | [Configuration](#configuration), [Application resources](#application-resources-and-lifecycle), [OBSERVABILITY](OBSERVABILITY.md) | `test_app/`, `test_config.py`; e2e `smoke`, `navigation` |
| Stores, ingestion and maintenance | `adapters/weaviate/`, `adapters/sql/`, `maintenance/` | — | [DATABASE](DATABASE.md), [DATA_MAINTENANCE](DATA_MAINTENANCE.md), [INGESTION_RUNBOOK](INGESTION_RUNBOOK.md), [DEPLOYMENT](DEPLOYMENT.md) | `integration/test_store_ownership.py`, `integration/test_partial_writes.py`, the command's own `test_<command>.py` |

## Backend (`semant_demo_backend/semant_demo/`)

### Module map

One application organized by feature ([ADR 0001](adr/0001-simple-feature-monolith.md)). Routes
parse HTTP and call one service function; services check access and coordinate work; concrete
storage and provider clients live in `adapters/` and are built by `bootstrap.py`. No service
reaches a raw Weaviate or OpenAI client: SDK objects stay inside `adapters/`.

| Package | Holds |
|---|---|
| `main.py`, `bootstrap.py`, `config.py`, `routes/` | the app factory and lifespan, application resources, configuration, dependency providers and the streamed-reply helper (closed and settled however the response ends) |
| `core/` | the shared errors (`NotFoundError` 404, `InvalidRequestError` 400, `IncompleteWriteError` 500) and the partial-write outcomes of ADR 0002 |
| `features/<feature>/` | each feature's routes, service, schemas and rules; the [feature map](#feature-map) names their contracts |
| `adapters/` | `weaviate/` (one repository per concern, best-effort write cascades, configured collection names), `sql/` (tables and repositories), `filesystem/` (the page asset store), `llm/` (the one LLM gateway), `embeddings/`, `topicer/`, `tts/` |
| `users/` | accounts and authentication (FastAPI Users) |
| `mcp/` | the public read-only MCP endpoint ([MCP.md](MCP.md)) |
| `configs/` | YAML for models, prompts, search filters, vectors and RAG configurations |
| `maintenance/` | operator commands ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md)) |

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

### Configuration

`Config` (`config.py`) reads every setting once, at construction, from the process environment
or from an explicit mapping (`Config(environ={...})`, as tests do). `create_app(config)` keeps
it on `app.state.config`, and code reads it through the `get_config` dependency, never from the
process environment later. The process-wide `config` instance is only for entry points
(`semant_demo.main:app`, `run.py`, standalone scripts). Where the settings are documented:

- every variable with its default: [DEPLOYMENT.md](DEPLOYMENT.md#environment-variables-reference);
  telemetry settings: [OBSERVABILITY.md](OBSERVABILITY.md#runtime-configuration);
- what a feature setting means: that feature's guide, linked from the table;
- prompts, model tiers, prices, filters and vectors: the YAML files in `configs/`, which are
  the source of their values.

### Application resources and lifecycle

`bootstrap.AppResources` holds everything with a lifetime longer than a request: the SQL engine
and session factory, the one Weaviate client and its repositories, the LLM gateway, provider
clients, the quota ledger and the RAG registry. The lifespan creates it, keeps it on
`app.state.resources` and closes it at shutdown; `routes/dependencies.py` hands its parts to
routes. A request that needs them while the lifespan is not running gets 503. Database sessions
are per request; the summarizers are built on first use.

- **Startup fails** on what would make every request wrong: an invalid model catalog, quota
  settings, search or annotation vector configuration or speech model catalog; an outdated
  SQL schema that `create_tables` cannot repair (missing tables are created, but an existing
  table is never altered, so for example a missing `annotation_attribute.all_tags` stops
  startup until the operator migration runs); a Weaviate that is not ready. Building the
  resources itself contacts nothing.
- **Startup degrades** where only some features depend on a store's state: a missing
  `Annotation` collection or missing optional annotation and chunk properties (derived data,
  sort keys, provenance, attributes) are detected once and logged as errors, and the affected
  functionality is off or answers 503 while the rest works. A RAG configuration naming an
  unknown model or an unpermitted tier is skipped with an error log. The startup steps an
  operator sees: [DEPLOYMENT](DEPLOYMENT.md#5-backend); the properties and their migrations:
  [DATABASE](DATABASE.md).
- **Shutdown,** also after a failed startup, closes the Weaviate client, disposes of the
  engine and drops cached resources, so the same app can be started again.
- **No connections without a lifespan.** `create_app()` and `app.openapi()` contact no store
  or provider; `export_openapi.py` relies on this, and tests replace the Weaviate connector
  through `create_app(config, weaviate_connector=...)`. With `OTEL_ENABLED`, `create_app()`
  also installs process-wide telemetry providers, so a process should create one such app
  ([OBSERVABILITY.md](OBSERVABILITY.md)).

### Authentication

Accounts are FastAPI Users records in SQL, with JWT bearer tokens valid for 7 days; login
accepts an email or a username (`users/manager.py`). The token secret is `JWT_SECRET`, which
must be overridden outside local development; signed page-asset URLs and, unless `TTS_FINGERPRINT_KEY` is set, speech fingerprints
use keys derived from it. Tokens are not renewed, and logout is local: the server keeps no session to revoke (#319).

Routes authenticate; services authorize ([ADR 0007](adr/0007-access-and-collaboration.md)):

- `current_active_user` (401 without a valid token) guards collection, tag, annotation, AI
  suggestion, span chat, collection-scoped document reads and user search.
- `current_active_optional_user` (`None` for a guest) serves the public corpus reads, search,
  analytics, the chats and RAG, translation and speech. Without a collection these cover
  public documents only, for signed-in users too; with a `collection_id`, a restricted or
  access-unknown document is read through a collection the user can read. The MCP tools call
  the same services as a guest.
- Rights within a collection are the services' (`features/user_collections/access.py`;
  [COLLECTIONS_AND_ANNOTATIONS](COLLECTIONS_AND_ANNOTATIONS.md#rights)). AI calls of guests
  and accounts alike are admitted against the caller's daily allowance
  ([AI_SERVICES](AI_SERVICES.md#daily-allowance)).

### Search, Explore and counts (`features/search/`, `features/analytics/`)

Search, document browsing, Analytics and the MCP tools share one definition of what is
filtered, `SearchCriteria` (`features/documents/criteria.py`). A search with a text query
ranks once within a configured limit; later pages and the charts of that search read the
ranked ids, with access and criteria checked again. Counts are native Weaviate aggregates that
share one filter, so single-valued distributions add up to the total (multi-valued ones may
overlap), and an unavailable property is reported as unavailable,
never as zero. `POST /api/search` remains as an API for existing clients, with the configured
filters and optional AI titles and summaries ([AI_SERVICES](AI_SERVICES.md#search-titles-and-summaries));
RAG uses its retrieval implementation in process through the scoped retrievers, not the route.
The contract (views, results modes, retrieval and ranking, counted populations, and the
measured Weaviate behaviour behind them) is [EXPLORATION.md](EXPLORATION.md); the configured
filters and exactly how each filter matches are in [SEARCH_FILTERS.md](SEARCH_FILTERS.md).

### AI features (`features/chat/`, `features/rag/`, `features/summarization/`, `features/translation/`, `features/tts/`, `features/quota/`, `adapters/llm/`)

Every backend LLM generation goes through one LLM gateway (`adapters/llm/`) with tiers chosen
by the server per feature. AI work is metered in bounded operations, each admitted against the
caller's daily allowance (`features/quota/`) before it starts and settled however it ends; a
suggestion run or a speech playback consists of several separately admitted operations.
Embedding, Topicer and speech calls use their own adapters; Topicer and speech are metered
without the gateway. The chats (Search, document,
collection, the Chat assistant and its RAG pipelines) read their sources on the server inside a
checked scope and stream common NDJSON events. Contracts: [CHAT.md](CHAT.md) for the chats,
their scopes, strategies, citations and RAG pipelines; [AI_SERVICES.md](AI_SERVICES.md) for
providers, the gateway and its limits, the daily allowance, cost accounting, search summaries,
the question endpoint, translation and speech.

### Collections and annotations (`features/user_collections/`, `features/annotations/`, `features/attributes/`, `features/saved_selections/`, `features/exports/`)

Collection services check rights themselves (owner, shared user; outsiders get 404). Annotations
are spans of canonical text in UTF-16 offsets on their anchor chunk, stored in one Weaviate
tenant per collection, so a span id is never a credential. Each span carries derived text,
positions, sort keys and a contextual vector valid only for the revision they were computed
for, and writes are checked against edit versions. The annotation workspace evaluates one shared
annotation query for its list, ranking, statistics, selection, saved filters and exports, and
refuses rather than truncates what it cannot read completely. Contract:
[COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md); both export formats and how
they are produced: [EXPORT_FORMAT.md](EXPORT_FORMAT.md).

## Frontend (`semant_demo_frontend/`)

Vue 3 + Quasar 2 SPA in TypeScript. Code is grouped by feature under `src/features/`: each
feature owns its pages, components, Pinia stores, composables and repository wrappers over the
generated client. `app/` is the shell (main layout, right sidebar, session scope), `router/` the
routes, the sign-in guard and the kept-alive pages (Search and Chat stay alive while a document
opened from them is shown, #605), and `shared/` the code without a feature owner: the API
transport, buttons and error display, write outcomes, recent-search history
([EXPLORATION](EXPLORATION.md#views-and-interaction)) and `visualization/VegaChart.vue`, which
loads vega-embed on demand and shows only the newest of overlapping redraws.

| Feature | Contents |
|---|---|
| `search` | the Search page (Explore's Results and Visualizations views), result cards and their classifications, the configured filters as editors of the shared criteria (`searchFilters.ts`), the AI Chat panel's scope (`searchChatScope`) and what recent-search history keeps of a search (`searchHistoryCriteria.ts`); behaviour: [EXPLORATION.md](EXPLORATION.md#views-and-interaction) |
| `explore` | Explore state: criteria and their URL form (`criteria.ts`), the applied location (`useExploreLocation`), the collection hand-off (`exploreHandoff`), passage and document retrieval (`usePassageSearch`, `useDocumentSearch`), the Visualizations view (`ExploreVisualizations`, `useExploreCharts`, `useResultCharts`); contract: [EXPLORATION.md](EXPLORATION.md) |
| `rag` | RAG chat page, the conversation's sources panel and its source registry/selection (`useChatSources`) |
| `user_collections` | collection list and workspace tabs, collection and share dialogs, `userCollectionsStore`, `useCollectionStats`, the Overview tab's document and passage charts (opening Explore through `exploreHandoff`), `permissions.ts` (mirrors the backend's owner-only rules), collection export (`useCollectionExport`) |
| `documents` | the document views and their text: the collection reader (`viewer/`), the split layout and the public view (`workspace/`), the scan viewer (`scan/`), the text/scan correspondence (`correspondence/`), the document context panel (`useChunkContext`), citations into the reader (`readerCitation.ts`) and the reader's focus for the chats (`readerFocus.ts`); also the collection documents table, library browser, text upload dialog (`upload/`), document rights label (#279) and links to the original (`originalSource.ts`); contracts: [DOCUMENT_READER.md](DOCUMENT_READER.md), [PAGE_LAYOUT.md](PAGE_LAYOUT.md) |
| `annotations` | the document view's annotation layer (annotated text, gutter, selection popover, tags and AI Tagging panels, span discussion; `tagsStore`, `tagSpansStore`, `spanOffsets.ts`) and the collection's annotation workspace (`concordance/`: list, filters, ranking, statistics, selection, review, boundary editing, saved filters, export); contract: [COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md) |
| `auth` | login/register/account dialogs, `userStore`, user search |
| `attributes` | attribute definitions and their assignment (#331): `attributesStore`, the definition dialogs, the Tags & attributes tab parts, and in the workspace `attributeAssignStore`, the value picker and the assignment dialog; contract: [COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md#collection-attributes) |
| `quota` | the daily AI allowance: `quotaStore`, `useQuotaScope`, header indicator and near-limit/used-up banner ([AI_SERVICES](AI_SERVICES.md#daily-allowance)) |
| `tts` | read aloud (#350): `ttsStore`, the one player, and `ttsPreferences`; [DOCUMENT_READER.md](DOCUMENT_READER.md#language-tools-in-the-reader) |
| `languageTools` | the right-sidebar *Language tools* panel over the independent `translation` and `tts` features |
| `translation` | text translation (#349): `translationStore` (`translate(source)`, the entry point also for later callers) and `TranslationPanel`; [DOCUMENT_READER.md](DOCUMENT_READER.md#language-tools-in-the-reader) |
| `help` | the built-in Help (#875): the manual of `docs/user/` bundled at build time (`content.ts`), its contract, safe rendering and links (`manual.ts`), local search (`helpSearch.ts`), the pages' contextual links (`helpLinks.ts`) and `HelpPage`; contract: [docs/user/README.md](user/README.md) |
| `feedback` | feedback page and its schema |
| `analytics` | the corpus overview page and its filter form, the publication timeline and library heatmap, its request (`useCorpusOverview`), and the chart components of one distributions answer shared with Explore Visualizations and the collection Overview tab (`DocumentDistributions`, `ScopedDocumentCharts`) and the chart-click filter (`withChartFilter`, `corpusOverview.ts`); counting rules: [EXPLORATION.md](EXPLORATION.md#visualizations-and-counts) |

The collection document view is `DocumentViewLayout` (header, sidebar panels, loading the
document, collection and tags) around the reader page `DocumentReaderPage`; the text itself is
`DocumentTextPane`, which uses no store, makes no request and reports canonical
`(chunkId, UTF-16 offset)` positions, so the public view reuses it read-only
([DOCUMENT_READER.md](DOCUMENT_READER.md)). Components use stores directly (`storeToRefs` for state);
composables exist where they add behavior (AI runs, span discussion, annotation editing, chunk
loading, dialogs).

| Route | Page | Description |
|---|---|---|
| `/search` | `search/SearchPage` | Explore: search with filters, Documents and Passages results, Visualizations, summaries, a result in its document context and recent searches; the applied search is in the URL ([EXPLORATION.md](EXPLORATION.md#views-and-interaction)) |
| `/rag` | `rag/RagPage` | Multi-turn RAG chat with source citations (`[S1]`...); the conversation's sources and one of them in its document in the right sidebar |
| `/corpus` | `analytics/CorpusOverviewPage` | Corpus overview: public documents by publication year, library and language, filtered by year, title, library and language (no sign-in) |
| `/entities` | `entities/EntitiesPage` | Minimal search of the corpus identities, in no menu until the identity selector (#996); `?q=`, `?page=` (no sign-in) |
| `/entities/:id` | `entities/EntityPage` | One identity: what its source says, a summary of its mentions over the whole corpus, and its mentions and documents in the public one (`?tab=documents`, `?page=`), opened in the public document view (no sign-in, #948) |
| `/collections` | `user_collections/UserCollectionsPage` | The user's collections as tiles or a table, mine / shared with me / all; view settings remembered in the browser (#479) |
| `/collections/:cid/overview` | `user_collections/CollectionOverviewPage` | Collection summary & stats: details incl. the users it is shared with; documents, chunks, tags, confirmed annotations and unresolved AI suggestions (`…/annotations/counts`) |
| `/collections/:cid/documents` | `user_collections/CollectionDocumentsPage` | Documents inside a collection |
| `/collections/:cid/annotations` | `annotations/concordance/CollectionAnnotationsPage` | The annotation workspace: the collection's annotations as aligned lines (KWIC), filtered, sorted or ranked, with statistics, selection, review, boundary editing, attributes, saved filters and export; the open annotation in the right sidebar; links into the document view keep `?from=annotations&annotation=&chunk=&order=` and return to the same state |
| `/collections/:cid/tags` | `user_collections/CollectionTagsAttributesPage` | Tags scoped to the collection, with the attributes that apply to each (read-only); the Tags part of the Tags & attributes tab |
| `/collections/:cid/attributes` | `user_collections/CollectionTagsAttributesPage` | The Attributes part of the Tags & attributes tab: attribute definitions and their values (#331, #506) |
| `/collections/:cid/members` | `user_collections/CollectionMembersPage` | Collection sharing / role management |
| `/collections/:cid/documents/:did/v1` | `documents/viewer/DocumentReaderPage` | The collection document view: text with annotations and the scan beside it ([DOCUMENT_READER.md](DOCUMENT_READER.md#two-views)) |
| `/collections/:cid/documents/:did/v2` | — | Redirects to the document view (the retired V2 variant) |
| `/feedback` | `feedback/FeedbackPage` | In-app feedback form |
| `/about` | `app/AboutPage` | Project information |
| `/help/:articleId?` | `help/HelpPage` | Built-in Help: contents and local search (`?q=`), an article, `#<heading id>` a section; public, needs no request |
| `/documents/:did` | `documents/workspace/PublicDocumentPage` | The public document view, read-only, no sign-in for a public document ([DOCUMENT_READER.md](DOCUMENT_READER.md#two-views)) |
| `/preview/scan/:did` | `documents/scan/ScanPreviewPage` | The scan viewer on its own, the harness of its browser tests, only in builds with `SEMANT_PREVIEW_ROUTES=1` (dev server, browser tests; `router/previewRoutes.ts`) |

### Transport and caching

- **One transport.** Every call goes through `src/shared/api`: one backend origin
  (`BACKEND_URL`), one bearer-token source, credentials on every request, the generated client
  (`src/generated/`, through `useApi()`) and `postNdjson()` for NDJSON streams, which turns a
  refused request into an `ApiError` with the backend's `detail`. There is no other HTTP client.
- **Late answers are dropped.** State that belongs to a context (collection, document, search,
  conversation) ignores answers that arrive after the context changed
  (`createContextGuard`, `createScope`).
- **Query cache** (TanStack Vue Query, #630, a trial: search vectors, configured search
  filters, collection statistics). One client (`shared/query.ts`) with no retries, no refetch
  on focus or reconnect, no polling, and requests sent also while the browser reports being
  offline. Keys and composables stay in the feature. Every query not marked
  `meta: SHARED_QUERY` is user-scoped: on any change of user, `forgetUserQueries` drops those
  not shown and resets those shown, so they never show the old user's answer; a user-dependent
  key is built reactively with `userScopedKey`.

### Session

- **Only a 401 ends a session.** A 401 to a request sent with the current token, or an
  explicit sign-out, ends it; network errors and 5xx answers never change a verified session's
  identity, route, token or user data, and the failed operation reports its error.
- **Ending a session** clears the token (only while it is still that session's), the user,
  user-scoped stores and page state (`app/session.ts`), never other browser preferences.
  Sign-out does this locally first, then sends the server logout best effort with the old
  token named, so a hanging or late answer cannot touch a newer session; a failed logout is
  reported (it revokes nothing anyway, #319).
- **Awaiting verification.** A stored session whose account cannot be read on page load
  (server unreachable or failing) is neither signed in nor signed out: no user data, a banner
  with Retry and Sign out, retries on focus or when the browser is back online. A protected
  link opened meanwhile waits on `/session-pending` and opens once the session is verified.
  The waiting destination belongs to that account: if the session ends or another account's
  token arrives, it is discarded, never opened for someone else (`router/authGuard.ts`). A
  sign-in whose account cannot be read afterwards is reported as a server problem, not as
  wrong credentials.
- **Tabs follow each other** through the `auth_token` storage event: a sign-out or another
  account's token ends the session in every tab; a new token of the same user keeps it.
- **Guards are conveniences.** `/collections` routes need a signed-in user
  (`router/authGuard.ts`); owner-only controls are hidden for shared users
  (`permissions.ts`); back links go to fixed parent routes. The backend authorizes every
  request.

## Stores, services and maintenance

- **Stores.** Weaviate and SQLite: schema, properties and tables in [DATABASE.md](DATABASE.md);
  which component owns which data in [Persistent data ownership](#persistent-data-ownership).
- **Corpus maintenance** runs as backend commands (`python -m semant_demo.maintenance.<command>`):
  imports, metadata sync, derived fields, schema additions and migrations. What each writes,
  its gates and order: [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md); the import procedure:
  [INGESTION_RUNBOOK.md](INGESTION_RUNBOOK.md). `chunk_titles` is the only command that calls a
  language model (through the gateway, without a user allowance).
- **`weaviate_utils/`** holds older standalone scripts outside the backend package. Several
  delete data or change the schema on `localhost` as soon as they run, without arguments or
  confirmation, and an SSH tunnel to a server store also looks like `localhost`; run none of
  them without checking the endpoint ([#444](https://github.com/DCGM/semant-demo/issues/444)).
- **`embedding_service/`** is the former Gemma embedding service, no longer deployed; the
  deployed embedder is Qwen3-Embedding-0.6B on vLLM, and only the `*_gemma.yaml` vector
  configurations still target the old service ([DEPLOYMENT.md](DEPLOYMENT.md#3-embedding-service)).

## Historical material

The old SQL-tracked background tagging tasks (`tagging/`, `Task` model, `/api/tag/task*`
polling) are retired; AI suggestions are request-scoped
([ADR 0003](adr/0003-request-scoped-ai.md)). The [span storage benchmark](archive/TagSpans_benchmark.md)
is a historical measurement, not a description of current behavior; the chunk tag reference
benchmark (`weaviate_benchmarks/`) was removed with the references (#733, ADR 0013).
