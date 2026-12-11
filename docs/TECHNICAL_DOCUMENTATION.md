# Usage overview

Quezio is a web application for semantic exploration of digitised Czech cultural-heritage texts.
It is the main user-facing result of the research project semANT (*Sémantický průzkumník
textového kulturního dědictví*, NAKI III, DH23P03OVV060), developed by Brno University of
Technology with the Moravian Library and Masaryk University.

Digitisation makes many historical sources available, but a researcher cannot read a whole
library to find a theme, compare its treatment across publications or follow its changes over
time. Exact words are often only one clue: historical terminology, several languages, changes in
spelling and OCR errors make word search miss relevant material. Quezio combines search by words
and by meaning with close reading of the sources, so that researchers (historians, literary
scholars, art historians, digital humanists, librarians and students) can both locate known
material and discover less obvious sources, collect and annotate the passages they find, and ask
AI models about them. The AI assistants are being developed to work in the application together
with the researcher, not only to answer questions: to search, filter, tag and manage collections.
It requires no programming or machine-learning knowledge from its users.

The application follows these principles:

- **From distant reading to close reading and back.** Search results, statistics and AI
  suggestions are starting points; every result leads back to the passage, its document and,
  where available, the page scan, where the researcher interprets it.
- **Evidence stays connected to its source.** Generated text, similarity scores and
  classifications are never presented as the source itself. Every AI answer cites the passages
  it is based on.
- **The scope is explicit.** A search result, a research collection and the material an AI tool
  actually read are different things; counts, comparisons and answers state which one they
  describe and what they cover.
- **Meaning is defined by the researcher.** Tags in a collection express the researcher's own
  questions. AI proposes occurrences, but the researcher decides what to accept.

The deployed instance indexes about 300,000 public documents (books, periodicals and other
digitised material) divided into about 8.3 million text passages. The text comes from OCR of the
page scans of Czech digital libraries; bibliographic metadata comes from their Kramerius
catalogues.

The application offers these top-level functionalities:

- **Search and Explore.** Search over the corpus, with results shown as passages or as
  documents, filters on bibliographic metadata (year, title, library, language) and on passage
  attributes (language, text type), and charts of what matched (distribution over time,
  libraries, languages, types).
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

# Research result and its novelty

Quezio is submitted as a result of the type *software* (R). This section summarizes how it meets
the definition of that result type.

**Goal of the result.** The goal is software that makes a large corpus of digitised historical
Czech texts explorable by meaning for researchers without technical knowledge, and that connects
corpus-scale discovery, close reading, systematic annotation and AI assistance in one workspace
in which every finding stays traceable to its source. The software also serves the project's
research: it is the environment in which retrieval, topic localization and AI assistance methods
are evaluated with real users.

**What is new.** Quezio is not an existing system extended with new functions; its core is
original design and implementation of the project's team:

- **Source-grounded AI over a fixed scope.** All AI chats share one retrieval design. The server
  checks the scope first (the results of a search, a document, a collection, an annotation or
  the public corpus), and a single planning call chooses searches or parts of documents within
  that scope only. Retrieved passages with their neighbours are fitted into an evidence budget,
  and every citation in the answer is mapped back to the exact passage. The scope can never be
  widened by the model or the client, and the answer states how much of the scope it used.
- **Semantic retrieval at corpus scale with consistent populations.** Hybrid search over
  8.3 million passages of historical text, in which the result list, its charts, the filters and
  the chats always describe the same ranked population. The retrieval was evaluated with a
  reproducible benchmark on a frozen dataset of corpus passages with information needs phrased in
  Czech, English and German.
- **Zero-shot localization of researcher-defined topics.** A researcher defines a phenomenon as a
  tag (name, definition, examples) without training data, and the application proposes its
  occurrences as exact text spans, which the researcher reviews. The models come from the
  project's CzechTopic research (below); an optimized mode first selects the relevant passages
  of a document by hybrid search on the tag's description, so that large documents can be
  processed.
- **Annotation analysis tied to the text.** The annotation workspace compares all occurrences of
  a phenomenon in keyword-in-context view, ranks them by semantic similarity (each annotation has
  a contextual embedding), and computes statistics over exactly the annotations shown, while
  each occurrence stays linked to its passage and page scan.
- **Text and scan side by side.** The reader aligns the OCR text with the page scan line by
  line, so the wording of any passage, citation or annotation can be checked against the
  original page.
- **Open access for external assistants.** A read-only Model Context Protocol endpoint lets a
  researcher's own AI assistant search and read the public corpus with the same retrieval.

**Research the software builds on.**

- *CzechTopic* [1] introduced a human-annotated benchmark of topic localization in historical
  Czech texts and showed that lightweight distilled BERT-style models remain competitive with
  large language models. Topicer uses cross-encoder models from this work for Quezio's AI
  annotation suggestions, and new models are compared on the CzechTopic test set before they are
  deployed.
- *TextBite* [2] addresses the segmentation of historical Czech pages (newspapers, dictionaries,
  handwritten records) into logical units of text. This segmentation step turns the page layout of
  the OCR output into coherent text from which Quezio forms its passages and the line-level
  correspondence between text and scan.

**Why it is not excluded by the definition.** Quezio is not a business application or an
information system built from known methods and existing tools: its retrieval, AI assistance and
annotation methods were designed, implemented and evaluated in the project, and the models it
uses come from the project's own research. It does not add user functions to an existing
application program: it is a standalone system with its own data model, services and stores.
It is not a website made with existing tools: web frameworks provide only the user interface,
while the substance of the software is in the backend algorithms and the offline data
processing.

**Use of programming languages.**

