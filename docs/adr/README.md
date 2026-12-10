# Architecture decisions

These records keep agreed decisions, their reasons and the alternatives considered. Current
behaviour is described in the guides the [feature map](../ARCHITECTURE.md#feature-map) links,
open work is on GitHub issues, and historical design evidence, including the pre-refactor
[review notes](../archive/refactor-2026/REVIEW_NOTES.md), is in the
[archive](../archive/README.md).

A record's **decision status** says whether the decision holds: *accepted*, *accepted,
amended* (a later dated amendment in the record changes part of it) or *partly superseded*
(another record replaces part of it). Whether it is implemented is a separate column; when and
where a migration ran is recorded on the issue, not here. Current behaviour is described in the
reference the last column names, and where an older record's technical detail differs from it,
the reference and the code are current.

| Record | Decision | Implementation | Current reference |
| --- | --- | --- | --- |
| [0001 - Simple feature monolith](0001-simple-feature-monolith.md) | accepted | implemented (#197) | [ARCHITECTURE](../ARCHITECTURE.md#module-map) |
| [0002 - Best-effort writes](0002-best-effort-writes.md) | accepted | implemented; envelope details optional | [ARCHITECTURE](../ARCHITECTURE.md#design-principles) |
| [0003 - Request-scoped AI](0003-request-scoped-ai.md) | accepted; retry and regeneration policy still proposed | implemented; suggestion runs keep a persistent history (#801, ADR 0010) | [AI_SERVICES](../AI_SERVICES.md#execution-contract) |
| [0004 - Storage and annotation search](0004-storage-and-annotation-search.md) | partly superseded by 0008 (span storage) and 0013 (chunk tag search) | storage in Weaviate and SQL identity storage implemented | [DATABASE](../DATABASE.md) |
| [0005 - Testing contract](0005-testing-contract.md) | accepted | implemented | [CONTRIBUTING](../../CONTRIBUTING.md#4-testing-contract) |
| [0006 - Context and text](0006-context-and-text.md) | accepted, amended (neighbouring context, #930) | implemented, including line-level text/scan correspondence (#351); polygons may be added later | [CHAT](../CHAT.md), [PAGE_LAYOUT](../PAGE_LAYOUT.md) |
| [0007 - Access and collaboration](0007-access-and-collaboration.md) | accepted, amended (corpus document rights, #279) | implemented | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#rights) |
| [0008 - Multi-tenant annotation storage](0008-multi-tenant-annotation-storage.md) | accepted | implemented (#327); idle deactivation implemented but disabled by default | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#storage-one-tenant-per-collection) |
| [0009 - Derived annotation data](0009-derived-annotation-data.md) | accepted, amended (absolute positions, #463) | implemented (#328, #463) | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#derived-data-and-revisions) |
| [0010 - Annotation provenance and edit versions](0010-annotation-provenance-and-edit-versions.md) | accepted, amended (persistent run history, #801) | implemented (#460) | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#provenance-and-edit-conflicts) |
| [0011 - Collection attributes](0011-collection-attributes.md) | accepted | implemented (#331) | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#collection-attributes) |
| [0012 - Contextual chat](0012-contextual-chat.md) | accepted, amended (dated in the record) | implemented for Search, documents and collections; the annotation workspace keeps its own span discussion (#938) | [CHAT](../CHAT.md) |
| [0013 - No chunk tag references](0013-no-chunk-tag-references.md) | accepted | implemented (#733) | [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#span-annotations) |

## Confirmed decisions

| ID | Decision | Continuing contract |
| --- | --- | --- |
| Q1 | Shared users may edit annotations, not collection membership. | Separate annotation and membership checks and denial tests. |
| Q2 | ~~Search uses chunk tag attributes.~~ Superseded by ADR 0013 (2026-11-17): no chunk tag attributes, no tag-filtered chunk search. Document view/export/concordances select manual, automatic, or both. | Annotations are read from spans only. Do not impose approved-only defaults. |
| Q3 | Search chat uses retrieved results or an explicitly selected subset. | Explicit source set; no silent query rerun or scope expansion. Applied to the sidebar chats by ADR 0012; a result's neighbouring chunks may be read as its context (ADR 0006 amendment, #930). |
| Q4 | Real-time means local Document-view annotation, including immediate streamed AI suggestions. | Scope-safe UI updates; no cross-user synchronization requirement. |
| Q5 | Line-level text-image correspondence, by a frontend mapping; polygons may be added later. | Preserve text/source anchors; geometry stays optional. Implemented from page layout files and `layoutStart` anchors ([PAGE_LAYOUT.md](../PAGE_LAYOUT.md)); polygons remain future work. |

These answers supersede the initial Q1–Q5 proposals. Changes to agreed behavior
require an explicit issue, review and ADR update; do not silently broaden scope.

## Deferred implementation decisions

Q6 (server-side persistent or shared chat history) remains future work; conversations kept
in the browser are implemented ([CHAT](../CHAT.md#conversations)); preserve current request-scoped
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

Record date, decision status, context, decision, alternatives and consequences. Amend a
record with a dated note of what changed and why, or supersede it with a new record that names
what it replaces; never rewrite an accepted decision silently. Keep implementation detail in
the current reference and rollout evidence (which store, when) on the issue or its run
record. Do not list placeholder people as approved reviewers or mark future work implemented.
