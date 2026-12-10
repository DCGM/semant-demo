# Thin wrappers around the project's tool commands. Each recipe is the documented command;
# see CONTRIBUTING.md for running them without Make.

VENV ?= .venv
PYTHON ?= $(VENV)/bin/python
# Absolute path when PYTHON is a path, so recipes can change directory.
PY := $(if $(findstring /,$(PYTHON)),$(abspath $(PYTHON)),$(PYTHON))
FAST_TESTS := not integration and not live and not benchmark

.PHONY: setup docker-check deps-check deps-check-backend deps-check-frontend check check-backend check-classifier check-frontend check-docs check-manual api-generate api-check lock lock-check test-integration test-e2e manual-images e2e-dev-manual-images \
	dev-up dev-down dev-backend dev-frontend dev-reset dev-status dev-verify dev-add-documents \
	e2e-dev-start e2e-dev-test e2e-dev-capture e2e-dev-rebuild e2e-dev-restart e2e-dev-stop e2e-dev-status

## Install pinned development dependencies (backend venv and frontend node_modules).
setup:
	test -x $(PYTHON) || python3.12 -m venv $(VENV)
	$(PY) -m pip install -r semant_demo_backend/requirements-dev.lock
	$(PY) -m pip install --no-deps -e semant_demo_backend
	cd semant_demo_frontend && npm ci

## Fail fast if .venv or node_modules no longer match their locks (after a pull or branch
## switch). The targets below run it first; cheap: compares versions, installs nothing.
deps-check: deps-check-backend deps-check-frontend

deps-check-backend:
	@test -x "$(PY)" || command -v "$(PY)" >/dev/null || { echo "no Python at $(PY); run make setup, or set PYTHON" >&2; exit 1; }
	@$(PY) scripts/check_python_deps.py

deps-check-frontend:
	@node semant_demo_frontend/scripts/check-deps.mjs

## Whether Docker works here, with a specific diagnosis if not (also checks the Weaviate image,
## pulling it if missing). The Docker-dependent targets below run the same check.
docker-check:
	@scripts/docker-preflight.sh --image

## Seeded local development environment (scripts/local-dev.sh; docs/DEVELOPMENT.md). Needs
## Docker. `dev-up` starts the development Weaviate and seeds it and .dev-data/semant.db on
## first use only; run `dev-backend` and `dev-frontend` in their own terminals.
dev-up:
	PYTHON="$(PY)" scripts/local-dev.sh up

dev-down:
	scripts/local-dev.sh down

dev-backend:
	PYTHON="$(PY)" scripts/local-dev.sh backend

dev-frontend:
	scripts/local-dev.sh frontend

## Destroys the development data and reseeds it; a dry run unless confirmed (CONFIRM=yes).
dev-reset:
	PYTHON="$(PY)" CONFIRM="$(CONFIRM)" scripts/local-dev.sh reset

dev-status:
	PYTHON="$(PY)" scripts/local-dev.sh status

dev-verify:
	PYTHON="$(PY)" scripts/local-dev.sh verify

## Adds synthetic metadata-only documents to the development store (#361): COUNT (default
## 2000) and OUTLIERS=no to omit the years 311 and 2879. Repeatable; dev-reset removes them.
dev-add-documents:
	PYTHON="$(PY)" COUNT="$(COUNT)" OUTLIERS="$(OUTLIERS)" scripts/local-dev.sh add-documents

## Fast offline checks: lint, types, unit tests and generated-client drift.
check: check-backend check-classifier check-frontend check-docs api-check

check-backend: deps-check-backend
	cd semant_demo_backend && $(PY) -m ruff check .
	cd semant_demo_backend && $(PY) -m pytest -m "$(FAST_TESTS)"

## Ruff for the chunk classifier in data_tools/meta_data_enrichment (#676); its tests run in the
## backend suites. Other data_tools/ subprojects are not linted yet.
check-classifier: deps-check-backend
	cd data_tools/meta_data_enrichment && $(PY) -m ruff check .

## Relative links and their heading fragments in the project's Markdown resolve (#687, #957);
## the documentation-only CI check. ARGS="--untracked" also checks new files, or name files.
check-docs:
	python3 scripts/check_doc_links.py $(ARGS)

## The built-in Help's manual (docs/user/, #875) against its contract (docs/user/README.md):
## front matter, ids, navigation, links, sections, named images and source pointers. Part of
## check-frontend; this runs only it, offline, without Docker or generated images.
check-manual: deps-check-frontend
	cd semant_demo_frontend && npx vitest run test/unit/helpManual.spec.ts test/unit/manualImages.spec.ts

check-frontend: deps-check-frontend
	cd semant_demo_frontend && npm run lint
	cd semant_demo_frontend && npm run typecheck
	cd semant_demo_frontend && npm test

