# Documentation integration review — 9 December 2026

**Scope:** [#964](https://github.com/DCGM/semant-demo/issues/964), the integration review for
[#951](https://github.com/DCGM/semant-demo/issues/951). **Reviewed baseline:** main at
[`91c261bd`](https://github.com/DCGM/semant-demo/commit/91c261bdaa6307645f19fdfef782df4db98cb0a0),
after #1009 merged. This is a dated review record, not another maintained guide. The
[5 December audit](documentation-audit-2026-12-05/README.md) remains unchanged.

## Assessment

The restructuring achieved its main purpose. README introduces the application and routes
humans; AGENTS and CONTRIBUTING route contributors; CONCEPTS explains a coherent research
workflow; VISION separates motivation and future direction; ARCHITECTURE provides the system
map and directs feature work to focused contracts. A contributor can investigate Search,
chat, annotations or reader behavior without loading the old architecture inventory.

The review still found meaningful gaps. The remaining problems were mostly overgeneralized
claims and procedures that did not compose, rather than a need for more documents. Corrections
accompany this report. Link validity did not establish the accuracy of the database diagram,
chat source checks, export memory use, import exit codes or backup verification.

Three fresh agents independently walked the human, contributor-contract and operator paths;
the coordinating reviewer checked the earlier audit, issue/PR evidence, source and corrections.
The human path was an agent reading without implementation knowledge first, not an observation
of an actual researcher. Application and operational behavior was checked against source and
existing tests, not newly exercised against a running application.
An independent final reviewer checked the complete correction diff and this report.

## Work-package and original-finding disposition

All ten prerequisites of #964 were closed and their corrective PRs merged at the baseline.
Closed status was checked against maintained files, not treated as sufficient evidence itself.

| Work package / original finding | Evidence and result |
| --- | --- |
| [#952](https://github.com/DCGM/semant-demo/issues/952), audit §2.1: removed chunk-tag search | [#965](https://github.com/DCGM/semant-demo/pull/965). CONTRIBUTING, SEARCH_FILTERS, annotations, DATABASE and ADRs 0004/0007/0008/0013 agree: spans are authoritative; legacy chunk references are inert; active legacy search filters are refused. `SearchRequest._no_tag_filter` and its tests confirm this. No projection-repair requirement was restored. |
| [#953](https://github.com/DCGM/semant-demo/issues/953), §2.2: chat scope/citations | [#966](https://github.com/DCGM/semant-demo/pull/966), then current CHAT and scoped retrievers. Result eligibility, evidence anchors, authorized neighbours and UI selection are distinct. Citation navigation does not select results. This review corrects the still-readable summary prefix and the large Standard strategy's source-availability exception, below. |
| [#954](https://github.com/DCGM/semant-demo/issues/954), §§2.3–2.6: stale facts | [#967](https://github.com/DCGM/semant-demo/pull/967), followed by extraction and #963. Qwen/Topicer/SQL topology, persistent AI-run history, UTF-16, implemented text/scan mapping, existing KWIC export, sidebar access and the `/search` route are represented correctly. SQL's registry matches the detailed inventory. This review removes a surviving obsolete DATABASE diagram and updates stale ADR 0005 examples. Old TODO findings have dispositions below. |
| [#955](https://github.com/DCGM/semant-demo/issues/955), prerequisite/test friction | [#969](https://github.com/DCGM/semant-demo/pull/969). DEVELOPMENT exposes ICU/pkg-config before setup and routes to dependency repair, Docker/Java requirements and synthetic fixtures. This review links existing asynchronous/lifecycle test examples and removes the classifier README's unexplained Conda assumption. Provisioning is not solved by prose. |
| [#956](https://github.com/DCGM/semant-demo/issues/956), §§2.7–2.8: ingestion/bootstrap | [#970](https://github.com/DCGM/semant-demo/pull/970), then #1008. The runbook owns the sequence; titles and summary refresh use explicit document lists, broader embedder/classifier scope is disclosed, and compatible schema is required. This review corrects partial-write exit 2, checkpoint verification, a CSV filename and standalone working directories. Bootstrap/preflight engineering remains #128/#176. |
| [#957](https://github.com/DCGM/semant-demo/issues/957), §2.9: fragments/new files | [#968](https://github.com/DCGM/semant-demo/pull/968). The existing checker handles local fragments, reference definitions, explicit/duplicate headings and selected/untracked files, while ignoring fenced examples. Current links pass. Existing regression cases were inspected; their pytest suite was not run locally. |
| [#960](https://github.com/DCGM/semant-demo/issues/960), entrypoints/ownership | [#971](https://github.com/DCGM/semant-demo/pull/971). Active START_HERE, TARGET_ARCHITECTURE and obsolete incoming references are gone; valid principles and task routing survive in the agreed homes. The archived target proposal stays historical. #951's agreed removal supersedes the original audit's suggestion to retain START_HERE. |
| [#961](https://github.com/DCGM/semant-demo/issues/961), concepts/vision | [#972](https://github.com/DCGM/semant-demo/pull/972), including its substantive rewrite. The fresh reader reconstructed the research workflow and distinguished current features from ambitions. This review adds whole-document collection membership, present About/Document search navigation, conversation lifetime and category aggregates versus AI prose summaries. |
| [#962](https://github.com/DCGM/semant-demo/issues/962), extraction | [#1000](https://github.com/DCGM/semant-demo/pull/1000)–[#1005](https://github.com/DCGM/semant-demo/pull/1005) account for overview, Search/Explore, AI, collections/annotations, reader/sidebar and storage/infrastructure. Contracts have focused homes and relevant code/test routes. Access, text, failure and lifecycle invariants survived representative source checks. Export's flat-memory claim needed correction. |
| [#963](https://github.com/DCGM/semant-demo/issues/963), history/operations/upkeep | [#1006](https://github.com/DCGM/semant-demo/pull/1006)–[#1009](https://github.com/DCGM/semant-demo/pull/1009). TODO is removed, ADR decisions are separate from implementation, dated reports are archived, and the changed-contract convention is concise. This review corrects selected-backup checks and recovery command composition. Stale issue flags remain issue-owner triage. |

The old TODO findings have specific dispositions: #218's tag lookup now pages through matches;
#402's empty Explain input has a handled outcome; #261's frontend build is pinned, while
floating backend base images remain an explicitly documented limitation; #666's rollout is
historical evidence, with missing/stale derived positions still handled rather than assumed
impossible. #227's cross-request concurrency is an accepted limitation; #43's durable jobs are
not an implementation requirement. Removing TODO did not erase those distinctions.

Dated reports retain measurements and pointers to current guidance. DB_BENCHMARK and
SEARCH_BENCHMARK remain procedural references; the collection-workspace vision is a proposal.
Help/cookbooks stay with [#382](https://github.com/DCGM/semant-demo/issues/382) and #875–#878,
independently of this review. Their delivery is not a new blocker for #951.

## Representative walkthroughs

| Task | Actual maintained route | What the reader could establish |
| --- | --- | --- |
| Understand the application | [README](../../README.md) → [CONCEPTS](../CONCEPTS.md) → [VISION](../VISION.md); optional workspace proposal | Documents contain passages; collections include documents and selected/all passages; reader context does not itself become membership. Tags, annotations, review and attributes support iterative research and export. Linked entities, the exploratory graph, assistant UI/data actions and broader MCP integration are future directions. Real-user AI evaluation is a project goal. About is the current in-app feature overview. |
| Choose prerequisites/checks | [AGENTS](../../AGENTS.md) → [CONTRIBUTING §§2/4](../../CONTRIBUTING.md#2-setup-and-commands) → [DEVELOPMENT quick start](../DEVELOPMENT.md#1-quick-start-the-seeded-local-application) and component READMEs | Prerequisites precede setup. Seeded application and disposable test stores are separate. Documentation uses `make check-docs`; feature work has selected pytest/Vitest/browser commands. `make deps-check` correctly diagnosed this checkout's absent `.venv`; no install was attempted. |
| Change Search/chat | [Feature map](../ARCHITECTURE.md#feature-map) → [EXPLORATION](../EXPLORATION.md), [SEARCH_FILTERS](../SEARCH_FILTERS.md), [CHAT scopes](../CHAT.md#scopes), [AI_SERVICES](../AI_SERVICES.md) | Applied criteria and supplied IDs bound eligibility; selection or the full ranking bounds the chat, including unloaded results. Evidence may be narrower. Neighbours are context under the same access, not new results or independent citations. Citation navigation does not select. Source-check and allowance timing depend on strategy. |
| Change annotations | Feature map → [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md), ADRs 0002/0006/0007/0008/0010/0013 | Services authorize; shared users may annotate but cannot change membership; tenants are explicit. Canonical half-open UTF-16 spans may continue into consecutive non-member chunks, unlike document-chat evidence. Provenance differs from review state; derived revision differs from edit version. Saved writes survive partial failure/cancellation; late replies cannot enter a new UI context. |
| Choose export/reader behavior | Feature map → [EXPORT_FORMAT](../EXPORT_FORMAT.md), [DOCUMENT_READER](../DOCUMENT_READER.md), [PAGE_LAYOUT](../PAGE_LAYOUT.md) | Collection ZIP differs from annotation CSV/JSON. ZIP includes continuation text and reports gaps; streaming is not constant-memory use. Reader positions use canonical text; source links need supported library/document identities; missing scans/mapping do not invent correspondence. |
| Append corpus data | README → [INGESTION_RUNBOOK](../INGESTION_RUNBOOK.md) → relevant [DATA_MAINTENANCE](../DATA_MAINTENANCE.md) entries/tool READMEs | On paper: target/schema/permissions → import → metadata → year/visibility → scoped titles → embedding → classification → document aggregates → bounded verification/run record. Imported-document lists include replays; embedder/classifier may affect older chunks; endpoint confirmation does not confirm the collection. Original inputs and checkpoint sidecars govern resumption. |
| Recover a store | README → [deploy recovery](../../deploy/README.md#restoring-production-from-a-backup), linked SQLite restore/schema steps | A selected backup and compatible SQLite pair, stopped writers, preserved stores, bounded probes, success and rehearsal comparison precede startup. The newest scheduled backup check does not validate any arbitrary chosen backup. This was an on-paper review; the combined procedure was not executed or rehearsed here. |

Source/test spot checks included chat routes/service, scoped search, collection access,
annotation offsets/source/suggestions, Weaviate spans, SQL's table registry, export service,
chunk ingestion and the backup script. Related Search/chat, access, annotation, export,
ingestion and reader tests were reached through the map and targeted symbol searches.
No archived report was needed as an implementation instruction.

## Corrections that require particular review

- **Large Standard Search chat.** Above `SEARCH_CHAT_WHOLE_MAX_RESULTS`, scope construction
  checks access/filters/vector but does not check whether any supplied ID remains readable
  before admission. Planning/retrieval can produce zero passage evidence and still spend
  allowance. Small Standard requests, summaries and chosen pipelines refuse an entirely
  unreadable set earlier. CHAT now describes the distinction without changing behavior.
  Evidence: [preparation/retriever](../../semant_demo_backend/semant_demo/features/chat/service.py),
  [route](../../semant_demo_backend/semant_demo/features/chat/routes.py),
  [retrieval tests](../../semant_demo_backend/tests/test_chat/test_search_chat_retrieval.py) and
  [quota route tests](../../semant_demo_backend/tests/test_quota/test_ai_routes.py).
- **Import exit 2.** `InputChanged` can follow written/checkpointed pages. The existing
  [integration test](../../semant_demo_backend/tests/integration/test_chunk_ingest.py),
  `test_an_input_file_changed_during_the_run_stops_it_before_its_documents`, proves earlier
  chunks remain. The runbook preserves evidence and distinguishes ordinary resume from changed
  input; the exit code no longer implies no writes.
- **Recovery verification.** Selected and restored SQLite files both need integrity checks.
  `weaviate_backup.py check` chooses the newest automatic backup; `plan` exposes the selected
  chain's metadata, and a rehearsal checks its actual data. Approximate/duplicate vectors do
  not guarantee first-place self-retrieval. The guide now uses bounded probes, quoted URLs,
  collision-checked preservation destinations and explicit stop points.
  A read-only check on the production host then found that the server's directories differ
  from a repository checkout: the app is CI-managed from `/opt/runner-workdir/semant-demo`
  (with its `.env`), Weaviate runs from `/opt/semant-demo`, whose `update.sh` disables the
  `app-*` commands. The restore steps now name both directories and stop/start the app
  container without recreating it. The installed backup scripts and cron files matched the
  repository, and `plan` printed the fields the selection step relies on.
- **Storage/reference accuracy.** DATABASE's old property diagram contradicted its metadata
  text and current API names. The replacement shows relationships and directs exact fields to
  models, schema code and maintenance mapping. Tenant ownership differs from a property or
  reference; fixture schema is not production bootstrap. Export now distinguishes streamed
  archive output from retained IDs and materialized per-document text; the module's overview
  comment was corrected as well.

## Friction and residual human decisions

Recent feature PRs [#959](https://github.com/DCGM/semant-demo/pull/959),
[#975](https://github.com/DCGM/semant-demo/pull/975),
[#987](https://github.com/DCGM/semant-demo/pull/987) and
[#992](https://github.com/DCGM/semant-demo/pull/992) changed relevant contracts with their
implementation. Their friction supports the small helper/lifecycle example links in the
frontend README and the existing changed-contract rule, not another checklist. The checker
does not validate table rendering or factual content. The adopted review policy is now
[#990](https://github.com/DCGM/semant-demo/pull/990) / [PR_REVIEW](../PR_REVIEW.md), following #662.

The review comment on #964 records evidence and recommended human dispositions:

1. **Search/chat maintainer:** decide whether large Standard requests should use the same
   readable-ID preflight as chosen pipelines. Keep a completely stale scope separate from
   a valid scope with no question-specific hits. A change needs a route regression showing no
   allowance/provider operation for the former case.
2. **Operators (#469/#602, #792):** establish and rehearse compatible Weaviate/SQLite recovery
   points and record the actual one-Topicer cleanup state. Separate historical backup tests
   and merged deployment code do not prove these facts. These corrections do not certify a
   production recovery.
3. **Roadmap owners:** #357 still exposes the experiment-first plan and open #773–#778 despite
   the maintainer's [replacement direction](https://github.com/DCGM/semant-demo/issues/357#issuecomment-7069678226).
   Reconcile it before assigning that work. The #963 flags on #496/#907 and
   #104/#138/#311/#622/#843 remain issue-owner triage, not reasons to recreate TODO or silently
   change requirements. The proposed #357 scope is not a shipped feature.
4. **Development tooling owners:** #959 reports repeated test-store read-only failures at high
   disk use; the launcher has no threshold override. #992 reports a direct route-import cycle.
   Triage these engineering problems without teaching permanent hand edits or a magic import
   order. Neither defect was reproduced in this environment.

Existing follow-ups retain their scope: [#128](https://github.com/DCGM/semant-demo/issues/128) /
[#176](https://github.com/DCGM/semant-demo/issues/176) for schema/preflight,
[#560](https://github.com/DCGM/semant-demo/issues/560) for ingestion orchestration,
[#602](https://github.com/DCGM/semant-demo/issues/602) for backup policy and
[#878](https://github.com/DCGM/semant-demo/issues/878) for manual upkeep. No unrelated issues
were closed or reparented. Researcher testing remains separate evidence, especially for the
goal of evaluating AI functions with real users.

## Verification and limits

- `make check-docs` passed at the baseline: 83 authored Markdown files, zero broken links.
  The enhanced checker caught an incorrect new reader fragment during editing; it was fixed.
  The final `make check-docs ARGS=--untracked` passed: 84 Markdown files, zero broken links.
- `git diff --check` passed. Maintained references to removed entrypoints and moved report
  paths were searched; surviving historical references are explicitly archived or pinned.
- The export module's executable AST is unchanged; only its overview docstring was edited.
- `bash -n` parsed the 12 recovery shell blocks; they were not executed.
- `make deps-check` was run and **did not pass**: this checkout has no repository `.venv`.
  Python 3.12 is available; Docker and pytest are unavailable. This is an environment limitation,
  not evidence that application tests pass or fail. No install or new environment was needed
  for the documentation checker.
- Existing checker/application tests were inspected, not run. No running-app walkthrough,
  human usability session, provider call, database read/write, snapshot access, model download,
  production operation or deployment was performed.
- #964 and #951 remain open for review of corrections and human disposition of residual
  questions. This report does not automatically close either tracker or require delivery of
  the separate user manual.
