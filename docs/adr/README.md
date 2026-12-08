# Architecture decisions

These records capture agreed behavior and constraints for the current application.
The core decisions are implemented; future proposals are clearly identified.
Current code is described in [ARCHITECTURE.md](../ARCHITECTURE.md), ongoing
work in [TODO.md](../TODO.md), and historical design evidence, including the pre-refactor
[review notes](../archive/refactor-2026/REVIEW_NOTES.md), in the
[archive](../archive/refactor-2026/README.md).

| Record | Status |
| --- | --- |
| [0001 - Simple feature monolith](0001-simple-feature-monolith.md) | Implemented architecture; classes/interfaces optional. |
| [0002 - Best-effort writes](0002-best-effort-writes.md) | Implemented partial-outcome principle; further envelope details are optional refinements. |
| [0003 - Request-scoped AI](0003-request-scoped-ai.md) | Agreed lifecycle; detailed events/retry policy proposed. |
| [0004 - Storage and annotation search](0004-storage-and-annotation-search.md) | Storage in Weaviate still applies; its chunk-tag search is superseded by 0013. |
| [0005 - Testing contract](0005-testing-contract.md) | Implemented baseline; detailed test guidance supporting CONTRIBUTING. |
| [0006 - Context and text](0006-context-and-text.md) | Search context agreed and implemented (neighbouring context amended, #930); line-level correspondence implemented as frontend mapping from stored chunk-start anchors (#351, validated in #546). |
| [0007 - Access and collaboration](0007-access-and-collaboration.md) | Implemented shared annotation editing, owner-only membership and local progressive UI. |
| [0008 - Multi-tenant annotation storage](0008-multi-tenant-annotation-storage.md) | Implemented one annotation tenant per collection; deployed stores migrated 2026-10-18; idle deactivation pending. |
| [0009 - Derived annotation data](0009-derived-annotation-data.md) | Implemented (#328, #463): annotation text, context, absolute document positions and a revision-guarded contextual vector; on production and the shared test store since 2026-10-25. |
| [0010 - Annotation provenance and edit versions](0010-annotation-provenance-and-edit-versions.md) | Implemented (#460): current-state provenance on annotations and `editVersion` conflicts for single and batch writes; recorded on production since `v0.1.29` (2026-10-24). Suggestion run history in SQL added by #801. |
| [0011 - Collection attributes](0011-collection-attributes.md) | Implemented (#331): SQL definitions, exact `attributeValues` assignments on approved annotations, `attributeVersion` conflicts and change records, edited and assigned in the collection's workspace; schema on production and the shared test store since 2026-10-25. |
| [0012 - Contextual chat](0012-contextual-chat.md) | Accepted; document and Search chat implemented, collection chat backend only (#247): chats in the right sidebar with in-memory or browser-kept history per scope and scoped server routes that load sources by ID. Current behaviour: [CHAT.md](../CHAT.md). |
| [0013 - No chunk tag references](0013-no-chunk-tag-references.md) | Implemented with #733: chunks hold no tag references, tag-filtered chunk search removed (active legacy filters refused, 422); existing stores keep inert references. |

## Confirmed decisions

| ID | Decision | Continuing contract |
| --- | --- | --- |
| Q1 | Shared users may edit annotations, not collection membership. | Separate annotation and membership checks and denial tests. |
| Q2 | ~~Search uses chunk tag attributes.~~ Superseded by ADR 0013 (2026-11-17): no chunk tag attributes, no tag-filtered chunk search. Document view/export/concordances select manual, automatic, or both. | Annotations are read from spans only. Do not impose approved-only defaults. |
| Q3 | Search chat uses retrieved results or an explicitly selected subset. | Explicit source set; no silent query rerun or scope expansion. Applied to the sidebar chats by ADR 0012; a result's neighbouring chunks may be read as its context (ADR 0006 amendment, #930). |
| Q4 | Real-time means local Document-view annotation, including immediate streamed AI suggestions. | Scope-safe UI updates; no cross-user synchronization requirement. |
| Q5 | Line-level text-image correspondence is planned, possibly by frontend chunk-to-ALTO mapping; polygons may be added later. | Preserve text/source anchors; geometry stays optional. Implemented in the frontend from page layout files and `layoutStart` anchors ([PAGE_LAYOUT.md](../PAGE_LAYOUT.md)); polygons remain future work. |

These answers supersede the initial Q1–Q5 proposals. Changes to agreed behavior
require an explicit issue, review and ADR update; do not silently broaden scope.

## Deferred implementation decisions

Q6 (persistent/shared chat history) remains future work; preserve current request-scoped
behavior until deliberately changed. Alignment placement, matching algorithm, optional polygon schema, export
formats, and annotation-selector field mappings belong to their feature changes, not
unrelated feature changes. Do not invent extra stored fields merely to anticipate them.

Before adding generation retries, define duplicate handling and preserve human-reviewed
work. Validate external provider data permissions when enabling new integrations. These
are implementation safeguards, not requests to reopen agreed lifecycle or storage choices.

Testing/tool choices (pytest, Vitest/Vue Test Utils, Playwright, blocking deterministic CI)
are implemented in the development toolchain, including the browser smoke suite in CI
([#212](https://github.com/DCGM/semant-demo/issues/212)). See [CONTRIBUTING](../../CONTRIBUTING.md).

## Updating decisions

Record date, status, context, decision, consequences, and verification. Mark changes to
proposals explicitly; retain a short note of what they supersede. Add an owner on adoption.
Do not list placeholder people as approved reviewers or mark future work implemented.