- **Python** implements the backend and the offline data processing: the scoped retrieval and
  the planning, evidence assembly and citation mapping of the AI chats; the hybrid search and
  aggregation over the Weaviate store; the annotation model (spans with character offsets,
  revisions, provenance and contextual embeddings) and its query engine; the integration with
  Topicer, including the selection of passages for the optimized mode; the MCP server; and the
  maintenance commands that build the corpus, embed and classify passages and derive the
  line-level page layout and passage anchors from OCR PAGE XML.
- **TypeScript** implements the browser application: the reader that aligns text and scan, the
  keyword-in-context annotation workspace with span editing and review, the streamed chat panels
  that turn citations into links to passages, and the charts of the search results. A typed API
  client is generated from the backend's OpenAPI schema.

The novelty lies in what is built in these languages, the methods and their combination, not in
the use of the languages or frameworks themselves.

**Requirements of the provider.** The software is available without registration at
<https://demo.semant.cz> (the public part: search, reading and AI chats over public documents).
The user manual is built into the application (*Help*) and is part of the repository
(`docs/user/`). The license terms are given in the section License. This document is the
technical documentation of the result.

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

BSD 3-Clause License

# Software and hardware requirements overview

The application runs on Linux servers with Docker; users only need a current web browser.

| Component | Requirement |
|---|---|
| Backend | Python 3.12 or newer; the exact package versions are locked in `semant_demo_backend/requirements-runtime.lock` |
| Frontend build | Node.js 22 and npm |
| Database | Weaviate 1.40 (vector and document store), run as a Docker container; an SQL database (SQLite by default) |
| Deployment | Docker Engine and Docker Compose; NVIDIA GPU with the NVIDIA container toolkit for the embedding service and for Topicer |
| Language models | An API key of an OpenAI-compatible provider (the deployed instance uses OpenRouter); Google Gemini and a local Ollama server are supported alternatives |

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
coordinates the work; adapters read and write the stores and call the providers.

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

Explore combines search, filters and visualizations. Every query is searched with **hybrid
search**, which fuses a text search (BM25, for names and exact expressions) with a vector search
(related ideas in other words, also across languages); the REST API and the MCP tools also offer
text-only and vector-only search. Results are shown as **Passages** or as
**Documents** ranked by their best passages. Filters on bibliographic metadata (year, title,
library, language) and on passage attributes (language, text type and other classifications)
are shared by the results, the charts, the chats and the MCP tools, so all of them describe the
same population; the applied search is part of the page address. Optional AI functions are
titles and summaries of results and the AI Chat panel.

# Document reader

The document reader shows a document's text, with its annotations, beside its page scans. Where
PAGE XML layout data of the OCR is available, the text and the scan correspond line by line:
selecting text highlights its lines on the scan and the other way round. A document is opened in
one of two views: the public view (read-only, available without signing in for public
documents) and the collection view, which adds the collection's annotations, tags and AI
functions. Language tools in the right sidebar translate a selected passage and read text aloud
(speech synthesis by a hosted model, with a choice of model and voice).

# AI chats and summaries

The application has several AI chats, each answering from a fixed scope. The **Search chat**
answers from the selected results or all results of a search, the **document chat** from one
document (optionally focused on a text selection or an open annotation), the **collection chat**
from a collection's passages and facts, the **span discussion** from one annotation with its tag
and surrounding text, and the **Chat assistant** from the public documents of the corpus.
Summaries cover the first results of a search or the beginning of a document.

All chats follow the same rules: the server reads every source itself (the browser sends only
ids and the conversation), the scope never widens silently, no conversation is stored on the
server, and every citation opens the passage it refers to. A small scope is given to the model
whole. For a larger one, one planning call chooses up to three searches or a part of the
document within the scope, and the found passages with their neighbours are fitted into an
evidence budget; at most two model calls are made per question. The Chat assistant can instead
use one of the configurable RAG pipelines (Basic, Adaptive and Agentic RAG).

The chats are the first step towards an assistant that works in the application together with
the researcher. Today the assistants search within their scope and answer from what they find.
The direction of the project is an assistant that also acts in the interface and on collection
data: it runs searches, applies filters, organises evidence in collections and proposes or
revises annotations, with every change shown to the researcher and applied only after approval.

# Collections and annotations

A **collection** is a research workspace. Its owner adds documents or passages from Explore,
uploads private plain-text documents (embedded by the self-hosted embedding service) and shares
the collection; members may read and annotate. A **tag** defines a phenomenon of interest (name,
definition, examples), an **annotation** marks a span of a passage with a tag and keeps its
provenance and edit history, and **attributes** are user-defined properties of annotations
(e.g. sentiment, role).

The **annotation workspace** lists a collection's annotations as aligned lines (keyword in
context), filtered, sorted or ranked by semantic similarity, with statistics, bulk review,
boundary editing and export. **AI suggestions** propose new annotations of chosen tags using
Topicer, over a whole document, its most relevant passages or a selection; the user confirms or
rejects each proposal. Each collection's annotations are stored in their own Weaviate tenant.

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

# References

1. M. Kostelník, M. Hradiš, M. Dočekal. CzechTopic: A Benchmark for Zero-Shot Topic Localization
   in Historical Czech Documents. arXiv:2603.03884, 2026. <https://arxiv.org/abs/2603.03884>
2. M. Kostelník, K. Beneš, M. Hradiš. TextBite: A Historical Czech Document Dataset for Logical
   Page Segmentation. In: Document Analysis and Recognition – ICDAR 2025 Workshops, Springer,
   2025, pp. 124–140. <https://arxiv.org/abs/2503.16664>
