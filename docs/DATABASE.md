# Database Schema

The application uses two databases:

1. **Weaviate** — primary vector + document store (collections, references, HNSW index)
2. **SQLite** (any SQLAlchemy async URL) — user accounts, RAG answer feedback, the daily LLM allowance ledger, AI suggestion run history, collection attribute definitions and change records, saved annotation filters and annotation tenant activity ([below](#sqlite-schema))

---

## Weaviate Schema

```mermaid
erDiagram
    Documents {
        uuid id PK
        text library
        text title
        text subTitle
        int partNumber
        text partName
        int yearIssued
        date dateIssued
        text_array authors
        text publisher
        text description
        text url
        bool public
        text documentType
        text_array keywords
        text genre
        text placeTerm
        text section
        text region
        text id_code
        text seriesName
        int seriesNumber
        text edition
        text manufacturePublisher
        text manufacturePlaceTerm
        text_array illustrators
        text_array translators
        text_array editors
        text_array redaktors
    }

    Chunks {
        uuid id PK
        text text
        vector embedding
        text start_page_id
        int from_page
        int to_page
        bool end_paragraph
        text language
        int yearIssued "copy of the document's"
        bool documentPublic "derived from the document's public (#793)"
        int startChar "UTF-16 units before it in the document (#463)"
        int startWord "words started before it (#463)"
        bool wordOpenAtStart "preceding text ends inside a word (#463)"
        object layoutStart "optional start on the page scans (#541)"
        text_array ner_P "Person"
        text_array ner_T "Temporal"
        text_array ner_A "Address"
        text_array ner_G "Geographical"
        text_array ner_I "Institution"
        text_array ner_M "Media"
        text_array ner_N "Unknown - legacy"
        text_array ner_O "Cultural artifact"
    }

    Tag {
        uuid id PK
        text tag_name
        text tag_shorthand
        text tag_color
        text tag_pictogram
        text tag_definition
        text_array tag_examples
        text collection_name "legacy / optional"
    }

    UserCollection {
        uuid id PK
        text name
        text user_id
        text description
        text color
        datetime created_at
        datetime updated_at
    }

    Annotation {
        uuid id PK "unique within its tenant"
        text tenant "user collection UUID"
        uuid tagId
        uuid chunkId "anchor chunk"
        uuid documentId
        int start
        int end
        text type "pos | neg | auto"
        text reason "AI-only, optional"
        number confidence "AI-only, optional"
        int revision "boundary changes (#328)"
        text text "derived (#328)"
        text leftContext "derived"
        text rightContext "derived"
        int documentStartChar "derived, absolute in the document"
        int documentStartWord "derived, absolute in the document"
        text origin "manual | ai | unknown (#460)"
        uuid createdBy "user (#460)"
        date reviewedAt "last approve/reject (#460)"
        uuid aiRunId "suggestion run (#460)"
        int editVersion "span writes (#460)"
    }

    Entity {
        uuid id PK
        text type
        text name
        text_array aliases
        uuid mergedInto
    }

    Mention {
        uuid id PK
        uuid entityId "Entity id or empty (no reference)"
        uuid documentId "no reference"
        uuid chunkId "anchor chunk (no reference)"
        int start "UTF-16 offset"
        int end "UTF-16 offset (exclusive)"
        bool documentPublic "fail-closed copy (#944)"
        int yearIssued
        text linkState
    }

    Chunks }o--|| Documents : "document (many:1)"
    Chunks }o--o{ UserCollection : "userCollection (many:many)"
    Tag }o--o{ UserCollection : "userCollection (many:many)"
    Annotation }o--|| Chunks : "text_chunk (many:1)"
    Annotation }o--|| UserCollection : "tenant = collection UUID"
```

`Entity` and `Mention` have no references: their ids are `uuid` properties filtered by value
([below](#collections-entity-and-mention-944)).

The legacy single-tenant `Span` collection (same span properties; references `tag` → Tag and
`text_chunk` → Chunks) is no longer read by the application; it is the source of the
annotation migration and kept for rollback ([below](#legacy-collection-span)).

### Collection: `Documents`

Stores bibliographic metadata for each digitised document (book, periodical issue, etc.). No vector index — documents are not directly searchable by similarity.

The property list in the diagram above is older than the local development snapshot
(`local_data/`, checked 2026-10-08), which stores `author` (`text[]`), `subtitle`,
`partNumber` (`text`), `url` (`uuid`), `placeOfPublication`, `editors`, `seriesName`,
`seriesNumber` (`text`), `edition`, `illustrators`, `translators`, `redaktors` and has no
`library`, `authors`, `subTitle`, `description`, `keywords`, `genre`, `placeTerm`,
`section`, `region` or `id_code`. The deployed production and shared test stores
(checked 2026-10-24, #496) declare the same `Documents` properties: `library` (`text`, `field`
tokenization), `yearIssued` and `yearIssuedMetadata` (`int`, range index), `dateIssued` and
`dateIssuedMetadata` (`date`, range index), `title` and `language` (`word`); the disposable
dev/test schema (`tests/weaviate_store.py`) declares `library` and `yearIssued` the same way.
The API reads every
store through one model, `features/documents/schemas.Document`: the snapshot's properties plus the
older `library`, `description`, `keywords` (`text[]`), `genre` and `placeTerm`. Properties
a store lacks are absent from the answer; stored properties the model does not name (e.g.
`authors`, `subTitle`, `manufacturePublisher`) are not returned, as before #208.

Key fields:
- `library` — source digital library code (e.g. `"mzk"`, `"nkp"`), as in the Kramerius
  metadata mirror; the API returns it only when stored (no default). With the document id
  (the Kramerius record UUID) and a chunk's `start_page_id` (its first page's UUID) it forms
  the link to the original, `https://www.digitalniknihovna.cz/<library>/view/uuid:<document>?page=uuid:<page>`,
  built in the frontend (`features/documents/originalSource.ts`) only for library codes that
  digitalniknihovna.cz serves (#255)
- `yearIssued` / `dateIssued` — publication year and date; the search filters years on the
  chunks' copy (`Chunks.yearIssued`, below)
- `authors` — array of author names
- `documentType`, `genre`, `keywords` — categorical metadata
- `url` — in the local snapshot (`uuid`) the Kramerius record UUID, equal to the document
  id, not a link; source links are built from `library` and the id (above)
- `public` — the source library's rights (#279): `true` is readable by anyone; `false`
  (restricted) and no value (unknown) are readable only through a user collection that holds
  the document ([ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18)).
  Every unscoped read filters on it (`public == true`); on `Chunks` the reads filter on its copy
  `Chunks.documentPublic` (#793, below), not through the `document` reference. The flag is
  copied from the selected source row and not verified otherwise
- `chunk_language`, `chunk_<classification>` (one per `TASK_CLASSES` entry; `text[]`, `field`
  tokenization) and `chunk_summaries_computed_at` (`date`) — the distinct chunk values of the
  document and when they were last written (an unchanged recomputation writes nothing, #909),
  for document-level chunk filters (#529).
  Derived data: declared by `chunk_summary_schema`, written only by `chunk_summaries`
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#document-chunk-value-summaries-chunk_summary_schema-chunk_summaries-529)),
  stale between runs; absent from stores where it was never run, including the disposable
  dev/test schema

#### Document metadata from the Kramerius mirror

`python -m semant_demo.maintenance.metadata_sync` ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#kramerius-metadata-sync-metadata_sync-257))
fills these properties from the `meta_records` row of the document's source library
(`semant_demo/maintenance/kramerius_mapping.py`). MODS values (`metadata_json`) list the
record's own values before its ancestors'; "first" is the first non-empty one, "all" every
distinct value in that order. A field is written only if the collection declares one of
its property names (the first declared one is used) and the value fits the declared type;
otherwise the report lists it as undeclared or skipped.

| Field | Source (same row only) | Property names (current, older) | API (`Document`) |
|---|---|---|---|
| title | the own titles of the row's ancestors in the same library and the row, root first, joined by ". " (e.g. periodical. volume. issue). A level's own title is `title`, else its own MODS `Title`, else (for a part) its own `PartNumber`; a leading repeat of a kept main title is dropped, and pieces within 2 characters of a kept piece (6+ characters; shorter only if equal) or a shortened variant are left out | `title` | yes |
| titleMetadata | first MODS `Title` | `titleMetadata` | no (stored provenance) |
| subtitle | first `Subtitle` | `subtitle`, `subTitle` | `subtitle` |
| partNumber, partName | first `PartNumber`, `PartName` | same (`partNumber` `text` or `int`) | yes |
| dateIssued | day of `date`, else of equal `start_date`/`end_date` (not 1 January), else of MODS `DateIssued`; only when the source names the day and it lies in yearIssued; midnight UTC | `dateIssued` | yes |
| yearIssued | year of `date`, else of `start_date`/`end_date` in one year, else of MODS `DateIssued`; ranges give none | `yearIssued` | yes |
| dateIssuedMetadata, yearIssuedMetadata | MODS `DateIssued` alone | same | no (stored provenance) |
| author | all `Author` | `author`, `authors` | `author` |
| editors, illustrators, translators, redaktors | all `Editor`, `Illustrator`, `Translator`, `Redaktor` | same | yes |
| publisher, language, seriesName, edition | first `Publisher`, `Language` (code as normalized by the MODS parser), `SeriesName`, `Edition` | same | yes |
| seriesNumber | first `SeriesNumber` (text such as "IV" kept) | `seriesNumber` (`text` or `int`) | yes |
| placeOfPublication | first `PlaceTerm` | `placeOfPublication`, `placeTerm` | yes |
| manufacturePublisher, manufacturePlaceTerm | first `ManufacturePublisher`, `ManufacturePlaceTerm` | same | no (stored only) |
| documentType | `record_type` | `documentType` | yes |
| public | `public` of the selected row, always (access matches the source library's record) | `public` | yes |
| library | the selected library (see the source library rule in DATA_MAINTENANCE) | `library` (`text`, field tokenization; added by `--add-library-property`) | yes |

`url` and chunk `language` are not written. `in_library` of the selected row is shown in the
report but does not change anything (the mirror sets it on rows added or updated since the
column was introduced; `false` is not an access or deletion signal). The local snapshot
declares no `library`; applying needs it declared first. In the snapshot (checked
2026-10-10 against the mirror) 237 of 500 documents have mirror rows in one library and
263 in several (207 of them `mzk` + `nkp`); for these the library comes from page evidence, the library
whose row has MODS metadata (`--prefer-library-with-metadata`) or `--library-priority` (DATA_MAINTENANCE).

### Collection: `Chunks`

The core searchable collection. Each chunk is a contiguous text block (typically paragraph-level, may span pages) with:

- **Named vectors** — pre-computed embeddings; the deployed store holds only `Qwen3_Embedding_0_6B` (Qwen/Qwen3-Embedding-0.6B, 1,024 dimensions, #385). The former `default` vector (`BAAI/bge-multilingual-gemma2`) was dropped ([audit](WEAVIATE_AUDIT_2026-10-17.md))
- `text` — the full chunk text (also used for BM25)
- `title` (`text`) — a short generated title of the chunk, shown on search hits and searched by
  BM25 with the other text properties. Chunk ingestion writes none: `python -m
  semant_demo.maintenance.chunk_titles` generates and writes it
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#chunk-titles-chunk_titles-575), #575)
- `from_page` / `to_page` — page range in the source document
- `start_page_id` — UUID of the first page
- `ner_*` — named entity arrays extracted by NER (Persons, Temporal, Address, Geographical, Institution, Media, Cultural artifacts)
- classifications (`text[]`, e.g. `communicative_mode`, `style`, `subject_domain`) — written by `data_tools/meta_data_enrichment`; the properties named in `features/search/filters.py::TASK_CLASSES` are search filters and are returned as a hit's `metadata` ([SEARCH_FILTERS](SEARCH_FILTERS.md#5-classifications-on-search-hits))
- `classification_provenance` (`text`, `field` tokenization, filterable) — the classification
  status (#590): `UNPROCESSED` on every chunk `chunk_ingest` inserts, the classifier's
  configured model/version identifier (`provenance` of `data_tools/meta_data_enrichment`) once
  classified, absent on chunks stored before the property was
  declared (never selected for classification). Declared by `classification_provenance_schema`
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#chunk-classification-status-classification_provenance_schema-590));
  `chunk_ingest` refuses a store without it.
- `haveVector` (`text[]`, `field` tokenization, filterable, not searchable) — the names of the
  named vectors stored on the chunk, e.g. `["Qwen3_Embedding_0_6B"]` (#805, #590); an embedder
  selects the chunks lacking a vector with `haveVector contains_none([name])`. Declared and
  filled on the existing corpus by `chunk_have_vector`
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#stored-named-vectors-on-chunks-chunk_have_vector-805)),
  only where the vector is stored. `data_tools/embedder` selects by it and adds the name with each
  vector it writes (#816), and text uploads ([TEXT_UPLOAD.md](TEXT_UPLOAD.md), #785) list the
  vectors they write; chunk ingestion writes none, and a chunk without the list is selected
  like one with `[]`.
- `yearIssued` (`int`, filterable with a range index) — a copy of the referenced document's
  `yearIssued`, absent when the document has none; the search's year filters use it, not the
  document reference (#153). It is not maintained by document writes or chunk ingestion:
  `python -m semant_demo.maintenance.chunk_year` declares it, copies the years and checks them
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#document-year-on-chunks-chunk_year-153)); keeping it
  current at ingestion is [#313](https://github.com/DCGM/semant-demo/issues/313). The shared
  test store's earlier copy `documentYearIssued` was removed by recreating `Chunks` (#496).
- `documentPublic` (`bool`, filterable) — the search eligibility index derived from the
  referenced document's `public` (#793, the policy of #279): `true` only when the chunk
  references exactly one existing document with `public` exactly `true`; `false` for a
  restricted (`false`) or unknown (absent) document and for a chunk without exactly one
  existing document. A chunk without the value is **not public**: unscoped queries select
  `documentPublic == true`, never "not false". `Documents.public` stays the source of truth
  (the UI still tells *Restricted* from *Access unknown*); the flag never widens access.
  Writers keep it fail-closed: `chunk_ingest` and text uploads (#785) insert new chunks with `false`;
  `metadata_sync` lowers a document's chunks to `false` **before** it writes a document that
  stops being public (and skips that write if the chunks could not all be verified), and
  raises them to `true` only **after** the document is verified `public=true` (a failure
  leaves them `false` and is reported as `chunks_pending`).
  `python -m semant_demo.maintenance.chunk_document_public` declares the property, backfills
  and audits it
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#document-visibility-on-chunks-chunk_document_public-793)).
- `order` (`int`) — the chunk's place in its document; a document's orders are consecutive
  (each the previous + 1, the first any integer) and its text is the chunks' `text` concatenated
  in `order` without separators (whatever their collections). A document with a gap or a
  duplicate order violates this model: its annotations are not derived and the position
  backfill reports it. Reads of neighbouring chunks (chunk context, span chat, annotation
  sources) rely on consecutive orders and query a bounded list of exact order values
  (`order` has no range index; sorting by `order` loads every chunk of the document, #376).
  A short read indicates the document boundary only when this invariant holds. Gaps and
  duplicate orders are invalid data, not repaired by neighbour reads; their results are
  not guaranteed.
- `startChar` (`int`), `startWord` (`int`), `wordOpenAtStart` (`boolean`) — where the chunk starts
  in its document's text (#463): the UTF-16 code units of all preceding chunks, the words that
  start in them (one continuing into this chunk included), and whether the last preceding
  character is a word character (letters, marks, digits, format characters). The first chunk
  has 0, 0, false; an empty chunk passes on the state it receives. Example: chunks `"hel"`,
  `"lo world"` have (0, 0, false) and (3, 1, true). Computed only by
  `features/documents/positions.py` and never changed: existing chunks get them from
  `python -m semant_demo.maintenance.chunk_positions`
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#chunk-positions-chunk_positions-463)), new chunks in
  the insert that creates them (the append-only import,
  [#313](https://github.com/DCGM/semant-demo/issues/313), which continues from the stored
  tail). Annotation positions are derived from them; they are part of the canonical schema
  of [#128](https://github.com/DCGM/semant-demo/issues/128).
- `layoutStart` (`object`: `pageId` text, `lineId` text, `offset` int, `match` text; optional,
  not indexed) — the line of the page layout file where the chunk's first character is, and its
  UTF-16 offset in that line ([PAGE_LAYOUT](PAGE_LAYOUT.md#layoutstart), #541). `match` is
  `exact` or `approximate`. Written and cleared as a whole by the existing-corpus import (#542),
  which also declares the property additively (`adapters/weaviate/layout_anchors.py`); stores
  without it, and chunks without a value, are text-only. It never changes `text`, `order` or the
  positions above. Reads parse it and leave out an invalid value (logged).

#### References from Chunks

| Reference | Target | Cardinality | Description |
|---|---|---|---|
| `document` | Documents | 1 | Parent document |
| `userCollection` | UserCollection | many | User collections containing this chunk |

Chunks hold no annotation tag references ([ADR 0013](adr/0013-no-chunk-tag-references.md),
#733): annotations are stored only as spans in the `Annotation` tenants. Existing stores
(production, shared test, older development snapshots) still have the legacy `automaticTag`,
`positiveTag` and `negativeTag` references to `Tag`. They are inert: no application code
reads or writes them, deleting a tag leaves them in place, and they are not cleaned up by
this change. New stores are created without them.

### Collection: `Tag`

User-defined tags with:
- `tag_name`, `tag_shorthand` — display name and abbreviation
- `tag_color`, `tag_pictogram` — UI presentation
- `tag_definition` — text description used by LLM for tagging
- `tag_examples` — example texts (used in LLM prompt)
- `collection_name` — legacy/optional string in existing data; ownership is primarily modeled via `userCollection` reference

### Collection: `UserCollection`

Named collections of chunks per user:
- `name` — user-provided collection name
- `user_id` — owner identifier
- `description` — optional description
- `color` — UI color identifier
- `created_at`, `updated_at` — timestamps managed by backend

### Collection: `Annotation` (multi-tenant, #327)

Character-level annotations of a tag, one **tenant per user collection**: the tenant name is
the collection's UUID (canonical lowercase form), never a user id. Sharing uses the same
tenant; renaming or changing the owner does not change it. Spans drive the manual
highlighting UI, the AI-assisted tagging workflow, concordance, exports and annotation search. Multi-tenancy:
`auto_tenant_creation` off (the backend creates a tenant on a collection's first span write),
`auto_tenant_activation` on (an inactive tenant is activated by the next read or write).

Properties:
- `tagId` (`UUID`) — the tag; always a tag of the tenant's collection
- `chunkId` (`UUID`) — the anchor chunk, where the span starts
- `documentId` (`UUID`) — the anchor chunk's document (filters of the document view)
- `start` (`INT`) — UTF-16 code-unit offset (inclusive) from the start of the anchor chunk's text
- `end` (`INT`) — offset (exclusive); may exceed the anchor chunk for a cross-chunk span
- `type` (`TEXT`, field tokenization, enum `SpanType`) — one of:
  - `pos` — manual or approved annotation
  - `neg` — rejected suggestion kept as a negative example
  - `auto` — AI proposal awaiting review
- `reason` (`TEXT`, optional) — natural-language justification produced by the AI tagger
- `confidence` (`NUMBER`, optional) — model self-reported confidence in `[0, 1]`

Derived properties (#328, #463; `features/annotations/derivation.py` defines them, the span's own
fields above stay authoritative). Absent on spans saved before #328 until the backfill
([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-derived-data-annotation_enrichment-328)):
- `revision` (`INT`) — 1 at creation, +1 on every offset change; absent (= 0) before #328.
  Type, tag and AI metadata changes keep it
- `text` (`TEXT`, searchable) — exactly the canonical text `start`/`end` select, also across chunks
- `leftContext` / `rightContext` (`TEXT`, searchable) — up to 200 code points around the span
  within its document, not ending inside a word
- `documentStartChar` / `documentEndChar` (`INT`, range filters) — half-open UTF-16 offsets from
  the document start (chunks outside the collection count): the anchor's `startChar` plus
  `start` / `end`
- `documentStartWord` / `documentEndWord` (`INT`, range filters) — half-open word range from the
  document start: the words ending at or before the span start, the words starting before its
  end; partially covered words are included
- `leftSortKey` / `rightSortKey` / `textSortKey` (`TEXT`, `field` tokenization, neither searchable
  nor filterable; #666) — hex-encoded ICU sort keys under the Czech collation of the nearest 5
  words of the left context (nearest first), the first 5 of the right context and the first 10
  of the text, joined by a space (`features/annotations/collation.py`); `""` for a side without
  words. Weaviate sorts them by code point, which is Czech dictionary order of the words
- `sortKeyVersion` (`TEXT`, `field`, filterable; #666) — the policy and collator of the keys
  (`1:icu-<ICU version>:<tailoring digest>`); `""` when the text could not be derived. Keys of
  another version are not current: the backfill recomputes them (e.g. after an ICU upgrade)
- `sortKeyRevision` (`INT`; #666) — the `revision` the keys were computed for: a release before
  #666 changes the text on an offset edit without its keys, which are then not current either
- `positionSegment` (`INT`, legacy) — the `order` where the span's gap-free run of chunks
  started (#328). Neither written nor read since #463; it stays declared on collections that
  have it until a separately approved cleanup. On documents with consecutive orders the
  positions of #328 are the absolute ones, so they were not rewritten
- `enrichmentStatus` (`TEXT`, field: `ready` / `failed` / `invalid`), `enrichedRevision` (`INT`),
  `derivationVersion` (`INT`) — the state of the derived text; it is current only when
  `ready`, `enrichedRevision` equals `revision` and `derivationVersion` is the application's
  `DERIVATION_VERSION`
- `vectorStatus` (`TEXT`, field: `pending` / `ready` / `failed`), `vectorRevision` (`INT`),
  `vectorConfig` (`TEXT`, field) — the state of the contextual vector; it is current only when
  `ready`, `vectorRevision` equals `revision`, `vectorConfig` is the configured id and the
  derived text is current (every re-derivation of the text sets it `pending`)

Provenance properties (#460; written by `features/annotations/service.py`, current state only,
no history). Absent on spans saved before #460: they read as `origin` `unknown`, no actor or
time, version 0, and nothing is invented for them:
- `origin` (`TEXT`, field: `manual` / `ai` / `unknown`) — how the span was created; independent
  of `type` and never changed later (approving an AI proposal keeps `ai`)
- `createdBy` (`UUID`), `createdAt` (`DATE`) — the user who created it (for `ai`: who started
  the suggestion run) and when
- `reviewedBy` (`UUID`), `reviewedAt` (`DATE`) — the last approve or reject (a type change to
  `pos` / `neg`)
- `lastEditedBy` (`UUID`), `lastEditedAt` (`DATE`) — the last span write (type, tag, offsets)
- `aiRunId` (`UUID`) — the suggestion run that proposed it; links to the SQL
  `ai_suggestion_run.id` where available (#801). Kept through approval, like `reason`
  and `confidence`; older annotations can have no recorded run.
- `editVersion` (`INT`) — span writes since creation (0 at creation). A write or delete that
  names the version it expects is refused when it differs (HTTP 409, per item `edit_conflict`
  in batches). `revision` keeps counting offset changes only

Attribute properties (#331, [ADR 0011](adr/0011-collection-attributes.md); written by
`features/attributes/service.py`; added on an existing collection by `annotation_attributes
add-schema`). Absent on older annotations: no accepted values, version 0:
- `attributeValues` (`TEXT[]`, whole-element tokenization, filterable, not searchable) — the
  accepted categorical assignments, elements `<attribute id>:<value id>` (canonical lowercase
  UUIDs; `features/annotations/attribute_codec.py`); the authoritative current state, sorted. Only approved
  annotations get values; AI-proposed values are never stored here until a person accepts them
- `attributeVersion` (`INT`) — assignment writes since creation; separate from `editVersion`
  and `revision`, refuses an assignment based on an outdated copy

User ids are stored; the client names them from the collection's owner and members
(`GET /api/user_collections/{id}/people`), anyone else as a former member.

Document metadata (title, year) is not copied onto annotations: reads join it per page of rows.

References:

| Reference | Target | Cardinality | Description |
|---|---|---|---|
| `text_chunk` | Chunks (the collection behind the alias, e.g. `Chunks_test` in production) | 1 | The anchor chunk; only for filters (statistics count spans whose chunk is still in the collection). Weaviate 1.40 does not return references of a multi-tenant object to a collection without tenants. Moving a span to another chunk (#436) replaces it with `reference_replace`; an object update would add the new chunk to the old one. |

Vectors: an unused self-provided `default` named vector (flat index) and the contextual
annotation vector `contextual` (#328, self-provided, flat index per tenant; its name is the
`target_vector` of `ANNOTATION_VECTOR_CONFIG`). On a collection created before #328, the
derived properties and the vector are added by `annotation_enrichment add-schema`
(`config.add_property` / `config.add_vector`, supported on 1.40), and on one created before
#460 the provenance properties by `annotation_provenance add-schema`, and the sort keys of #666
(also on a collection created before it) by `annotation_enrichment add-schema`; the backend writes them
only when they exist (decided at startup), so Weaviate's auto-schema never guesses their types.

The application never creates the collection; the migration does
(`python -m semant_demo.maintenance.annotation_migration backfill --execute`,
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#annotation-migration-annotation_migration-327)).

> **Cascades.** Deleting a Tag removes its spans in its collection's tenant (`delete_many`),
> then the Tag. Deleting a collection removes its chunk/document links, its tags, then its tenant (all its
> spans at once), then the collection; the tenant counts as removed only when a lookup no
> longer finds it. Done by the backend (`adapters/weaviate/writes.py`), not atomic: a failed
> step keeps the completed deletions and is reported, and deleting again continues.

### Collections: `Entity` and `Mention` (#944)

Corpus-wide located mentions linked to identities (#353, ADR 0006): a person's mentions are
`Mention` objects, kept separate from the identity (`Entity`), so repeated or identical names can
be told apart and a link can be corrected without touching the mention. Not multi-tenant, no
vectors (an explicit self-provided vector that nothing writes, so no vectorizer module applies), **no cross-references**: ids are `uuid` properties filtered by value (filters through
references are slow on the corpus, ADR 0013). Defined in `adapters/weaviate/entities.py`. Filled by
the PeopleGator import (#945); the application only reads them (`features/entities/`). Existing
stores get them from `entity_schema`
([DATA_MAINTENANCE](DATA_MAINTENANCE.md#entity-and-mention-collections-entity_schema-944)); a store
without them reads as one without entities, and nothing creates them automatically.

`Entity` — one identity:
- `type` (`TEXT`, field, filterable) — `person` now; `location`, `organization`… later
- `name` (`TEXT`) — preferred name; `aliases` (`TEXT[]`) — name variants for lookup (BM25)
- `wikidataId`, `nkcrId`, `peoplegatorId` (`TEXT`, field, optional) — external identifiers; an
  entity without any is normal. Ids are deterministic from (source, external id), e.g. uuid5 of
  `peoplegator:<id>`, so a re-import keeps them
- `attributes` (`OBJECT`, optional: `birthYear`, `deathYear` `INT`) — from an external record;
  further nested properties need a schema change
- `status` (`TEXT`, field) — `automatic` / `verified` (the identity as a whole)
- `mergedInto` (`UUID`, optional) — after a merge the old id answers with the target (followed
  while the target exists), and mentions still linked to the old id count for the target; a
  chain that loops or is longer than 32 counts as not merged
- `origin`, `runId`, `dataVersion` (`TEXT`, field) — the source / run that created it

`Mention` — one located occurrence:
- `entityId` (`UUID`, optional) — empty for an unresolved mention; one identity per mention
- `entityType` (`TEXT`, field) — the type from detection, also for unresolved mentions
- `documentId`, `chunkId` (`UUID`) — `chunkId` is the anchor chunk, where the mention starts
- `start`, `end` (`INT`) — half-open **UTF-16** offsets in the anchor chunk's text, as
  `Annotation.start` / `end`; `end` may exceed the anchor chunk for a cross-chunk mention (the
  document text joins chunks without separators)
- `docStart`, `docEnd` (`INT`, range filters, optional) — the same offsets from the document
  start (the anchor's `startChar` plus `start` / `end`, #463). A document's mentions are returned
  by `docStart` (then `start`, then id): a writer should set it, since `start` alone does not order
  mentions of different chunks (Weaviate cannot sort by a `uuid` property such as `chunkId`)
- `text` (`TEXT`) — exactly what `start` / `end` select (OCR spelling); never an approximate
  location (#353)
- `leftContext`, `rightContext` (`TEXT`, not indexed) — stored by the writer for KWIC rows
- `documentPublic` (`BOOL`, filterable) — derived visibility, **fail-closed** like
  `Chunks.documentPublic` (#793): a writer sets `true` only after verifying `Documents.public`
  is exactly `true`; `false` or **absent counts as not public**. Every read selects
  `documentPublic == true` inside the query (before sorting, paging and counts), never "not
  false". When a document stops being public, the import's verify step (#945) lowers the flags;
  lowering them from `metadata_sync` is a follow-up
- `yearIssued` (`INT`, range filters, optional) — copy of the document's `yearIssued`, for sorting
  by date and first / last year
- `linkState` (`TEXT`, field) — `automatic` / `manual` / `verified` / `rejected`. A `rejected`
  link stays stored so a re-import does not link it again; it does not count as a mention of
  that entity (only `automatic`, `manual` and `verified` do)
- `confidence` (`NUMBER`, optional) — only when the source provides it; not a probability
- `origin` (`TEXT`, field) — `model` / `person`; `runId` (`TEXT`, field), `createdAt` (`DATE`),
  `reviewedBy` (`UUID`), `reviewedAt` (`DATE`) — provenance (not returned by the API)

Reads (`/api/entities…`, `/api/documents/{id}/mentions`): public documents only. An entity is
listed and readable only while it has a currently linked mention in a public document, so a name
known only from restricted documents is not shown. Until the audit lowers stale flags, what is
shown is also checked against `Documents.public` (for an entity's visibility: its 500 documents
with most mentions, beyond which the flag is trusted); the aggregates (counts, totals, first / last
year, name variants) may then still include such mentions. A document's mentions are paged by
offset, so at most the first 10,000 of one document can be read; a `docStart` range filter can be
added when the reader needs more. Counts and summaries are grouped aggregates
over `Mention`, computed on read (not stored on `Entity`). No copy is kept on `Chunks` or
`Documents`: `Mention` is the single source.

### Legacy collection: `Span`

The single-tenant span store before #327: `start`, `end`, `type`, `reason`, `confidence`
and the references `tag` → Tag and `text_chunk` → Chunks; a span's collection was its
tag's collection. Only `annotation_migration` reads it; nothing writes it. Keep it until the
migration is verified and the rollback window has passed; removing it is a separate,
reviewed data change.

---

## SQLite Schema

The SQL database (`SQL_DB_URL`, SQLite file `tasks.db` by default — the name is historical)
holds the application tables, declared on `adapters/sql/base.Base` and created at startup by
`adapters/sql/tables.create_tables` when missing: `user` (below), `rag_user_feedback` (likes /
dislikes of RAG answers, `adapters/sql/feedback.py`), the LLM quota ledger (below,
`adapters/sql/quota.py`), `ai_suggestion_run` (below), `annotation_tenant_activity` (below), the
collection attributes (`annotation_attribute`, `annotation_attribute_value`,
`annotation_attribute_change`, below) and `saved_selection` (saved live filters of the annotation
workspace, #824, `adapters/sql/saved_selections.py`; [ARCHITECTURE.md](ARCHITECTURE.md#saved-live-filters-824-parent-335)).
The registry is `adapters/sql/tables.py`. The Kramerius metadata mirror (`meta_records`,
`adapters/sql/kramerius_metadata.py`) is a separate, external, read-only PostgreSQL database,
not one of these tables.
Startup never drops or alters existing tables or rows.

Databases created before the refactor may also contain a `tasks` table from the removed
background tagging jobs. Nothing reads or writes it any more; it is left in place (dropping it
would be a separate, reviewed data change).

### `user` — User accounts (FastAPI Users)

```sql
CREATE TABLE user (
    id              VARCHAR(36)  PRIMARY KEY,   -- UUID
    email           VARCHAR      NOT NULL UNIQUE,
    hashed_password VARCHAR      NOT NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    is_superuser    BOOLEAN      NOT NULL DEFAULT FALSE,
    is_verified     BOOLEAN      NOT NULL DEFAULT FALSE,
    username        VARCHAR(100) UNIQUE,        -- optional, indexed; accepted at login
    name            VARCHAR(200),               -- display name
    institution     VARCHAR(300)                -- optional affiliation
);
```

Users authenticate with a JWT Bearer token (via FastAPI Users). Login accepts **email or username**. Token lifetime is 7 days; the secret is set via the `JWT_SECRET` environment variable.

### LLM quota ledger — daily AI allowances (#371)

Behavior: [ARCHITECTURE.md](ARCHITECTURE.md#daily-llm-allowances-featuresquota-adapterssqlquotapy).
Amounts are integer micro-USD (1 USD = 1,000,000), USD-equivalent estimates. A principal is
`guest` (id: SHA-256 hex of the guest cookie) or `account` (id: user UUID). Days are UTC
`YYYY-MM-DD`. No row holds prompts, answers or secrets; rows are kept indefinitely for now.

```sql
-- Admission totals; changed only together with an operation, by conditional UPDATEs.
CREATE TABLE llm_quota_day (
    principal_kind      VARCHAR(16),
    principal_id        VARCHAR(64),
    day                 VARCHAR(10),
    reserved_micro_usd  BIGINT NOT NULL,  -- reservations of operations not settled (yet, or ever)
    charged_micro_usd   BIGINT NOT NULL,  -- charges of settled operations
    PRIMARY KEY (principal_kind, principal_id, day)
);

-- One admitted user-visible AI operation, booked on its UTC start day.
CREATE TABLE llm_quota_operation (
    id                  VARCHAR(36) PRIMARY KEY,
    principal_kind      VARCHAR(16) NOT NULL,
    principal_id        VARCHAR(64) NOT NULL,   -- indexed
    day                 VARCHAR(10) NOT NULL,
    feature             VARCHAR(64) NOT NULL,
    status              VARCHAR(16) NOT NULL,   -- pending | settled
    reserved_micro_usd  BIGINT NOT NULL,
    charged_micro_usd   BIGINT,                 -- set at settlement
    unknown_cost_calls  INTEGER,
    started_at          DATETIME NOT NULL,
    settled_at          DATETIME
);

-- The model calls of a settled operation.
CREATE TABLE llm_quota_call (
    id              INTEGER PRIMARY KEY,
    operation_id    VARCHAR(36) NOT NULL REFERENCES llm_quota_operation (id),  -- indexed
    feature, tier, provider, model, outcome, usage_source, cost_source  VARCHAR NOT NULL,
    -- outcome: success | error | cancelled | unfinished (still running when the operation
    -- ended: tier/provider/model empty, cost unknown)
    cost_micro_usd  BIGINT,                     -- NULL when unknown, never 0 for unknown
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    recorded_at     DATETIME
);
```

### `ai_suggestion_run` — persistent AI suggestion run history (#801)

`adapters/sql/ai_runs.py`. One row is recorded for each AI suggestion run, including
runs that save no suggestions. The metadata is kept when its suggestions are approved,
rejected or deleted; it is separate from the annotations in Weaviate. History reads
are scoped to a document in an accessible collection (`GET /api/ai/suggestion_runs`).

```sql
CREATE TABLE ai_suggestion_run (
    id                VARCHAR(36)  PRIMARY KEY,  -- run UUID; Annotation.aiRunId
    collection_id     VARCHAR(36)  NOT NULL,     -- user collection UUID (indexed)
    document_id       VARCHAR(36)  NOT NULL,     -- document UUID (indexed)
    created_by        VARCHAR(36)  NOT NULL,     -- user who started the run
    mode              VARCHAR(16)  NOT NULL,     -- thorough | optimized | selection
    config_name       VARCHAR(200) NOT NULL,     -- selected Topicer configuration
    tag_ids           JSON         NOT NULL,     -- requested tag IDs
    started_at        VARCHAR(40)  NOT NULL,     -- UTC ISO 8601
    finished_at       VARCHAR(40),               -- NULL while unfinished
    outcome           VARCHAR(16)  NOT NULL,     -- running | complete | partial | failed | cancelled
    saved             INTEGER      NOT NULL DEFAULT 0,  -- saved suggestions
    unit              VARCHAR(16)  NOT NULL DEFAULT 'chunk',  -- chunk | call | selection
    units_total       INTEGER      NOT NULL DEFAULT 0,
    units_completed   INTEGER      NOT NULL DEFAULT 0,
    provider_failures INTEGER      NOT NULL DEFAULT 0,
    save_failures     INTEGER      NOT NULL DEFAULT 0
);
CREATE INDEX ix_ai_suggestion_run_document
    ON ai_suggestion_run (collection_id, document_id, started_at);
```

The backend creates the row before streaming and records the outcome, saved count,
completed units and failures when the run finishes (also on cancellation). `units_total`
and `units_completed` count chunks in thorough mode, Topicer calls in optimized mode,
and the selection in selection mode. A stale `running` row can be displayed as
`interrupted` by the history API; this display status does not rewrite the row.
The Topicer `config_name` identifies the requested configuration, not necessarily the
underlying model when that configuration routes requests dynamically.

The link from Weaviate `Annotation.aiRunId` to the SQL row is logical, not a SQL foreign
key. Suggestions saved before run history, or without a matching run record, retain
unknown/legacy provenance; their model is not inferred from timestamps.
New installations create the complete `ai_suggestion_run` table at startup;
databases from before #801 have no run history to migrate.

### `annotation_tenant_activity` — last use of each annotation tenant (#327)

```sql
CREATE TABLE annotation_tenant_activity (
    tenant        VARCHAR(64) PRIMARY KEY,   -- a user collection UUID (the tenant name)
    last_used_at  DATETIME NOT NULL          -- UTC
);
```

Written by the backend at most once per `ANNOTATION_TENANT_TOUCH_SECONDS` per tenant and
process (and by long operations with a heartbeat), read by the idle deactivation
(`maintenance.annotation_tenants`). Advisory: a failed write is logged and never fails a
request. Rows of removed tenants are dropped by the deactivation command.

### Collection attributes (#331)

Definitions and change records of the user-defined categorical attributes
([ADR 0011](adr/0011-collection-attributes.md)); the accepted assignments themselves are on the
annotations in Weaviate (`Annotation.attributeValues`). `adapters/sql/attributes.py`.

```sql
CREATE TABLE annotation_attribute (
    id            VARCHAR(36)  PRIMARY KEY,   -- UUID, stored in assignments
    collection_id VARCHAR(36)  NOT NULL,      -- indexed; the user collection
    name          VARCHAR(200) NOT NULL,
    name_key      VARCHAR(200) NOT NULL,      -- casefolded, trimmed; UNIQUE (collection_id, name_key)
    description   TEXT         NOT NULL,
    cardinality   VARCHAR(8)   NOT NULL,      -- single | multi (only single -> multi, #498)
    all_tags      BOOLEAN      NOT NULL DEFAULT 0,  -- applies to every tag, tag_ids is [] (#522)
    tag_ids       JSON         NOT NULL,      -- with all_tags 0: the tags it applies to; [] = no tag
    retired       BOOLEAN      NOT NULL,
    revision      INTEGER      NOT NULL,      -- +1 per edit of the attribute or its values
    created_by    VARCHAR(36)  NOT NULL,
    created_at    DATETIME     NOT NULL
);
CREATE TABLE annotation_attribute_value (
    id            VARCHAR(36)  PRIMARY KEY,   -- UUID, stored in assignments
    attribute_id  VARCHAR(36)  NOT NULL REFERENCES annotation_attribute (id),  -- indexed
    label         VARCHAR(200) NOT NULL,
    label_key     VARCHAR(200) NOT NULL,      -- UNIQUE (attribute_id, label_key)
    description   TEXT         NOT NULL,
    examples      JSON         NOT NULL,
    kind          VARCHAR(16)  NOT NULL,      -- value | unknown | not_applicable
    retired       BOOLEAN      NOT NULL,
    position      INTEGER      NOT NULL
);
CREATE TABLE annotation_attribute_change (    -- append-only
    id INTEGER PRIMARY KEY, collection_id VARCHAR(36) NOT NULL, annotation_id VARCHAR(36) NOT NULL,
    attribute_id VARCHAR(36) NOT NULL, attribute_name VARCHAR(200) NOT NULL,          -- name when recorded
    previous JSON NOT NULL, current JSON NOT NULL,  -- [{id, label, kind}] as defined when recorded
    actor_id VARCHAR(36) NOT NULL, at DATETIME NOT NULL, source VARCHAR(16) NOT NULL,   -- manual | ai_assisted
    run_id VARCHAR(36), annotation_edit_version INTEGER, attribute_revision INTEGER NOT NULL
);
```

`create_all` creates `all_tags` in a new database but never alters an existing table; a
database created before #522 gets the column from
`python -m semant_demo.maintenance.attribute_scope_schema`, which deployments run before the new
backend starts. It sets `all_tags` on existing definitions with an empty or null tag list, which
meant All tags before #522, and refuses a tag list the backend could not read (#574,
[deploy/README](../deploy/README.md#sqlite-schema-steps-522)). Startup refuses a table without
the column.

Change records are never rewritten: they keep the attribute name and value labels and kinds of
their time (an id without a definition then has `label` and `kind` null), not descriptions or
examples (versioned definitions: #502). Deleting a collection deletes the collection (Weaviate) first and its definitions and records
afterwards; a failure of that second step is reported and leaves unreachable rows (cleanup: #499).

---

## Data Ingestion

New chunks are added by the append-only import
`python -m semant_demo.maintenance.chunk_ingest` (#313) into the existing collections:

- **What it writes.** It inserts absent chunks: text, `order`, the `document` reference, the source
  fields `start_page_id`, `language`, `from_page`, `to_page`, `end_paragraph`, and the positions
  `startChar`, `startWord`, `wordOpenAtStart` computed from the stored tail. Before a new document's
  first chunk it inserts an empty `Documents` object. Where `Chunks` declares `documentPublic`, new
  chunks get `false` (not public until derived from their document, #793).
- **What it never does.** It never changes the schema or an existing object, and writes no document
  metadata, `yearIssued`, vectors or annotations.
- **Afterwards.** `metadata_sync` fills the documents, `chunk_year --document-ids` the chunk years,
  `chunk_document_public --document-ids` the chunk visibility (after `metadata_sync`),
  `chunk_titles --documents-from` (after `metadata_sync`) the chunk titles and `data_tools/embedder` the
  `Qwen3_Embedding_0_6B` vectors.

The input format, the plan per document and the procedure are in
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#chunk-import-chunk_ingest-313). The former
`weaviate_utils/db_insert_jsonl.py`, which created the schema, could drop collections and
took precomputed vectors, was removed.
