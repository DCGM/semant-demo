# Quezio: technical documentation

This is the body of the project's technical documentation of the software Quezio (semANT
2026), written to be imported into the official document template (title page, project
identification and the Czech summary are in the template) and submitted as PDF. It describes the
software as released in v0.3.0. The detailed, maintained contracts are the guides in `docs/`;
this document summarizes them for a reader who does not work on the code.

# Usage overview

Quezio is a web application for semantic exploration of digitised Czech cultural-heritage texts.
It lets researchers (historians, literary scholars, digital humanists, librarians and students)
search a large corpus of library documents by meaning and by words, read the passages with their
page scans, collect and annotate them in shared workspaces, and ask AI models about them, with
every answer citing the source text it is based on. It requires no programming or
machine-learning knowledge from its users.

The deployed instance indexes about 300,000 public documents (books, periodicals and other
digitised material) divided into about 8.3 million text passages. The text comes from OCR of the
page scans of Czech digital libraries; bibliographic metadata comes from their Kramerius
catalogues.

The application offers these top-level functionalities:

- **Search and Explore.** Full-text, semantic (vector) or hybrid search over the corpus, with
  results shown as passages or as documents, filters on bibliographic metadata (year, title,
  library, language) and on passage attributes (language, text type), and charts of what
  matched (distribution over time, libraries, languages, types).
- **Document reader.** The text of a document beside its page scans, with line-level
  correspondence between the text and the scan where layout data is available; translation of a
  passage and reading it aloud.
- **AI chats and summaries.** Questions about a search's results, a document, a collection or
  the whole public corpus, answered by a large language model from passages the application
  retrieves within that scope; every citation leads back to its passage.
- **Collections.** A research workspace built from whole documents or selected passages,
  optionally with privately uploaded text documents, shared with collaborators.
- **Annotations.** Marking text spans with a collection's tags, describing them with
  attributes, reviewing all occurrences of a tag across the collection in the annotation
  workspace (keyword-in-context view, filters, statistics), and AI suggestions of new
  annotations.
- **Export.** A collection with its annotations, provenance and passages as a ZIP of JSON files,
  or filtered annotations as CSV or JSON.
- **MCP endpoint.** A read-only Model Context Protocol server that lets a personal AI client
  search and read the public corpus.
- **Help, corpus overview and feedback.** A built-in user manual, statistics of the public corpus
  and an in-app feedback form.

Public documents can be searched, read and discussed with the AI without an account.
Collections, annotations and the collection-scoped AI functions require signing in.

# Availability

The software is available from <https://github.com/DCGM/semant-demo>. The git repository
includes:

- the backend application (Python, FastAPI) with its maintenance commands,
- the frontend application (TypeScript, Vue 3 and Quasar 2),
- offline data tools (passage embedding, passage classification),
- Docker and Docker Compose files for deployment and the CI/CD workflows,
- the developer documentation (`docs/`) and the user manual (`docs/user/`).

Released versions are tagged in the repository; the list of releases with their notes is at
<https://github.com/DCGM/semant-demo/releases>. A tag `vX.Y.Z` on the `main` branch is deployed
to the production instance at <https://demo.semant.cz>.

