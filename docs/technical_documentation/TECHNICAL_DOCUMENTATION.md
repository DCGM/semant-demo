# Purpose and research context

Quezio is a software environment developed within the semANT project for investigating and
supporting AI-assisted research on historical document collections. Historians, literary
scholars, art historians, digital humanists, librarians and students use it to discover
sources, read and interpret documents, create annotations and analyse collected evidence.
These activities are available through a web application without requiring programming or
machine-learning expertise.

The project investigates how information retrieval, automatically derived metadata,
document viewing, qualitative annotation and AI assistance can be combined into effective
research workflows. Historical material presents particular challenges: OCR inaccuracies,
historical and multilingual language, heterogeneous document structures, and research
questions whose relevant concepts may be expressed through many different words.
Researchers also need to inspect the original sources and distinguish their interpretations
from automatically generated information.

Quezio serves both as a functioning research application and as an environment for
developing, testing and refining approaches to these problems. It enables the project to
examine how AI methods behave on historical material, how their results support concrete
research tasks, and how researchers can inspect, correct and reuse those results.

# Research contribution and design

The innovation of Quezio lies in the design and implementation of interconnected methods of
working with historical sources. Its architecture and user interactions connect exploration
of a large corpus with close reading, researcher-defined annotation and AI assistance.
Material found during one activity becomes available for subsequent interpretation,
annotation and analysis within the same research environment.

The software develops this approach in four principal areas.

**Corpus exploration through retrieval and derived information.** Quezio combines lexical
and semantic retrieval with bibliographic metadata, automatically derived passage
attributes, filtering and visual exploration. Researchers can investigate material through
both its wording and its meaning, then refine their investigation using information such
as publication period, language and text type. The design supports investigation of how
retrieval methods and derived information can work together to help researchers discover
relevant sources and compare selected material.

**Source-oriented reading with integrated AI assistance.** The document reader brings
together OCR text, page scans and their correspondence where layout information is
available. Translation, speech synthesis, summaries and contextual questions support
interpretation within this reading environment. Researchers can move between an
AI-assisted interpretation and the source text or scan they need to examine. The research
concerns how these forms of assistance should interact with source inspection and support
reading historical material.

**Researcher-defined annotation and analysis.** Collections provide a workspace in which
researchers define the phenomena they want to study, gather relevant material and mark
occurrences as text spans. AI proposes further annotations, which researchers can inspect,
revise, accept or reject. Annotation attributes, filtering, statistics and a
keyword-in-context (KWIC) view support comparison across documents. In this setting,
concordance analysis operates over occurrences of a researcher-defined concept expressed
in different words. The resulting annotations constitute structured research data that
can be reviewed, analysed and exported.

**Contextual AI assistance and interoperability.** AI assistance is integrated into
different research contexts, including search results, documents, collections and
individual annotations. The application uses the selected context to determine what
material is available to the assistant and reports the evidence used for an answer.
Its read-only Model Context Protocol (MCP) endpoint also makes public-corpus retrieval
and document access available to external AI clients. These mechanisms support work
with historical sources and research contexts through both the application interface
and external tools.

Together, these capabilities let researchers discover material, examine its sources,
formulate categories, obtain and review annotation proposals, compare occurrences and
use the resulting evidence to guide further investigation. The original software design
concerns the relationships between these activities, the representations they share and
the interaction between computational assistance and researcher judgement.

## Why the excluded categories do not apply

Quezio addresses research questions about how AI-assisted exploration, source inspection
and qualitative annotation can work together on historical material. The project develops
and tests a particular solution through its representation of sources and research data,
the selection of evidence for AI operations, and the interactions through which researchers
review and reuse annotation proposals. The contribution includes the design and
implementation of these mechanisms and their connections across the research workflow.

Established frameworks, retrieval methods and AI models provide components for this work.
The submitted result is the software design developed through this research and its
implementation in a functioning research environment. Its development therefore extends
beyond routine website construction, adding isolated functions to an existing application,
or applying an unchanged tool to a different dataset. This is the basis for distinguishing
Quezio from the excluded categories in the Ministry of Culture's definition of a software
result (R).

# Implementation approach

Quezio implements its own application data model and services for documents, passages,
collections, tags and annotation spans. These connect corpus retrieval and source inspection
with researcher-created data and AI operations. The architecture and implementation chapters
explain the mechanisms and design decisions through which these activities work together.

Python is used for the backend services and offline data-processing tools, including
retrieval, evidence selection, citation mapping, annotation management and preparation of
corpus data. TypeScript is used for the browser application, including search and exploration,
the document reader, annotation analysis and contextual AI panels. Separately deployed
services provide capabilities such as embeddings and annotation proposals.

The system builds on complementary research and software. Topicer provides annotation
proposals; the project's CzechTopic research [1] studies topic localization in historical
Czech documents. The corpus uses text transcribed from page scans with PERO-OCR [3–5].
The reader connects that text with page-layout information, while the project's TextBite
research [2] studies the segmentation of historical pages into units of text. These
components and research foundations support the research environment implemented in Quezio.

# Scope and related documentation

