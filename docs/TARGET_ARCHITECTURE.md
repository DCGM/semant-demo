# Architecture principles and future directions

This page holds **ongoing design constraints**, not a second implementation plan. The original design proposal is [archived](archive/refactor-2026/TARGET_ARCHITECTURE.md).

The authoritative description of what the application **does today** is [ARCHITECTURE.md](ARCHITECTURE.md). Adopted contracts and decisions are in the [ADRs](adr/README.md), and future product objectives are in [VISION.md](VISION.md). Track new implementation work with a scoped GitHub issue, linked from [TODO.md](TODO.md) when appropriate.

## Current architectural principles

- Keep one feature-oriented FastAPI application with explicit request dependencies and application-lifespan resources; storage and external-provider calls belong in `adapters/`. Add layers or interfaces only when they solve a demonstrated problem.
- Services enforce collection- and resource-level authorization; [ADR 0007](adr/0007-access-and-collaboration.md) defines what shared users may change.
- Store annotations in Weaviate as spans only, in one tenant per collection; chunks hold no tag projection ([ADR 0013](adr/0013-no-chunk-tag-references.md)). Treat failed later steps of a write (derived data, vectors) as **partial**, not as rollback successes ([ADR 0002](adr/0002-best-effort-writes.md)).
- Keep AI proposal generation request-scoped with progressive results and cancellation, not an implicit durable job system ([ADR 0003](adr/0003-request-scoped-ai.md)). Durable bulk jobs were considered and not planned ([#43](https://github.com/DCGM/semant-demo/issues/43)); suggestion runs keep persistent history, not a job queue ([ADR 0010](adr/0010-annotation-provenance-and-edit-versions.md)).
- Preserve canonical corpus text, document IDs and UTF-16 span coordinates. Line-level text-to-scan correspondence is implemented in the frontend from stored PAGE-derived layout files and chunk anchors ([PAGE_LAYOUT.md](PAGE_LAYOUT.md)); stored polygons or other geometry remain optional future work ([ADR 0006](adr/0006-context-and-text.md)).
- Partition frontend state by user/collection/document and reject late responses. Search chat scope is decision Q3 in the [ADR index](adr/README.md#confirmed-decisions).
- Keep deterministic offline fast tests, real-store integration tests and small browser smoke tests; require passing CI and generated API client drift checks before merging to protected `main` ([CONTRIBUTING](../CONTRIBUTING.md)).

## Open boundaries

See [TODO.md](TODO.md) for relevant issues, and the accepted limit on multi-request AI concurrency (#227, not planned), and data/index repair as explicitly reviewed maintenance. These do not require reintroducing obsolete architectural layers.
