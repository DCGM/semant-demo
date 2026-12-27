# Deployment & Configuration

This document is the backend configuration reference and describes a manual standalone setup.
The Docker Compose stacks, CI/CD, previews, Topicer deployment and server setup are documented in
[deploy/README.md](../deploy/README.md). Its
[runner installation layout](../deploy/README.md#runner-installation-layout) is the canonical
reference for the self-hosted runners' on-server paths. For local development (the seeded local
application started with `make dev-up`, and the optional advanced snapshot workflow), see
[DEVELOPMENT.md](DEVELOPMENT.md).

## Prerequisites

| Component | Version | Notes |
|---|---|---|
| Python | ≥ 3.12 | Backend and embedding service |
| Node.js | 22.23.4 | Frontend build (`semant_demo_frontend/.nvmrc`; `package.json` engines allow any 22) |
| Docker + Docker Compose | Latest | Weaviate container |
| GPU (optional for standalone setup) | CUDA-capable | Required for the deployed Qwen embedder and GPU-based Topicer configurations |
| Ollama | Latest | If using local LLM models |

## Service Ports (Defaults)

| Service | Port | Protocol |
|---|---|---|
| Weaviate HTTP | 8080 | REST |
| Weaviate gRPC | 50051 | gRPC |
| Legacy Embedding Service (standalone) | 8001 | HTTP |
| Topicer API (separate service) | 8089 | HTTP |
| Backend API | 8000 | HTTP |
| Frontend (dev) | 9000 | HTTP |
| Ollama | 11434 | HTTP |

---

## Docker / Production Deployment

For server deployments, use the compose files in `deploy/` instead of the manual steps below; see [deploy/README.md](../deploy/README.md). CI/CD deploys production from a `v*.*.*` tag on `main`, a persistent `test-main` instance from `main`, and an ephemeral preview per PR (deployed even when checks fail, with separate preview credentials).

