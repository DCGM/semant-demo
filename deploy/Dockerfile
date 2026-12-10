
FROM alpine AS git
LABEL project=semant-demo

RUN apk add --no-cache git 

ARG REPO=https://github.com/DCGM/semant-demo.git
ARG BRANCH=main
# Full commit SHA to build. CI sets it to the commit the deploy run is for (the same commit its
# deploy files come from), so a later push to BRANCH cannot change what is deployed.
# Empty: build the current tip of BRANCH.
ARG COMMIT=

RUN if [ -n "${COMMIT}" ]; then \
        git init -q /tmp/repo && \
        git -C /tmp/repo fetch --depth 1 "${REPO}" "${COMMIT}" && \
        git -C /tmp/repo checkout -q FETCH_HEAD && \
        test "$(git -C /tmp/repo rev-parse HEAD)" = "${COMMIT}"; \
    else \
        git clone --branch "${BRANCH}" --depth 1 "${REPO}" /tmp/repo; \
    fi
# The commit actually built, which the manual's screenshots must have been captured for (#877).
RUN git -C /tmp/repo rev-parse HEAD > /tmp/source-commit


# The frontend is built from the committed generated API client (src/generated/api), which
# CI checks against a fresh generation (api-client-drift); it is not regenerated here.
FROM node:22.23.4-bookworm@sha256:18a6d90fd60542269850c80ca03b29b1d9b14d6b221ac7ee8e35b0d33ef904bd AS node-build
WORKDIR /repo/semant_demo_frontend
# Install from the manifests (and the local file: dependency) alone, so the npm ci layer is
# reused from the build cache until they change; the rest of the source arrives afterwards.
COPY --from=git /tmp/repo/semant_demo_frontend/package.json \
                /tmp/repo/semant_demo_frontend/package-lock.json \
                /tmp/repo/semant_demo_frontend/.npmrc ./
COPY --from=git /tmp/repo/semant_demo_frontend/test/unit/environment/ ./test/unit/environment/
RUN npm ci
COPY --from=git /tmp/repo/ /repo/
# The user manual's screenshots (#877), captured by CI from the seeded synthetic instance for
# the commit this deployment builds (ci-cd.yml, manual-images) and handed over in the build
# context. Refused unless complete for the manual's references, unchanged and captured for the
# commit built: there is no fallback to older images. Help serves them as help/images/<id>.png.
COPY manual-images/ /tmp/manual-images/
COPY --from=git /tmp/source-commit /tmp/source-commit
RUN node scripts/manualImages.mjs verify /tmp/manual-images "$(cat /tmp/source-commit)" && \
    mkdir -p public/help && cp -R /tmp/manual-images public/help/images
ARG BACKEND_URL
RUN BACKEND_URL=${BACKEND_URL} npx quasar build && \
    node scripts/manualImages.mjs verify dist/spa/help/images "$(cat /tmp/source-commit)"



FROM python:3.12 AS python-builder
# libicu-dev and pkg-config: PyICU (#666) is built from source against the system ICU.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ build-essential libicu-dev pkg-config && \
    rm -rf /var/lib/apt/lists/*
# Install the hashed runtime lock, which pins the same versions as the CI-tested dev lock;
# --require-hashes also rejects any dependency the lock does not pin, so nothing is resolved
# here. requirements.txt only declares the direct dependencies (#139).
COPY --from=git /tmp/repo/semant_demo_backend/requirements-runtime.lock /tmp/requirements-runtime.lock
RUN pip install --user --no-cache-dir --require-hashes -r /tmp/requirements-runtime.lock && \
    pip check



FROM python:3.12-slim AS backend
# The ICU runtime library PyICU was built against: the libicuNN of this Debian release, the one
# python:3.12 (the builder) is based on. The import check fails the build if they differ.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        "$(apt-cache search --names-only '^libicu[0-9]+$' | cut -d' ' -f1 | sort -V | tail -n1)" && \
    rm -rf /var/lib/apt/lists/*
COPY --from=python-builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH
RUN python -c "import icu; print('ICU', icu.ICU_VERSION)"
COPY --from=git /tmp/repo/semant_demo_backend /app
COPY --from=node-build /repo/semant_demo_frontend/dist/spa /app/static
WORKDIR /app
# Production server without the reloader (#298); run.py is the local development entry point.
ENTRYPOINT ["sh", "-c", "exec python -m uvicorn semant_demo.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
