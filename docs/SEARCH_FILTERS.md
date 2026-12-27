# Search Filters Configuration

This document explains how search filters are configured, validated, and applied in the backend of the Semant Demo application.

## Overview
Search filters allow users to restrict text chunk searches based on document metadata properties (e.g., year of issue, language, communicative mode, etc.). 
The filters are driven by a centralized YAML configuration file that defines which filters are available, their types, their human-readable descriptions, and their valid choices.

## 1. The Configuration File
The search filters configuration is stored in:
`semant_demo_backend/semant_demo/configs/search_filters.yaml`

This file is automatically loaded at runtime. It represents a `SearchFiltersResponse` object. Each filter in the YAML contains:
- `id`: A unique internal ID (e.g., `year_range`, `language`, `complexity`).
- `name`: A human-readable display name.
- `type`: Either `interval` (for ranges, like years) or `nominal` (for categorical enums).
- `description`: Instructions/details for the frontend/user.
- `target_property`: The backend Weaviate property name.
- `values`: (For nominal types) A list of valid options, mapped between a `user_form` and `backend_form`.
- `min_value` / `max_value`: (For interval types) The absolute boundaries allowed for the filter.

## 2. Default Configuration Generation
To avoid hardcoding dynamic data like the absolute maximum and minimum document years or available languages, the configuration can be generated programmatically using `create_default_configurations.py`.

Under the hood, the script connects to Weaviate and calls `generate_default_filters_async(chunks)` (in `features/search/filters.py`), which reads the `min` and `max` document `yearIssued` and the top occurring `language` codes through `ChunkSearchRepository.document_filter_stats()` (`adapters/weaviate/search.py`). If the database cannot be read, the static defaults are used.
The script then writes these dynamically discovered values, along with static classification tasks (like `communicative_mode`, `complexity`), into the `search_filters.yaml` file.

*If the YAML file is missing at runtime, `load_search_filters_config()` writes and returns the static defaults (`generate_default_filters()`); it does not query the database.*

## 3. Exposing Filters via the API
The frontend can request the currently available filters via the GET `/api/search/filters` endpoint (defined in `features/search/routes.py`). This endpoint simply reads the active configuration and returns the `SearchFiltersResponse` schema. This allows the UI to dynamically render dropdowns, sliders, and checkboxes without hardcoding filter logic on the client. Its `entities` field is not configuration: it says whether this corpus database can filter by identity (both `Documents.entityIds` and `Chunks.entityIds` are declared, read once per process).

## 4. Applying Filters in Search
When a user submits a search request to the POST `/api/search` endpoint, they include their desired filters. The pipeline works as follows:

1. **Validation (`parse_and_validate_search_filters`)**:
   Located in `features/search/filters.py` and called by the search service (`features/search/service.py`), this function validates the user's input against the loaded YAML configuration.
   - It checks that the requested filter `id` exists.
   - For `interval` types, it validates that the provided min/max bounds are logical.
   - For `nominal` types, it verifies that the requested value matches one of the allowed `backend_form` or `user_form` choices defined in the configuration.
   - Raises `InvalidSearchFilterError` (an `InvalidRequestError`, answered with 400 Bad Request) if invalid data is passed, before any embedding or database call.

   Valid filters become neutral `FieldCondition`s (`features/search/schemas.py`): a field name, an operation and a value. When the request has no `filters`, the legacy `min_year`, `max_year` and `language` fields are turned into conditions instead (RAG uses these). The legacy `min_date`/`max_date` fields are accepted but not applied.

