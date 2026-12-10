# ADR 0006 - Shared context, source text, and optional image alignment

Status: search-chat scope agreed and implemented (#245, #931), amended 2026-12 to read a
result's neighbouring chunks as its context (#930, below); line-level text/scan correspondence implemented and
validated on real material (#351, #546); detailed context contracts and polygon fields
remain proposals.
Date: 2026-10-07; line-level correspondence updated 2026-11-04 (#546). Q3 and Q5
clarified; replaces the earlier whole-query alternative and page-only starting
recommendation.

## Context

Document text will be reused in search, chat, translation, summary, TTS, annotations,
concordances, export, NER display, and page images. A shared sidebar must not cause these
tools to silently operate on a different source or a wider selection.

The pinned review found browser string-length calculations and Python slicing, NER
string lists, and chunk start-page/page-range fields. Those inspected fields do not
establish complete line geometry. No ALTO dataset or deployed alignment was validated.

## Shared context

The app/workspace shell owns the sidebar and active context; feature panels receive
explicit inputs, not unrelated global state. Add only the context variants needed by
implemented features: corpus, search results, collection, document, collection-document,
or passage/annotation. Do not build a generic context framework ahead of use cases.

For server-side AI work, resolve authorized source text and IDs on the server. Client
text, retrieved content, model IDs, and conversation history cannot widen access or scope.
Preserve stable source references in responses and reject late events with a context/run
token. Loading state and caches must also be scoped to the user and active context.

### Search chat - confirmed

Chat operates on **the retrieved results, or an explicitly selected subset of those
results**. It does not mean the whole matching query/filter scope.
[ADR 0012](0012-contextual-chat.md) applies this to the sidebar chats without
changing it: which set a question uses, and what a selection change does. The current
contract, with an example, is in [CHAT.md](../CHAT.md#search-chat-results-evidence-context-and-citations).

Represent the chosen result set explicitly, using existing hit/chunk identifiers and
ranges where applicable. Resolve and re-authorize those sources on use. Do not rerun
the original query and silently substitute a larger or changed result set; do not add
unselected chunks, full documents, or old-conversation sources as independently citable
evidence. Except for the bounded neighbouring context allowed by the amendment below,
adjacent context outside the chosen result set needs an explicit scope change, not a
hidden fallback.

*Amended (user decision, #930/#931):* when a question searches within the results, a found
result may be shown to the model with one neighbouring chunk on each side from its document,
as **context of that result**, even when the neighbour is not itself a result or does not match
the search's filters. A neighbour is read only from the document's scope for the search
(the collection's chunks of the document, or a public document's chunks), is never numbered or
cited on its own (a fact from it cites its result), and does not change the result set or the
selection. No other adjacent context is added.

An empty or unavailable selected scope is reported, not expanded to the corpus. A new
search or selection creates a new context; late responses cannot overwrite it. Separate
corpus/collection/document chat modes remain separate user-selected modes. Collection-
document context is limited to the included document content, not the entire document.

## Canonical text and coordinates

Keep source text separate from display transformations, translations, TTS normalization,
and alignment-normalized strings. Preserve existing cross-chunk semantics until deliberately changed.
Use shared Python/TypeScript fixtures for Unicode, chunk boundaries, and gaps.

Span and text offsets are **half-open UTF-16 code-unit offsets** into the canonical stored
chunk text (and, for derived positions, the document's concatenated chunk text; see
[DATABASE.md](../DATABASE.md#collection-annotation-multi-tenant-327)). This is the settled
contract, used by the browser, the backend and every stored offset. Providers that count
otherwise are converted at their boundary (Topicer proposals are read as code points and
stored as UTF-16; [COLLECTIONS_AND_ANNOTATIONS](../COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion)). *(Earlier wording called a
half-open convention the proposed target and offered Unicode code points as a backend
alternative; that choice is closed.)* A coordinate change needs a compatibility or migration
plan, not an incidental schema edit.

## Line-level text-image correspondence - confirmed roadmap

Line-level correspondence is planned. **Its computation may remain entirely in the
frontend**, for example by mapping canonical chunk text to page ALTO XML. This does not
require moving the alignment algorithm to the backend or adding stored geometry now.

Keep mapping in a small document-viewer module so it can be tested and later replaced.
Make source-page/ALTO access an explicit viewer input or adapter, respecting source access
rules. Add a proxy, alignment service, or OCR pipeline only when a concrete viewer need justifies it.
Matching may normalize strings internally, but must map back to canonical text offsets.
Uncertain, ambiguous, or unavailable matches must be visible rather than presented as exact.
The page layout files and chunk-start anchors from PERO PAGE XML that this mapping uses
(#351) are described in [PAGE_LAYOUT.md](../PAGE_LAYOUT.md).

**As implemented (#351).** The mapping is in the frontend (`correspondence/layoutMap.ts`).
The only stored inputs are one layout file per page (the lines that make the canonical text,
with baselines and estimated word starts, made offline from PERO PAGE XML) and, per chunk,
the optional `layoutStart` (page, line, UTF-16 offset, `exact`/`approximate`); no line
table, text ranges or polygons are stored. Text offsets stay the existing half-open UTF-16
chunk offsets. A map is exact only when the walk from an exact anchor reproduces every
character of the stored chunk text; otherwise whole lines are shown and marked approximate,
and a chunk without an anchor is text only. Positions within a line are estimates
(proportional word starts), never presented as character positions. On the 32 documents of
the shared test store, 88.5 % of the stored chunks anchor exactly, 2.5 % approximately;
the rest are mostly chunks not made from the current PAGE XML. Measurements, limitations and
the real-page regression fixtures: [PAGE_LAYOUT.md](../PAGE_LAYOUT.md#validation-on-real-material-546).

Later, chunks, tag annotations, or NER occurrences may carry **optional lists of polygons**.
Geometry is derived location information, not a replacement for stable IDs and text ranges.
A future contract should identify the page and coordinate system for each polygon, support
multiple pages/regions, and record enough source/alignment revision information to avoid
using stale locations. Text-only records and clients must continue working when geometry
is absent. Do not add mandatory geometry fields or a database migration just for alignment planning.

NER string lists do not uniquely identify repeated occurrences. Frontend matching or later
located NER data may provide that correspondence; keep ambiguity explicit and share the
source-location conventions rather than inventing a separate coordinate model.

## Deferred decisions

Frontend-only versus persisted alignment and the mapping algorithm were chosen during the
viewer work (#351, above): frontend mapping from stored chunk-start anchors, validated on real
PERO PAGE XML and stored chunks (#546). Polygon fields for chunks, annotations or NER
occurrences remain deferred; they are not blockers for cleanup.

Q6, chat-history persistence/sharing, remains deferred; preserve existing
request-scoped behavior until a separate feature is approved. Persistent history
is distinct from durable jobs and never permanently grants
access to sources. Recheck access when loading history or citations after sharing changes.

## Verification

When changing text/context features, preserve stored offset behavior and test navigation races and
collection-subset isolation. For search chat, test full retrieved set, selected
subset, empty selection, missing/revoked sources, no fallback to broader retrieval, and that
neighbouring context is cited as its result.

When alignment is implemented, test real or synthetic ALTO fixtures: line breaks,
hyphenation, repeated text, Unicode, cross-page/multi-polygon locations, missing/ambiguous
matches, and polygon transforms after image resize/zoom. Exact fixture-to-overlay assertions
belong in mapping tests plus a small browser test. These future tests are not required
before the feature exists.

Pinned evidence: [frontend coordinates](https://github.com/DCGM/semant-demo/blob/375caa5f7f68defba25a56cccbb7dbc7fdf99a13/semant_demo_frontend/src/composables/useAnnotations.ts),
[AI selection](https://github.com/DCGM/semant-demo/blob/375caa5f7f68defba25a56cccbb7dbc7fdf99a13/semant_demo_backend/semant_demo/routes/ai_assistance_routes.py),
[text/NER schema](https://github.com/DCGM/semant-demo/blob/375caa5f7f68defba25a56cccbb7dbc7fdf99a13/semant_demo_backend/semant_demo/schemas.py).
