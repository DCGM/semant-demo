# Collections and annotations

The contract of user collections and everything researchers create in them: membership and
sharing, tags, span annotations and their derived data, the annotation workspace's query,
ranking, statistics and review, collection attributes, saved filters and AI span suggestions.
What these are for is in [CONCEPTS.md](CONCEPTS.md#collections-a-workspace-for-an-investigation);
the decisions behind them in ADRs [0002](adr/0002-best-effort-writes.md) (partial writes),
[0006](adr/0006-context-and-text.md) (canonical text), [0007](adr/0007-access-and-collaboration.md)
(rights), [0008](adr/0008-multi-tenant-annotation-storage.md) (tenants),
[0009](adr/0009-derived-annotation-data.md) (derived data),
[0010](adr/0010-annotation-provenance-and-edit-versions.md) (provenance and versions),
[0011](adr/0011-collection-attributes.md) (attributes) and
[0013](adr/0013-no-chunk-tag-references.md) (no chunk tag references). Stored properties and
tables are in [DATABASE.md](DATABASE.md), operator commands (migration, enrichment backfill,
tenant deactivation) in [DATA_MAINTENANCE.md](DATA_MAINTENANCE.md), private text uploads in
[TEXT_UPLOAD.md](TEXT_UPLOAD.md), both export formats in [EXPORT_FORMAT.md](EXPORT_FORMAT.md),
and metering of AI suggestions in [AI_SERVICES.md](AI_SERVICES.md#daily-allowance). Request and
response fields are in the OpenAPI schema.

Code: backend `features/user_collections/`, `features/annotations/`, `features/attributes/`,
`features/saved_selections/`, `adapters/weaviate/{user_collections,tags,spans}.py`,
`adapters/sql/{attributes,saved_selections,tenant_activity,ai_runs}.py`, `adapters/topicer/`;
frontend `features/user_collections/`, `features/annotations/` (the document view's annotation
layer and the workspace, `concordance/`), `features/attributes/`. Tests: the feature map rows in
[ARCHITECTURE.md](ARCHITECTURE.md#feature-map).

## Collections

### Rights

Most collection-scoped routes are under `/api/user_collections/{collection_id}/…`; span and AI
routes (`/api/tag_spans`, `/api/ai/…`) name the collection in a parameter instead. Every service
function checks access itself (`features/user_collections/access.py`) before any other read,
write or provider call; an anonymous request is 401:

| Right | Owner | Shared user | Anyone else |
|---|---|---|---|
| read the collection, its documents, tags, annotations and statistics | yes | yes | 404 |
| write annotations, run AI suggestions, review | yes | yes | 404 |
| define tags and attributes | yes | yes | 404 |
| add or remove documents and passages | yes | 403 | 404 |
| change metadata, sharing, delete | yes | 403 | 404 |

Users who cannot read a collection get "not found", so ids of other users' collections are not
confirmed. There is no administrator bypass; the one admin-only action is changing a
collection's owner (`PATCH …/owner`). A tag belongs to exactly one collection; a tag linked to
none or several is treated as inaccessible, not guessed. The frontend hides owner-only controls
for shared users (`permissions.ts`) as a convenience only.

### Membership

Annotations and their queries and exports are authorized by **collection rights**, not by the
current readability of their documents (ADR 0007). Removing documents or passages from a
collection does not remove their annotations, which remain collection data; only span
discussion additionally requires the anchor chunk to be still included.

A collection holds **documents** and **included passages** (chunks), linked by references in
Weaviate. Adding a passage also links its document; adding a document links all its chunks;
removing a document unlinks its chunks first and keeps the document linked if that failed
(a `partial` result). The two are not the same population: a document can be linked with no
included passage, and Explore and the statistics use them deliberately for different things
([EXPLORATION](EXPLORATION.md#scope-and-terminology)).

Adding a document or passage requires that the user can already read the document (public, or
linked to another collection the user can read, #279); otherwise any signed-in user could unlock
a restricted document by adding its id to a collection of their own. Adding a restricted or
access-unknown document seen through a shared collection to one's own collection creates an
independent, durable access route: it survives revocation of the original share. A collection-scoped document
read also needs the document to be linked to that collection. Owners can add private text
documents of their own ([TEXT_UPLOAD](TEXT_UPLOAD.md)).

### Deletion and partial failures

Multi-step writes report the step that failed instead of rolling back (ADR 0002). Deleting a
collection deletes it with its tags and its annotation tenant, then its attribute definitions and
change records, then its saved filters; a failure answers 500 with the `step` and the completed
steps. Deleting again continues only while the collection still exists: once it is deleted, a
failed SQL cleanup (attribute definitions, saved filters) cannot be retried through the API,
because the request fails its access check; the unreachable rows are left for a maintenance
check that does not exist yet ([#499](https://github.com/DCGM/semant-demo/issues/499)). The
same check is to find the opposite case, annotations whose stored values name an attribute or
value that no longer exists, as after a restore of Weaviate and SQL from different times or a
definition deleted concurrently with an assignment; until then such values are shown as
unknown and filters on them stay exact (ADR 0011). The SQL rows go last, so a failed collection deletion never costs a surviving
collection its definitions, and collection ids are never reused.

Creating a tag inserts it and then links it to its collection; when the link fails the tag is
deleted again (`step: link_collection`, or `delete_unlinked_tag` when an unreachable tag may
remain). Deleting a tag deletes its spans, the tag, and last its id from the attributes that
select it; when only that last step fails, the tag is gone and its id is shown as a deleted tag
to be removed. Tags are listed by name (case-insensitive, then id), since Weaviate returns them
in no defined order.

## Span annotations

An annotation is a span of canonical text with a tag. Its **type** is `pos` (confirmed), `neg`
(rejected, kept as a negative example) or `auto` (an AI proposal, with optional `reason` and
`confidence`). Annotations are stored as spans only; chunks hold no tag references and there is
no tag-filtered chunk search (ADR 0013). Legacy chunk tag references in existing stores are inert:
never read, written or cleaned up.

### Coordinates

A span is stored on the chunk where it starts (its **anchor**); `start`/`end` are half-open
UTF-16 code-unit offsets (the browser's `String.length`) from the start of that chunk's text
(`features/annotations/offsets.py`, frontend twin `spanOffsets.ts`, shared cases in
`tests/fixtures/text_offsets.json`). `end` may run past the chunk: the span continues into the
following chunks while their `order` is consecutive, **whether or not they are in the
collection**. Creating a span or changing its offsets is refused (400) when `start` is negative
or outside the anchor, the span is empty, crosses a gap in chunk order, or ends after the
document's text. Approve, reject and retag do not re-check stored offsets.

A start moved into another chunk moves the span there in place (#436): one `PATCH` with the new
`chunkId` and offsets from that chunk, which must belong to the collection and the span's
document. The span keeps its id, provenance and AI metadata and gets a new revision; the chunk
reference is replaced in a second, best-effort write under the span's lock
(`step: update_chunk_reference`), and saving again repeats it.

### Storage: one tenant per collection

Spans live in the multi-tenant `Annotation` collection, whose tenant is the **user collection's
id** (ADR 0008): sharing reads and writes the same tenant, and renaming or transferring a
collection copies nothing. Every repository method takes the collection whose tenant it uses,
and the service passes only a collection it has authorized, so **a span id is never a
credential**: span routes name the collection (`collection_id`), and a span id of another
collection is "not found", also for a user who can read both. A batch mixing collections is
refused before any write. Nothing scans tenants to find a span.

- `tagId`, `chunkId` and `documentId` are plain UUID properties, filtered directly, because
  Weaviate 1.40 can filter on but not return references from a multi-tenant object to a
  collection without tenants.
- Tenants are created lazily by a collection's first span write (idempotent, cached per
  process, recreated if removed meanwhile). Reading a collection without a tenant returns nothing
  and creates none; a "tenant not found" is confirmed by a lookup before it is read as empty.
  Deleting a collection removes its tenant and counts it removed only when a lookup no longer
  finds it, since Weaviate also acknowledges removing a tenant that does not exist.
- Each use of a tenant is recorded in SQL (`annotation_tenant_activity`): requests at most once
  per `ANNOTATION_TENANT_TOUCH_SECONDS` per process, and AI runs, exports and the migration hold
  it "in use" with a heartbeat. Idle tenants can be deactivated by a maintenance command, which
  is refused unless `ANNOTATION_TENANT_DEACTIVATION_ENABLED` (off until backup and restore of
  inactive tenants are rehearsed). A failed activity write never fails a request.
- The legacy single-tenant `Span` collection is read only by the operator migration and kept for
  rollback.

### Derived data and revisions

The anchor chunk, tag and offsets are authoritative, and so are the review state, provenance
and attribute assignments. The text, contexts, positions, sort keys and vector are derived from
the anchor, offsets and the document's canonical chunk text (`derivation.py`, ADR 0009), so the
workspace reads annotations only, never their chunks:

- **Text and contexts.** `text` is exactly what the offsets select (cross-chunk spans joined in
  order, no display normalization); the contexts are up to 200 code points on each side, not
  ending inside a word. Chunk texts are joined without a separator, as the canonical text is,
  so words of neighbouring chunks can run together in a context ("ošklivé.Pozdravuj"); a
  display separator would need the chunk boundaries stored with the context.
- **Document positions.** A document's text is all its chunks concatenated in order, including
  chunks outside the collection, so two annotations of a document are comparable. Positions are
  absolute UTF-16 offsets and a half-open word range that includes partially covered words.
  Words are runs of letters, marks, digits and format characters; a word split only by a chunk
  boundary is one word. They are not model tokens.
- **Chunk positions.** Each chunk stores where it starts (`startChar`, `startWord`,
  `wordOpenAtStart`), computed by one calculator (`features/documents/positions.py`) when a
  chunk is inserted, or by an operator backfill for existing chunks. Existing chunks never
  change; an append continues from the stored tail.
- **Bounded reads.** A derivation reads the anchor by id and its neighbours by short lists of
  orders, never a range query or the whole document, so its cost does not depend on the
  document's length. A missing or inconsistent chunk position, or a gap or duplicate in the
  orders around the span, fails the derivation rather than reading the whole document.
- **Sort keys** (#666): ICU sort keys (`cs` locale, hex-encoded so Weaviate's code-point sort
  keeps Czech dictionary order) of the nearest words of each context and of the text. They are
  versioned apart from the derivation, so adding them or an ICU upgrade never makes text
  unsearchable; stale keys are recomputed from stored text.
- **Contextual vector.** One named vector embeds the configured template (default
  `{left}<<<{text}>>>{right}`) with the embedder of `ANNOTATION_VECTOR_CONFIG`. Tag, type and AI
  metadata are not embedded, so changing them never re-embeds. A vector counts only while the
  derived text is current, for the same revision, and for the configured embedding.

**Write protocol.** A create or an offset change derives and stores the span with its derived
fields and a new `revision` in one write, then embeds and stores the vector. A failure keeps the
span change and answers `partial`: a failed derivation marks the text failed and clears the
stored text and contexts, so text of an earlier revision is never searched or sorted by; a
failed embedding marks the vector failed. A vector is stored only if the span still has the
revision it was computed for (checked under a per-span lock in the process), and every derived
field records the revision and policy it belongs to, so a stale write from another process is
detectable, never trusted. Saving the same offsets again re-derives what is not current. The
backend writes derived properties, sort keys, provenance and attributes only when the store
declares them (detected at startup, an error logged otherwise), so Weaviate's auto-schema never
adds them.

### Provenance and edit conflicts

With the provenance properties (ADR 0010), each create records its origin (`ai` with the run id,
or `manual`), creator and time; each write increments `editVersion` and records the last editor;
an approve or reject records the reviewer. Origin, run id, reason and confidence are never
rewritten.

A write that names the version its client knows (`expected_version`, required for every item of
a review) is checked under the span's lock and refused when the span was written since: 409 with
the current span, or `edit_conflict` per item in a batch. A write that finds the span already as
asked counts as done without writing, so retrying an uncertain write that landed is no conflict.
Deletes are checked; the document-wide cleanups (deleting a document's spans of some tags, or its
AI proposals) are not. The document view sends the loaded version with every edit and, on 409,
shows the span as it is now.

## The annotation workspace

### One annotation query

`AnnotationFilters` defines which annotations match. The list, id resolution, facets,
statistics, exports, saved filters and proximity all take it, so the same filters select the same
annotations everywhere. Filters combine with AND, values of one filter with OR.

- **Types** default to confirmed and proposals; rejected only when asked.
- **Words** (`q` with a scope: annotation, context or both): each word must occur inside a word
  of the scope's fields, ignoring case, not diacritics, among spans whose text is current. Words
  are split as Weaviate's `word` tokenization splits stored text; the query is composed to NFC
  first. It is word containment, not phrase or substring search. The workspace marks matched
  words by the same rule (`textMatches.ts`).
- **Document filters** are the shared `DocumentFilters`
  ([SEARCH_FILTERS](SEARCH_FILTERS.md#5-matching-the-shared-criteria)). Document metadata is
  joined per query, never copied onto annotations (ADR 0009): matching annotations are counted
  per document and those documents read once. A document without a year never matches a year
  range, one deleted from the corpus matches no document filter, and a filter the store cannot
  evaluate is 422.
- **Attributes**: any of an attribute's values, and "no value of A" (see
  [Attributes](#collection-attributes)).
- **Proximity** (#333): annotations with (or provably without) a neighbour annotation of the same
  document matching its own tags, types and values, within a distance in words or characters, or
  overlapping, containing, contained by or in the same document. It compares the stored document
  intervals, so text outside the collection counts. An annotation is never its own neighbour.
  Annotations without current positions never match and never prove absence, and the page says
  how many there were. Work is bounded (positions of at most 10,000 annotations per side, at most
  5,000,000 comparisons); more is refused, never truncated.
- **Fixed annotations** (`annotation_ids`, at most 5,000, #821): only these annotations, combined
  with the other filters. Request bodies only; `POST annotations/query` is the list with a body
  for such a query (the GET list's `annotation_id` takes at most 200). The workspace's *Only*
  filter uses it: *Show only selected* (following the selection) and a part of a subset comparison
  (fixed when listed) list exactly those annotations, every status. The filters before stay the
  user's query (`only.previous`): removing *Only* restores them, and a saved filter and the
  comparison's *Current filters* are still them. It is never saved as a live filter.

**Limits are refusals, never truncation.** One Weaviate query reads at most 10,000 rows (its
query window). Document order pages through more than that overall, document by document, but a
page past 10,000 rows within one document, a text-ordered page past 10,000, or more than 10,000
annotated documents is refused with 400, as are id resolutions over 5,000 and proximity over its
bounds.

**Order is total.** Every order ends with the annotation id, so pages neither overlap nor skip
while the annotations do not change. Document order is title, year, document, then position.
Text and context orders use the sort keys; rows without a current key take Weaviate's placement
of missing values (first ascending, last descending, observed on 1.40.1), and the page reports
how many such rows there are. Missing document titles, years and attribute values are different:
they stay last in both directions. On a store without sort keys, context orders are 503. The
attribute order (active values in definition order, then retired values, then annotations
without a value, each in document order) lists an annotation once, under its first value, so
totals stay annotation counts. `descending` reverses titles, years, text and values, but missing
titles, years and values stay last and rows of one document stay in reading order.

### Ranked retrieval (#664)

`q` always filters; `ranking_query` is the separate text to rank by (#716). The modes are
`lexical` (every match, exact total), `semantic` (query embedding against the contextual
vector), `hybrid` (that vector and BM25 over text and both contexts, alpha 0.5) and `similar`
(the stored vector of one annotation, excluded unless asked). Every filter applies **before**
ranking, so the ranked population is the filtered one. A ranked result is the top `k` (at most
500), says whether more could have been ranked and how many matching annotations have no current
vector, and cannot be re-sorted. A ranked result can be exported only as its explicit top `k` (JSON), never
as the complete population of the filter.

Whether a vector belongs to the current revision cannot be filtered in Weaviate, so the service
reads more candidates (doubling, bounded) and skips stale ones until it has `k` current ones. A
ranked mode without a configured annotation vector is 503. A failing embedding call is 503
with a fixed message for `semantic` and `hybrid`; lexical search and Find similar still work,
since Find similar uses the source's stored vector (400 when the source has no current
vector). Validation precedes the provider call.

### Facets and statistics

Facet counts (#667) are read with aggregations, never rows. A lexical query's facets count the
whole filtered population, each **without its own filter** (`self_exclusion`), so the other
choices of an active filter stay visible; a ranked query's facets count exactly its top `k`,
since re-ranking per facet would change who is counted. Every facet reports annotations without
a value (`missing`). Values of a multi-valued attribute can add up to more than the total. A
facet that cannot be counted (more than 10,000 documents) is left out, never shown as zero; a
statistics request whose population cannot be read fails as a whole.

The Statistics view and sidebar (#334) use the facets with `self_exclusion: false`, so every
distribution counts exactly what the list lists. A ranked query's statistics say they are of the
top `k`, not the collection, and offer no drill-down, which would rank again. Drill-down reproduces exactly the counted
population, not merely a filter on the clicked value: for accepted attribute values that is the
query's own restrictions plus confirmed status, the attribute's applicable tags and the value or
"not assigned". When the query cannot express that intersection, the row is not a link. Attribute statistics count the **confirmed** annotations
whose current tag the attribute applies to; values kept after the attribute stopped applying
(#500) are a different population, shown only on request and without shares.

A **cross-tabulation** (#820) is a distribution broken down by a second dimension: every
statistics card has *Break down…*, and a distribution's detail
(`?view=statistics&dimension=<d>`, also `attribute:<id>`) has *Break down by* (`&by=<d>`).
`POST annotations/crosstab` counts the lexical query (ranked queries are refused) by both values
at once, with each axis's Missing line, margins and total. With an attribute among the
dimensions the population is the attribute statistics' one above. A tag, status or attribute
dimension is the outer one, and the other is counted over the query narrowed to each of its
values, so every cell is exact, also for multi-valued attributes. Each axis shows at most 50
values with most annotations (the rest reported as `truncated`), and an inner attribute counts
only its shown values, so one request makes at most about 50 × 51 counts. Swapping rows and
columns transposes the current answer without a read; counts changed by a review, undo,
boundary edit or assignment are read again. A cell, line or total lists exactly its annotations
where the list's filters can express them; otherwise it is not a link.

**Subset comparison** (#821) compares two subsets of the collection's annotations
(`?view=statistics&compare=<d>&a=<subset>&b=<subset>`, keeping the statistics' `dimension` and
`by` to return to): each the current filters, the selection's ids as taken when it was chosen (a
changed selection is named, and compared only when asked) or a saved live filter; ranked ones are
refused. The same subset, or two with the same filters, is not compared; a deleted saved filter
named by a link is named, not replaced. `POST annotations/compare`
counts A, B and their overlap exactly and never assumes them disjoint: each subset becomes one
self-contained query (its proximity matches and the documents its document filters select folded
in), nested into the other's as a Weaviate AND (`AnnotationQuery.also`); one without the other is
a NOT (`also_not`), so the overlap needs no id lists and has no size limit. A dimension is counted
in A, B and both with the facet aggregations (an attribute over the attribute statistics'
population); only-A and only-B are the differences. Shares are of each subset's own total, named
on screen. Every count lists exactly its annotations: `annotations/compare/ids` resolves a part
(and value) to at most 5,000 ids (a larger count is not a link), and the list shows them with the
*Only* filter, named by the subsets, with a way back to the comparison; the selection is left as
it is.

### Selection, review and undo

- **Selection** (#459) is a fixed set of annotation ids, never a live query: *Select all
  matches* resolves the ids at that moment (at most 5,000, refused beyond), so later filters
  never widen it. Each member keeps the edit and attribute versions it was selected at; only this
  user's saved writes move them on.
- **Review** (approve, reject, retag within the collection, delete) applies to at most 200 ids
  per request, each on its own and reported per item; nothing is rolled back. The client sends
  larger selections in parts of 200 and stops further parts when the selection's members change.
  Conflicts are listed apart and never retried; *Show changed* selects them at their current
  versions.
- **Boundary editing** (#461) is the document view's offset `PATCH` with the row's version, in
  the same coordinates.
- **Undo** reverses the last review or boundary edit of at most 200 annotations once, in memory
  only. The server returns the previous values only for annotations the request itself wrote,
  and restores each only while it still has the version the change left; it needs the
  provenance properties (versions) and is refused without them. Deletions and attribute
  assignments cannot be undone; an assignment that changed something replaces the pending undo.
- **Retry** sends only failed and uncertain items, never conflicts or parts not sent.

### Saved live filters (#824)

A saved filter stores the annotation query, sort and shown attribute columns, not its result:
opening evaluates it again. Owner and shared users list, open and create them; the creator and
the owner rename, replace and delete (403 otherwise). Every request checks the collection first,
so revoked sharing denies them at once. A stored query that no longer validates is listed as
unreadable instead of failing the list; references to deleted tags, attributes or documents
simply match nothing, and the workspace warns. A query restricted to fixed annotations
(`annotation_ids`, #821) is refused as a live filter.

### Fixed selections (#825)

A fixed selection saves the workspace selection as annotation **identities**: each id with the
`editVersion` and `attributeVersion` it had when it was **selected** (at most 5,000), in the same
`saved_selection` table (`kind` `fixed`, members as JSON in `query`). It is not a snapshot of
annotation fields: only an export (#826) keeps values. Its members are never replaced; rename,
delete, access and names are those of saved filters.

- `GET .../saved-selections/{id}/annotations` pages through its members that still exist, as they
  are now (every status, the concordance's sorts), never another annotation.
- `GET .../saved-selections/{id}/members` reports each member `unchanged`, `changed` (another
  edit or attribute version than when it was selected: edited, reviewed, retagged, reassigned,
  also by someone else before the selection was saved) or `deleted`. There is no per-annotation
  access state: losing access to the collection denies the whole selection.
- In the workspace, *Save N selected annotations as fixed…* saves without changing the view.
  Opening one switches to the list, resets the filters and lists only its members; the order
  can change, a filter change (or Find similar) leaves it. While it is open, collection-wide
  statistics (view and sidebar) and saving a live filter are not offered. The header shows a
  *Fixed* label, *M of N annotations · K changed since selected* and the deleted ones by id;
  changed rows are marked *Changed*. Member states are read again after every review, boundary
  edit or assignment made in the workspace, and *Select all* takes their current versions.

## Collection attributes

Researchers define categorical attributes per collection and assign values to confirmed
annotations (#331, ADR 0011).

- **Definitions** (attributes and their values, with kinds value, Unknown and Not applicable)
  are SQL rows with stable ids, edited by owner and shared users like tags. Renaming, describing
  or retiring never touches an annotation. Every definition change is written only on the
  revision it was read at, so concurrent changes are all kept or refused with 409.
- **Accepted values** are an array on the annotation (`<attribute id>:<value id>`), with an
  `attributeVersion` of their own, independent of `editVersion`. Filters match the array
  exactly; "no value of A" is the negation of the prefix `A:`.
- **Assignment** adds, removes, replaces or clears one attribute's values on at most 200
  annotations, each on its own (at most 16 written at a time). **Adding** values requires a
  confirmed annotation, an attribute that applies to its tag and is not retired, and values that
  are not retired. **Removing and clearing** are allowed on any annotation and for retired or
  inapplicable attributes; on a confirmed annotation a `replace` that only leaves values out can
  also clean up inapplicable values of an attribute that is not retired. A single-valued
  attribute takes one value, Unknown and Not applicable stand alone, and an item whose expected
  `attributeVersion` differs is `edit_conflict`. An annotation
  already as asked counts as done and is not written again, so retrying a lost answer is safe.
  Every saved change appends a change record with the definitions' names at that time; a failed
  record is reported for that annotation and does not undo the assignment.
- **Applicability follows the current tag.** Values are kept when an annotation is retagged to a
  tag the attribute does not apply to; they still match their filter and can be removed, but none
  can be added. Attribute-value filters match confirmed annotations only. Narrowing an attribute's tags so that held values stop applying needs
  confirmation with the number of affected annotations (409 `confirm: narrowing` until resent
  with that number); it changes only the definition. Values stay stored on rejected annotations
  but are shown only on confirmed ones.
- **One-way changes.** Cardinality changes only from single to multi. A used attribute or value
  cannot be deleted (409 with the count); the UI retires instead. "All tags" is an explicit flag,
  and an empty tag list means no tags.
- Without the attribute properties on `Annotation`, definitions work and assignments, attribute
  filters and usage counts answer 503.
- Not yet supported (open issues): merging values
  ([#498](https://github.com/DCGM/semant-demo/issues/498)), usage counts in the definitions
  list ([#509](https://github.com/DCGM/semant-demo/issues/509)), and versioned definitions for
  interpreting past decisions; change records keep names, labels and kinds of their time, not
  descriptions or examples ([#502](https://github.com/DCGM/semant-demo/issues/502)).

## AI span suggestions and span discussion

**Suggestions** (`suggestions.py`, Topicer). Request-scoped (ADR 0003): access, the tags, the
document's chunks in the collection and the chosen Topicer configuration are checked and loaded
before the stream, so a denied request makes no provider call. semANT sends Topicer only text;
Topicer reads no database, so one Topicer serves every instance (#792).

| Mode | Topicer calls |
|---|---|
| thorough | one per chunk of the document in the collection, with all requested tags |
| optimized | per tag, semANT ranks the document's chunks in the collection (hybrid: tag name and the embedding of its name, definition and examples) and sends at most `TOPICER_MAX_CHUNKS_PER_TAG` of them, each with that tag |
| selection | one, with the user's selection across the selected chunks |

Each proposal is validated (a requested tag, a chunk of the document in the collection, offsets
within the text sent, read as code points and stored as UTF-16) and saved as an `auto` span, then
a `result` event is streamed. Invalid proposals are rejected, not clamped. Failures do not stop
the run and nothing is rolled back; the `end` event reports the outcome and counts, and a stream
without it was interrupted. On disconnect, running Topicer calls are cancelled and awaited, a
span write in progress finishes, and saved spans remain. Proposals are not compared with stored
spans, so running again duplicates them. AI spans saved before Topicer offsets were converted from code points
may be shifted near characters outside the BMP; nothing migrates them, so review such spans by
hand. A configuration other than the default must be listed
by Topicer, checked after access (unknown: 400, list unreadable: 503). Each run is recorded in
the AI run history (`ai_suggestion_run`); its metering is in
[AI_SERVICES](AI_SERVICES.md#where-each-feature-is-admitted). The AI Tagging panel's sort and filters apply to pending proposals only; *Select all* selects
the matching ones, and proposals selected earlier but now hidden stay selected, are counted
apart and are included in a bulk confirm or reject. The frontend gives each run a token,
so changing document or collection aborts it and its late events change nothing.

**Span discussion** (`span_chat.py`, `POST /api/ai/discuss_span`) answers about one annotation:
the span must be one of the collection's and its chunk still linked to the collection (404
otherwise), checked before the stream. The prompt holds the tag's definition and examples, the
document's metadata, the span marked `<<<SPAN>>>…<<<END_SPAN>>>` and a window of surrounding
text from the document (also outside the collection), from the `span_chat` tier. Optional context
that cannot be read is left out. It streams its own NDJSON format, stores nothing, and uses the
last `SPAN_CHAT_HISTORY_LIMIT` messages the client sends. How it relates to the contextual chats:
[CHAT.md](CHAT.md#the-chats).

**Annotation-set discussion** (#978, `set_chat.py`, `POST /api/ai/discuss_annotations`, the
`annotation_chat` tier) answers about a fixed set of the collection's annotations: the checked
ones or every match of the query (a ranked query: its top k), resolved by the client when the
conversation starts (at most 5,000 ids) and sent unchanged with every question. Before the stream
the server checks collection read access and reads each id from the collection's tenant; only
annotations whose chunk is still linked to the collection and whose text is current are used, the
others are reported as `missing` / `unavailable` and never replaced (none readable: 404). An
annotation edited since the set was fixed is read as it is now. The whole set is used if it fits
the budget, otherwise a seeded sample spread over documents (a ranked set: its most relevant
first); each annotation's text is clipped to `ANNOTATION_CHAT_TEXT_CHARS`, and a block that still
does not fit is skipped (a ranked set stops there, so a less relevant one never takes its place).
The set's description, tags and frame count towards `ANNOTATION_CHAT_INPUT_CHARS`. The server labels the annotations `A1…An`; their text is fenced as quoted
data. Events, citations and limits: [CHAT.md](CHAT.md#events-and-citations).

In the workspace the *AI Chat* panel switches between *Open annotation*, *Selected (N)* and *All
filtered (N)* (*Top N* for a ranked query; more than 5,000 matches cannot be asked about and
the panel says so before a question); it follows the workspace until the user picks a scope.
One conversation per set scope is kept in memory while the page is open
(`useAnnotationSetChat.ts`); a later change of the selection or filters offers a new
conversation. In a set scope opening a row shows *Annotation*; a citation opens the cited
annotation there (read by id when not on this page) without changing the selection, filters, page
or scope.

## Quality check of an annotation set

The session-only, read-only quality check (#980, `quality_check.py`, the `annotation_check` tier)
reviews a fixed set of the collection's annotations (the selection or every match, resolved as for
the set discussion) with a bounded LLM review and returns findings: annotations a person should look
at again, each with a reason and, where given, an alternative **as text only**. Nothing is changed or
stored; persisted dismissals and applicable corrections are #981.

- **Checks.** *Tag fit*: the set's annotations of one tag (not rejected) against its definition and
  examples; an alternative may name another tag. *Attribute values*: confirmed annotations holding an
  accepted value of a chosen attribute that applies to their tag, against the value definitions; an
  alternative may name another value of that attribute. When the other tags' definitions are too long
  for one prompt, fewer of them are offered as alternatives. Other methods (embedding outliers, neighbour
  disagreement) are not implemented and not offered.
- **Plan first.** `POST /api/ai/check_annotations/plan` (no model call, no allowance) checks access,
  reads the set by id (`set_chat.read_readable`: ids that are gone or whose source left are counted,
  never replaced) and answers how many can be checked, in how many batches, and the reservation
  estimate. More checkable annotations than `ANNOTATION_CHECK_MAX_ANNOTATIONS` need an explicit
  bound: the first ones in the set's order (a ranked set: the most relevant) or a seeded sample
  spread over documents; `bound: all` is then refused (400).
- **Run.** `POST /api/ai/check_annotations` streams NDJSON `AnnotationCheckEvent`s: `start` (the plan
  and `configuration`: method, model, tier, temperature, batch size, sample seed), a `batch` per batch
  of `ANNOTATION_CHECK_BATCH_SIZE`, then `end` (`outcome` `complete`, `partial` or `failed`, checked of
  total, `failed_batches`, `invalid`, `skipped`, `stop_reason`); no `end` means interrupted. Each batch
  is one model call in an operation of its own, admitted right before it (the first before the
  stream: 429). Before each later batch, read access is checked again (revoked: the run stops,
  `access_revoked`, nothing more is read) and its annotations are read again (deleted, moved out or
  no longer checkable: `skipped`). A failed batch does not stop the run. Closing the request stops
  it; findings already sent stay with the client.
- **Validation.** The model answers JSON with the batch's labels (`A<n>`, the annotation's place in
  the set), attribute labels `B<n>` and alternative labels `T<n>` / `B<n>.<m>`. Items with a label not
  given, a disallowed tag or value (the checked tag itself, another attribute's or a retired value),
  no reason, or repeating an annotation and attribute are dropped and counted (`invalid`); a reply
  that is no JSON fails its batch. Annotation text and definitions are fenced as quoted data with
  their delimiters neutralized; the instructions say nothing in them is an instruction.
- **Findings** (`CheckFinding`) carry the annotation's text (shortened), tag, the attribute's values,
  reason, alternative and the annotation's `editVersion` / `attributeVersion` when checked. "No
  findings" means none found by this method in the checked annotations.

In the workspace a check starts from the batch bar: *Check with AI*, in its first line (so the
batch actions keep their line when the sidebar opens), offers *Tag fit* for a tag (the selection's tags first; when all
of it is listed on the page, only its tags, with their counts) and *Attribute
values* for one or all attributes; to check all filtered annotations, select all matches first. The
check has its own right-sidebar panel, *Check*, registered while a check exists; the *AI Chat* stays a
chat. The panel keeps a steady layout: what is checked and the session note at the top, then one slot
in which the plan, the progress and the outcome take turns, then the findings. A check of at most
`AUTO_START_BATCHES` (2) batches that needs no bound starts at once; a larger one shows its plan with
its share of today's AI allowance and waits for *Check N annotations*, and one over the limit for the
bounded or sampled choice. Findings arrive per batch and *Stop* keeps them. Picking a finding opens
its row (highlighted, scrolled to where the list shows it) and the panel stays, as does *Next*;
*Open* shows the annotation in *Annotation*, where the finding is shown above the existing controls
with *Next*, *Dismiss* and a way back to the panel; on narrow screens, where the panel covers the
list, picking a finding opens it so at once. *Next* skips dismissed and changed findings. *Show in list* lists the findings' annotations
(#821). The queue (`useAnnotationCheck.ts`) is in memory only. A finding whose annotation's versions
moved since the check is marked *Changed since check*. Dismissing is for the session, and *Restore* brings the dismissed
ones back. A failed plan can be tried again, and a run that did not complete checked again. A new check, or
closing the panel, forgets unreviewed findings only after a confirmation; another collection or
account forgets the check, and leaving or reloading the page with unreviewed findings or a running
check asks first.

## Frontend state

Interaction contracts of the workspace:

- Opening or focusing an annotation does not select it; selection is explicit.
- Reviewed rows that no longer match the filters stay visibly marked until the query is read
  again.
- The focused annotation stays open and reachable when an edit takes it out of the filtered
  list.
- Statistics of an earlier query are dimmed and offer no drill-down.

The workspace keeps its state per collection and clears it on sign-out: the query, page, open
annotation and scroll position survive a visit to a document (`concordanceStore`), the selection
is `annotationSelectionStore`, reviews and undo `annotationReviewStore`, attribute assignments
`attributeAssignStore` (one assignment per annotation at a time; every answer's versions replace
the rows' copies), saved filters `savedFiltersStore`. Answers for an earlier query, collection or
session are dropped. Facets and statistics are read again after every review, undo, boundary
edit or assignment that may have changed annotations. Saved filters live on the server; the
current, unsaved query is kept in memory only.