This document describes Quezio's research purpose, original software design, architecture
and implementation, together with instructions for deployment and operation. Instructions
for using the application are provided by its built-in **Help**, available through the
application navigation and at the [user manual](https://demo.semant.cz/#/help/getting-started).
The manual covers finding and reading sources, collections, annotations, AI assistance
and export. Planned capabilities are described separately under Further development.

# Usage overview

The interface provides Search and Explore, a document reader, research collections with an
annotation workspace, and AI chats and summaries. Collections can contain whole documents,
selected passages and privately uploaded text, and can be shared with collaborators.
A collection's passages, annotations and provenance can be exported as a ZIP of JSON files;
filtered annotations can also be exported as CSV or JSON. Corpus statistics and an in-app
feedback form complement the research tools.

![Search results](assets/01-search-results.png)

Figure 1. Search results for the query “Letadlo” shown as passages. Each result shows its document’s metadata, a link to the digital library and the passage’s classifications; the AI Chat panel on the right is scoped to the 1,000 best-ranked results.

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

- **Researcher control and source inspection.** Tags express the researcher's questions.
  AI proposes annotations that the researcher can review and revise. Search results,
  annotations and cited passages lead back to the source text and, where available, its scan.
- **Explicit research context.** A search result set, a collection and the evidence used
  for one AI answer have different scopes. The interface identifies the context of a request
  and reports how its evidence was selected and how much was used.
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

![Search visualizations](assets/02-search-visualizations.png)

Figure 2. Visualizations of the same search: the 1,000 ranked passages by publication year. The AI Chat panel shows a brief summary of the results whose citations [S1]–[S8] lead to the cited passages.

# Document reader

The document reader shows a document's text, with its annotations, beside its page scans. Where
PAGE XML layout data of the OCR is available, the text and the scan correspond line by line:
selecting text highlights its lines on the scan and the other way round. A document is opened in
one of two views: the public view (read-only, available without signing in for public
documents) and the collection view, which adds the collection's annotations, tags and AI
functions. Language tools in the right sidebar translate a selected passage and read text aloud
(speech synthesis by a hosted model, with a choice of model and voice).

![Document reader](assets/03-document-reader.png)

Figure 3. The document reader in the Text and scan view: the passage selected in the text is highlighted line by line on the page scan, and the right panel shows the document’s bibliographic metadata.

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

![Chat assistant](assets/04-chat-assistant.png)

Figure 4. The Chat assistant answering a question about petrol prices at the beginning of the twentieth century from the public corpus (Agentic RAG configuration); each statement cites the passage it comes from.

# Collections and annotations

A **collection** is a research workspace. Its owner adds documents or passages from Explore,
uploads private plain-text documents (embedded by the self-hosted embedding service) and shares
the collection; members may read and annotate. A **tag** defines a phenomenon of interest (name,
definition, examples), an **annotation** marks a span of a passage with a tag and keeps its
provenance and edit history, and **attributes** are user-defined properties of annotations
(e.g. sentiment, role).

![Tags and attributes](assets/05-tags-attributes.png)

Figure 5. The tags of a collection on its Tags & Attributes tab, each with a shorthand, colour, pictogram, definition and examples.

The **annotation workspace** lists a collection's annotations as aligned lines (keyword in
context), filtered, sorted or ranked by semantic similarity, with statistics, bulk review,
boundary editing and export. **AI suggestions** propose new annotations of chosen tags using
Topicer, over a whole document, its most relevant passages or a selection; the user confirms or
rejects each proposal. Each collection's annotations are stored in their own Weaviate tenant.

![Annotation workspace](assets/06-annotation-workspace.png)

Figure 6. The annotation workspace of a collection: annotations in keyword-in-context view with their review status, tag, source and year, filtered by tag, status, words or similar meaning.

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

# Further development

Further research and development investigates linked named entities and knowledge graphs
to connect people, places and other entities across historical sources and researcher-created
data. It also concerns AI assistants that participate in research tasks: running searches,
applying filters, organizing evidence in collections and proposing or revising annotations,
with changes shown to the researcher and applied after approval.

The same direction extends to external AI agents connected through MCP. The current endpoint
provides read-only access to the public corpus; future work concerns access to the researcher's
collections and annotations under the application's permission rules. These capabilities are
planned extensions of the implemented research environment.

# References

1. M. Kostelník, M. Hradiš, M. Dočekal. CzechTopic: A Benchmark for Zero-Shot Topic Localization
   in Historical Czech Documents. In: Document Analysis and Recognition – ICDAR 2026, Springer,
   2026, pp. 452–468. <https://doi.org/10.1007/978-3-032-36033-5_27>
2. M. Kostelník, K. Beneš, M. Hradiš. TextBite: A Historical Czech Document Dataset for Logical
   Page Segmentation. In: Document Analysis and Recognition – ICDAR 2025 Workshops, Springer,
   2025, pp. 124–140. <https://doi.org/10.1007/978-3-032-09368-4_8>
3. O. Kodym, M. Hradiš. Page Layout Analysis System for Unconstrained Historic Documents. In:
   Document Analysis and Recognition – ICDAR 2021, Springer, 2021.
4. M. Kišš, K. Beneš, M. Hradiš. AT-ST: Self-Training Adaptation Strategy for OCR in Domains with
   Limited Transcriptions. In: Document Analysis and Recognition – ICDAR 2021, Springer, 2021.
5. J. Kohút, M. Hradiš. TS-Net: OCR Trained to Switch Between Text Transcription Styles. In:
   Document Analysis and Recognition – ICDAR 2021, Springer, 2021.