2. **Weaviate Query Construction (`adapters/weaviate/search.py`)**:
   The search adapter translates the conditions into Weaviate `Filter` objects. Fields of the `Document` collection (`DOCUMENT_FIELDS`, e.g. `genre`, `dateIssued`) are filtered through the reference (`Filter.by_ref(link_on="document")`), chunk fields directly. It combines them (AND) with the collection scope. There is no tag filter ([ADR 0013](adr/0013-no-chunk-tag-references.md)).

   **Years are filtered on the chunk** (#153): `yearIssued` conditions, from the `year_range` filter and the legacy `min_year`/`max_year` fields (RAG), use the chunk's own `Chunks.yearIssued`, a copy of its document's `yearIssued`. Combining a lower and an upper bound through the `document` reference gave wrong, often empty, results in Weaviate 1.34. Both bounds are inclusive; chunks without a year (their document has none) never match a year condition. The copy is written and checked by `python -m semant_demo.maintenance.chunk_year` ([DATA_MAINTENANCE.md](DATA_MAINTENANCE.md#document-year-on-chunks-chunk_year-153)); a store whose `Chunks` lacks `yearIssued` answers year-filtered searches with an error, so run it before deploying this code against a store, and again after ingesting chunks or changing document years.

3. **Database Execution (`ChunkSearchRepository.search`)**:
   The adapter runs the `.bm25()`, `.near_vector()` or `.hybrid()` query with the combined filter, so restrictions apply during retrieval, not to the top-k hits afterwards. The query vector for vector/hybrid search is computed beforehand by the service through the injected embedding client.

## 5. Matching the shared criteria

Search, document browsing, Analytics and the MCP tools also accept the shared search criteria,
`DocumentFilters` and `ChunkFilters` (`features/documents/criteria.py`; what they mean for each
results mode: [EXPLORATION](EXPLORATION.md#shared-criteria-and-matching)). A search request
sends either these (`document_filters`, `chunk_filters`) or the configured `filters` above;
both kinds at once are refused (400). The criteria become neutral predicates that
`adapters/weaviate/criteria.py` renders for the queried collection, checked against its
declared schema: a property the store lacks or holds as another type is `UnavailableFilter`
(422), never zero matches. Malformed values (a reversed year range, too many values) are rejected with 422 before the
store is queried.

- **Chunk filter values** come from this configuration (`chunk_vocabulary`): the values of the
  nominal filter on `language` are the chunk languages, and the nominal filters on a
  `TASK_CLASSES` property are the classifications, named by `target_property`. Values are
  `backend_form` in any case and get the configured spelling; an unknown classification or
  value is 400.
- **Chunk values on passages.** The stored classifications are `text[]` with `word`
  tokenization, where `easy` also matches `very_easy`. A value is therefore matched while
  excluding the configured values that contain all its words (the older nominal `filters` do
  not exclude them). This is not fully exact: a chunk holding both `easy` and `very_easy` is
  not found by `easy`. Accepted for now; the correction, `field`-tokenized chunk properties,
  needs a chunk-schema migration ([#533](https://github.com/DCGM/semant-demo/issues/533)).
- **Chunk values on documents** match the documents' chunk-value summaries
  (`Documents.chunk_<dimension>`, `field`-tokenized, whole values, exact), per dimension.
  Browse takes them as `chunk_languages` and repeated
  `chunk_classifications=<classification>:<value>` (e.g. `complexity:easy`).
- **Identities** (`ChunkFilters.entities`, at most 50 ids; Browse: repeated `entities=<id>`) are
  matched as whole values on `Chunks.entityIds` or `Documents.entityIds` (`field`-tokenized). They
  have no configured values: a malformed id is 422, an unknown one matches nothing.
- **Years** (`year_min`/`year_max`): whole years, inclusive,
  `1 ≤ min ≤ max ≤` the current year. A document without a year never matches. Passages are
  filtered on the chunk's copy `Chunks.yearIssued` (see section 4), documents on
  `Documents.yearIssued`. The bound is sent as an integer for an `int` property and as a float
  for an older store's `number`, where a fractional year matches the range but is counted as
  unknown.
- **Title** (`title_contains`): up to 10 alternatives, any of which may match. Each is split
  into words at anything but letters and digits, as `word` tokenization does. One-letter words
  are ignored, at most 5 words and 100 characters are allowed, and `*` and `?` are rejected.
  Every word of an alternative must occur inside some title word (`like("*word*")`), in any
  order, ignoring case but not diacritics (`skola` does not match "Škola"). This relies on
  `word` tokenization of `Documents.title`.
- **Library and document language** (at most 50 values each) are compared with `equal`, which
  follows the property's tokenization: `library` (`field`) matches exactly apart from
  surrounding whitespace; `language` (`word`) matches by word, ignoring case, so `ces` also
  matches `CES`. Counts still list both stored spellings. An exact language filter needs
  `field` tokenization (#128).

## 6. Classifications on Search Hits
Each search hit (`SearchResultChunk`) has an optional `metadata` field with the chunk's stored classifications: property name -> list of values, e.g. `{"communicative_mode": ["narration"], "style": ["formal", "literary"]}`.

- Only the classification properties named by `TASK_CLASSES` (`features/search/filters.py`) are included, in that order; other chunk or document properties are never copied. `ChunkSearchRepository.search` builds it with `classifications()` (`adapters/weaviate/search.py`).
- Properties without values are left out, so an unclassified chunk has `{}`. A single string (older data) becomes a one-element list; empty and repeated values are dropped.
- Retrieval, ranking and filters are unchanged; clients that ignore the field keep working.

The Search page shows them on each result card (`features/search/SearchResultCard.vue`, badges in `ResultClassifications.vue`) as one line of value badges, using the `user_form` of the filter whose `target_property` matches (humanized fallback). The badge color encodes the category: each search filter position has its own color (`CATEGORY_COLORS` in `features/search/classifications.ts`); the category name is in the badge tooltip and in screen-reader text. Badges that do not fit on the first line are hidden behind *+N more* / *Show less*, which expands one result only.
