# deploy — Docker Compose service management

This folder holds the Docker Compose files, Dockerfiles and environment templates of the deployed stack (app, Weaviate, embedding service, Topicer) and documents CI/CD and server setup.

## Contents

| File | Purpose |
|---|---|
| `docker-compose.app.yaml` | Production app: backend + built frontend |
| `docker-compose.app-test.yml` | Test app for `test-main` and PR previews (CI/CD managed) |
| `docker-compose.database.yml` / `docker-compose.database-test.yml` | Weaviate for production / for all test instances |
| `docker-compose.embedder.yml` | GPU embedding service: Qwen3-Embedding-0.6B on vLLM (#385) |
| `docker-compose.topicer.yml` | Topicer service of all instances (#792), started manually with `update.sh` (CI/CD does not deploy it, but the app compose files require its external networks); see [Topicer](#topicer) |
| `Dockerfile.topicer` | Build of the Topicer API from a branch of [DCGM/topicer](https://github.com/DCGM/topicer) |
| `Dockerfile` | Multi-stage build of backend + frontend (`npm ci` and the committed generated API client, not regenerated) |
| `Dockerfile.embedder` | Build of the former Gemma embedding service (`embedding_service/`); no longer used by `docker-compose.embedder.yml` |
| `update.sh` | Named shortcuts for the `docker compose` commands below |
| `sqlite_backup.sh` / `semant-sqlite-backup.cron` / `test_sqlite_backup.sh` | Daily backup of the production `tasks.db` (host cron) and its tests; see [SQLite backup](#sqlite-backup-399) |
| `weaviate_backup.py` / `semant-weaviate-backup.cron` | Daily production Weaviate backup (weekly full, incremental in between) with chain-aware retention (host cron); see [Weaviate backup](#weaviate-backup-469) |
| `.env.example` / `.env.test.example` | Environment templates for production / test instances |

## Services

The stack is split across several compose files that are started independently and communicate via shared Docker networks:

| Compose file | Service | Network | Notes |
|---|---|---|---|
| `docker-compose.database.yml` | `weaviate` | `semant_demo_database` | Production Weaviate (REST :8080, gRPC :50051) |
| `docker-compose.database-test.yml` | `weaviate` | `semant_demo_test_database` | Shared Weaviate for **all** test instances (REST :8082, gRPC :50053) |
| `docker-compose.embedder.yml` | `qwen-embedder` | `semant_demo_embedder` | Single GPU embedder (vLLM) shared by **production, all test instances and the vector backfill** (`http://qwen-embedder:8000/v1`; host loopback port 8002) |
| `docker-compose.app.yaml` | `app` | `web`, `semant_demo_database`, `semant_demo_embedder`, `semant_demo_topicer` | Production app instance; own `$SQL_DB_PATH` directory (with `tasks.db` and `feedback/`) mounted at `/app/sql_data` |
| `docker-compose.app-test.yml` | `app` | `web`, `semant_demo_test_database`, `semant_demo_embedder`, `semant_demo_topicer` | One container per test instance (CI/CD managed); each has its own `$SQL_DB_PATH` directory (with `tasks.db` and `feedback/`) mounted at `/app/sql_data` |
| `docker-compose.topicer.yml` | `topicer` | `semant_demo_topicer` | Topicer shared by production and **all** test instances (`http://topicer:8089`; host loopback port 8089; GPU; reads no database, #792) |

**`SQL_DB_PATH`** (set by `.github/workflows/ci-cd.yml`; the directory, its `tasks.db` file and the `feedback/` directory must exist, see [SQLite database directory](#sqlite-database-directory-406) and [In-app feedback storage](#in-app-feedback-storage)):
- **Production:** `$SQL_DB_DIR` from the GitHub variables
- **Test:** a unique subdirectory per instance under `$SQL_DB_DIR_TEST`:
  - `test-main`: `${SQL_DB_DIR_TEST}/test-main`
  - `test-pr-{N}`: `${SQL_DB_DIR_TEST}/test-pr-${PR_NUMBER}`

## Requirements

- Docker Engine + Docker Compose plugin
- NVIDIA GPU + nvidia-container-toolkit (for the embedding service)

---

## Configuration

Before the first run, create `.env` from the template and fill in the values:

```bash
cp .env.example .env
```

### Environment Variables

The `.env` file holds the backend settings (reference: [DEPLOYMENT.md](../docs/DEPLOYMENT.md#backend-semant_demo_backend);
`.env.example` has the production values, e.g. `WEAVIATE_HOST=weaviate`) and these
deployment-only values:

| Variable | Example | Description |
|---|---|---|
| `REPO` / `BRANCH` | `https://github.com/DCGM/semant-demo.git` / `main` | Source cloned by the image build |
| `COMMIT` | _(empty)_ | Full commit SHA to build. CI sets it to the commit the deploy run is for and copies the Dockerfile, Compose file and `.env` template from that same commit, so a later push cannot change the deployed source. Production: the tagged commit; test-main: the pushed `main` commit (both after the required checks pass on it). PR previews: the PR head, while the PR checks run on GitHub's merge commit. Empty builds the current tip of `BRANCH` |
| `BACKEND_URL` | `https://demo.semant.cz` | Public backend URL baked into the frontend bundle at build time |
| `DOMAIN` | `demo.semant.cz` | Traefik Host rule |
| `SQL_DB_PATH` | `/mnt/ssd2/semant_demo_app_data` | Host directory of the instance, mounted at `/app/sql_data`; the app opens `tasks.db` there (`SQL_DB_URL` is set in the Compose file) and writes the feedback log to its `feedback/` (also mounted at `/app/feedback`) |
| `PAGE_ASSETS_PATH` | `/mnt/zfs1/semant_demo_page_assets/production` (test: `.../test`) | Host directory of the page asset store, mounted read-only at `/app/page_assets` (`PAGE_ASSETS_DIR` is set in the Compose file; [below](#page-asset-store-594)). It must exist before a deploy |
| `FEEDBACK_LOG_PATH` | `/app/feedback/feedback.log.jsonl` | In-app feedback log inside the mounted `feedback/` directory; keep this template value |
| `GPU_DEVICE` | `0` | GPU of the embedding service |
| `QWEN_EMBEDDER_PORT`, `QWEN_MAX_MODEL_LEN`, `QWEN_MAX_NUM_BATCHED_TOKENS`, `QWEN_GPU_MEMORY_UTILIZATION` | `8002`, `2048`, `16384`, `0.5` | Optional settings of the Qwen embedding service ([below](#qwen-embedding-service-385)) |
| `EMBEDDING_API_KEY` | _(empty)_ | Optional key of the embedding service: the server requires it when set and the apps send it |
| `GEMMA_MODEL` | `BAAI/bge-multilingual-gemma2` | Model of the former Gemma embedding service |
| `OTEL_ENABLED`, `OTEL_SERVICE_NAME`, `DEPLOYMENT_ENVIRONMENT` | `true`, `semant-demo-app`, `production` | Telemetry of the deployed instances; CI sets the environment per instance ([OBSERVABILITY.md](../docs/OBSERVABILITY.md#runtime-configuration)) |

---

## Commands

CI/CD builds and starts the app instances (below). For manual operation on the server, run
`update.sh` **from the `deploy/` directory**; it accepts only these named commands and prints
them when called without one.

On the production server the directories differ. The production app is CI-managed from
`/opt/runner-workdir/semant-demo/` ([layout](#runner-installation-layout)), which holds its
`.env`; the operator copy of `update.sh` in `/opt/semant-demo/` runs the shared services (databases,
embedder, Topicer) and has its `app-*` commands disabled. Do not run `app-up` from a repository
checkout's `deploy/` on the server: without that `.env` it resolves the production project with
blank paths. The [restore procedures](#restoring-production-from-a-backup) give the exact commands.

| Command | Runs |
|---|---|
| `./update.sh app-up` / `app-down` / `app-build` | `docker compose -p semant-demo -f docker-compose.app.yaml up -d` / `down` / `build` |
| `./update.sh database-up` / `database-down` | production Weaviate (`docker-compose.database.yml`) |
| `./update.sh test-database-up` / `test-database-down` | test Weaviate (`docker-compose.database-test.yml`, project `semant-demo-test`) |
| `./update.sh embedder-up` / `embedder-down` / `embedder-pull` | Qwen embedding service (pulls the pinned vLLM image) |
| `./update.sh topicer-up` / `topicer-down` / `topicer-build` | Topicer of all instances ([below](#topicer)); `build` runs with `--no-cache` |

Other operations use `docker compose` with the same project and file, for example:

```bash
docker compose -p semant-demo -f docker-compose.app.yaml logs -f app
docker compose -p semant-demo -f docker-compose.app.yaml ps
```

### Qwen embedding service (#385)

`docker-compose.embedder.yml` serves `Qwen/Qwen3-Embedding-0.6B` (1,024 dimensions, pinned
model revision) with vLLM's OpenAI-compatible `/v1/embeddings` (pinned image
`vllm/vllm-openai:v0.31.0`, a CUDA 13.0 build: the host driver must support CUDA 13.0).
The apps reach it as `http://qwen-embedder:8000/v1` on `semant_demo_embedder`; the vector
backfill (`data_tools/embedder`, template `data_tools/embedder/config.qwen.yaml`) uses the
loopback port `http://127.0.0.1:8002/v1`. Nothing starts it automatically.

- **Input length.** At most `QWEN_MAX_MODEL_LEN` = 2048 tokens. A longer input is refused
  (HTTP 400); the backfill asks for truncation to the first 2048 tokens
  (`truncate_prompt_tokens: -1`). Search queries are far shorter.
- **No `dimensions`.** vLLM serves this model without Matryoshka support; requests with
  `dimensions` are refused. Vectors are unit length.
- **Shared GPU.** `QWEN_GPU_MEMORY_UTILIZATION` (default 0.5 of the GPU) bounds vLLM's
  memory. On the RTX 4090 the server sustained about 375 chunks/s (≈330 tokens each) in a
  smoke test; the backfill config keeps 4 concurrent requests to leave room for queries.
- **Key.** Without `EMBEDDING_API_KEY` the server needs no key (reachable only from the
  embedder network and loopback). With one, set the same value in each app's `.env`.

The cutover from the former Gemma service is complete; its order and smoke test are recorded
on [#385](https://github.com/DCGM/semant-demo/issues/385). To change the model:

1. Reserve memory and disk for a second vector and its index in every affected store, as the
   [embedder README](../data_tools/embedder/README.md#using-the-vector-in-the-application)
   requires; on production get the operator's approval.
2. Add the new named vector next to the old one and fill it with the embedder.
3. In every affected store (production and the shared test store), verify that the new vector
   covers the chunks, is indexed and retrieves a chunk by its own vector.
4. Switch `SEARCH_VECTORS_CONFIG` in the `.env` templates through a PR (CI rebuilds every
   instance's `.env` from them, so an edit of a deployed `.env` is lost).
5. Only then drop the old vector (below).

Stop or replace a service of the shared `semant-demo` Compose project by its own file and
container name; never use `docker compose ... --remove-orphans` there, which would also remove
the production app and Weaviate. Vector names may contain only letters, digits and `_`:
Weaviate builds GraphQL names from them, and one name with `-` breaks GraphQL for the whole
instance until that vector is dropped.

### Weaviate 1.40 upgrade and dropping a named vector (#312)

Both `docker-compose.database*.yml` pin Weaviate **1.40.12** (a patch upgrade from 1.40.1
in #1038: only the image tag changes; stop and start the database, then check as in step 2).
1.40 refuses a query that names a
property missing from the schema (1.34 ignored it); the app requests only the document
properties the store has, so it runs on both versions. **Deploy the app before upgrading
the database.** There is no downgrade: the backup is the rollback.

1. Back up the data directory, deploy the app, stop Weaviate (`./update.sh database-down`).
2. Start the pinned 1.40 version (`./update.sh database-up`) on the same data; check the version,
   aliases, schema and object counts.
3. Drop a named vector (its index, its stored vectors and its schema entry; objects,
   properties and references stay) with
   `curl -X DELETE http://127.0.0.1:8080/v1/schema/<PhysicalCollection>/vectors/<vector>/index`.
   It is a background task: wait for `drop-vector: task-completion: dropped vector(s)
   removed from schema` in the Weaviate log before restarting (a restart pauses it; it
   resumes on the next start). Until then the schema lists the vector without an index and
   the Python client's `config.get()` fails. Use the physical name (`Chunks_test`), not the alias.
4. Check `/v1/graphql`, the schema and a sample of objects.
5. A collection whose last named vector was dropped has no vector config, which
   `weaviate-client` 4.23.1 cannot parse (`config.get()` raises `KeyError: 'vectorizer'`).
   Add its new vector right away with `collection.config.add_vector(...)` (it works without
   reading the config first); check the precondition over REST.

Both database compose files set `LIMIT_RESOURCES: "true"`: Weaviate sets its Go memory limit
to 80% of the container's `mem_limit` (1.40 warns that its memory-pressure checks are inert
without one); CPU use is not limited because no CPU quota is set.

The upgrade of the shared test store and production and its rehearsal are recorded on #312.
Dropping a vector is fast on a small store (seconds for 3,260 chunks) but was not measured at
production size: plan a write pause and keep the backup until the drop has finished.

### Topicer

`Dockerfile.topicer` clones [DCGM/topicer](https://github.com/DCGM/topicer) at the release
tag in the compose file's `TOPICER_VERSION` (`v0.1.0`, #392; built from `main` until then,
from `semant-debug` until 2026-10-17). The service reserves a GPU (CrossBERT configs).

**One Topicer serves production, test-main and every PR preview (#792).** semANT sends it
only text (`POST /v1/tags/propose/texts`); for optimized suggestions semANT ranks the
candidate chunks itself (`features/annotations/candidates.py`). Topicer therefore reads no
database and needs no embedder: it is only on `semant_demo_topicer`, which every app joins
(`TOPICER_URL=http://topicer:8089` in both `.env` templates). Test traffic uses the same
configs and provider keys as production. Topicer's own database endpoints
(`/v1/tags/propose/db*`, topic discovery) are not used by semANT. Until #792, each Weaviate had
its own Topicer (`topicer-test`, #473).

The `semant_demo_topicer` network is `external` in all Compose files; create it once with
`docker network create semant_demo_topicer`.

To change the Topicer version: read the release notes on
[DCGM/topicer releases](https://github.com/DCGM/topicer/releases) for config changes, set
`TOPICER_VERSION` and the tag in `image` (`semant-demo-topicer:<tag>`) in
`docker-compose.topicer.yml` by a PR, so the repository records what runs, then
`./update.sh topicer-build` and `./update.sh topicer-up`. Check its image tag
(`docker ps --filter name=topicer`), its loaded configs (below) and AI suggestions on test-main
and production. To roll back, build the previous tag the same way. Releases are made in the
Topicer repository (its README, "Versions and releases").

The server's `deploy/data/` is mounted at `/app/data`. At startup the API loads every
`*.yaml` in `TOPICER_API_CONFIGS_DIR` (`/app/data/topicer/configs`, from `.env`; top level
only) as a config named after the file. The apps choose a config with `TOPICER_CONFIG_NAME`
(`llm-openrouter`). Configs need no `db_connection` and no `embedding_service`: with the
database networks gone, a `db_connection` would fail to connect at startup. **A config that
fails to load is only logged as a warning** (`Failed to load topicer config ...`) and is then
missing; after a rebuild or a config change, check that the log line
`Loaded topicer configurations: [...]` lists all of them
(`docker logs --since 2m semant-demo-topicer-1`). `docker restart` does not re-read `.env`;
after changing it, run `topicer-down` and `topicer-up`. Config files hold provider keys and
are not in this repository. Topicer `v0.1.0` requires `stride` (e.g. `32`) in
`CrossBertTopicer` configs.

semANT charges AI suggestions to the daily allowance call by call from the usage Topicer
reports (#408). This needs Topicer with DCGM/topicer#81 (`v0.1.0` and later); an older one
reports no usage, so every call is charged its full reservation. For costs below the
reservation, the provider must report cost (OpenRouter `usage.cost`) or the config must set
`prices` per model; without either, cost is `unknown` and charged at least the reservation.
`TOPICER_MAX_CHUNKS_PER_TAG` (40) is semANT's own limit of candidate chunks per tag; it is no
longer sent to Topicer.

Production configs (#470, #140), named after the method:

- `llm-openrouter` — `LLMTopicer` on OpenRouter; used by semANT.
- `crossbert-<model type>-<training YYYY-MM>` — `CrossBertTopicer` cross-encoders (GPU), listed
  below; offered in the AI Assist model picker, not used by semANT by default. Since #792 they
  serve optimized suggestions too. The name carries the training date, which identifies the
  weights; the deployment date is in the table.

| Config | Model type | Provenance | Trained | Deployed | Threshold / max_length | CzechTopic test span-F1 | Model directory |
|---|---|---|---|---|---|---|---|
| `crossbert-czechtopic-2026-05` | BERT (WordPiece) | Best model from CzechTopic | before 2026-05 | 2026-05 (as `crossbert`; renamed 2026-11-19) | 0.77 / 350 | not measured with Topicer | `models/czechtopic-2026-05/` |
| `crossbert-mmbert-2026-08` | mmBERT-base | Best of 9 variants of the 2026-08-05 training (`normalize_score`, `soft_max_score`, no `scale_positives`, max_length 512); threshold calibrated on validation | 2026-08-05 | 2026-11-19 | 0.32 / 512 | 0.440 [0.412, 0.467] (token-topicer inference) | `models/mmbert-2026-08/` |

mmBERT needs `TORCH_DISABLE_NATIVE_JIT=1`, set in `docker-compose.topicer.yml`: the image installs
the newest torch (2.14.1 on 2026-11-19), which sends mmBERT's rotary embeddings to a Triton kernel
that needs a C compiler the image lacks, so every mmBERT request failed with HTTP 500. Changing
it needs `topicer-down` and `topicer-up`, not a restart.

Both use `stride: 32`, `normalize_score: true` and `soft_max_score: true`; mmBERT also sets
`gap_tolerance: 5` and `confidence_mode: mean`. Topicer loads every config at startup and keeps
its model on the GPU (about 2 GB for both, 2026-11-19); mmBERT is much slower per chunk than the
BERT model.

Server layout (`/opt/semant-demo/data/topicer/`, mounted at `/app/data/topicer`; a
`README.md` there points here):

```text
configs/<config>.yaml           one Topicer config per file (only *.yaml loads; backups use .bak-<date>)
models/<type>-<YYYY-MM>/        one traced model per directory, referenced by its config's `model:`
  model_cuda.pt                 traced model (torch.jit) for device cuda
  tokenizer.json, tokenizer_config.json, special_tokens_map.json   tokenizer (vocab.txt for BERT)
```

To add a cross-encoder: copy the traced model and its tokenizer files into a new
`models/<type>-<YYYY-MM>/`, add `configs/crossbert-<type>-<YYYY-MM>.yaml` with the calibrated
threshold and the training max_length, `docker restart semant-demo-topicer-1`, check the loaded
configs and GPU memory (`nvidia-smi`), and add a row to the table above.

`openai-xsucha` (`TagProposalV2`, mDeBERTa NLI) was removed: nothing has called it since
`propose_tags_routes.py` was deleted.

#### Rollout of one Topicer (#792, operator steps)

A one-time rollout. #792 is merged; whether a release has carried it to production and
whether steps 3 and 4 were done on the server is not recorded on the issue. Record their completion on #792, then replace
this list by that pointer.

1. **Merge** (CI deploys test-main): test-main and new previews join `semant_demo_topicer` and
   call the production Topicer's `/texts`, which it already serves. Previews built from older
   branches keep calling `topicer-test` (all their AI suggestions depend on it).
2. **Release** to production: production no longer calls Topicer's database stream.
3. **Remove the test Topicer** once no preview built from an older branch is needed. Such
   previews still use `TOPICER_URL=http://topicer-test:8089` and the `semant_demo_test_topicer`
   network: without the test Topicer they lose **all** AI suggestions (thorough and selection
   too), and without the network they can no longer be redeployed, until rebased. Tear those
   previews down (or rebase them) first, then on the server: `docker compose -p semant-demo-test
   -f ./docker-compose.topicer-test.yml down`, delete that file, its `test-topicer-*` lines in
   the server's `update.sh` and `data/topicer-test/`, and finally
   `docker network rm semant_demo_test_topicer` (it fails while a container is still attached;
   `docker network inspect semant_demo_test_topicer` lists them).
4. **Take Topicer off the database**: remove `db_connection` and `embedding_service` from the
   configs in `data/topicer/configs/` (`llm-openrouter.yaml`, `crossbert.yaml`), copy this
   repository's `docker-compose.topicer.yml` over the server's (keeping its local differences),
   then `./update.sh topicer-down && ./update.sh topicer-up` and check the loaded configs.

### In-app feedback storage

In-app feedback (`POST /api/v1/feedback`) is appended to `FEEDBACK_LOG_PATH`. The `.env`
templates set it to `/app/feedback/feedback.log.jsonl`, and both app Compose files mount the
host directory `${SQL_DB_PATH}/feedback` at `/app/feedback`, so the log survives container
recreation and redeploys. Without the mount, the log would live inside the container and be
lost when it is recreated; `FEEDBACK_WEBHOOK_URL` is only an optional extra copy.

- **Provisioning.** The mount uses `create_host_path: false`, so the directory must exist
  before `docker compose up`. CI creates it in each deploy job (`mkdir -p
  "$SQL_DB_PATH/feedback"`, as the `runner` user). For a manually managed instance, create it
  yourself next to `tasks.db`.
- **Permissions.** The backend runs as root in the container, so the log file is owned by
  root on the host. Because `runner` owns the `feedback/` directory, it can still remove the
  file (PR teardown deletes the whole `SQL_DB_PATH`). Reading it on the host needs `sudo`
  or root-readable permissions.
- **Retention.** Production and `test-main` keep the log indefinitely; it is not rotated.
  A PR preview's log is deleted with its instance when the PR closes. Feedback may contain
  personal data (message text, optional e-mail, IP address, user agent); prune or archive
  it by hand under your data policy.
- **Migration.** CI recreates `.env` from the template on every deploy, so CI-managed
  instances pick up the new value on their next deploy. A manually maintained `.env` with an
  empty `FEEDBACK_LOG_PATH=` must be changed to `/app/feedback/feedback.log.jsonl` and the
  directory created; an empty value otherwise falls back to the in-container default path.
  Before this change, an empty value made feedback fail, so there is no earlier log to move.

Smoke test after a deploy (writes one feedback entry; use a test instance where possible):

```bash
curl -fsS -X POST "https://<host>/api/v1/feedback" -H 'Content-Type: application/json' \
  -d '{"type":"other","subject":"smoke test","message":"feedback persistence check"}'
docker compose -p <project> -f <compose file> up -d --force-recreate app
sudo tail -n 1 "$SQL_DB_PATH/feedback/feedback.log.jsonl"   # still shows the entry
```

### Page asset store (#594)

The page scans, layout files, thumbnails and manifests of the paired text/scan viewer
([PAGE_LAYOUT](../docs/PAGE_LAYOUT.md#page-asset-store-and-reads-541)) live on the ZFS pool,
written on the host by the page import
([DATA_MAINTENANCE](../docs/DATA_MAINTENANCE.md#page-scans-layouts-and-anchors-for-the-existing-corpus-page_import-542)):

| Directory | Used by |
|---|---|
| `/mnt/zfs1/semant_demo_page_assets/test` | All test instances (`test-main` and PR previews share the test Weaviate, hence its chunks and anchors); mounted read-only by `docker-compose.app-test.yml` |
| `/mnt/zfs1/semant_demo_page_assets/production` | Production; mounted read-only by `docker-compose.app.yaml` |

Created once by an administrator, writable by the operator who runs the import (the
containers run as root and only read):

```bash
sudo mkdir -p /mnt/zfs1/semant_demo_page_assets/test /mnt/zfs1/semant_demo_page_assets/production
sudo chown -R <operator>:semantdemo /mnt/zfs1/semant_demo_page_assets
sudo chmod -R 2775 /mnt/zfs1/semant_demo_page_assets
```

The mount uses `create_host_path: false`: a deploy fails when the directory is missing,
instead of silently serving an empty store. The assets are derived from the originals in the
library share and can be regenerated; they are not backed up. An import into a mounted store
is visible at once (no restart); browsers may show cached scans for up to a day (#595).

### SQLite database directory (#406)

SQLite keeps a rollback journal, `tasks.db-journal`, beside the database while a write
transaction runs, and deletes it at commit. If the process dies mid-write, the journal stays
behind (a *hot journal*), and the next connection uses it to undo the partly written
transaction. Without it, the database file keeps the uncommitted pages, and
`integrity_check` does not necessarily notice.

Both app Compose files therefore bind-mount the whole instance directory `${SQL_DB_PATH}` at
`/app/sql_data` and set `SQL_DB_URL=sqlite+aiosqlite:////app/sql_data/tasks.db` in the
Compose file itself (it overrides any `SQL_DB_URL` in `.env`). The database, its journal (and
`-wal`/`-shm` files, should the journal mode ever change to WAL) are on host storage together, so a
killed or recreated container leaves the journal for the next start, which rolls it back.
Before #406 only the file `${SQL_DB_PATH}/tasks.db` was mounted at `/app/tasks.db`, so the
journal was in the container's writable layer and was lost when the container was recreated.

- **Paths.** The host file is unchanged (`${SQL_DB_PATH}/tasks.db`, production
  `/mnt/ssd2/semant_demo_app_data/tasks.db`), and so is the [backup](#sqlite-backup-399) job. Each
  test instance still has its own `${SQL_DB_DIR_TEST}/<instance>`. If the directory is
  missing, `docker compose up` fails (`create_host_path: false`); the app does not fall back
  to a new database inside the container.
- **Permissions.** The backend runs as root in the container and creates the journal as root.
  `runner` owns the directory, so PR teardown can still remove it. The app needs write access to
  the directory, not only to the file.
- **Journal mode.** The app does not set `journal_mode`, so it is SQLite's default rollback
  journal (`DELETE`). The host backup only reads the database.
- **After a crash.** Start the app again (or open the file read-write, e.g. `sudo sqlite3
  "$SQL_DB_PATH/tasks.db" "PRAGMA integrity_check;"`). Never delete, move or copy
  `tasks.db` without its `tasks.db-journal` while the journal exists.
- **Tests.** `tests/test_deploy_sqlite_storage.py` checks the Compose mounts and kills a writer
  mid-transaction: reopening the directory restores the committed rows, while the file alone
  keeps the uncommitted ones. `test_sqlite_backup.sh` checks that the backup refuses a database with a hot journal.

The one-time move of production's database into the mounted directory, with its journal
check and validation, is recorded on [#406](https://github.com/DCGM/semant-demo/issues/406).

### SQLite schema steps (#522)

The app creates missing tables at startup but never alters an existing one, and it refuses to
start when a table lacks a column it needs. A new column therefore comes with an explicit,
repeatable step that every deployment runs after stopping the old app and before starting the
new one, inside the new image and against the same mount and `SQL_DB_URL` as the app
(`docker compose ... run --rm --no-deps app`, in the "Build and start" step of each deploy job in
`.github/workflows/ci-cd.yml`). New instances need nothing.

- `python -m semant_demo.maintenance.attribute_scope_schema` adds `annotation_attribute.all_tags`
  (explicit All tags, #522). It does nothing without the table or when the column exists. When it
  adds the column it keeps what existing definitions meant before #522 (#574): one with an empty
  or null tag list meant All tags and gets `all_tags = 1`; one with tags stays Selected tags. It
  prints how many definitions it set to All tags. It refuses, changes nothing and fails the
  deployment only when a definition's tag list is something the backend could not read (not
  JSON, or not a list of tag ids). A refused production deployment rolls back to the previous
  image, which still works with the unchanged file.
- **After a rollback past #522** (a failed health check once the step has added the column), the
  old image ignores `all_tags`: definitions it creates get `all_tags = 0`, which the new image
  reads as no tag (the old one meant All tags), and one it edits may keep `all_tags = 1` beside
  selected tags. The step does not run again, because the column exists. Before the next deploy,
  check with `SELECT id, all_tags, tag_ids FROM annotation_attribute WHERE (all_tags = 0 AND
  tag_ids = '[]') OR (all_tags = 1 AND tag_ids != '[]');` and fix those rows by hand.

To check an instance by hand (the old app stopped), run the same step:

```sh
docker compose -p <project> -f <compose file> run --rm --no-deps -T -l traefik.enable=false \
  --entrypoint python app -m semant_demo.maintenance.attribute_scope_schema
sudo sqlite3 -readonly "$SQL_DB_PATH/tasks.db" "PRAGMA table_info(annotation_attribute);"  # lists all_tags
```

### SQLite backup (#399)

The production `tasks.db` (`$SQL_DB_PATH/tasks.db` = `/mnt/ssd2/semant_demo_app_data/tasks.db`)
holds user accounts, RAG answer feedback and the LLM quota ledger. Weaviate backups do not
include it. As of 2026-10-17, no other host backup covers it either: `/mnt/ssd2` is on the root ext4
RAID (`/dev/md1`), which has no snapshots, and none of the readable cron jobs or systemd timers copy it.

- **What.** `sqlite_backup.sh` copies the database with the SQLite online backup API
  (`sqlite3 .backup` on a read-only connection), so it waits for the app's locks rather than
  copying the file in the middle of a write. It runs `PRAGMA integrity_check` on the copy before
  keeping it. The database uses the rollback journal (not WAL): after a committed write the
  file is the whole database. While a hot journal is left beside it (an interrupted write,
  [#406](#sqlite-database-directory-406)), the read-only copy fails instead of copying
  uncommitted pages; the next read-write open rolls the journal back.
- **Where.** `/mnt/zfs1/semant_demo_app_data/sqlite_backups/tasks_<UTC timestamp>.db`, with
  `latest.db` pointing to the newest. This is a different disk pool from the live file, but the
  same server: it is not an off-site copy. The cron entry sets `BACKUP_MOUNT=/mnt/zfs1`, so a
  run fails (and does not create the directory on the root filesystem) when the pool is not
  mounted.
- **Schedule and retention.** Daily at 03:30 server time (`semant-sqlite-backup.cron`); the
  newest 30 backups are kept (`KEEP`). The database is about 4 MB.
- **Permissions.** The job runs as root with `umask 077`: the directory is `700` and the
  backups are `600`, because they contain password hashes and e-mail addresses. Reading them
  needs `sudo`.
- **Failure visibility.** Every run logs to syslog (tag `semant-sqlite-backup`) and to
  `backup.log`. It writes `RUNNING` to `last_status` when it starts and replaces it with
  `OK <backup>` only after every step succeeded; any failure, including an unexpected command
  error, writes `FAILED: …`. A successful run prints nothing; a failed one prints an error,
  which cron mails to root.

Install or update (copy the script; the cron entry does not depend on a checkout):

```bash
sudo install -m 755 deploy/sqlite_backup.sh /usr/local/sbin/semant-sqlite-backup
sudo install -m 644 deploy/semant-sqlite-backup.cron /etc/cron.d/semant-sqlite-backup
# First backup now, instead of waiting for 03:30
sudo BACKUP_MOUNT=/mnt/zfs1 /usr/local/sbin/semant-sqlite-backup /mnt/ssd2/semant_demo_app_data/tasks.db /mnt/zfs1/semant_demo_app_data/sqlite_backups
```

Did the most recent backup succeed? `--check` exits 1 unless `last_status` is `OK` for the
newest backup (so a failed, unfinished or missing status fails), and also when the newest
backup is older than 26 h (`MAX_AGE_HOURS`), fails `integrity_check`, or `BACKUP_MOUNT` is set
and not mounted:

```bash
sudo BACKUP_MOUNT=/mnt/zfs1 /usr/local/sbin/semant-sqlite-backup --check /mnt/ssd2/semant_demo_app_data/tasks.db /mnt/zfs1/semant_demo_app_data/sqlite_backups
sudo tail -n 5 /mnt/zfs1/semant_demo_app_data/sqlite_backups/backup.log
journalctl -t semant-sqlite-backup --since -2d
```

The script's tests use a synthetic database in a temporary directory and need only `bash` and
`sqlite3`: `bash deploy/test_sqlite_backup.sh`.

Restore test (into a separate path; never write over the production file while testing):

```bash
T=$(mktemp -d) && sudo cp /mnt/zfs1/semant_demo_app_data/sqlite_backups/latest.db "$T/tasks.db" && sudo chown "$USER" "$T/tasks.db"
sqlite3 -readonly "$T/tasks.db" "PRAGMA integrity_check; SELECT count(*) FROM user; SELECT count(*) FROM rag_user_feedback;"
sqlite3 -readonly "$T/tasks.db" "SELECT count(*) FROM llm_quota_day;"   # once a release with #371 has started
rm -r "$T"
```

Restore into production with explicit authorization, one stage at a time; stop on any command
failure. Keep one shell for the whole procedure; the commands name their directories, so
they do not depend on the current one. The production app is CI-managed from `APP_DIR`, not
from a repository checkout (see [Commands](#commands)); it is stopped and started by hand
there, without removing or rebuilding its container, and no deploy may run meanwhile. First
select the exact backup from the required time and check it; replace `<timestamp>` with that
file's timestamp. The scheduled job's `--check` validates the newest backup, not an arbitrary
selected one.

```bash
APP_DIR=/opt/runner-workdir/semant-demo   # CI-managed production app and its .env
SQLITE_BACKUP="/mnt/zfs1/semant_demo_app_data/sqlite_backups/tasks_<timestamp>.db"
sudo sqlite3 -readonly "$SQLITE_BACKUP" "PRAGMA integrity_check;"
```

Require exit 0 and exactly `ok` before continuing. Stop the app, roll back any hot journal of
the current file (a journal left beside the restored file would be applied to it), and keep
the current file as evidence:

```bash
(cd "$APP_DIR" && docker compose -p semant-demo -f docker-compose.app.yaml stop app)
sudo ls -la /mnt/ssd2/semant_demo_app_data/   # with tasks.db-journal: roll it back first (next line), never delete it
sudo sqlite3 /mnt/ssd2/semant_demo_app_data/tasks.db "PRAGMA integrity_check;"   # a read-write open rolls back a hot journal
```

Require exit 0 and exactly `ok` here too. If recovery fails or the current file is corrupt,
stop and preserve the database and any journal together for operator-led recovery; do not
replace a file whose journal recovery is unresolved. After this check succeeds, preserve the
current file at a new path; require the nonexistence check below to exit 0. If that path is
already used, choose another unused one and check again. Record it with the incident:

```bash
SQLITE_BEFORE_RESTORE="/mnt/ssd2/semant_demo_app_data/tasks.db.before-restore-$(date -u +%Y-%m-%dT%H%M%SZ)"
sudo test ! -e "$SQLITE_BEFORE_RESTORE"
```

Only after that check succeeds, preserve the current file, copy the checked backup, and
verify the restored file too:

```bash
sudo cp -a /mnt/ssd2/semant_demo_app_data/tasks.db "$SQLITE_BEFORE_RESTORE" && \
sudo cp "$SQLITE_BACKUP" /mnt/ssd2/semant_demo_app_data/tasks.db && \
sudo sqlite3 -readonly /mnt/ssd2/semant_demo_app_data/tasks.db "PRAGMA integrity_check;"
```

Only after that check exits 0 and prints exactly `ok`, and any required
[schema step](#sqlite-schema-steps-522) is complete, start the app. A combined recovery also
needs the [Weaviate verification](#restoring-production-from-a-backup) before this step:

```bash
(cd "$APP_DIR" && docker compose -p semant-demo -f docker-compose.app.yaml start app)
```

Tested on 2026-10-17. A backup of production was restored into a temporary path, and the restored
copy had the same tables and counts as the live file (41 users, 330 feedback rows). It passed
`integrity_check`, and the backend at `b95eb57` opened it and created the quota tables in that
copy. The live file's checksum was unchanged afterwards. The feedback log
(`feedback/feedback.log.jsonl`) is not part of this backup.

### Weaviate backup (#469)

Production Weaviate writes `backup-filesystem` backups to `/mnt/zfs1/weaviate_semant/backups`
(mounted at `BACKUP_FILESYSTEM_PATH=/var/lib/weaviate/backups` by `docker-compose.database.yml`).
`weaviate_backup.py` (standard library only, runs on the host's `python3`) takes them on a
schedule and deletes old ones. Before #469 they were made and deleted by hand.

- **Schedule.** Daily at 01:00 server time (`semant-weaviate-backup.cron`). A run takes a
  **full** backup when the newest full backup made by the script is 7 days old (`FULL_INTERVAL_DAYS`,
  less 12 h so that a daily run starts it on the 7th day), otherwise an **incremental** backup
  based on the newest successful backup of that chain. A full backup of the store (8.3 M chunks)
  took 2 h 48 min and 261 GB before compression (`backup-2026-11-16`, by hand). Measured on the
  first chain (#469): the full backup took 2 h 35 min and 104.8 GiB on disk. An ordinary day's
  incremental took 2.5 min and 1.3 GiB, and an incremental after two Chunk rewrites took
  1 h 32 min and 68.5 GiB (about 65% of the full backup). With occasional rewrites, the two
  kept chains fit in the pool's ~1.1 TiB free. If rewrites become routine, revisit the schedule,
  for example a full backup after each rewrite.
- **Chains.** Weaviate stores an incremental backup's unchanged files as references to its base
  and records the base in `<id>/backup_config.json` (`baseBackupId`). An incremental backup
  restores only while **every backup it depends on** still exists. The script reads the chains
  from these files, so it also sees backups made by hand. A backup counts as restorable only
  when every backup of its chain is present, has readable metadata and is `SUCCESS`; the next
  incremental is never based on one that is not.
- **Retention.** The newest 2 chains are kept (`KEEP_CHAINS`). An older chain is deleted as a
  whole (by removing its directories; Weaviate has no delete API) once 2 newer full backups
  have succeeded, so the pool holds a third chain while a new full backup runs. Failed or
  cancelled backups are deleted too. Only ids starting with `auto-` are ever deleted;
  **backups made by hand are never touched**, and an `auto-` backup that any remaining backup
  (also one made by hand) depends on is kept. **Nothing is deleted while any backup is
  unfinished or has unreadable metadata** (for example a backup made by hand that is still
  running): its base is unknown. The run then logs `RETENTION SKIPPED` and ends `OK … retention=skipped(…)`.
- **Free space.** A run refuses to start when the pool has less free space than 200 GiB
  (`MIN_FREE_GIB`) or than 1.25× (`FREE_FACTOR`) the disk usage of the newest full backup.
  The pool is shared with other projects and was 98% full (1.2 TiB free of 43 TiB) on 2026-11-16.
- **On the same host.** The backups are on a different pool from the data (`/mnt/ssd2`, RAID 0
  without redundancy), but on the same server; there is no off-host copy. This was accepted
  by the maintainer on 2026-11-16 (#469, decision 2).
- **Failure visibility.** State is kept in `/mnt/zfs1/weaviate_semant/backup_state` (outside the
  backup root, so Weaviate does not list it): `last_status` (`RUNNING`, then `OK id=…` or
  `FAILED: …`), `backup.log` and `manifest.jsonl` (one line per run: id, kind, base, chain, status,
  times, sizes, deleted ids). Every run also logs to syslog (tag `semant-weaviate-backup`). A
  successful run prints nothing; a failed one prints an error, which cron mails to root. A
  second run while one is still going fails on the lock without touching `last_status`.
- **Settings** (environment): `WEAVIATE_URL` (`http://127.0.0.1:8080`), `FULL_INTERVAL_DAYS` (7),
  `KEEP_CHAINS` (2), `MAX_AGE_HOURS` (26), `MIN_FREE_GIB` (200), `FREE_FACTOR` (1.25),
  `TIMEOUT_HOURS` (20), `POLL_SECONDS` (30), `BACKUP_MOUNT` (set to `/mnt/zfs1` by the cron entry),
  `REHEARSAL_ENDPOINTS` (`restore` targets; `127.0.0.1:18090,localhost:18090`).

Install or update (the aligned `docker-compose.database.yml` already matches the running
container, so no restart is needed):

```bash
sudo install -m 755 deploy/weaviate_backup.py /usr/local/sbin/semant-weaviate-backup
sudo install -m 644 deploy/semant-weaviate-backup.cron /etc/cron.d/semant-weaviate-backup
# What the next run would do, read-only:
/usr/local/sbin/semant-weaviate-backup plan /mnt/zfs1/weaviate_semant/backups
```

Did the most recent backup succeed? `check` exits 1 unless `last_status` is `OK` for the newest
`auto-` backup, that backup and every backup of its chain are `SUCCESS` with readable metadata
on disk (it names the first broken one), the backup is `SUCCESS` in Weaviate, it finished less
than 26 h ago (`MAX_AGE_HOURS`), no backup has stayed unfinished or unreadable (blocking
retention) for longer than `TIMEOUT_HOURS`, and `BACKUP_MOUNT` (when set) is mounted:

```bash
sudo BACKUP_MOUNT=/mnt/zfs1 /usr/local/sbin/semant-weaviate-backup check /mnt/zfs1/weaviate_semant/backups /mnt/zfs1/weaviate_semant/backup_state
sudo tail -n 5 /mnt/zfs1/weaviate_semant/backup_state/backup.log
journalctl -t semant-weaviate-backup --since -2d
```

A maintenance command that needs `--backup-id` ([DATA_MAINTENANCE.md](../docs/DATA_MAINTENANCE.md#safety-rules-all-commands))
can name the newest `OK` backup from `last_status` when it was taken after the last write
that matters; a backup taken right before the run is still the safest choice for a
destructive write. The application's SQLite database is backed up separately
([SQLite backup](#sqlite-backup-399), daily at 03:30); restore the two from matching times.

Tests: `tests/test_weaviate_backup_script.py` (chains, retention, free space, `check`; a fake
backup directory) and `tests/integration/test_weaviate_backup.py` (a full and an incremental
backup, restored with matching counts, against a throwaway Weaviate).

**Restore rehearsal** (into a disposable Weaviate; never into production). A restore writes
`restore_config.json` into the backup's directory, so it cannot read a read-only mount
(tested 2026-11-16), and the production backup directory must not be shared with a second
Weaviate. Use a ZFS clone, which costs no space until written and is destroyed afterwards
(while the snapshot exists, blocks freed on the pool are not released), or copy the chain's
directories (its full backup and every incremental up to the one to restore):

```bash
ss -ltn | grep ':18090 ' && echo 'port 18090 is taken: pick another and add it to REHEARSAL_ENDPOINTS'
free -g    # the instance needs ~18 GiB (peak in the 2026-11-19 rehearsal); keep --memory below "available"
sudo zfs snapshot zfs1@rehearsal-469
sudo zfs clone -o mountpoint=/mnt/rehearsal-469 zfs1@rehearsal-469 zfs1/rehearsal-469
sudo mkdir /mnt/ssd2/weaviate_rehearsal   # room for the restored store: ~170-260 GiB; the root RAID had 985 GiB free
docker run -d --name weaviate-rehearsal -p 127.0.0.1:18090:8080 --memory 32g \
  -e AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=true -e PERSISTENCE_DATA_PATH=/var/lib/weaviate \
  -e CLUSTER_HOSTNAME=node1 -e ENABLE_MODULES=backup-filesystem -e BACKUP_FILESYSTEM_PATH=/backups \
  -e LIMIT_RESOURCES=true -v /mnt/ssd2/weaviate_rehearsal:/var/lib/weaviate \
  -v /mnt/rehearsal-469/weaviate_semant/backups:/backups cr.weaviate.io/semitechnologies/weaviate:1.40.12
WEAVIATE_URL=http://127.0.0.1:18090 deploy/weaviate_backup.py restore <newest auto-incr id> --confirm-endpoint 127.0.0.1:18090
# Compare with production. Read-only, but it aggregates every collection and tenant; the
# production counts move with any write since the backup, so compare outside write windows.
deploy/weaviate_backup.py counts > /tmp/counts-production.tsv
WEAVIATE_URL=http://127.0.0.1:18090 deploy/weaviate_backup.py counts > /tmp/counts-restored.tsv
diff /tmp/counts-production.tsv /tmp/counts-restored.tsv
# Inactive tenants: count their restored objects too (activates each one in the rehearsal
# instance, counts it and sets it back)
WEAVIATE_URL=http://127.0.0.1:18090 deploy/weaviate_backup.py counts --activate-inactive --confirm-endpoint 127.0.0.1:18090 > /tmp/counts-restored-all.tsv
# Clean up
docker rm -f weaviate-rehearsal && sudo rm -r /mnt/ssd2/weaviate_rehearsal
sudo zfs destroy zfs1/rehearsal-469 && sudo zfs destroy zfs1@rehearsal-469
```

`counts` prints one line per collection and per tenant of a multi-tenant collection, and the
aliases. An inactive tenant cannot be counted without activating it, so plain `counts` lists it
by its status (`COLD`) and changes nothing. `--activate-inactive` (with `--confirm-endpoint`)
activates each inactive tenant, counts it and sets it back (`COLD 3`). Use it freely on the
rehearsal instance. On production it is a tenant-status write: comparing the inactive tenants'
counts with production needs an explicit authorization and a write pause (the app activates
a tenant on access). Without it, the rehearsal shows that every inactive tenant was restored,
activates and holds objects, but not that its count equals production's.
`restore` accepts only an endpoint listed in `REHEARSAL_ENDPOINTS` (default
`127.0.0.1:18090,localhost:18090`, never `:8080`) and repeated in `--confirm-endpoint`. A deny list
would let another name or address of production through. Record the date, backup ids, duration and the
diff on #469. The vector index needs memory (8-bit RQ of the 1024-dimensional chunk vectors:
about 8 GiB, [audit](../docs/archive/reports-2026/WEAVIATE_AUDIT_2026-10.md)); the host has 188 GiB, of which
production Weaviate may use 98 GiB. The default rehearsal port is 18090 because ClearML and
another service hold 8090 and 8091 on `semant`.

The first rehearsal (2026-11-19, #469) restored `auto-incr-20261119-000001` (full + one
incremental, 8.28 M chunks) in 15.5 min with a 32 GiB limit and a peak of 17.7 GiB. Every count
matched, except for objects written or deleted in production after the backup.

Restoring production itself: [below](#restoring-production-from-a-backup).

#### Test Weaviate backups (#1012)

The shared test Weaviate (`test-main` and every PR preview) writes its `backup-filesystem`
backups to `/mnt/zfs1/weaviate_semant_test/backups`, mounted at the same
`BACKUP_FILESYSTEM_PATH` by `docker-compose.database-test.yml`. That root holds only
**manual** backups, taken before a migration or maintenance write on the test store (for example
`pre-594-layoutstart-20261104`, `test-pr715-pre-sortkeys-2026-11-16`). None of the above applies
to it: the scheduled backup job (the cron entry running `weaviate_backup.py`) targets production
only. The script itself accepts other endpoints and is also used for restore rehearsals, but no
schedule or retention runs on the test store, and whoever takes a test backup deletes it once it
is no longer needed.

### Restoring production from a backup

Recovery means restoring a backup. **Rebuilding from an empty store is not supported:** no
command creates the application's collections (#128), and `chunk_ingest` refuses a missing
collection. This procedure has not been run against production; only its restore step was
rehearsed into a disposable instance
([#469 rehearsal](https://github.com/DCGM/semant-demo/issues/469#issuecomment-7024312899)). Run
it with explicit authorization, one stage at a time. Keep the same shell and **stop at any check
that fails**. The production Weaviate runs from the operator directory `DB_DIR` and the app
from the CI-managed `APP_DIR` ([Commands](#commands)); the commands below name them, so the
current directory does not matter.

**1. Choose and check the backup.** Set `RESTORE_ID` to the exact backup id (replace the
placeholder), and verify the backup mount:

```bash
APP_DIR=/opt/runner-workdir/semant-demo   # CI-managed production app and its .env
DB_DIR=/opt/semant-demo                   # operator-managed production Weaviate
RESTORE_ID='replace-with-exact-backup-id'
mountpoint /mnt/zfs1                     # must succeed; stop if it is not mounted
sudo /usr/local/sbin/semant-weaviate-backup plan /mnt/zfs1/weaviate_semant/backups
```

In this read-only inventory, find the exact value of `RESTORE_ID`: it must be `SUCCESS` and
have `chain=<full backup id>`, never `chain=BROKEN`. Stop if it is absent or fails those checks.
The script follows that id's base links and requires every member's
metadata to be readable and `SUCCESS`. The scheduled job's `check` checks the newest `auto-`
backup and its chain, so it does not validate an older or manual backup selected for recovery.
Require a restore rehearsal of the exact selected id with matching counts, and keep its
`counts` output; the metadata inventory alone does not verify the backup's data files. Select
and check the exact SQLite backup from a matching time too
([SQLite restore steps](#sqlite-backup-399)). Verify this Weaviate/SQLite pair together in the
rehearsal or incident plan: matching timestamps alone do not prove consistency of the
accounts, attribute definitions and run-history links across stores. If no compatible pair
has been established, stop; this procedure does not provide a reconciliation policy.

**2. Stop every writer.** Pause what could write or deploy meanwhile: do not push a release
tag (it deploys production, `.github/workflows/ci-cd.yml`); comment out the two backup cron jobs
(`/etc/cron.d/semant-weaviate-backup`, `/etc/cron.d/semant-sqlite-backup`), whose retention
could otherwise act on the chain; let no maintenance command or embedder or classifier run.
Then stop the production app and database and check that they are stopped:

```bash
(cd "$APP_DIR" && docker compose -p semant-demo -f docker-compose.app.yaml stop app)
(cd "$DB_DIR" && ./update.sh database-down)
timeout 10s docker ps --format '{{.Names}}'
```

Require the listing to exit 0, with no name beginning `semant-demo-app` or
`semant-demo-weaviate`. If it fails, times out or shows either service, stop and resolve that
before proceeding; a failed listing does not prove that the containers stopped.

**3. Keep the old store.** Move the data directory aside instead of deleting it (a rename on the
same filesystem costs no space); the restore needs free space for a whole store (about
170–260 GiB in the rehearsal). Choose a new preservation path for every attempt:

```bash
df -h /mnt/ssd2
WEAVIATE_BEFORE_RESTORE="/mnt/ssd2/weaviate_semant.before-restore-$(date -u +%Y-%m-%dT%H%M%SZ)"
sudo test ! -e "$WEAVIATE_BEFORE_RESTORE"
```

Check the free space and require the nonexistence check to exit 0. If the destination already
exists, choose another unused path and check again; do not move the store into an existing
preserved directory. Only then move it and create the empty restore directory:

```bash
sudo mv -T /mnt/ssd2/weaviate_semant "$WEAVIATE_BEFORE_RESTORE" && \
sudo mkdir /mnt/ssd2/weaviate_semant
```

Record the preserved path, and delete it only after the recovery is accepted.

**4. Restore.** Start Weaviate and make one bounded readiness check:

```bash
(cd "$DB_DIR" && ./update.sh database-up)
curl -fsS --connect-timeout 5 --max-time 10 "http://127.0.0.1:8080/v1/.well-known/ready"
```

If the check fails or times out, stop and inspect the Weaviate log before repeating it. Only
after it succeeds, send the restore request once, using the `RESTORE_ID` verified in step 1:

```bash
curl -fsS --connect-timeout 5 --max-time 30 -X POST \
  "http://127.0.0.1:8080/v1/backups/filesystem/${RESTORE_ID}/restore" \
  -H 'Content-Type: application/json' -d '{}'
```

An HTTP error or timeout is not permission to repeat the POST: a timed-out request may have
started the restore. Inspect its status and the Weaviate log before deciding what to do.
Use this bounded read-only status check:

```bash
curl -fsS --connect-timeout 5 --max-time 10 \
  "http://127.0.0.1:8080/v1/backups/filesystem/${RESTORE_ID}/restore"
```

For an in-progress status, inspect progress and repeat only this GET when appropriate. If the
status check fails or times out, stop and inspect the log; do not infer completion. Proceed
to step 5 only when the response reports `"status": "SUCCESS"`, not just because curl exited 0.

A status of `FAILED`, or a restore interrupted by a restart, leaves the store in an unknown,
possibly partial state. Do not start the app and do not retry at once: check that no restore is
still running, read the Weaviate log, and before another attempt stop Weaviate and move or
clear the partial data directory again.

**5. Verify Weaviate.** Compare `/usr/local/sbin/semant-weaviate-backup counts` (the installed
`weaviate_backup.py`) with the rehearsal's output for
the same backup (collections, tenants and their statuses, aliases; inactive tenants are listed
by status unless counted as in the rehearsal), check the schema and the named vectors
(`GET /v1/schema`). For a recorded sample of at most 100 chunks, query with each chunk's stored
vector and the intended named vector: look for its id in the top 10, retrying misses in the top
100, as in [import status](../docs/DATA_MAINTENANCE.md#import-status-import_status-884). First
place is not guaranteed: graph search is approximate, and identical vectors can crowd a chunk
out of the results. A query filtered to its id checks that its vector is stored and readable,
not that it is in the graph. Compare the same sample with the rehearsal and investigate
misses before proceeding; a self-retrieval miss alone does not prove a broken restore.

**6. Restore SQLite** with the [SQLite restore steps](#sqlite-backup-399) (hot journal, the
current file kept, `integrity_check` on the selected backup and the restored file), **without
their final app start**. If the restored database predates a schema step the current
release needs, run it now
([SQLite schema steps](#sqlite-schema-steps-522)).

**7. Start and record.** Start the app with the SQLite steps' final command, check search, a collection with its annotations and a
document view, then re-enable the cron jobs and deployments. Record the backup ids, times,
counts and outcome on the incident's issue (and #469).

---

## CI/CD — GitHub Actions

Tests and deployment run on self-hosted GitHub Actions runners, all on **one physical
server** sharing its Docker daemon.

### Runners

#### Runner installation layout

This is the canonical on-host layout for the semANT GitHub Actions runners. Runner
applications are installed below `/opt/actions-runners/`, with one independent
installation per runner:

```text
/opt/actions-runners/
|-- actions-runner-semant-server/
|-- actions-runner-semant-ci-01/
|-- actions-runner-semant-ci-02/
|-- actions-runner-semant-ci-03/
|-- actions-runner-semant-ci-04/
|-- actions-runner-semant-ci-05/
|-- ...
`-- actions-runner-semant-ci-10/
```

Each installation is owned and run by `runner:runner`, contains its own `_work/`
directory for GitHub Actions job workspaces, and is registered as its own systemd
service. Inspect or manage one runner through the `svc.sh` in that runner's installation,
for example:

```bash
cd /opt/actions-runners/actions-runner-semant-ci-01
sudo ./svc.sh status
sudo ./svc.sh stop
sudo ./svc.sh start
```

These paths have different purposes:

| Path | Purpose |
|---|---|
| `/opt/actions-runners/` | Installation root for eleven runner applications (ten CI, one deployment) |
| `/opt/actions-runners/<runner>/_work/` | Job workspace local to one runner installation; GitHub Actions manages its contents |
| `RUNNER_WORKDIR=/opt/runner-workdir` | Root for persistent CI-managed deployments used by the dedicated `semant-server` runner: production is in `semant-demo/`, `test-main` in `semant-demo-test-main/`, and PR previews in `semant-demo-test-pr-<N>/`. It is not a runner installation or runner-local `_work` directory |
| `/opt/semant-demo/` | Operator-managed working directory for shared Compose services run outside CI (the production and test databases, embedder and Topicer). It may also contain app deployment files for manual operation; CI-managed app deployments do not run from this directory |

#### Labels and jobs

| Label | Runners | Jobs |
|---|---|---|
| `semant-ci` | ten CI runners (`actions-runner-semant-ci-01` through `actions-runner-semant-ci-10`) | `test-backend`, `test-frontend`, `test-integration-shard` (two shards, each with its own Weaviate service), `test-integration` (shard gate), `test-browser-shard` (two shards, each with its own Weaviate service and backend), `test-browser` (shard gate), `api-client-drift`, `python-locks` |
| `semant-server` | one dedicated deployment runner (`actions-runner-semant-server`) | `deploy-production`, `deploy-test-main`, `deploy-test-pr`, `teardown-test-pr` |

Jobs select runners with `runs-on: [self-hosted, <label>]`. The ten `semant-ci` runners
let eligible test jobs execute in parallel, while deployments stay on the dedicated
`semant-server` runner that uses `RUNNER_WORKDIR`, the deployment Compose projects and
database paths.

Because all runners share one host, parallel jobs compete for CPU, memory and disk, and
every job's containers (including the per-job Weaviate service of the integration tests)
run on the same Docker daemon. Job containers and service containers are created per
job with unique names and no volumes apart from the shared pip cache below, so jobs do
not see each other's data. Free disk space matters: a full disk fails the Docker builds
of the deploy jobs.

### Workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| `ci-cd.yml` | Push of a `v*.*.*` tag from `main` | Deploy to production |
| `ci-cd.yml` | Push to `main` | Deploy/update `test-main` preview |
| `ci-cd.yml` | PR opened or updated | Deploy/update ephemeral `test-pr-<N>` preview with telemetry enabled; a new preview starts with a copy of the template account ([Preview seed](#preview-seed-901)) |
| `ci-cd.yml` | PR closed | Tear down `test-pr-<N>` preview: remove its collections from the shared test Weaviate, then its database |

Runs are serialized per PR (`test-pr-<N>`) and per ref otherwise (`main`, tags). A new push to a
PR cancels its running checks; the teardown of a closed or merged PR is not cancelled by runs on `main` or other PRs and waits
for that PR's running deploy. Before this grouping (#419), merged PRs often kept their preview.

### Required GitHub Variables

Set these in **Settings → Secrets and variables → Actions → Variables**:

| Variable | Example value | Description |
|---|---|---|
| `BASE_DOMAIN` | `demo.semant.cz` | Base domain; `DOMAIN`, `BACKEND_URL`, `ALLOWED_ORIGIN` are derived from it |
| `RUNNER_WORKDIR` | `/opt/runner-workdir` | Root for the CI-managed production, `test-main` and PR-preview deployment directories used by the `semant-server` runner; separate from `/opt/actions-runners/`, runner-local `_work/` directories and `/opt/semant-demo/` |
| `DEPLOY_SUBDIR` | `semant-demo` | Subdirectory under `RUNNER_WORKDIR` for the production deploy |
| `SQL_DB_DIR` | `/mnt/ssd2/semant_demo_app_data` | Production SQLite database directory (must exist, owned by `runner`) |
| `SQL_DB_DIR_TEST` | `/mnt/ssd2/semant_demo_app_test_data` | Test SQLite database root (subdirectories are created per instance) |
| `PREVIEW_TEMPLATE_USERNAME` (optional) | `preview` (default) | The `test-main` account that new PR previews start with a copy of ([Preview seed](#preview-seed-901)) |
| `CI_PIP_CACHE_DIR` (optional) | `/var/cache/semant-ci/pip` (default) | Host directory for the pip cache shared by the Python CI jobs (see below) |

### Required GitHub Secrets

Set these in **Settings → Secrets and variables → Actions → Secrets**:

| Secret | Used by | Description |
|---|---|---|
| `OPENAI_API_KEY` | production, `test-main` | OpenAI / OpenRouter API key |
| `JWT_SECRET` | production, `test-main` | JWT signing secret (long random string) |
| `OPENAI_API_KEY_PREVIEW` | PR previews only | Separate provider key with a low spending limit (see below) |
| `JWT_SECRET_PREVIEW` | PR previews only | Separate JWT signing secret, different from `JWT_SECRET` |

### PR preview credentials

PR previews run unreviewed PR code on the deployment runner, so `deploy-test-pr` never
receives the production `OPENAI_API_KEY` or `JWT_SECRET`. It writes `OPENAI_API_KEY_PREVIEW`
and `JWT_SECRET_PREVIEW` into the preview `.env` as `OPENAI_API_KEY` and `JWT_SECRET`, so
the application itself needs no change. If either preview secret is missing, the job's first
step ("Check preview credentials") fails with an error naming it; there is no fallback to
the production secrets. Production and `test-main` keep using the production secrets.

A repository administrator provisions them (only administrators can set Actions secrets):

1. **Provider key:** in the OpenAI / OpenRouter account, create a separate project or key
   used only for previews and give it a low monthly budget / spending limit, so a leaked or
   misused key can cost at most that amount. Never reuse the production key.
2. **JWT secret:** generate a fresh value that is not the production one, e.g.
   `openssl rand -base64 48`.
3. Store each value with **Settings → Secrets and variables → Actions → New repository
   secret**, or `gh secret set OPENAI_API_KEY_PREVIEW` / `gh secret set JWT_SECRET_PREVIEW`,
   which read the value from the prompt or stdin. Do not pass values as command-line
   arguments or paste them into issues, logs or chat.

**Rotation.** Rotate after a suspected leak, when someone with access leaves, or
periodically:

1. Create the new provider key (or JWT value) and update the secret as above.
2. Redeploy open previews by pushing to their PRs or re-running their `deploy-test-pr` job;
   each deploy rewrites the preview `.env`. A preview not redeployed keeps the old values.
3. Revoke the old provider key in the provider console. A new `JWT_SECRET_PREVIEW`
   invalidates existing preview logins once a preview is redeployed; users log in again.

The separate credentials limit what preview code can obtain. They are not full isolation:
previews, test jobs and the other deployments share the same server and Docker daemon, and
code running there with access to that daemon can reach more than its own `.env`. That is a
known scope boundary; host separation is not planned.

**Test results versus preview availability.** `deploy-test-pr` does not depend on any test
job: it starts with the checks as soon as the `semant-server` runner is free (#689), so a
preview is built and deployed while the tests run and even when backend, frontend,
integration, browser, API client drift or dependency lock checks fail; this lets developers
diagnose a failing PR by hand. The preview build shares the host and Docker daemon with the
`semant-ci` test jobs. A healthy preview (and a green "Deploy test PR" job) does **not** mean
the PR passed CI or can be merged: the failed checks stay visible on the PR, and branch
protection, not the preview, blocks merging. The deploy job's summary repeats this.

### Preview seed (#901)

A new PR preview has its own empty SQLite database, so it has no accounts. To spare testers
from registering and building a collection by hand, its first deploy copies a **template
account** from `test-main` and the collections it owns. Later pushes to the PR keep whatever
testers changed. A new `tasks.db` gets a `seed_pending` marker beside it, which is removed only
after a seed was attempted. So a first run that was cancelled (a quick follow-up push) or failed
before seeding still seeds on the next run.

**Setting up the template (once, and whenever it should change).** On `test-main`, register
the account `preview` (or the name in the `PREVIEW_TEMPLATE_USERNAME` variable). Create the
collections testers need, with their tags, documents, attributes and annotations. Previews
deployed afterwards start with a copy; existing previews keep theirs.

**What a preview gets**
- **The account,** with a new id and the template's username, email, name and password hash.
  Sign in with the template account's `test-main` password. No new secret is needed, and the
  hash is never printed.
- **A copy of every collection the template owns** (not the ones shared with it), owned by the
  preview account:
  - name, description and colour;
  - tags;
  - exactly the template's chunks and their documents (linked, not copied);
  - attributes (definitions and values, without the change history);
  - annotations and AI suggestions as stored, with their contextual vectors and derived fields.
    Nothing is recomputed. The copies point to the copied tags and attribute values, their
    author is the preview account, and the AI run link is cleared.

  Changing the copy never changes the template.

Why a copy and not the database itself: collections, tags and annotations live in the shared
test Weaviate and are linked to their owner only by user id. An account with the template's id
would open `test-main`'s own collections, and every preview could change them.

**How (`semant_demo.maintenance.preview_seed`).** In "Build and start", after the schema step
and before `up`:
1. `export` runs in `test-main`'s image against `test-main`'s database, opened read-only. It
   writes one seed file (mode 600) into the preview's directory: the template account and its
   collections' ids and attributes. The PR's code thus never reads `test-main`'s users.
   Because of the shared Docker daemon (see above), this is not a security boundary.
2. `import` runs in the PR's image against the preview's database. It creates the account,
   clones the collections and deletes the seed file.

The export runs only while `test-main`'s app image exists. While `test-main` is redeploying,
`compose run` would otherwise build that image a second time.

The job summary shows the counts. Everything short of a full copy is a warning annotation, and
the preview then starts empty or with what was copied:
- a missing template (`"skipped"`);
- no running `test-main`, or one without the command (before the merge of #901);
- a failed step. A failed step of one collection (tags, documents, attributes, annotations)
  doesn't stop the others.

The deployment never fails because of it. Errors never quote the password hash: the user insert
reports only the error type, and the database connection hides statement parameters.

**Teardown.** Before `docker compose down`, `preview_seed remove` runs in the preview's image.
It deletes from the shared Weaviate every collection owned by a user of the preview's database,
seeded or registered there, with its tags, annotations and annotation tenant. Preview user ids
are new UUIDs, so no `test-main` collection matches. A failure is a warning. Collections left by
previews closed before #901, and uploaded private documents, are not covered (#902).

### First-time Server Setup

Create the database directories and grant the runner user ownership:

```bash
sudo mkdir -p /mnt/ssd2/semant_demo_app_data
sudo mkdir -p /mnt/ssd2/semant_demo_app_test_data
sudo chown runner:runner /mnt/ssd2/semant_demo_app_data
sudo chown runner:runner /mnt/ssd2/semant_demo_app_test_data
```

### Shared pip cache for CI jobs

The backend, integration and browser test jobs mount `CI_PIP_CACHE_DIR` (default
`/var/cache/semant-ci/pip`) into their containers as pip's cache (`PIP_CACHE_DIR=/pip-cache`),
so pinned packages are not downloaded on every run. All ten `semant-ci` runners use the same
directory: pip writes each cache entry to a temporary file and renames it into place, so
concurrent jobs never read a partial entry. Runners on another host need their own
directory.

The cache is a **trusted directory**; only the CI job containers may write to it. The jobs
install `semant_demo_backend/requirements-dev.lock` with `--require-hashes`, and pip checks
every downloaded archive against the lock's hashes, including archives served from the
cache. That does not cover everything in the cache: a wheel that pip builds locally from a
source distribution is stored under `wheels/` and reused after pip checks only the source
archive hash recorded next to it, not the wheel itself. PyICU publishes only a source
distribution, so its wheel is built into the shared cache; the editable project is built
in a temporary cache that is discarded. A cached PyICU wheel is linked against the ICU of
the image that built it, so every job that installs the backend lock must use the same
`python:3.12` base (see [CI images](#ci-images)); otherwise clear the cache.

The job containers run as uid 1025, gid 1027. Setup (already done on the server):

```bash
sudo mkdir -p /var/cache/semant-ci/pip
sudo chown 1025:1027 /var/cache/semant-ci/pip
sudo chmod 775 /var/cache/semant-ci/pip
```

**Checking it works.** Before installing, the "Install pinned dependencies" step tries to
create a file in the cache and prints `pip cache /pip-cache is writable by 1025:1027`. If
that fails it adds a `pip cache unavailable` warning annotation to the run, showing the
directory's owner and mode. pip itself only prints a warning, disables the cache and
downloads everything, so a green job does not prove that the cache works. In a working run,
the step log shows `Using cached …` for the packages, and the cache directory on the host
is not empty:

```bash
sudo du -sh /var/cache/semant-ci/pip
```

**Cleaning it.** pip never prunes the cache, so it grows with dependency updates (about
160 MB for one lock). Clear it when disk space is needed or if you suspect a bad entry;
the next run refills it:

```bash
sudo find /var/cache/semant-ci/pip -mindepth 1 -delete
```

### CI images

The browser smoke-test shards run in `localhost:5000/semant-ci-browser`, built from
[`ci/Dockerfile.browser`](ci/Dockerfile.browser): the CI `python:3.12` image plus Node and
the Chromium build matching the Playwright version in `semant_demo_frontend/package-lock.json`.
The GitHub Actions runner always pulls a job's image, so a host-local image must come from a
registry. CI runs only on this server, so a local registry serves it on `127.0.0.1:5000`
(Docker trusts localhost registries without TLS). Start it once; it restarts with Docker
and keeps images in a named volume:

```bash
docker compose -f deploy/ci/docker-compose.registry.yml up -d
curl -fsS http://localhost:5000/v2/_catalog
```

If the registry is down, the browser shards fail when pulling their image.

**Rebuild the image** after a Playwright upgrade (the "Verify browser test toolchain" step
fails with "Browser CI image out of date") or when the `python:3.12` tag moves to another
Debian release (another ICU), then put the printed digest into the `test-browser-shard`
job in `.github/workflows/ci-cd.yml`:

```bash
deploy/ci/build-browser-image.sh
```

### User manual screenshots (#877)

The app image packages the manual's screenshots (`help/images/<id>.png`) of the commit it
builds. They are not in Git: the CI job *Manual screenshots* (`manual-images`) captures every
image `docs/user` references from the seeded synthetic test profile with fake AI providers,
for the deployed commit (the PR head for previews), and uploads the bundle with a manifest of
its commit and image digests. Each deployment job then replaces `manual-images/` in its
deploy directory, the Compose build context, with that run's bundle. `deploy/Dockerfile`
verifies it against the commit it cloned, before and after the frontend build, and fails on a
missing, changed, extra or other-commit image; there is no fallback to older images. The
runtime needs no browser tooling and no CI artifact. PR previews therefore wait for the
capture (a few minutes), not for the tests; a failed capture skips the preview and fails the
*CI result* gate.

The bundle is kept for 7 days. To retry a deployment later, re-run its workflow run's
*Manual screenshots* job: GitHub re-runs the jobs that depend on it, so the deployment gets a
fresh bundle of the same commit (the re-run replaces the run's artifact).

**Manual builds** (`./update.sh app-build`) need the same bundle in the deploy directory:
download the `manual-images` artifact of the CI run for that commit, or capture it with
`make manual-images` in a clean checkout of that commit and copy
`semant_demo_frontend/public/help/images/` to `manual-images/`.

### Docker image build cache for deployment jobs

CI production, test-main and PR-preview jobs build the app image with the Docker build
cache (without `--no-cache`). Each job sets `COMMIT` to the exact revision being
deployed. A different `COMMIT` reruns the Git fetch and source-dependent build steps;
unchanged runtime dependencies (`requirements-runtime.lock`) and frontend dependencies
(`package.json`, `package-lock.json`, `.npmrc` and `test/unit/environment/`) can reuse
cached installation layers.

`--no-cache` disables reuse but still stores build layers. The previous deployment builds
added about 1.5 GB each (~29 GB/day observed on 11–15 November 2026). Cache reuse cuts
this redundant growth but does not cap disk usage: monitor Docker build-cache usage and
schedule a controlled cleanup or BuildKit garbage-collection policy when needed.

**Manual builds:** An empty `COMMIT` with a moving `BRANCH` can reuse a cached Git
clone and build stale branch content. Supply an explicit commit SHA when freshness matters;
the CI deployment jobs always do so.

### Production Deployment

```bash
git tag v1.2.3
git push origin v1.2.3
```

The workflow validates the database directory, clones the tagged deploy files, builds the image, applies the [SQLite schema steps](#sqlite-schema-steps-522), starts the containers, runs a health check, and rolls back automatically if the health check fails or a schema step refuses.