## Real-Weaviate tests in a throwaway, test-owned Weaviate container (needs Docker).
## ARGS selects tests while iterating; quote as on a shell command line, e.g.
##   make test-integration ARGS="tests/integration/test_annotations.py -k deletion"
##   make test-integration ARGS="tests/integration/test_access.py -k 'case_a or case_b'"
## ARGS is expanded outside the quoted sh -c script and arrives as "$$@", so its quoting
## survives (#696).
test-integration: deps-check-backend
	scripts/with-test-weaviate.sh sh -c 'cd semant_demo_backend && py="$$1" && shift && exec "$$py" -m pytest -m integration "$$@"' \
		test-integration "$(PY)" $(ARGS)

## Browser smoke tests: build the frontend and run it against the deterministic backend
## profile (test-owned Weaviate, fixture corpus, fake AI providers). Needs Docker.
## Headless Chromium needs no display; with a forwarded one (ssh -X) it stalls ~25 s.
test-e2e: deps-check
	@# Docker before the Chromium download; an external SEMANT_TEST_WEAVIATE_HOST needs none.
	@test -n "$$SEMANT_TEST_WEAVIATE_HOST" || scripts/docker-preflight.sh --image
	cd semant_demo_frontend && npx playwright install --only-shell chromium
	scripts/with-test-weaviate.sh sh -c 'cd semant_demo_frontend && env -u DISPLAY PYTHON="$(PY)" npm run test:e2e'

## The user manual's screenshots (#877): capture every image docs/user references from a fresh
## seeded profile, as deployment does, into semant_demo_frontend/public/help/images (ignored by
## Git; `quasar dev` and local builds show them). Deployment does not need it: CI captures for
## the deployed commit. e2e-dev-manual-images uses the running fast loop (make e2e-dev-start).
MANUAL_IMAGES := semant_demo_frontend/public/help/images
MANUAL_COMMIT = $$(git rev-parse HEAD)$$(test -z "$$(git status --porcelain)" || echo -dirty)

manual-images: deps-check
	@test -n "$$SEMANT_TEST_WEAVIATE_HOST" || scripts/docker-preflight.sh --image
	cd semant_demo_frontend && npx playwright install --only-shell chromium
	node semant_demo_frontend/scripts/manualImages.mjs clean $(MANUAL_IMAGES)
	scripts/with-test-weaviate.sh sh -c 'cd semant_demo_frontend && env -u DISPLAY E2E_MANUAL=1 PYTHON="$(PY)" npx playwright test'
	node semant_demo_frontend/scripts/manualImages.mjs manifest $(MANUAL_IMAGES) "$(MANUAL_COMMIT)"

e2e-dev-manual-images: deps-check-frontend
	node semant_demo_frontend/scripts/manualImages.mjs clean $(MANUAL_IMAGES)
	scripts/e2e-dev.sh manual $(ARGS)
	node semant_demo_frontend/scripts/manualImages.mjs manifest $(MANUAL_IMAGES) "$(MANUAL_COMMIT)"

## Fast local browser-test loop (scripts/e2e-dev.sh; docs/DEVELOPMENT.md). Not a substitute
## for the fresh `make test-e2e` suite (CONTRIBUTING.md §4). Start once, run selected specs
## repeatedly, then stop:
##   make e2e-dev-start
##   make e2e-dev-test ARGS="test/e2e/searchResultCards.spec.ts --grep phone"
##   make e2e-dev-stop
e2e-dev-start: deps-check
	@scripts/docker-preflight.sh --image
	cd semant_demo_frontend && npx playwright install --only-shell chromium
	PYTHON="$(PY)" scripts/e2e-dev.sh start

e2e-dev-test: deps-check-frontend
	scripts/e2e-dev.sh test $(ARGS)

e2e-dev-capture: deps-check-frontend
	scripts/e2e-dev.sh capture $(ARGS)

e2e-dev-rebuild: deps-check-frontend
	scripts/e2e-dev.sh rebuild

e2e-dev-restart: deps-check
	PYTHON="$(PY)" scripts/e2e-dev.sh restart

e2e-dev-stop:
	scripts/e2e-dev.sh stop

e2e-dev-status:
	scripts/e2e-dev.sh status

## Regenerate the TypeScript client from the backend schema (needs Java 11+).
api-generate: deps-check
	cd semant_demo_frontend && PYTHON=$(PY) npm run api-generate

api-check: deps-check
	cd semant_demo_frontend && PYTHON=$(PY) npm run api-check

## Regenerate the backend Python locks after changing requirements*.txt (needs pip-tools).
lock:
	LOCK_COMPILER=$(VENV)/bin/pip-compile scripts/python-locks.sh update

## Fail if either backend Python lock is stale for its requirements (needs network).
lock-check:
	LOCK_COMPILER=$(VENV)/bin/pip-compile scripts/python-locks.sh check