The AI span suggestions are provided by the separate service Topicer
(<https://github.com/DCGM/topicer>), documented in its own technical documentation (semANT 2025).

# License

TODO: the repository has no license file yet.

# Software and hardware requirements overview

The application runs on Linux servers with Docker; users only need a current web browser.

| Component | Requirement |
|---|---|
| Backend | Python 3.12 or newer; the exact package versions are locked in `semant_demo_backend/requirements-runtime.lock` |
| Frontend build | Node.js 22 and npm |
| Database | Weaviate 1.40 (vector and document store), run as a Docker container; an SQL database (SQLite by default) |
| Deployment | Docker Engine and Docker Compose; NVIDIA GPU with the NVIDIA container toolkit for the embedding service and for Topicer |
| Language models | An API key of an OpenAI-compatible provider (the deployed instance uses OpenRouter); Google Gemini and a local Ollama server are supported alternatives |

Hardware requirements depend mainly on the corpus size. The deployed instance with 8.3 million
passages keeps the vector index in memory with rotational quantization (1,024-dimensional vectors
compressed to 1,024 bytes each) and runs the embedding model (Qwen3-Embedding-0.6B) and Topicer on
one shared GPU. A local development instance with the small seeded corpus needs no GPU, no
network access to AI providers and no credentials: it uses fake AI providers.

# System architecture

Quezio is one FastAPI backend and one Vue/Quasar single-page frontend. The backend owns all
access to the durable stores and calls separately deployed services and external AI APIs.

| Component | Responsible for |
|---|---|
| Frontend (browser) | the pages of each feature, view state kept per user, collection, document and search, chat conversations and preferences kept in the browser |
| Backend API (FastAPI) | authentication, authorization of every resource, reads and writes of the stores, scoped retrieval, AI operations with their daily allowance |
| Weaviate | corpus documents and passages with their vectors, user collections, tags and annotations (one tenant per collection) |
| SQL database | user accounts, the daily AI allowance ledger, AI suggestion run history, collection attribute definitions, saved annotation filters, answer feedback |
| Page asset store (files) | page scans, layout files and thumbnails, read-only to the application |
| Embedding service | query and document embeddings (Qwen3-Embedding-0.6B served by vLLM through an OpenAI-compatible API) |
| Topicer | AI span (annotation) suggestions |
| LLM providers | chat answers, summaries, translation and speech (OpenRouter; optionally Google Gemini or Ollama) |
| Maintenance commands | offline corpus ingestion, metadata synchronization, embeddings, classification, page assets and data repairs |

Requests flow as follows: the browser calls the backend REST API (`/api/*`; answers of the AI
chats are streamed as NDJSON events), and optional MCP clients call `/mcp`. A route authenticates
the caller and calls one service function; the service checks access to the resource and
coordinates the work; adapters read and write the stores and call the providers. No service
reaches a raw database or provider client: these stay inside the adapters.

The main design principles are:

- **One feature-oriented application.** The code of both backend and frontend is organized by
  feature (search, documents, chat, user collections, annotations, …); storage and provider
  clients live in adapters.
- **Services authorize.** Every service checks the caller's rights to the resource it touches.
  Without a collection every reader sees public documents only; a restricted document is
  readable only through a collection the user can read.
- **Source text is canonical.** Corpus text, document ids and annotation offsets (UTF-16) are
  preserved; generated text, similarity scores and classifications are never confused with the
  source.
- **AI work is request-scoped and bounded.** AI work runs within the request that asked for it,
  after the access check, with bounded input, output and number of model calls; there is no job
  queue.
- **Partial writes are reported.** A multi-step write (an annotation and its derived data, an
  upload's passages and vectors) whose later steps fail is answered as *partial*, with the failed
  steps, rather than as a success or a rollback.

Important decisions and their reasons are recorded as architecture decision records in
`docs/adr/`.

# Search and Explore

Explore combines search, filters and visualizations. A query can be searched in three modes:

- **Text** search (BM25) finds the query's words; it suits names and exact expressions.
- **Vector** search compares the embedding of the query with the embeddings of the passages; it
  finds related ideas expressed in different words, also across languages.
- **Hybrid** search (the default) fuses both rankings with a configurable weight.

Results are shown either as **Passages** (relevant excerpts, each with its document) or as
**Documents** (sources ranked by their best passages). Filters on the document's bibliographic
metadata (publication year range, title, library, language) and on the passage's own attributes
(language, text type and other classifications) are shared by the search, the charts, the chats
and the MCP tools, so all of them describe the same population. The applied search is part of
the page address, so it can be bookmarked and shared.

A search with a query ranks once, up to a configured limit, and later pages read the ranked list
by id; the charts of the Visualizations view count exactly that ranked population. Without a
query, documents matching the filters are browsed and counted as the whole matching population.
Counts are computed by native database aggregations with the same filter as the results.

Optional AI functions on the results are titles and summaries of results, a brief or detailed
summary of the first results, and the AI Chat panel (below).

Passage embeddings are computed offline by the data tools with the same model and input as the
queries. Passage attributes such as text type are produced offline by classifying the passages
(`data_tools/meta_data_enrichment`: a local ModernBERT multitask classifier or a model behind an
OpenAI-compatible API).

A reproducible relevance benchmark of the passage retrieval (`docs/SEARCH_BENCHMARK.md`) measures
nDCG@10, P@10 and Hit@10 of different embedding models and search settings on a frozen dataset of
corpus passages, information needs phrased in Czech, English and German and graded relevance
judgements.

# Document reader

The document reader shows a document's text, with its annotations, beside its page scans. Where
PAGE XML layout data of the OCR is available, the text and the scan correspond line by line:
selecting text highlights its lines on the scan and the other way round. A document is opened in
one of two views: the public view (read-only, available without signing in for public
documents) and the collection view, which adds the collection's annotations, tags and AI
functions. Language tools in the right sidebar translate a selected passage and read text aloud
(speech synthesis by a hosted model, with a choice of model and voice).

# AI chats and summaries

All chats follow the same rules: the server reads every source itself (the browser sends only
ids, positions and the earlier conversation, never source text), the scope never widens
silently, and the server stores no conversation. Each answer is streamed and its citations
(`[doc1]`, `[doc2]`, …) are mapped back to the passages they refer to, so a click on a citation
opens the passage in its document.

| Chat | Where | What it answers from |
|---|---|---|
| Search chat | AI Chat panel of Search | the selected results, or all results of the search (not only the loaded ones) |
| Document chat | AI Chat panel of the document reader | the document; a text selection or an open annotation can be the focus of a question |
| Collection chat | AI Chat panel of the collection pages | the collection's passages and its facts (statistics, tags, documents' metadata) |
| Span discussion | an annotation's popover and the annotation workspace | one annotation, its tag and the text around it |
| Chat assistant | the Chat Assistant page | the public documents of the corpus |
| Summaries | Search chat and document chat | the first results of a search, or the beginning of a document |

How a chat chooses its passages depends on the size of the scope:

- **Whole scope.** A small scope (up to 20 search results, or a document of up to 100 passages)
  is sent to the model whole, if it fits.
- **Plan once.** For a larger scope, one planning call reads the question and the recent
  conversation and returns a short JSON plan: one to three search queries within the scope, a
  part of a document (beginning, middle or end) or, in the collection chat, which collection
  facts to read. The application runs the plan within the scope, adds one neighbouring passage on
  each side of every hit and the passages cited by the previous answer, and fits them into an
  evidence budget. At most two model calls are made per question, and the answer states how its
  passages were chosen.
- **RAG pipelines.** The Chat assistant can also use one of the configurable retrieval-augmented
  generation pipelines: Basic RAG, Adaptive RAG (a LangGraph state machine that rewrites
  follow-up questions, retrieves in up to three iterations with query variants and a HyDE search,
  grades the passages and the answer, and may fall back to web search) and Agentic RAG (a model
  with search tools). The user chooses the strategy in the settings.

Every chat retrieves through scoped retrievers bound to an already checked scope: a pipeline may
narrow a search (e.g. by year or language) but never widen it.

# Collections, annotations and AI suggestions

A **collection** is a research workspace. Its owner adds whole documents or selected passages
from Explore, uploads private plain-text documents (chunked into passages and embedded by the
self-hosted embedding service, so private text is not sent to outside providers for embedding)
and shares the collection with other users. Members may read and annotate; only the owner changes
membership, documents and sharing.

A **tag** defines a phenomenon of interest within a collection (a name, a definition and
examples). An **annotation** is a span of a passage's canonical text marked with a tag, stored
with its provenance (manual, or proposed by AI and confirmed or rejected), derived data (the
span's text, positions, sort keys and a contextual embedding) and edit revisions that detect
concurrent edits. **Attributes** are user-defined properties (e.g. sentiment, role) whose values
describe annotations of chosen tags.

The **annotation workspace** of a collection evaluates one annotation query for its list, ranking,
statistics, selection, saved filters and export. It shows the annotations as aligned lines
(keyword in context), filtered by tag, document, attribute value, provenance and text, sorted or
ranked by semantic similarity, with statistics, bulk review, boundary editing and undo.

**AI suggestions** propose new annotations of selected tags in a document using Topicer. Three
modes are available: *thorough* (every passage of the document with all requested tags),
*optimized* (per tag, the application first ranks the document's passages by hybrid search on
the tag's name, definition and examples and sends Topicer only the best ones) and *selection*
(only the user's selection). Proposals are validated, saved as pending suggestions and streamed
to the user, who confirms or rejects them; every run is kept in a run history. Topicer receives
only the text to process and reads no database, so one Topicer serves all instances.

Annotations are stored in Weaviate in one tenant per collection, so collections are isolated and
an annotation id is never a credential.

# Export

A collection can be exported as a ZIP file with a `manifest.json` and one JSON file per
collection containing its documents, included passages, tags, attributes and every annotation
with its text, context and provenance (format version 1, `docs/EXPORT_FORMAT.md`). The annotation
workspace exports the currently filtered annotations as CSV or JSON, one row per annotation with
its context. The exports are intended for annotator agreement studies, data analysis, datasets
and backup.

# MCP endpoint

The backend can serve a read-only Model Context Protocol endpoint at `/mcp` (streamable HTTP,
enabled by `MCP_ENABLED`), so
that a user's own AI client (e.g. Claude or ChatGPT desktop applications, or an agent framework)
can search and read the public corpus. It offers seven tools, each calling the same service as
the corresponding REST endpoint as an anonymous user:

| Tool | Purpose |
|---|---|
| `search_passages` | ranked passages with their documents (text, vector or hybrid search with filters) |
| `search_documents` | documents with their best passage, or filter-only browsing |
| `search_document_passages` | ranked passages within one document |
| `get_document` | bibliographic metadata, number of passages and pages, links |
| `get_passage_context` | a passage with its neighbours in document order |
| `get_document_range` | consecutive passages of a document |
| `get_document_page` | the passages of one page of a document |

Quezio makes no model call for MCP requests; the client's own model works with the returned
text.

# AI services and models

Every language model call of the backend goes through one LLM gateway. The server defines which
model may be used for each feature: a tier catalog (`configs/llm_models.yaml`) maps four tiers
(tiny, small, medium, large) to a provider, a model and estimated prices, and lists each
feature's permitted tiers, default tier and limits. Clients never choose a model directly. The
catalog holds no secrets; API keys come from the environment.

Each AI operation (one chat answer, one summary, one translation, …) is bounded by the feature's
limits on input tokens, output tokens and the number of model calls, refused before anything is
sent when its input is too large, and admitted against the caller's **daily allowance** before it
starts. The allowance is a best-effort per-visitor limit of AI cost per day (signed-in users per
account, guests per cookie), shown to the user in the header; it is not billing.

| Provider | Used for |
|---|---|
| OpenRouter (OpenAI-compatible API) | chats, summaries, translation, read aloud |
| Google Gemini, Ollama | alternative LLM providers for other deployments |
| Qwen3-Embedding-0.6B on vLLM (self-hosted) | embeddings of queries, passages and annotations |
| Topicer (self-hosted) | AI span suggestions |
| DuckDuckGo | web search of the Adaptive RAG pipeline, when its configuration allows |

Retrieved text and model output are treated as data, never as instructions. Logs of the AI
features carry no content (no questions, answers or source text), only counts, kinds, times and
costs; the backend exports OpenTelemetry metrics and traces (`docs/OBSERVABILITY.md`).

# Data model

The application uses two databases and a file store.

**Weaviate** holds:

- `Documents`: bibliographic metadata, the `public` flag and summaries of the values of their
  passages (languages, types);
- `Chunks` (passages): canonical text, order within the document, page range, language and
  classifications, and named vectors;
- `UserCollection`: collections, their owner and the users they are shared with, referenced from
  documents and passages;
- `Tag`: tags of collections;
- `Annotation`: annotation spans (multi-tenant, one tenant per collection).

**SQL** (SQLite `tasks.db` by default, any SQLAlchemy async URL): user accounts, the daily
allowance ledger, AI suggestion run history, collection attribute definitions and their change
records, saved annotation filters, annotation tenant activity and RAG answer feedback.

**Page assets** (files): page scans, PAGE XML-derived layout files and thumbnails, written by the
offline page import and only read by the application.

The detailed schema is in `docs/DATABASE.md`.

# REST API

The backend's REST API is described by its OpenAPI schema, served by a running backend at
`/docs`. The frontend calls it only through a TypeScript client generated from that schema
(`make api-generate`); a CI check fails when the generated client and the schema differ. The
main groups of endpoints are:

| Endpoints | Purpose |
|---|---|
| `/api/auth/*`, `/api/users/*` | registration, login (JWT bearer tokens), account |
| `/api/search/*` | passage and document search, search vectors, filters, Search chat |
| `/api/document/*`, `/api/documents/*` | document metadata, passages, pages and scans, public document chat |
| `/api/analytics/*` | corpus statistics and result charts |
| `/api/user_collections/*` | collections, membership, sharing, text upload, annotations, attributes, collection and document chats, annotation export |
| `/api/tags/*`, `/api/tag_spans/*` | tags and annotation spans |
| `/api/ai/*` | AI suggestions and span discussion |
| `/api/exports/*` | collection export |
| `/api/rag/*` | the Chat assistant and its configurations |
| `/api/translation`, `/api/tts/*` | translation and read aloud |
| `/api/quota` | the caller's daily AI allowance |
| `/mcp` | the MCP endpoint (when enabled) |

The chat endpoints stream NDJSON events: `delta` (a piece of the answer), `sources` (the cited
passages), `end` (how the passages were chosen and how many were used) and `error`. Errors use
fixed HTTP answers: 401 without a valid token, 404 for a resource the caller may not read (it is
indistinguishable from a missing one), 400 or 422 for invalid input, 429 when the daily allowance
is used up and 503 when a required service is unavailable.

# Repository structure

| Path | Contents |
|---|---|
| `semant_demo_backend/semant_demo/` | the FastAPI application: `main.py`, `bootstrap.py` and `config.py` (application factory, resources, settings) |
| `semant_demo_backend/semant_demo/features/` | one package per feature (search, documents, chat, rag, user_collections, annotations, attributes, exports, analytics, quota, translation, tts, …) with its routes, service and schemas |
| `semant_demo_backend/semant_demo/adapters/` | Weaviate, SQL, file system, LLM gateway, embeddings, Topicer and speech clients |
| `semant_demo_backend/semant_demo/users/` | accounts and authentication |
| `semant_demo_backend/semant_demo/mcp/` | the MCP endpoint |
| `semant_demo_backend/semant_demo/configs/` | YAML configuration of models, prompts, search filters, vectors and RAG pipelines |
| `semant_demo_backend/semant_demo/maintenance/` | offline operator commands (ingestion, migrations, repairs) |
| `semant_demo_backend/tests/` | fast unit tests and real-database integration tests (`tests/integration/`) |
| `semant_demo_frontend/src/features/` | one folder per feature with its pages, components and stores |
| `semant_demo_frontend/src/app/`, `src/router/`, `src/shared/` | application shell, routes, shared code |
| `semant_demo_frontend/src/generated/` | the generated API client (never edited by hand) |
| `semant_demo_frontend/test/` | unit tests (Vitest, `unit/`) and browser tests (Playwright, `e2e/`) |
| `data_tools/` | offline passage embedding and classification |
| `deploy/` | Docker Compose stacks, Dockerfiles, environment templates, backup scripts |
| `docs/` | developer guides, architecture decision records (`adr/`) and the user manual (`user/`) |
| `scripts/` | development and CI helpers |

# Configuration

The backend reads every setting once at startup from environment variables (reference with
defaults in `docs/DEPLOYMENT.md`); a deployment keeps them in a `.env` file. The main settings
are the Weaviate host and ports, the SQL database URL, the page asset directory, the JWT secret,
the allowed frontend origin, the URLs and keys of the embedding service, Topicer and LLM
providers, the daily allowance amounts and the chat limits. Models, prompts, search filters,
search vectors and RAG pipelines are configured in YAML files in `semant_demo/configs/`, selected
by environment variables. Startup fails on a configuration that would make every request wrong
(e.g. an invalid model catalog) and degrades only the affected features when optional data is
missing.

# Deployment

## Local instance for development and evaluation

A local instance with a small seeded corpus, seeded accounts and fake AI providers runs without
GPU, credentials or project data. On Linux with Python 3.12, Node.js 22, Docker, `libicu-dev` and
`pkg-config`, from the repository root:

```bash
make setup          # Python virtual environment and frontend dependencies
make dev-up         # start a local Weaviate and seed it and SQLite on first use
make dev-backend    # terminal 1: fake AI providers and the backend on port 8000
make dev-frontend   # terminal 2: the frontend development server on port 9000
```

The application is then available at <http://localhost:9000> (seeded login `owner`, password
`owner-password-1`); the backend's API documentation at <http://localhost:8000/docs>. Details:
`docs/DEVELOPMENT.md`.

## Server deployment with Docker

All deployment files are in `deploy/` (`deploy/README.md`). The stack consists of separately
started Docker Compose projects communicating over shared Docker networks:

| Compose file | Service |
|---|---|
| `docker-compose.database.yml` | Weaviate |
| `docker-compose.embedder.yml` | Qwen3-Embedding-0.6B on vLLM (GPU), shared by all instances |
| `docker-compose.topicer.yml` | Topicer (GPU), shared by all instances |
| `docker-compose.app.yaml` | the application: backend and the built frontend in one image |

Steps:

1. Install Docker Engine, Docker Compose and the NVIDIA container toolkit.
2. In `deploy/`, copy `.env.example` to `.env` and fill in the values (public URL and domain,
   data directories, provider keys, JWT secret).
3. Start the shared services: `./update.sh database-up`, `./update.sh embedder-up`,
   `./update.sh topicer-build` and `./update.sh topicer-up`.
4. Build and start the application: `./update.sh app-build` and `./update.sh app-up`.

The application image installs the locked backend dependencies with hash checking and builds the
frontend with a pinned Node image. A reverse proxy (Traefik in the deployed instance) serves it
under the configured domain.

## Continuous integration and delivery

GitHub Actions run on every pull request: linters and type checks, the fast backend tests,
integration tests against a disposable Weaviate, frontend unit tests, browser tests, the API
client drift check and the documentation link check. Only changes that pass may be merged into
the protected `main` branch. Every pull request is deployed as a temporary preview instance,
`main` is deployed to a persistent test instance and a version tag to production. The production
databases are backed up daily (SQLite) and incrementally (Weaviate).

# Data ingestion and maintenance

The corpus is built and changed only by offline, reviewed maintenance commands
(`python -m semant_demo.maintenance.<command>`), never by application requests. They import
documents and passages, synchronize bibliographic metadata from a Kramerius metadata mirror,
compute derived fields, import page scans and layout files, add schema properties and migrate or
repair data. Passage vectors are computed by `data_tools/embedder` and passage classifications by
`data_tools/meta_data_enrichment`. Each command states what it writes, whether it is safe to repeat and how to verify its
result; commands that change data typically report what they would do unless run with
`--write`. The procedures are in
`docs/INGESTION_RUNBOOK.md` and `docs/DATA_MAINTENANCE.md`.

# Testing

The repository has four levels of automated tests: deterministic offline backend unit tests,
backend integration tests against a disposable Weaviate and SQL database, frontend unit tests
(Vitest) and browser tests (Playwright) against a seeded test instance. AI providers are replaced
by fakes in all of them, so the tests need no network access and make no paid calls. The testing
contract (`CONTRIBUTING.md`) states which tests a change needs.

# Contributions

Contributions follow `CONTRIBUTING.md`: branch from the latest `main`, keep the change focused,
include tests and documentation, and open a pull request; every pull request is reviewed and must
pass CI before it is merged. Larger changes and changes to confirmed architectural decisions are
discussed in a GitHub issue first. Librarians, researchers and annotators without technical
knowledge can report problems or suggest improvements as GitHub issues whose title begins with
`[User draft]` (`docs/USER_FEEDBACK_ISSUES.md`); users of the application can also send feedback
from inside it.