The backend image installs `semant_demo_backend/requirements-runtime.lock` with `--require-hashes`: the same Python package versions that CI tests, with no resolution at build time (see [CONTRIBUTING.md](../CONTRIBUTING.md) for updating the locks). To audit a running instance, run `docker compose -p <project> -f <compose file> exec app python -m pip freeze --user` and compare it with the lock. The lock does not freeze the floating `python:3.12` / `python:3.12-slim` base images (OS packages and patch release). Production uses a pinned vLLM image and model revision for Qwen embeddings ([deploy/README](../deploy/README.md#qwen-embedding-service-385)), not the legacy `deploy/Dockerfile.embedder` (which still installs unpinned requirements). Topicer is built separately from a pinned upstream release tag with independently resolved dependencies ([Topicer deployment](../deploy/README.md#topicer)); it is not covered by the backend lock.

CI deployment-image caching and its operational caveats are documented in
[deploy/README.md](../deploy/README.md#docker-image-build-cache-for-deployment-jobs).

### Frontend build toolchain

The `node-build` stage of `deploy/Dockerfile` uses a Node image pinned by patch release and multi-architecture digest (npm is the version bundled with it), and the `quasar` command from `@quasar/app-vite` in `package-lock.json`, not a global CLI (#261). The CI *Frontend checks* job runs in the same image and ends with the production `npx quasar build`.

To upgrade Node, in one reviewed PR (a major version also needs `@quasar/app-vite` and Vite support): get the digest with `docker buildx imagetools inspect node:<version>-bookworm`, then update the `FROM` line in `deploy/Dockerfile`, the *Frontend checks* image in `.github/workflows/ci-cd.yml`, `semant_demo_frontend/.nvmrc` and the Node row above.

---

## Manual Standalone Setup

This section builds a standalone environment from scratch, e.g. to construct a corpus database
on a server. It is not needed for development: run the application locally with the seeded
environment (`make dev-up`, [DEVELOPMENT.md](DEVELOPMENT.md#1-quick-start-the-seeded-local-application)),
which also covers test-owned stores. Working against a copy of real data is the separate,
explicitly authorized [snapshot workflow](DEVELOPMENT.md#5-advanced-an-authorized-realistic-snapshot).

Start each numbered step below from the repository root; its initial `cd` is relative to
that root. Code blocks within one step continue in that step's directory. Return to the
repository root before starting another step or following the linked ingestion runbook.

### 1. Weaviate

Start a Weaviate. It starts empty, and **no supported command creates the application's
collections** (`Chunks`, `Documents`, `UserCollection`, ...): the canonical schema definition
and its check are still open ([#128](https://github.com/DCGM/semant-demo/issues/128), with the
deployment preflight [#176](https://github.com/DCGM/semant-demo/issues/176)). A standalone
corpus database therefore starts from an existing store with the schema in place, for example a
restored `backup-filesystem` backup or an offline copy of the data directory, used with
explicit authorization. `weaviate_utils/build_db/create_schema.py` is a legacy script that
first drops every application collection; it is not a supported bootstrap
([weaviate_utils/README](../weaviate_utils/README.md)). The development and test stores build
their schema from test fixtures, which are not a production schema either.

```bash
cd weaviate_utils
docker compose up -d
```

Data is persisted to `./weaviate_db`. The compose file enables anonymous access and configures
HNSW indexing. It pins Weaviate **1.40.12**, the version of the deployments, the test stores and
the local development environment.

To verify:

```bash
curl http://localhost:8080/v1/.well-known/ready
```

It publishes the default ports 8080/50051, which a running snapshot Weaviate also uses; the
development Weaviate of `make dev-up` uses 8180/50151 and does not conflict.

### 2. Data Ingestion

Add chunks with the append-only import `python -m semant_demo.maintenance.chunk_ingest`
into the existing collections, then fill the document metadata and the derived data. Follow the
[ingestion runbook](INGESTION_RUNBOOK.md), which orders the steps, scopes document-based
operations to the import's document list and lists the checks. Embedding and classification
can also process eligible older chunks: they require explicit authorization of that broader
selection before execution. The commands, input format and safety rules are in
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#chunk-import-chunk_ingest-313). The import never
creates the schema: it refuses a missing collection, property or type before any write.

The supported schema commands only add properties to existing collections (`entity_schema --apply`
also creates the `Entity`, `Mention` and `EntityImport` collections):
`classification_provenance_schema --apply` (before the first import),
`chunk_summary_schema --apply` and `metadata_sync --add-library-property`; `chunk_year --write`,
`chunk_document_public --write` and `chunk_have_vector --write` declare their own property when
it is missing. The multi-tenant `Annotation` collection is created by
the [annotation migration](DATA_MAINTENANCE.md#annotation-migration-annotation_migration-327).

A store whose search filters on chunk visibility needs `Chunks.documentPublic` declared,
backfilled and audited before that application is deployed
([rollout order](DATA_MAINTENANCE.md#document-visibility-on-chunks-chunk_document_public-793)).

### 3. Embedding Service

This runs the **former** Gemma service, which `configs/search_vectors_gemma.yaml` and `configs/annotation_vector_gemma.yaml` target (select them with `SEARCH_VECTORS_CONFIG` / `ANNOTATION_VECTOR_CONFIG`). The deployed embedder, and the default configuration, is Qwen3-Embedding-0.6B on vLLM ([deploy/README](../deploy/README.md#qwen-embedding-service-385)): `configs/search_vectors_qwen.yaml` (adjust its `base_url` outside the deployment).

```bash
cd embedding_service
pip install -r requirements.txt
# Optionally set model:
export GEMMA_MODEL="BAAI/bge-multilingual-gemma2"
python run.py
```

Runs on port 8001. First startup downloads the model (~4 GB). GPU is recommended for reasonable latency.

### 4. Ollama (for local LLM)

```bash
# Install Ollama: https://ollama.ai
ollama pull gemma3:12b
ollama serve
```

`OLLAMA_URLS` accepts a comma-separated list, but only the first URL is used; a tier in `configs/llm_models.yaml` may also set its own endpoint.

### 5. Backend

```bash
cd semant_demo_backend
pip install --require-hashes -r requirements-runtime.lock
python run.py
```

`run.py` starts `uvicorn` in reload mode on `PORT` (8000) for local development. The Docker image runs `python -m uvicorn semant_demo.main:app --host 0.0.0.0 --port $PORT` without the reloader. On startup the application:
1. Creates missing SQL tables (`user`, `rag_user_feedback`, the LLM quota ledger `llm_quota_day`, `llm_quota_operation`, `llm_quota_call`, and `annotation_tenant_activity`); existing tables and rows are kept
2. Connects to Weaviate (startup fails if it is not ready) and logs an error when the multi-tenant `Annotation` collection does not exist; it never creates or migrates it ([annotation migration](DATA_MAINTENANCE.md#annotation-migration-annotation_migration-327))
3. Loads all RAG configurations from `RAG_CONFIGS_PATH` (default `configs/rag/demo_configs/*.yaml`)
4. Mounts static files from `STATIC_PATH` if the directory exists

### 6. Frontend

#### Development

```bash
cd semant_demo_frontend
npm ci
npx quasar dev
```

#### Production Build

```bash
npx quasar build
```

Output goes to `dist/spa/`. To serve from the backend, copy to the backend's `STATIC_PATH`:

```bash
cp -r dist/spa/* ../semant_demo_backend/static/
```

The backend's `main.py` will auto-mount the directory and serve the SPA.

#### Frontend Environment

Set `BACKEND_URL` environment variable before building to point to your backend:

```bash
BACKEND_URL=https://your-server.example.com npx quasar build
```

If unset, `quasar.config.js` uses `http://localhost:8000`, which only suits local development. Every API request (generated client and NDJSON streams) goes to `BACKEND_URL` + `/api/...` (`src/shared/api/config.ts`).

---

## Environment Variables Reference

### Backend (`semant_demo_backend`)

`semant_demo/config.py` reads these once at startup. Paths default to files inside the
`semant_demo` package. Docker deployments set them in `deploy/.env` (templates:
`deploy/.env.example`, `deploy/.env.test.example`).

| Variable | Default | Description |
|---|---|---|
| `WEAVIATE_HOST` / `WEAVIATE_REST_PORT` / `WEAVIATE_GRPC_PORT` | `localhost` / `8080` / `50051` | Weaviate endpoint |
| `EMBEDDING_SERVICE_HOST` / `EMBEDDING_SERVICE_PORT` | `embedding-service` / `8001` | Embedding service endpoint |
| `SQL_DB_URL` | `sqlite+aiosqlite:///tasks.db` | The application's SQL tables (accounts, allowance ledger, attributes, saved filters and others: [DATABASE](DATABASE.md#sqlite-schema)); the default is `tasks.db` in the working directory (the name is historical). The app Compose files set `sqlite+aiosqlite:////app/sql_data/tasks.db`, in the mounted instance directory that also holds the rollback journal ([deploy/README](../deploy/README.md#sqlite-database-directory-406)) |
| `JWT_SECRET` | placeholder | **Must be overridden** with a long random string outside local development; tokens are valid for 7 days |
| `ALLOWED_ORIGIN` | `http://localhost:9000` | CORS origin of the frontend |
| `PORT` | `8000` | Listen port of `run.py` and of the Docker image's uvicorn |
| `STATIC_PATH` | `./static` | Built frontend served by the backend when the directory exists |
| `PAGE_ASSETS_DIR` | (empty) | Page asset store: page scans, layout files, thumbnails and page manifests ([PAGE_LAYOUT](PAGE_LAYOUT.md#page-asset-store-and-reads-541)). Empty: every document is text-only. Read-only for the application; the import (#542) writes it. Both Compose files (test and production) set it to their read-only mount of `PAGE_ASSETS_PATH` ([deploy/README](../deploy/README.md#page-asset-store-594)) |
| `LOG_LEVEL` | `INFO` | Python and OTLP log level |
| `LLM_MODELS_CONFIG` | `configs/llm_models.yaml` | Server-side model, reasoning profile, temperature support, price estimate (or `local_rate` of a self-hosted tier), permitted feature tiers and per-feature limits ([AI_SERVICES.md](AI_SERVICES.md#operations-and-limits)). Shipped tiers use OpenRouter; see [the October 2026 review](archive/reports-2026/LLM_MODEL_SELECTION_2026-10.md). |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | `120` / `1` | Timeout and SDK retries of one LLM provider request (Ollama does not retry) |
| `OPENAI_API_KEY` / `OPENAI_API_URL` | empty / `https://openrouter.ai/api/v1` | **OpenRouter key and endpoint required by all shipped LLM tiers.** The adapter is OpenAI-compatible; override the endpoint only when custom models/credentials support it. |
| `TTS_MODELS_CONFIG` | `configs/tts_models.yaml` | Read aloud (#350): the allowed OpenRouter speech models, their languages and preset voices, output formats and listed prices ([AI_SERVICES.md](AI_SERVICES.md#speech-read-aloud)). Uses `OPENAI_API_KEY` / `OPENAI_API_URL`. |
| `TTS_TIMEOUT_SECONDS` / `TTS_SEGMENT_CHARS` / `TTS_FIRST_SEGMENT_CHARS` | `60` / `600` / `250` | Timeout of one synthesis request; longest segment synthesized at once, and the shorter first segment of a playback |
| `TTS_FINGERPRINT_KEY` | derived from `JWT_SECRET` | Key of the HMAC fingerprints of synthesized text in speech telemetry; set it to keep fingerprints comparable when `JWT_SECRET` changes |
| `OLLAMA_URLS` | `http://localhost:11434` | Default endpoint of `ollama` tiers (only the first URL is used) |
| `GOOGLE_API_KEY` | empty | Key of `google` tiers |
| `RAG_CONFIGS_PATH` | `configs/rag/demo_configs` | Directory of the RAG configurations offered to users |
| `LLM_QUOTA_GUEST_DAILY_USD` / `LLM_QUOTA_ACCOUNT_DAILY_USD` | `0.25` / `1.00` | Daily (UTC) LLM allowance of a guest and of a signed-in account, in USD-equivalent estimates, not a bill; provisional test values ([AI_SERVICES.md](AI_SERVICES.md#daily-allowance)). Must be positive |
| `LLM_QUOTA_NEAR_LIMIT_RATIO` | `0.8` | Share of the allowance used from which `GET /api/quota` reports `near_limit` |
| `LLM_QUOTA_GUEST_COOKIE_DAYS` / `LLM_QUOTA_GUEST_COOKIE_SECURE` | `30` / https `ALLOWED_ORIGIN` | Lifetime of the guest identity cookie (`semant_guest`); whether it is sent over HTTPS only |
| `RAG_HISTORY_LIMIT` | `20` | Most recent RAG/Explain chat history messages sent to the model |
| `SEARCH_SUMMARIZER_CONFIG` | `configs/search_summarizer.yaml` | Summary prompts, fallbacks, options, results-summary length levels (`gen_results_summary_lengths`, #360) and `max_generated_results` (results of one search that get titles and per-result summaries) |
| `DOCUMENT_SUMMARIZER_CONFIG` | `configs/document_summarizer.yaml` | Document summary prompts, options, `chunk_limit` (at most 200, and within the `document_summary` input limit: about 40 at the default) and length levels (`gen_summary_lengths`, #360); loaded on the first summary. Its fallback text is unused since #651 (a failed summary is an error) |
| `SEARCH_FILTERS_CONFIG` | `configs/search_filters.yaml` | Search filters ([SEARCH_FILTERS.md](SEARCH_FILTERS.md)) |
| `SEARCH_PASSAGES_LIMIT` | `1000` | Most ranked passages one Search ranks, once, and then reads page by page (`POST /api/search/passages`, #605, #611); 1 to 9999 (a search ranks the limit + 1 to tell whether the limit cut it, within Weaviate's `QUERY_MAXIMUM_RESULTS` of 10000), reported to the page as the retrieval limit; each search ranks this many ids, Load more none (hybrid at 1000: about 200 ms on production, at 2000 about 370 ms) |
| `SEARCH_HYBRID_ALPHA` | `0.75` | Vector weight of hybrid Passages, of the chunk ranking of Documents and of the MCP search tools when a request gives none (#892; 1 vector only, 0 BM25 only; [EXPLORATION.md](EXPLORATION.md#rank-once-then-read-by-id)). A number from 0 to 1; anything else stops the backend at startup. Read at startup: recreate the backend container (`docker compose up -d`) after changing it, and set it on a deployment through `deploy/.env*.example` in a PR. The best value depends on the embedding model: rerun the search benchmark ([SEARCH_BENCHMARK.md](SEARCH_BENCHMARK.md)) when the model changes. `0.5` restores the earlier ranking. Not used by legacy `POST /api/search`, RAG, the chats or annotation search |
| `SEARCH_DOCUMENTS_METADATA_LIMIT` | `1000` | Most documents a text-query document search ranks by their metadata (title, subtitle, authors, publisher; `POST /api/search/documents`, #607); 1 to 9999 (it reads the limit + 1); reported as `retrieval.metadata_limit` |
| `SEARCH_DOCUMENTS_CHUNK_LIMIT` | `2000` | Most chunks a text-query document search ranks to find the documents matching by text, each document by its best chunk (#607); 1 to 9999; reported as `retrieval.chunk_limit`. Hybrid ranking at 2001 on production: about 250 ms median, 1 170–1 600 distinct documents; with a chunk filter, which goes through the document reference, 1.4–1.9 s; fewer distinct documents than chunks, since a document can hold several of the best chunks |
| `DOCUMENT_CHAT_WHOLE_MAX_CHUNKS` | `100` | Document chat (#843): a document with at most this many chunks in the collection is sent to the model whole, when it also fits the input limit beside the history budget; 0 to 200 |
| `DOCUMENT_CHAT_EVIDENCE_TOKENS` | `10000` | Document chat: most tokens of passages chosen for a question (search hits with neighbours, or a range at a position) when the document is not sent whole; 1000 to 40000 |
| `DOCUMENT_CHAT_HISTORY_TOKENS` | `8000` | Document chat: most tokens of earlier turns sent with a question, newest exchanges first; 0 to 40000 |
| `SEARCH_CHAT_WHOLE_MAX_RESULTS` | `20` | Search chat (#931): at most this many results (or selected results) are sent to the model whole, the first that fit; a question about more searches within them; 1 to 100 |
| `SEARCH_CHAT_EVIDENCE_TOKENS` | `10000` | Search chat: most tokens of results chosen for a question (hits with their neighbours, or the best-ranked results) when they are not sent whole; 1000 to 40000 |
| `SEARCH_CHAT_HISTORY_TOKENS` | `8000` | Search chat: most tokens of earlier turns sent with a question about many results, newest exchanges first; 0 to 40000 |
| `COLLECTION_CHAT_EVIDENCE_TOKENS` | `10000` | Collection chat (#247): most tokens of passages and collection facts chosen for a question (the facts at most half beside a search); 1000 to 40000 |
| `COLLECTION_CHAT_HISTORY_TOKENS` | `8000` | Collection chat: most tokens of earlier turns sent with a question, newest exchanges first; 0 to 40000 |
| `ASSISTANT_CHAT_EVIDENCE_TOKENS` | `10000` | Chat assistant's Standard (#991): most tokens of public passages found for a question (hits with their neighbours); 1000 to 40000 |
| `ASSISTANT_CHAT_HISTORY_TOKENS` | `8000` | Chat assistant's Standard: most tokens of earlier turns sent with a question, newest exchanges first; 0 to 40000 |
| `SEARCH_VECTORS_CONFIG` | `configs/search_vectors_qwen.yaml` | Weaviate named vectors Search and RAG may query, their query embedding and the default ([EXPLORATION.md](EXPLORATION.md#rank-once-then-read-by-id), the file's comments); validated at startup. List a vector only after it is populated in the chunk collection |
| `ANNOTATION_VECTOR_CONFIG` | `configs/annotation_vector_qwen.yaml` | Contextual vector of span annotations (#328): its `id`, Weaviate `target_vector`, input template and embedding ([COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md#derived-data-and-revisions)); validated at startup; empty configures none. Used only once the annotation collection has the vector ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-derived-data-annotation_enrichment-328)) |
| `EMBEDDING_API_KEY` | (empty) | Bearer key sent to the OpenAI-compatible embedding endpoints of search vectors; empty sends none |
| `TOPICER_URL` / `TOPICER_CONFIG_NAME` / `TOPICER_TIMEOUT` | `http://topicer:8089` / `llm-openrouter` / `600` | External Topicer span-proposal service; deployed separately. One Topicer serves production and all test instances; it reads no database (#792) ([Topicer deployment](../deploy/README.md#topicer)) |
| `TOPICER_MAX_CHUNKS_PER_TAG` | `40` | Most candidate chunks one optimized AI suggestion run sends to Topicer per tag, ranked by semANT (#792; backend policy; the frontend reads it from document stats for its size warning). Integer from 1 to 200 (each candidate is a paid Topicer call); the backend refuses to start otherwise |
| `TOPICER_RESERVE_USD_PER_CHUNK` | `0.005` | Daily-allowance reservation for one Topicer chunk evaluation (a thorough or optimized call); unknown Topicer usage is charged at least this. Must be positive ([AI_SERVICES.md](AI_SERVICES.md#daily-allowance)) |
| `ANNOTATION_TENANT_TOUCH_SECONDS` | `60` | How often (at most, per tenant and process) a use of a collection's annotation tenant is recorded in `annotation_tenant_activity`; long operations repeat it at this interval |
| `ANNOTATION_TENANT_IDLE_SECONDS` / `ANNOTATION_TENANT_DEACTIVATION_ENABLED` | `3600` / `false` | Idle time after which `maintenance.annotation_tenants deactivate-idle` deactivates a tenant, and whether it may (keep `false` until rehearsed, [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-tenants-annotation_tenants-327)) |
| `SPAN_CHAT_TEMPERATURE` / `SPAN_CHAT_MAX_TOKENS` | `0.4` / `1024` | Span discussion replies (`span_chat` tier; the tokens are capped by its `max_output_tokens`) |
| `ANNOTATION_CHAT_TEMPERATURE` / `ANNOTATION_CHAT_MAX_TOKENS` | `0.3` / `1536` | Annotation-set discussion replies (#978, `annotation_chat` tier) |
| `ANNOTATION_CHAT_INPUT_CHARS` / `ANNOTATION_CHAT_MAX_ANNOTATIONS` / `ANNOTATION_CHAT_CONTEXT_CHARS` / `ANNOTATION_CHAT_TEXT_CHARS` / `ANNOTATION_CHAT_HISTORY_LIMIT` / `ANNOTATION_CHAT_HISTORY_CHARS` | `40000` / `150` / `160` / `4000` / `12` / `24000` | Evidence of one annotation-set question: characters, annotations at most, stored context per side, one annotation's text at most (a longer one is shortened, marked and counted) (a larger set is sampled and the answer says so); messages and characters of history sent (newest first). Together about 17,000 estimated tokens, below the `annotation_chat` input limit (24,000) |
| `ANNOTATION_CHECK_TEMPERATURE` / `ANNOTATION_CHECK_MAX_TOKENS` | `0.0` / `2048` | Quality check batches (#980, `annotation_check` tier) |
| `ANNOTATION_CHECK_MAX_ANNOTATIONS` / `ANNOTATION_CHECK_BATCH_SIZE` / `ANNOTATION_CHECK_CONTEXT_CHARS` / `ANNOTATION_CHECK_TEXT_CHARS` | `200` / `20` / `160` / `1500` | Annotations one check reviews at most (more need the first ones or a sample), annotations per model call, stored context per side and one annotation's text at most (longer: shortened and marked) |
| `SPAN_CHAT_CONTEXT_CHARS` / `SPAN_CHAT_HISTORY_LIMIT` | `1500` / `20` | Context window around the span; chat messages forwarded |
| `CORPUS_OVERVIEW_MAX_AGE` | `600` | Seconds the computed unfiltered corpus counts (`/api/analytics/corpus/overview`, and `/api/analytics/corpus/distributions` without filters) are served again before they are recomputed; `0` computes them on every request; filtered counts are never cached |
| `FEEDBACK_LOG_PATH` | `semant_demo/feedback.log.jsonl` | JSONL file receiving in-app feedback. An empty value means the default. Deployed instances use `/app/feedback/feedback.log.jsonl`, a host directory mounted from the instance data ([deploy/README](../deploy/README.md#in-app-feedback-storage)) |
| `FEEDBACK_WEBHOOK_URL` | empty | Optional webhook that also receives in-app feedback |
| `MCP_ENABLED` | `false` | Serve the public read-only MCP endpoint at `/mcp` (#635); `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`, `MCP_TOOL_TIMEOUT_SECONDS` (`30`) and `MCP_MAX_CONCURRENT_SEARCHES` (`4`) bound it ([MCP.md](MCP.md#endpoint-and-configuration)) |
| `OTEL_ENABLED`, `OTEL_*`, `DEPLOYMENT_ENVIRONMENT` | off | Telemetry export; see [OBSERVABILITY.md](OBSERVABILITY.md#runtime-configuration) |

A tier whose provider has no key refuses calls before sending them. `PRODUCTION` is read but
not used. `LANGCHAIN_API_KEY` in the `.env` templates is not read by the application; LangChain
uses it only if LangSmith tracing is enabled (`LANGCHAIN_TRACING_V2`), which would send
prompts and texts to LangSmith. `SQL_DB_PATH` and the build arguments are used by Docker
Compose only ([deploy/README.md](../deploy/README.md#environment-variables)).

### Embedding Service (former Gemma service)

| Variable | Default | Description |
|---|---|---|
| `GEMMA_MODEL` | `BAAI/bge-multilingual-gemma2` | Sentence-transformer model name |

---

## Debugging

### Backend

- Run with `uvicorn` reload mode (default in `run.py`, not used by the Docker image): changes auto-reload
- FastAPI auto-generates interactive docs at `http://localhost:8000/docs` (Swagger) and `http://localhost:8000/redoc`
- Enable debug logging with `LOG_LEVEL=DEBUG` (RAG pipeline progress is logged at `DEBUG`)
- Check Weaviate connectivity: `curl http://localhost:8080/v1/.well-known/ready`
- Inspect DB state: `python weaviate_utils/inspect_chunks.py` / `inspect_documents.py`

### Frontend

- Vue DevTools browser extension for component/store inspection
- Quasar dev mode includes HMR and source maps
- Network tab to inspect API calls and responses

### RAG Debugging

- Each RAG config can be tested independently by sending requests to `POST /api/rag/chat` (`{"rag_id": …, "question": …}`; the answer streams as NDJSON) with the config's `id`
- `python -m semant_demo.features.rag.run_demo` runs one configuration without the application (it calls the configured Weaviate, embedding service and providers)
- Route tests use the `TestRag` class (a fixed answer, no retrieval or model calls)

### AI Suggestion Debugging

- Suggestion runs are request-scoped NDJSON streams (`/api/ai/suggest_spans/*`); the last line is an `end` event with the outcome and counts (saved, rejected, failed saves, provider failures). A stream without it was interrupted.
- Saved suggestions are ordinary `auto` spans; reload them with `GET /api/tag_spans?collection_id=...`.

---

## Production Considerations

1. **No reload mode** — `run.py` runs uvicorn with `reload=True` for development; outside Docker run `uvicorn semant_demo.main:app` instead, as the image does
2. **Configure CORS** — set `ALLOWED_ORIGIN` to your actual frontend domain
3. **Use HTTPS** — put a reverse proxy (nginx, Caddy) in front of the backend
4. **One backend process** — annotation edit-version checks and vector writes are serialized only within one process ([ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md)); the LLM quota ledger's admissions are atomic across SQL connections ([DATABASE.md](DATABASE.md#sqlite-schema))
5. **Weaviate backups** — use Weaviate's backup API or snapshot the `weaviate_db` volume; production uses a daily host cron job with weekly full and daily incremental `backup-filesystem` backups and chain-aware retention ([deploy/README](../deploy/README.md#weaviate-backup-469))
6. **A store still on `Span`** — releases since #327 read and write annotations only in `Annotation`. Production and the shared test store are migrated; any other store whose annotations are only in the legacy `Span` collection (an older backup, for example) needs the operator-run [migration](DATA_MAINTENANCE.md#cutover-of-a-store-still-on-span) during a write pause before such a release runs on it; otherwise annotations appear empty and cannot be saved
7. **Weaviate segment cleanup** — `PERSISTENCE_LSM_SEGMENTS_CLEANUP_INTERVAL_HOURS: "24"` (both database compose files) rewrites each replace-bucket segment (`lsm/objects`) without superseded object versions at most once per 24 h per segment. Every merge update rewrites the whole object, and compaction merges only same-level segments, so without it a bulk update such as a backfill can leave tens of GiB of old versions (#793: 127.7 GB `Chunks` `lsm/objects` with about 50 GB live). Weaviate cleans a segment only when newer segments total at least 10% of its size and never the newest one; each rewrite needs free disk for a temporary copy of the segment.
8. **SQLite backups** — back up `tasks.db` (users, feedback, LLM quota, AI run history, attribute definitions and change records, saved filters) separately, and restore it together with Weaviate; production uses a daily host cron job with `sqlite3 .backup` ([deploy/README](../deploy/README.md#sqlite-backup-399))
9. **Embedding service** — the deployed embedder is Qwen3-Embedding-0.6B on vLLM (`deploy/docker-compose.embedder.yml`, #385), reached through an `openai` search vector (`configs/search_vectors_qwen.yaml`); settings and cutover order: [deploy/README](../deploy/README.md#qwen-embedding-service-385). `EMBEDDING_SERVICE_HOST` / `EMBEDDING_SERVICE_PORT` locate the former Gemma service (`embedding_service/`, the `embedding_service` provider of `search_vectors_gemma.yaml` and `annotation_vector_gemma.yaml`).
10. **MCP rate limit** — Traefik limits `/mcp` (the public MCP endpoint, #635) to an average of 60 requests per minute per client IP, with bursts of 30; more get 429 from the proxy. A separate router with a `ratelimit` middleware in the app's Compose labels (`<router>-mcp`) does this, so the rest of the host is unlimited. The counters live in Traefik's memory, and clients behind one NAT share a quota. Traefik terminates TLS on the public address, so the remote address is the client; if a proxy or CDN is ever put in front, the middleware needs a `sourceCriterion`. The numbers are set in both `deploy/docker-compose.app.yaml` and `deploy/docker-compose.app-test.yml`.
11. **An existing Weaviate store** — before deploying against one, compare its property types (document metadata especially) with what the release expects; the application never rewrites or resets shared data to make them fit. Automatic schema validation is open work ([#128](https://github.com/DCGM/semant-demo/issues/128), [#176](https://github.com/DCGM/semant-demo/issues/176)). The shared test and local/CI `Documents` and `Chunks` schemas were aligned with production in October 2026 (run records on [#496](https://github.com/DCGM/semant-demo/issues/496), declared properties in [DATABASE](DATABASE.md#weaviate-schema)); that record is history, not proof of a live store's current schema, so compare before every deployment
