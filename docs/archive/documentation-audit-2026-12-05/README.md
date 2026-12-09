# semANT documentation audit and update roadmap

**Date:** 5 December 2026  
**Repository:** [DCGM/semant-demo](https://github.com/DCGM/semant-demo)  
**Code/documentation snapshot:** [`887ef849a6c87c091d18182006d523d7a528db43`](https://github.com/DCGM/semant-demo/commit/887ef849a6c87c091d18182006d523d7a528db43), including PR #936.  
**Status:** historical assessment and proposed implementation roadmap, as of 5 December 2026. Not current instructions or accepted requirements. The audit itself was read-only. Follow-up work is tracked in [#951](https://github.com/DCGM/semant-demo/issues/951).

## 1. Assessment

The documentation is substantial and often useful, but its authority and organization need repair. The main weakness is accumulated inconsistency: a feature change is documented in one place while an earlier rule, diagram, status label or example survives elsewhere. An agent can follow the shared development contract and still be instructed to preserve behavior that has already been removed.

The highest-value work is to correct those contradictions, establish one maintained home for each contract, and make task-specific information easier to find. Additional documentation should fill identifiable gaps—especially a current application explanation for humans—not become another parallel manual for agents.

| Dimension | Assessment | Practical consequence |
| --- | --- | --- |
| Coverage | Strong for implementation, operations and constraints | Preserve useful knowledge rather than starting again. |
| Consistency | Several direct contradictions in authoritative documents | Correct these before moving or shortening files. |
| Navigation | Good entrypoints, but oversized destination pages | Improve the route from a task to one focused reference. |
| Audience separation | Partial | Human research workflows, API details and code mechanics frequently share the same paragraph. |
| Currency | Mixed | Recently updated files can still contain stale earlier sections. |
| Historical separation | Good foundation, incomplete application | Some reports and completed audit ledgers remain alongside current guides and still sound actionable. |
| Maintenance process | Useful existing rules, incomplete enforcement | Keep the friction convention and targeted documentation checks; improve canonical ownership and anchors. |

The compact [AGENTS.md](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/AGENTS.md) is a strength. It routes agents through CONTRIBUTING and relevant sections instead of requiring every guide. Keep that approach. The previous [October documentation audit](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/archive/DOCS_AUDIT_2026-10.md) already recommended several of these boundaries, and many improvements were implemented. This audit identifies where growth and later changes have weakened them again.

### Scope and evidence

- Inventoried **80 authored Markdown files**, excluding generated API-client documentation. They total **1,304,448 bytes and 184,767 whitespace-delimited words**; ten files are in the explicit archive. Seventy remain outside it, including dated reports. These are size measurements, not token estimates or a claim that every paragraph received equal scrutiny.
- Reviewed the principal agent/contributor entrypoints, architecture and all 13 ADRs, feature documentation, development/testing instructions, deployment and maintenance boundaries, and relevant historical audits. Used targeted code/configuration checks to establish concrete discrepancies.
- Enumerated and screened **all 162 open issues**: full bodies were collected, with deeper examination of documentation/process/architecture-relevant requirements and selected discussions. Relevant closed issues were also checked to distinguish fixed, declined and remaining work. The accompanying issue map contains every open issue; it does not propose 162 documentation tasks.
- Collected **all 50 PRs updated during the GitHub date window 21 November–5 December 2026 inclusive**, including their bodies and **398 discussion/review entries**. Forty-five were created in the window; five were created on 20 November and remained active. At the snapshot, 41 had merged, seven were open and two closed without merging. This is a friction/documentation review, not a new correctness review of every implementation.
- Ran the existing **`make check-docs`**: it passed, reporting **80 Markdown files and zero broken relative file links**. Additional inspection found **two broken heading-fragment links** that its implementation deliberately does not check.
- Did not perform a fresh dependency-install/application walkthrough, execute application test suites, inspect live deployments or run maintenance/model jobs. Deployment claims below are attributed to dated repository records, not newly measured production state.

## 2. Concrete problems to fix first

Priorities in this report concern documentation work. They do not assert that every discrepancy is an application defect.

### 2.1 The contributor contract requires a removed search representation

[CONTRIBUTING §5](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/CONTRIBUTING.md#5-data-failures-and-safety) instructs contributors to keep annotation search on chunk-tag attributes. Related descriptions remain in SEARCH_FILTERS, ADR 0007 and an architecture sequence diagram. However, [ADR 0013](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/adr/0013-no-chunk-tag-references.md) records their removal, and the [current request schema](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_backend/semant_demo/features/search/schemas.py#L89-L135) rejects active legacy tag filters.

**Fix:** amend the contributor rule and every active summary/example of that rule together. Preserve ADR 0004 as partly superseded rationale with an explicit boundary between the still-applicable storage decision and the removed projection/search design.

### 2.2 Chat scope and citation rules disagree

[ADR 0006](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/adr/0006-context-and-text.md#search-chat---confirmed) forbids adjacent context beyond selected results without a scope change. Current [CHAT.md](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/CHAT.md#scopes) distinguishes eligible result anchors from neighboring context. [PR #933](https://github.com/DCGM/semant-demo/pull/933) records the user-approved exception; [its review](https://github.com/DCGM/semant-demo/pull/933#discussion_r4786634529) corrects the corresponding docstring. [#935](https://github.com/DCGM/semant-demo/pull/935) describes how neighbors are shown as Before/After context of a cited result.

ADR 0012 also says both that a Search citation never selects a result and, later, that it selects it. [Current code](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_frontend/src/features/search/SearchPage.vue#L781-L798) opens/highlights the source without changing the selection.

**Fix:** synchronize the already approved behavior; no new product decision is required for the neighbor exception. Define five concepts separately: allowed result set, evidence selection, authorized contextual neighbors, citation target, and UI selection/focus. Include an example such as a selected Hungarian result with a Czech neighboring passage used only as context.

### 2.3 Accepted decisions, implementation and rollout are conflated

The [ADR index](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/adr/README.md) still describes annotation enrichment, provenance and attributes as proposed or awaiting rollout. [#328's deployment record](https://github.com/DCGM/semant-demo/issues/328#issuecomment-6397032790) and [#460's record](https://github.com/DCGM/semant-demo/issues/460#issuecomment-6397032986) already document rollout; ADR 0011 itself records deployed schema while its index row says rollout is pending. The index also refers to the closed browser-CI decision #212 as remaining work.

Contextual chat is partially implemented, so a single “proposed” or “implemented” label is insufficient. Search/document chat exist, including question-aware long-document retrieval; collection chat #247 remains future work. [CHAT.md](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/CHAT.md) is the better current inventory.

**Fix:** record decision status separately from implementation and operational prerequisites. Use a short capability table for partially delivered decisions. Link dated rollout evidence; do not copy changing production counts into several current documents.

### 2.4 The persistence model is incomplete or contradictory

[ADR 0010](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/adr/0010-annotation-provenance-and-edit-versions.md#decision) says there is no suggestion-run table. [The current SQL registry](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_backend/semant_demo/adapters/sql/tables.py) registers AI-run history, attribute definitions/change records and saved selections, as well as users, feedback, quota and tenant activity. START_HERE, architectural summaries and DEPLOYMENT's “SQLite holds only…” wording omit important parts of this state. DATABASE has much of the detailed information, but even its overview should be reconciled with the registry.

**Fix:** explain the durable responsibilities of Weaviate, SQL and page assets in one current architecture overview. Maintain the detailed table inventory in DATABASE/reference. Update ADR 0010 for run metadata while preserving the distinction between **persistent history** and **request-scoped execution without a durable worker**.

### 2.5 Diagrams and feature-status statements lag behind prose and code

| Location | Verified discrepancy | Correction |
| --- | --- | --- |
| [ARCHITECTURE overview](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/ARCHITECTURE.md#system-overview) | Diagram shows the retired Gemma FastAPI embedder; the following section identifies Qwen/vLLM as current. SQL and Topicer are missing from the picture. | Draw logical components/ownership once; put current deployment endpoints and optional legacy providers in the relevant reference. |
| [TARGET_ARCHITECTURE](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/TARGET_ARCHITECTURE.md) | Calls any geometry/ALTO mapping future work, although implemented correspondence is documented in PAGE_LAYOUT and ADR 0006. | Distinguish current PAGE-derived mapping from genuinely future geometry/polygon work. |
| [ADR 0006 coordinate convention](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/adr/0006-context-and-text.md#canonical-text-and-coordinates) | Still calls half-open coordinates a proposed target and offers Unicode code points, although its implemented contract uses UTF-16. | State the settled UTF-16 contract directly; avoid suggesting a coordinate change is an open implementation choice. |
| [EXPORT_FORMAT](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/EXPORT_FORMAT.md) | Calls KWIC export a later feature; [CSV/JSON routes exist](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_backend/semant_demo/features/annotations/routes.py#L466-L503). | Compare collection ZIP and annotation CSV/JSON; move format details out of ARCHITECTURE into export reference. |
| [RIGHT_SIDEBAR](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/RIGHT_SIDEBAR.md) | Access discussion still points to #279 as unresolved; AI Tagging scrolling/fill examples disagree with its current implementation and the page's own overview. | Keep one verified component example and current context/access rules. |
| [EXPLORATION](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/EXPLORATION.md) | Intro says the workspace is at `/search`, while its convention table still names `/explore`. | Describe the current route; keep “Explore” as UI terminology where applicable. |

### 2.6 TODO is no longer a dependable index of open risks

[TODO.md](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/TODO.md) explicitly promises open limitations, yet includes several completed or declined items:

- **#218:** the 2,000-tag deduplication limitation is described as current; the issue is closed and the tag adapter now uses paginated name lookup/fallback.
- **#402:** the empty Explain-input 500 is still listed; the closed issue and current RAG implementation contain the handled outcome.
- **#261:** frontend build reproducibility is described as unresolved, while DEPLOYMENT documents the pinned Node image, lock and local build CLI. Remaining floating backend images are a separate limitation.
- **#666:** says production/shared-test sort keys have not been rolled out, contradicted by [the November 16 rollout record](https://github.com/DCGM/semant-demo/pull/715#issuecomment-6928862501). Preserve the recorded residual missing-position case rather than claiming perfect coverage.
- **#227:** was closed as not planned. Its per-run concurrency observation can still be technically true, but it is not an outstanding accepted implementation task. [The maintainer decision](https://github.com/DCGM/semant-demo/issues/227#issuecomment-6249454344) says to revisit only after a measured operational problem.
- **#43:** is closed/deprecated, but TODO and TARGET_ARCHITECTURE still promote it as product work.

**Fix:** keep only current limitations with an explicit disposition: accepted limitation, actionable open work, or operational prerequisite. Remove fixed defects. Link the authoritative issue state; keep historical rollout counts in records. A closed issue is not automatically proof that its underlying limitation disappeared, so this reconciliation requires semantic review rather than blanket deletion.

### 2.7 Operational recipes disagree about work scope

[DATA_MAINTENANCE's after-import list](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/DATA_MAINTENANCE.md#L911-L920) suggests title generation over every untitled chunk. [INGESTION_RUNBOOK step 5](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/INGESTION_RUNBOOK.md#5-chunk-titles-chunk_titles) deliberately passes `--documents-from` and explains that omission processes unrelated backlog. The maintenance reference itself already documents the flag.

**Fix:** make the incremental-ingestion runbook the canonical sequence and link it from the maintenance catalog. Keep whole-backlog processing as a separate intentional workflow under #87. This is a behavior/cost distinction, not a cosmetic wording issue.

### 2.8 The “from scratch” setup has a missing step

[DEPLOYMENT's standalone recipe](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/DEPLOYMENT.md#manual-standalone-setup) starts empty Weaviate, then imports into existing collections, correctly noting that import creates no schema. [The server guide](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/deploy/README.md#recovering--rebuilding-the-weaviate-database) acknowledges that supported schema creation is still missing under #128.

**Fix:** make the compatible-schema prerequisite and incomplete path explicit now. Keep implementation in #128/#176. Clarify working directories and optional providers if retaining the legacy Gemma/Ollama walkthrough; it should not look like the default current stack.

### 2.9 Passing link checks do not prove working navigation

[scripts/check_doc_links.py](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/scripts/check_doc_links.py) enumerates tracked files, ignores in-page links and strips fragments from file links. It therefore passes links to the old `annotation-derived-data-328` heading in ARCHITECTURE and DEPLOYMENT. The heading is now “Annotation derived data (#328, #463).” PR [#889](https://github.com/DCGM/semant-demo/pull/889) independently reported the same blind spots; [#936 review](https://github.com/DCGM/semant-demo/pull/936#pullrequestreview-6203112496) caught another heading-change problem.

**Fix:** extend the existing checker to heading fragments and explicitly selected/new working-tree files. Keep the check cheap. Stable headings should not acquire issue numbers as part of their identity; put references in body text or preserve an explicit old anchor.

## 3. What recent PR friction tells us

The convention is producing useful evidence: **47 of 50 PR bodies have a friction section; 36 report substantive friction and 11 report none**. Three omit the heading (#919, #914, #873). There is no need for a longer mandatory template. The missing step is triage against current documentation and completed work.

| Theme | Evidence | Current interpretation | Recommended response |
| --- | --- | --- | --- |
| ICU/system prerequisites | Eight PRs: #823, #827, #828, #879, #883, #886, #915, #916 | Requirements exist in CONTRIBUTING/backend README, but quick-start routing and cloud provisioning repeatedly fail. | Link prerequisites at the actual entrypoint; improve environment setup/preflight. |
| Persistent local schema | #889, #903 | Missing `documentPublic` caused opaque failures; preserving a store is not proof of compatibility. | Read-only compatibility diagnosis under #128/#176; use #496's completed alignment as historical evidence. |
| Stale dependencies/worktrees | #899, #936; missing frontend install in #897 | `make deps-check` already exists. | Make the established repair path easy to find; do not duplicate it in every guide. |
| Operational requirements omitted | #908 | Sampling omission caused an additional roughly 20-minute GPU run; fix is already merged. | Retain the correction; clarify that each pilot/import gets its own run issue before execution. |
| Ambiguous product scope | #933; stale issue assumptions in #836 | Words such as “all” and “whole search” hid different populations. | Define scope by example and update issues/ADRs when decisions change. |
| Duplicate implementation descriptions | #900, #928, #874, #936 reviews | Reviewers repeatedly find earlier contradictory paragraphs. | One current feature/reference owner; architecture and ADRs link to it. |
| Browser/async-test investigation | #890, #865, #904, #885, #919 | Observable states and controlled response/layout holds reveal races that repetition misses. | A short optional testing cookbook linked to existing helpers. |
| Audit ledger conflicts | #864, #861 | Parallel work edits a shared historical ledger. | Separate stage records or allocate sections; freeze the completed report. |

The detailed [#915 report](https://github.com/DCGM/semant-demo/pull/915) explicitly says ICU requirements are documented but absent from the cloud setup script. The [backend README](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_backend/README.md#installation-and-checks) already provides concrete install commands; [DEVELOPMENT's first steps](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/docs/DEVELOPMENT.md#1-quick-start-the-seeded-local-application) omit that prerequisite pointer. This is an example of a small doc fix paired with an engineering fix.

### Findings that should not generate another instruction

- #927 says the fixture Unicode caveats are missing, but [CORPUS.md](https://github.com/DCGM/semant-demo/blob/887ef849a6c87c091d18182006d523d7a528db43/semant_demo_backend/tests/fixtures/CORPUS.md#intentional-unicode-edge-cases) already explains NFD, non-BMP characters and offsets. Improve discoverability rather than adding a second fixture narrative.
- The localhost-origin rule, dependency-lock repair and fast-loop backend restart already have documentation.
- Hash-route mistakes, an incorrect relative test path, a shell quoting slip, or forgetting an existing typecheck normally need no permanent policy expansion.
- Config-import side effects (#936), failed capture cleanup (#872), missing schema diagnosis, Podman compatibility and opt-in benchmark drift are engineering problems. More AGENTS prose cannot enforce their behavior.
- ICU stubs used as a temporary workaround must not be presented as validation equivalent to the real dependency. Document actual available capabilities and which checks remain unrun.

Useful friction dispositions are: **fixed in this PR; already documented/findability; missing contract; tooling defect; accepted/no action**. Record only the decision and follow-up link. Avoid estimated time/token savings that were not measured.

## 4. Proposed documentation structure

### 4.1 Separate documents by purpose and change rate

| Layer / suggested home | Audience | What belongs there | What should be linked elsewhere |
| --- | --- | --- | --- |
| README | Humans assessing the project; agents orienting | Purpose, current principal capabilities, small system picture, entrypoints | Full directory inventory, every endpoint, old deployment detail |
| AGENTS | Coding agents | Agent-specific execution/safety/handoff rules and task routing | Repeated shared policy, setup recipes, accumulated troubleshooting |
| CONTRIBUTING | Agents and developers | Shared implementation/test/review contract | Feature implementation, changing deployment state |
| START_HERE | New contributors and task-oriented agents | Task → guide → code/tests map; one runnable entry path | A second full setup manual |
| VISION and explicitly labelled proposals | Humans and maintainers | Purpose, research workflows, design principles, future direction | Exact model IDs, current API catalogs, copied issue progress |
| `docs/user/` under #382 | Researchers, librarians, human readers; also useful to agents | Concepts, current capabilities, meaningful limitations, research cookbooks | Internal class names, CI mechanics, infrastructure details |
| Architecture overview | Developers and agents | Components, data ownership, flows, boundaries, invariants, feature map | Hundreds of endpoint fields, benchmark tables, implementation chronology |
| Feature contracts / reference | Agents and developers; integrators | Current behavior, edge cases, code/test locations, wire/config formats | Duplicated policy or speculative feature requirements |
| Development/testing guides | Contributors | Setup, capability matrix, selected-test recipes, fixtures, CI/diagnosis | Historical benchmark narratives |
| Operations/runbooks | Operators | Preconditions, exact task sequence, verification, restart/recovery, evidence location | Duplicated tool specifications and old rollout narratives |
| ADRs | Maintainers and agents | Decision, rationale, alternatives, consequences, adoption/supersession | A second evolving API or UI specification |
| Dated reports/archive | Investigators and maintainers | What was observed at a commit/date/environment | Current instructions or active task ownership |

These are content boundaries, not a demand to rename every file. Existing focused files can stay where they are. Preserve inbound links and useful anchors when moving sections. START_HERE can remain the index; another broad index is unnecessary.

### 4.2 Architecture should become an orientation map

ARCHITECTURE currently has **28,249 words in 204,488 bytes**. Its document-chat paragraph alone has roughly 980 words, and its attribute-assignment paragraph roughly 975. The problem is the mixture of material inside those blocks, not merely file length.

Its maintained outline should be:

1. What the application is and the core research objects.
2. Browser, backend, both databases, page assets and external services; who owns which data.
3. Representative request/data flows and authorization boundaries.
4. Cross-cutting invariants: canonical UTF-16 text, resource rights, evidence scope, late-response guards, partial writes and AI lifecycle.
5. A feature map: task → frontend/backend module → canonical guide → tests/config → relevant ADR.
6. Links to current limitations and planned changes.

Extract by coherent domain: search/Explore; contextual chat and legacy RAG; collections/annotations/attributes/export; reader/text/page mapping; persistence/access; operational/configuration reference. Reuse CHAT, PAGE_LAYOUT, MCP and EXPORT_FORMAT as starting points. Do not copy their contents into new chapters and leave the old copies active.

### 4.3 Human understanding needs its own reading path

The first conceptual guide should explain:

- Corpus, library document, OCR text, scan, chunk/passage and source reference.
- Collection membership, including partial-document membership and sharing. Explain that access to a collection's document and the reader's surrounding document context differ from the included-chunk scope used by document chat.
- Tags, annotations, review status, provenance and attributes.
- Search criteria versus ranked results, loaded results, selected results and a focused row.
- What each AI operation may read, what it actually used, how coverage/citations work, and what consumes the allowance.
- What persists in the server, what is browser/session state, and what is merely a proposal.
- Collection ZIP export versus annotation CSV/JSON export.

Use the same glossary from developer feature pages rather than maintaining a second set of definitions. A useful explanation can be shared by humans and agents; a wire-format reference need not be embedded in the explanation.

One especially important distinction is **natural-language AI summaries** versus the existing `chunk_summaries` **categorical document aggregates**. The latter is not an LLM-written document synopsis. The [#357 direction](https://github.com/DCGM/semant-demo/issues/357#issuecomment-7069678226) already makes this explicit.

### 4.4 What to shorten, move or retain

- **Keep:** non-obvious permissions, canonical-text/UTF-16 contracts, collection/chunk membership, partial failures, conflict semantics, real-vs-fake data boundaries and working examples.
- **Move to focused references:** current format fields, settings and feature-specific implementation details.
- **Move to dated reports:** old measured timings, rollout trials, one-time migration narratives and completed audit ledgers after extracting durable lessons.
- **Remove from active guidance:** fixed bugs presented as risks, obsolete commands/examples, duplicate inventories and instructions superseded by accepted decisions.
- **Retain as labelled proposals:** the researcher-oriented collection-workspace vision and useful future decisions. Point readers to current capability pages rather than mixing release status into the vision.
- **Keep generated API documentation generated:** it is useful for exact signatures but cannot explain access, partial writes, research meaning or source scope.

The model-selection report should remain a dated selection rationale. Current model assignments belong to configuration/current reference; its October pricing and pre-quota rollout text should not be presented as current operational advice. Likewise, old Weaviate audits remain valuable evidence, but an “act now” recommendation from October must not appear to be a fresh diagnosis.

## 5. Prioritized, issue-ready roadmap

Create one bounded developer-documentation tracker, for example **“Documentation coherence and navigation for repository contributors”**. Link the existing #382 user-manual roadmap as a peer. Do not put all 162 feature issues under the new tracker. The following work packages can become children; some should instead be completed within the existing owners noted below.

### D1 — Correct current contracts and stale active statements

**Priority:** first. **Dependencies:** none. **Delivery:** one or two focused corrective PRs, without large moves.

Scope: removed chunk-tag search, approved neighbor/citation semantics, ADR status, AI-run storage, current system diagram, scan/export status, sidebar examples, TODO defects, scoped title-generation recipe and the two broken anchors. Make the standalone-schema prerequisite explicit.

Acceptance:

- Every contradiction in §2 has a clear disposition and a code/accepted-decision reference.
- No current instruction requires the removed search representation.
- Search scope distinguishes result anchors from authorized surrounding context.
- Accepted/implemented/operationally pending are separate where necessary.
- Relevant current summaries agree; historical records remain labelled and preserved.
- Existing doc checks pass, and changed heading links are manually verified until D7 lands.

This is immediately actionable; no product redesign or production access is required.

### D2 — Define canonical homes and task-based navigation

**Priority:** next, can begin alongside D1. **Dependencies:** none for the mapping; reconcile wording with D1 before merge. **Delivery:** one navigation/policy PR.

Scope: a compact ownership map in START_HERE or the existing documentation policy; audience/purpose/status lines for major pages; topic routes to code/tests; retain short AGENTS and CONTRIBUTING roles. Consolidate uniquely useful TARGET_ARCHITECTURE principles into the architecture overview/ADR map, leaving a forwarding entry if its path moves.

Acceptance:

- A contributor can locate the current guide for Search, chat, annotation/export, local tests and ingestion without reading unrelated material.
- Every evolving contract has one maintained home; brief summaries link to it.
- Proposals and dated evidence cannot be mistaken for current acceptance criteria.
- No new mandatory “read all docs” requirement or duplicated agent manual is introduced.

### D3 — Extract the architecture into coherent feature contracts

**Priority:** next. **Depends on:** D2 boundaries; use corrected D1 content. **Delivery:** small domain-based PRs, with stable links.

Scope: keep the architecture outline in §4.2 and extract detailed feature contracts. Expand export reference to cover the existing formats. Separate sidebar shell lifecycle/how-to from its growing tool inventory. Reconcile DATABASE ownership with the SQL registry and Weaviate contracts.

Acceptance:

- The overview explains topology, ownership and invariants without becoming an API catalog.
- A chat or annotation change has a specific guide to update instead of appending to a giant paragraph.
- Useful examples, limits, failure semantics and non-obvious invariants survive extraction.
- Each moved subject is removed from its former active home or reduced to a summary/link.
- Parallel domain edits have explicit file ownership; the index is updated once when integrating.

### D4 — Repair onboarding and create a compact testing cookbook

**Priority:** next; the small prerequisite pointer belongs in D1 if convenient. **Depends on:** D2 for extracting development/testing material; the prerequisite correction is independent. **Delivery:** documentation PR plus separately scoped tooling fixes where justified.

Scope: one canonical prerequisites entry including ICU/pkg-config; capability routing for Docker/network/Java; existing dependency refresh; distinguish persistent development stores, disposable tests and authorized snapshots. Extract testing and CI details from the long DEVELOPMENT page. Link CORPUS and shared helpers. Add a few demonstrated recipes for loading/busy-state waits, focus/race diagnosis and capture-output lifecycle.

Acceptance:

- The first `make setup` path exposes all documented system prerequisites.
- Users of limited environments can identify supported checks and honestly report unavailable ones.
- A contributor can choose a targeted test and valid fixture without reading an old audit ledger.
- Recipes use supported helpers; #919's wait helper is documented as shipped only after it merges.
- Rootless ICU support has one tested procedure or a clear support boundary; temporary stubs are not represented as full validation.

Engineering follow-ups: environment provisioning/preflight, generator caching if justified, stale-schema diagnosis coordinated with **#128/#176**, capture cleanup and concrete import-side-effect defects. **#496** supplies a completed schema-alignment baseline whose stale open status needs reconciliation; it should not become a new diagnosis project. Keep engineering changes out of a documentation-only PR.

### D5 — Consolidate operations and configuration references

**Priority:** next. **Depends on:** D2 ownership; exact schema creation remains owned by #128. **Delivery:** limited moves by operator task.

Scope: preserve INGESTION_RUNBOOK as the end-to-end entrypoint and DATA_MAINTENANCE as a catalog/reference. Split current stack/service operations, backup/restore and CI/runner administration where doing so reduces scanning. Separate verified completed migration records from current procedures. Put variable defaults in one reference linked to Config and templates.

Acceptance:

- Incremental imports consistently constrain work to the intended batch.
- A runbook provides preconditions, working directory, steps, expected result, failure/resume behavior and a destination for evidence.
- Tool help owns exact options; examples illustrate safe intended use without competing sequences.
- A pilot/import issue exists before execution; #87/#560 retain their distinct backlog/engineering roles.
- Current deployment/storage descriptions agree with code; “merged” is not presented as proof of production rollout.

Reuse **#560**, **#128/#176**, **#602**, **#444**, **#870**, **#922** and **#937** for their existing engineering/operational scopes. **#907** is completed rehearsal evidence awaiting reconciliation/closure; a later independent run needs its own record. Do not reopen #908's fixed sampling issue or replace the ingestion roadmap.

### D6 — Reconcile trackers, decisions and historical records

**Priority:** start now; independent of most content extraction. **Delivery:** issue triage plus a small documentation cleanup.

Scope: reconcile GitHub issue dispositions and parent checklists; settle the repository home/status of the review policy in [#662](https://github.com/DCGM/semant-demo/issues/662); reconcile #357 with its maintainer direction; freeze completed reports and extract lasting lessons before archiving. D1 owns factual corrections to TODO; D6 owns subsequent status/index reconciliation. Assign one owner for that shared file if the work proceeds in parallel.

Acceptance:

- Fixed and not-planned work is not presented as an open mandatory task.
- Every unblocked implementation issue states a current outcome and real dependencies.
- Superseded proposals are unmistakable in title, label and closure reason, with a replacement link.
- #847's completed test-audit stages and stale #907/#909/#842/#843 status are reconciled against merged evidence and acceptance criteria.
- #104/#138/#311/#622 distinguish delivered baselines from remaining stages.
- The proposed review/merge policy in #662 is explicitly adopted/amended before becoming normative; documentation does not silently grant agents broader merge authority.

For **#357**, the November 21 comment proposes rewriting the parent around persistent document/collection/tag information and **closing #773–#778 as superseded**, with `[Superseded]` titles, a `superseded` label, `not_planned` closure reason and replacement links. The parent and children still expose the earlier roadmap. Reconcile those records before assigning work; do not retain obsolete open issues solely as optional history, and do not claim the proposed persistent artifacts already exist in current architecture.

### D7 — Strengthen lightweight validation and maintenance

**Priority:** early, preferably before substantial moves. **Dependencies:** none for the link checker. **Delivery:** one focused checker PR, then small process updates.

Scope: enhance the existing Markdown checker for heading fragments (including reference-style targets) and selected/new files; preserve stable entrypoints; keep doc-only checks proportional. The checker already parses reference definitions. Add a short changed-contract review convention: name the canonical page, update conflicting summaries, and state when documentation is unaffected.

Acceptance:

- The two current dangling fragment links are detected by the checker.
- A newly created document can be checked before commit.
- Code examples, external URLs and generated files are handled deliberately, avoiding false-positive noise.
- Moves do not silently break old links; fixed historical references are preserved or explicitly forwarded.
- No full application suite, paid model call or broad prose-snapshot testing is added for ordinary documentation edits.

Coordinate with **#687** for existing doc-only CI and **#878** for the user-manual release workflow. User-manual navigation/assets checks remain part of #875–#878, not a duplicate implementation in this tracker. Avoid hard-failing CI on remote GitHub issue state; produce a reviewable stale-link/status report when useful.

### D8 — Deliver the existing user-manual roadmap

**Priority:** parallel human-facing track. **Owner:** existing **[#382](https://github.com/DCGM/semant-demo/issues/382)**, not a new child hierarchy under developer-doc cleanup.

- **[#875](https://github.com/DCGM/semant-demo/issues/875):** built-in public Help, versioned Markdown, navigation/search and stable links.
- **[#876](https://github.com/DCGM/semant-demo/issues/876):** concepts, feature guides and at least three validated research cookbooks.
- **[#877](https://github.com/DCGM/semant-demo/issues/877):** curated reproducible screenshots from synthetic data, generated as release assets rather than committed images.
- **[#878](https://github.com/DCGM/semant-demo/issues/878):** incremental PR/release upkeep and matching documentation/assets to the app revision.
- **[#383](https://github.com/DCGM/semant-demo/issues/383):** optional AI guide after the manual exists.

Prioritize the conceptual questions in §4.3 and workflows that are already implemented: discover/filter evidence; build a collection; annotate/review and export it. Explain AI input scope, incomplete coverage and allowances without exposing internal classes or environment flags in the ordinary user flow. Writing can proceed alongside #875's infrastructure, as #382 already states.

### Suggested sequence

**First batch:** D1 corrections, D7 link-check improvement, D2 canonical-home map, and D6 status reconciliation. These reduce the risk of carrying stale content into a new structure.

**Second batch:** D3 architecture/feature extraction, D4 development/testing guidance and D5 operations cleanup in parallel, using the agreed boundaries. Start #875/#876 alongside them.

**Third batch:** #877/#878 release integration and the short independent navigation walkthrough below. Optional AI help #383 follows useful, verified content.

This sequence is based on dependencies, not speculative effort estimates. Individual small fixes can land immediately; the whole program should not become a prerequisite for unrelated feature work.

## 6. Issue backlog implications

The complete 162-row mapping accompanies this report. Categories identify documentation impact and ownership; most feature issues only need a documentation update when their behavior lands.

| Existing issue group | Documentation action | Boundary |
| --- | --- | --- |
| #382, #875–#878, #383 | Execute the existing human-help roadmap. | Developer documentation rewrite is explicitly outside #382. |
| #662 | Resolve adoption and place shared review rules in the contributor workflow. | A proposal or individual developer agreement is not a new universal authorization policy. |
| #128, #176; historical #496 | Canonical schema/compatibility/setup diagnosis under #128/#176; reconcile the completed #496 alignment's open status. | Do not invent a second schema-definition project or reuse completed #496 for new diagnosis. |
| #104, #138, #247, #248, #842, #843, #846, #932, #938 | Synchronize current chat scopes/strategies and delivered baseline; keep future integration labelled. | #938 explicitly keeps contextual chat and KWIC chat independent for now. |
| #311, #324–#343, #334, #335, #820–#822, #825 | Current concepts and shipped workspace/export capabilities; feature-linked updates for remaining work. | Do not document proposed clustering, analysis or fixed selections as already shipped. |
| #357, #773–#778 | Rewrite the parent and close superseded research children with explicit title/label/reason/replacement links, following the maintainer direction. | Interactive chat summaries and categorical document aggregates have different meanings; obsolete open issues are not historical storage. |
| #87, #560, #907, #909, #922, #937 | Separate rolling processing backlog, tool engineering, rehearsals and actual run records. | A completed script/PR does not establish corpus-wide or production completion. |
| #454, #687, #847, #815, #917, #918 | Extract durable testing guidance, reconcile completed audit status and pending helpers. | Performance, schema and flake fixes stay engineering work. |
| #349, #350, #787, #351, #594 and other feature work | Update the relevant current feature/user chapter as behavior ships. | Docs cleanup does not block delivery or expand feature scope. |

Issues such as #444, #870, #901/#902 or #912 may expose documentation needs, but their central acceptance criteria are code/operations behavior. Keep the documentation roadmap from becoming a substitute for their fixes.

## 7. Definition of done for the program

The program is complete when the known contradictions are resolved, current information has clear ownership, and representative readers can find and use it. A useful final check is a short fresh-agent/reviewer walkthrough:

1. Find prerequisites and run an appropriate targeted offline check in a supported environment.
2. Explain Search criteria, ranked results, visible results, selection and permitted contextual neighbors; locate the relevant implementation and tests.
3. Locate the annotation/export contract and select the correct existing output format.
4. Prepare an AI-chat change while identifying access, quota, cancellation and fixture requirements.
5. Follow the ingestion documentation to identify prerequisites, bounded commands, verification and evidence destinations, without guessing an absent schema step.
6. Have a human follow the three #876 cookbooks in a seeded/test environment.

Record specific wrong turns or missing facts; fix them in the responsible page or tool. Do not measure success by file count, word reduction, a mandatory context budget or the number of newly opened issues.

### Maintenance after the audit

Preserve the current short friction section. During review, triage its useful observations against existing docs and issues. Feature authors update the relevant current contract; reviewers look for contrary earlier statements when a contract is superseded. Reports retain their commit/date/environment. Release preparation rechecks user-visible changes through #878. This provides a concrete maintenance loop without making every PR a documentation audit.

## 8. Accompanying evidence files

- [issue_map.csv](issue_map.csv): every one of the 162 open issues, its documentation relevance, workstream and proposed handling.
- [pr_friction.csv](pr_friction.csv): all 50 PRs, dates/state, comment coverage, friction classification and extracted reported friction.
- [documentation_inventory.csv](documentation_inventory.csv): all 80 authored Markdown files, measured size and proposed document disposition. Dispositions are recommendations, not changes already made.

Repository/PR/issue links in this report are the primary evidence. File links are pinned to the audited commit; issue and PR discussion state may subsequently change.
