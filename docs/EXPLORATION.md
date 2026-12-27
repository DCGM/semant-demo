# Explore — search, results and counts

Explore is how researchers find material in the corpus: a text query and filters, results as
**Documents** or **Passages**, and charts of what was found. This document is its contract:
what the views mean, how retrieval and counting behave, and why. How the configured filters
are defined and how each filter matches stored values is in
[SEARCH_FILTERS.md](SEARCH_FILTERS.md). Request and response fields are in the OpenAPI schema
(`/docs` on a running backend). Code and tests: the
[feature map](ARCHITECTURE.md#feature-map) rows *Search and Explore* and *Corpus and result
counts*.

**Status.** Implemented on the `/search` page; there is no `/explore` route, Explore grows from
`/search` rather than as a second, incomplete destination (maintainer decision on #527).
Planning parent: [#346](https://github.com/DCGM/semant-demo/issues/346). Not yet implemented:
filter-only Passages browsing, ranking fusion and marking semantic evidence (#926). The
`/corpus` page and `POST /api/search` stay for their current users (see
[Compatibility](#ownership-and-compatibility)).

## Scope and terminology

Explore is not a backend service of its own. Without a collection scope it covers only public
documents (`Documents.public` true), for anonymous and signed-in users alike, in results,
counts and charts. A selected collection scope also covers that collection's restricted and
unknown documents, labelled **Restricted** or **Access unknown** on their results, and links
from them keep the collection (#279,
[ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18)).
Other collections a user can read are never added to an unscoped search.

What "in the collection" means differs by results mode, on purpose:

- **Passages** searches the passages *included* in the collection (`Chunks.userCollection`).
- **Documents** searches the documents *linked* to the collection (`Documents.collection`),
  also linked documents with no included passage. Ranking them by a text query may use any
  passage of those documents, not only the included ones, and their chunk filters use the
  whole-document chunk-value summaries, not values of the included passages.
- Collection counts follow the same split: document counts are of the linked documents,
  passage counts (#807) of the included passages.

| Concept | UI term | Code/route convention |
| --- | --- | --- |
| Workspace | **Explore** | `/search`; frontend `features/explore/` (shared state) and `features/search/` (the page) |
| Main views | **Results**, **Visualizations** | `ExploreView = 'results' \| 'visualizations'` |
| Results modes | **Documents**, **Passages** | `ResultsMode = 'documents' \| 'passages'` |
| Shared submitted query and filters | **Search criteria** | Backend `SearchCriteria`; frontend `searchCriteria` |
| Optional free-text input | **Text query** | `SearchCriteria.text_query` (TypeScript `textQuery`) |
| Bibliographic restrictions | **Document filters** | `DocumentFilters` |
| Restrictions on stored chunks | **Passage filters** in UI | `ChunkFilters` (chunk language, configured classifications, identities mentioned) |
| Statistics page | **Corpus overview** | `/corpus`, `CorpusOverviewPage.vue` |
| Source reading | **Document reader** | the application-wide reader ([#351](https://github.com/DCGM/semant-demo/issues/351)) |

**Passage** names a user-facing search result, not a stored entity: the record is a `Chunk`,
returned as `SearchResultChunk`. Keep **Chunk** in the database, backend schemas and APIs; use
**Passage** in UI labels and UX documentation. A text query is not the document-title filter.

## Views and interaction

- **Draft and applied criteria.** Typing edits draft criteria; Enter or Search applies them to
  both views. Results never show under criteria they were not found by: while a search runs,
  older results are not relabelled as new ones.
- **URL and history.** The applied criteria, the view, the results mode and the search vector
  are in the URL (`features/explore/criteria.ts`), so reload, Back/Forward and shared links
  restore a search. Applying pushes a history entry. Values a link holds that are malformed or
  no longer offered are left out with a notice. The collection scope, the ranking and
  retrieved text are never put in the URL; the text query is, and may itself be sensitive
  when a link is shared. A later search from a link is a new search, not a frozen result set.
- **People** (#996). `entities` holds identity ids; names are read by id (`usePeople`). A person
  without an identity stays applied as "Unknown person" and finds nothing: dropping the filter
  would show unfiltered results as filtered. Every place that rebuilds the criteria field by
  field must keep it (`exploreResults.spec.ts` lists them).
  Passage and document search answers carry the identities of each result with their names, all
  named by one read per page (`service._name_entities`), so the chips of the cards need no
  request; a chip reads its identity when opened. A document's card tells the filtered people it
  mentions anywhere from those of its best passage, which need not mention them.
- **Collection scope.** The scope is a page setting, not part of the URL. The collection page
  hands it over in memory (`exploreHandoff`, #795: user and collection for one navigation,
  never in the URL, history state or local storage). It is used only once the user's
  collections, loaded again, confirm the collection can be read; otherwise it is left out with
  a notice. Until then the views show a loading state, never earlier results under the
  handed-over criteria.
- **Switching** between Results and Visualizations or between results modes keeps the applied
  criteria. It searches or counts again only when the shown answers belong to other criteria;
  an explicit Search, Retry or a changed collection scope always does. Without a text query
  the default mode is Documents.
- **Chips.** Applied filters are removable chips; removing one searches again at once, and
  Clear all removes all of them.
- **Charts filter, they do not inspect.** Clicking a year bin, a library or a document-language
  bar (or the Filter of its row in the chart's collapsed data table) applies it as the filter
  of its own dimension, replacing that dimension's values and keeping the text query, other
  filters, mode, vector and collection. It is a new search whose ranking and counts may differ
  from the charted population; there is no separate inspection of the former result (#627).
  The language bar applies the document's bibliographic language, also on charts that count
  passages. Unknown and Other are not filters. Zooming or dragging the timeline changes the
  view only.
- **Late answers.** Each search, page read and count belongs to the criteria and scope it was
  sent for; an answer for an earlier state is dropped (`usePassageSearch`, `useExploreCharts`,
  `useCorpusOverview`). On `/corpus` every filter change is built on the filters last
  requested, and once answered on the server's normalized ones, so a change made while
  counting never undoes the previous one (#548).
- **Opening a result** uses the application-wide document reader, focused on the passage, with
  a back link to the same search (the kept-alive page and its last URL). Explore does not
  implement another reader.
- **Recent searches** (`shared/searchHistory/`, #558) are kept in this browser, one list per
  signed-in user and one for signed-out use, never merged and kept after sign-out. An entry
  holds what decides the results (query, type, vector, collection, filters, people), not generated
  text. It is run only once filters, vectors and the user's collections are loaded; criteria
  no longer available are left out and named. The list records its own format and its
  criteria's version: older criteria are converted or dropped, and a list written by a newer
  version is neither read nor overwritten. A failed search is not saved, and clearing the
  history is refused while a search runs (that search would be saved into it).

## Shared criteria and matching

One backend `SearchCriteria` (`features/documents/criteria.py`) has an optional text query,
`DocumentFilters` and `ChunkFilters`. Search, document browsing, Analytics and the MCP tools
share its definitions, normalization, validation and predicates. Document browsing, Documents
eligibility and document counts select the same documents for the same criteria; Passages
intentionally differ (same-chunk filters, included passages of a collection, below). Retrieval settings (method, limit, vector) belong to each
endpoint's request, and collections, tags and annotations are not criteria.

- Different filters combine with **AND**, values of one filter with **OR**.
- Invalid or unavailable filters are rejected explicitly, never answered as zero matches: an
  unknown value is 400, a property the store lacks or holds with another type is 422
  (`UnavailableFilter`).
- **Document filters** refer to document metadata (year, source library, title, document
  language). **Passage language** is `Chunks.language`, not `Documents.language`; the two
  are never merged, in filters or statistics.
- **Chunk filters** match the chunk language, the configured classifications and the
  **identities** mentioned (#996, below); no year, and missing values cannot be selected. How they
  apply depends on the unit
  (decided on [#526](https://github.com/DCGM/semant-demo/issues/526#issuecomment-6549472480)):
  - **Passages: same chunk.** The passage itself satisfies every chunk filter, and its
    document every document filter.
  - **Documents: per dimension.** For each selected chunk filter, at least one of the
    document's chunks has one of the values; different filters may be satisfied by different
    chunks. Document results and document-level counts use this rule.
  - The rules differ only with two or more chunk filters: for "Czech AND narration", a document
    with a Czech chunk and a separate narration chunk qualifies, but neither passage does.
- Document-level chunk filtering uses the documents' **chunk-value summaries**
  (`Documents.chunk_<dimension>`, #529), a snapshot recomputed only by the `chunk_summaries`
  maintenance command
  ([DATA_MAINTENANCE](DATA_MAINTENANCE.md#document-chunk-value-summaries-chunk_summary_schema-chunk_summaries-529)).
  They may be stale between runs, which is accepted without a warning; a document never
  recomputed matches no chunk filter; a store without them rejects chunk filters on document
  endpoints (422).
- **Identities** (`ChunkFilters.entities`, ids of the corpus' identities, `GET /api/entities`)
  follow the same two rules. A passage must itself mention one of them (`Chunks.entityIds`); a
  document qualifies when one is mentioned **anywhere in it** (`Documents.entityIds`), so the
  passage that matches a text query may be a different one. Identities are told apart by id, never
  by searching a name in the text. An unknown id matches nothing. The lists are kept with the
  imported mentions ([DATABASE](DATABASE.md)), not with the chunk-value summaries; a store
  without them rejects the filter (422), and `GET /api/search/filters` says so (`entities`).
- Restrictions apply **inside the retrieval or counting query**, never by discarding hits from
  an already limited top k and calling the rest complete.
- The exact matching of each filter (tokenization, years, titles, the accepted
  classification limitation of #533) is in
  [SEARCH_FILTERS.md](SEARCH_FILTERS.md#5-matching-the-shared-criteria).

## Results and retrieval

| Endpoint | Used for |
|---|---|
| `POST /api/search/passages`, `…/passages/read` | Passages: rank once, then read further pages of the ranking |
| `POST /api/search/documents`, `…/documents/read` | Documents: browse the filtered documents, or rank them by a text query and read further pages |
| `GET /api/search/vectors`, `GET /api/search/filters` | the configured search vectors and filters |
| `POST /api/search` | the older search API with optional AI titles and summaries, kept for existing clients |

### Rank once, then read by id

A search with a text query ranks once, within a configured limit, and returns the ranked ids
with the first page read in full; later pages (Load more) send ids of that ranking back and
nothing is ranked or embedded again. The browser keeps the ranking in its search state only,
and it is the population that charts of the same search count.

- **Why.** A page is never a query of its own: on Weaviate 1.40.1 hybrid `offset` returns
  nothing past about the first 200 results, and the hybrid ranking itself depends on `limit`
  (the top 21 at limit 21 and at limit 2000 differ), so offset or growing-limit pages would
  skip or repeat results (measured read-only on production, 8.3M chunks, 2026-11-06).
- **Read pages are checked again.** The ids come from the client, so access and the criteria
  sent with them are checked again and the ids are read under the same restrictions as the
  search (collection, document and same-chunk filters, plus the ids). An id that does not pass
  (deleted, changed, outside the scope) is left out, never replaced. This proves the passage
  matches the criteria, not that it was in the ranking or matches the text query.
- **Bounded results.** The limits are `SEARCH_PASSAGES_LIMIT` for passages and
  `SEARCH_DOCUMENTS_METADATA_LIMIT`/`SEARCH_DOCUMENTS_CHUNK_LIMIT` for documents. Each is at
  most 9999: a search ranks one more than its limit to tell whether the limit cut it, within
  Weaviate's `QUERY_MAXIMUM_RESULTS` (10 000). Every answer says whether the ranking is
  `bounded` and, when it is not, gives the exact `total_count`. Vector and hybrid search match
  every passage the filters admit, so they are bounded unless the filters leave fewer than the
  limit.
- **Search vectors** (#217) are the named vectors of `SEARCH_VECTORS_CONFIG`, validated at
  startup and never discovered from Weaviate (fields and the population prerequisite: the
  comments in `configs/search_vectors_qwen.yaml`). A request without a selection uses the
  default; an unknown id is 400 before any embedding or query, also for text search. A vector
  marked `private_text` may embed uploaded private text; uploads need every configured vector
  marked ([TEXT_UPLOAD](TEXT_UPLOAD.md)).
- **Hybrid weighting** (#892): hybrid Passages, the chunk ranking of Documents and the MCP
  search tools weight the vector by `SEARCH_HYBRID_ALPHA` (0.75 unless configured; 1 vector
  only, 0 BM25 only) when a request gives no `hybrid_search_alpha` (MCP `alpha`); an explicit
  value, 0 and 1 included, is used as given. 0.75 is from the search relevance benchmark
  preview (#883: better across languages than 0.5, no worse within one), pending its frozen
  dataset (#730). Legacy `POST /api/search` (0.5), RAG configurations, the chats' retrieval
  and annotation search keep their own weights.
- **No tag filter** ([ADR 0013](adr/0013-no-chunk-tag-references.md)): an active tag filter
  from an older client is refused with 422 rather than answered unfiltered.

### Passages

With a text query, Passages use chunk-level keyword, vector or hybrid retrieval (HyDE
optional), presented as Passages. The first page is 20, then Load more reads 100 ids of the
ranking at a time. Filter-only Passages ask for a text query (browsing them is deferred).

### Documents

- **Without a text query** Documents lists every document the filters admit, with the exact
  number (`total_count`, an aggregate, never an estimate) through the same document browsing
  as `GET /api/documents/browse` and Analytics, so the counts agree. The order is stable for
  paging: publication year, oldest first, then id, undated documents last. Weaviate sorts
  missing values first ascending and cannot filter by a missing value without
  `indexNullState`, which the stores do not enable (1.40), so a page is read in at most two
  parts, the dated and the undated documents. Weaviate reads nothing past `offset + limit` =
  10 000, so only that many can be paged through; beyond it the answer is `bounded` and the
  page asks to narrow the filters. The page loads 20 documents, then 100 per Load more, by
  offset; a document already shown is not added again when the corpus changes between pages.
- **With a text query** the filters decide **eligibility** and the text query only the
  **ranking**:
  1. eligible documents whose bibliographic metadata holds every word of the query first, by
     BM25 relevance (title weighted double, subtitle, authors, publisher; Weaviate applies the
     `and` operator per property, so all words must be in one field);
  2. then the other eligible documents in the order of their best chunk in the chunk ranking
     (BM25, vector or hybrid, as Passages), without score fusion.

  Eligibility restricts both queries inside the query, before the limit. The best chunk need
  not satisfy the chunk filters itself (a document admitted by a Czech chunk can rank by a
  German one, #527). Each result names its match (metadata or text) and shows its best passage.
  On later pages the evidence chunk is read among the eligible documents' chunks and kept only
  when it belongs to its own document; a chunk gone or mismatched leaves the result without
  evidence rather than substituting another chunk or dropping the document.
  `total_count` is exact only when neither limit cut the ranking; otherwise the answer is
  bounded and `eligible_count` is an upper bound.
- **Why not `group_by`.** Weaviate's `group_by` on the `document` reference returned no groups
  for BM25 and hybrid search and grouped only the first `limit` chunks of a vector search on
  1.40.1, so documents are deduplicated from the chunk ranking instead
  (`tests/integration/test_document_search_benchmark.py`).
- **Known cost.** A chunk-summary filter through the `document` reference makes the chunk
  ranking slow: `chunk_language=ces`, which nearly every document has, took 1.4–1.9 s for
  hybrid at depth 2001, against about 250 ms unfiltered (production, 2026-11-08).

### Query words in results

The text query is composed to NFC when the request is read, and every retrieval's text again:
the corpus is stored composed, and a decomposed query (pasted text) would otherwise find nothing
by BM25 (#925, checked on 1.40.1).

Explore marks the query's words in Passages and in a document's best passage
(`features/search/queryMatches.ts`) in bold, without a background colour. The browser
computes the marks with BM25's rule on `Chunks.text`, so a mark means "a query word BM25
matched, excluding common Czech function words":

- whole words of the `word` tokenization;
- lowercased letter by letter as Weaviate's tokenizer does (Go's simple case mapping: a final
  `Σ` is `σ`, `İ` is `i`, unlike `toLowerCase()` of a whole word);
- without the collection's `en` stopwords (`BM25_STOPWORDS`);
- no diacritics folding or morphology;
- not marked: common Czech function words (`CZECH_FUNCTION_WORDS`, #1029), whole query words
  in any case. `Chunks` has only the `en` stopwords, so BM25 searches and matches "co", "se",
  "po"; marking them would flood a natural-language query's results with noise. The list is
  based on Apache Lucene's Czech stop list (Apache License 2.0), without its content words
  ("strana", "první", "nový", ...) and completed by word class (all forms of the pronouns, of
  "být", the prepositions, conjunctions, particles and a few abbreviations such as "r." for
  "roku"), as Lucene's misses frequent forms ("že", "jsi", "této") and older ones ("jest",
  "jenž"). Only marks change; retrieval and ranking do not, so marks stay a subset of BM25's
  matches.

The browser shows display text, in which a hyphenated line break is joined ("Mas-\naryk"
shows "Masaryk") while the store holds two words. Each hit therefore reports the joins
(`text_joins`, UTF-16 offsets) and the browser splits words there. The terms come from the
query that found the shown results, not the draft (`searchTerms`, the one place to change when
lexical search expands its terms, #880). A passage with none of the words (found by meaning, or
by its title or classifications) says so; a passage BM25 matched only through function words,
and every result of a query of function words alone, shows neither marks nor that note
(`searchTerms` keeps the searched and the marked terms apart). Almost every Czech passage holds
some function word ("v", "se", "na"), so for a natural-language query most passages found by
meaning show neither marks nor the note: the note says only that no searched word occurs.
`tests/integration/test_search_highlighting.py` checks that the store agrees with the rule.

## Visualizations and counts

### Which population a chart describes

- **No text query:** the full population the filters admit, with the unit named (documents).
  The Documents results' `total_count` is that population, never counted from their pages.
  Filter-only Passages state why they are not charted.
- **With a text query:** exactly the ranking the Results hold, in either mode
  (`POST /api/analytics/results/distributions`, #619, #620). Nothing is ranked again, embedded
  or scanned, and no other search stands in for the Results. Each chart names its unit
  (documents, or passages with their distinct documents), the ranking and whether the
  retrieval limit cut it. A chart of 100 passages from 40 documents is not a corpus-wide
  distribution.
- **Collection scope without a text query:** the documents linked to the collection (#768),
  the same population as its document list, its statistics and its Overview charts. The
  collection is part of the count's key, so another collection or signing out counts again.
  Adding results to that collection from the selection toolbar marks its counts stale; changes
  made in another tab or by a collaborator appear after an explicit Search or Retry.
- A chart may show another unit **within** the same population (distinct documents of
  passages) but never silently widen it. Missing, unknown and unavailable values stay
  distinguishable.
- Document distributions over a chunk dimension are **multi-valued**: a document with Czech and
  German chunks counts under both, so the groups overlap.

### Counting rules

All corpus and collection counts (`features/analytics/`) are native Weaviate aggregates over
`Documents` (or `Chunks` for included passages), never objects or vectors.

- **One filter for every count.** The total, the grouped aggregates and the per-library counts
  of one answer share one filter, so they describe the same documents. For each single-valued
  dimension (year, library, document language), listed counts + `other_count` +
  `unknown_count` = the total; multi-valued counts (chunk values, passage classifications)
  overlap and need not add up. Counts that do not add up (the
  data changed between the aggregates, or more than 10 000 groups) are answered with an error,
  never as numbers that do not fit together; the heatmap and the collection passage counts,
  which combine several readings, count once more before failing.
- **Missing is derived.** The stores do not index null state, so missing values are
  `total − known`. Empty or blank values are unknown. Years that are not whole numbers from 1 to
  the current year are unknown or invalid. Up to 50 libraries or languages are listed, the
  rest is `other_count`. Stored values are returned unchanged, and the page adds names.
- **Unavailable is not zero.** A property the collection lacks (e.g. `library` before
  `metadata_sync`) or holds as another type is `available: false` with null counts. The rest of
  the answer is still returned.
- **Public population.** Without a collection, only public documents are counted, one scope for
  every reader, so the overview cache needs no per-user key. Documents without chunks are not
  checked per request: their absence is a maintenance invariant (#281, #313).
- **Collections are checked every time.** With a collection, read access is checked on every
  request (401 without a user, 404 for one the caller cannot read; never a fallback to the
  corpus) and the counts are always computed live. Responses name their `scope`, from which
  clients label them; a client shows only answers of the scope it asked for.
- **Ranked results** (#619): the ids are untrusted and are read again under the mode's
  eligibility, as later pages are. Ids that do not pass are not counted but reported
  (`missing_count`). The values are read in batches rather than aggregated, three document
  properties only.

### Endpoints and their costs

- **Corpus overview and distributions** (`GET /api/analytics/corpus/overview`,
  `POST /api/analytics/corpus/distributions`, public): documents per year, library and
  language, for optional document and chunk filters. The unfiltered counts are cached per
  backend process for `CORPUS_OVERVIEW_MAX_AGE` seconds (default 600). Concurrent requests wait
  for one computation, and a failure is not cached. Filtered and collection counts are always
  live. The cache exists because the unfiltered overview took about 1.9 s for 300 000
  synthetic documents, and 20 concurrent computations 26 s (Weaviate 1.34.4, local). A filtered
  request costs more the more documents it matches.
- **Library × year heatmap** (`POST /api/analytics/corpus/library-years`, public, #361): one row
  per library (at most 20, most documents first) and a remaining row. Weaviate groups by one
  property only, so years are counted per library with a filter on it, and the remaining row
  is the difference to the distributions. Those distributions are computed with it, never
  taken from the cache, because older totals and live per-library counts would not add up. It
  costs about twice the distributions, so the page asks for it only when the heatmap is opened.
  Library values that differ only in surrounding whitespace match the same documents (`field`
  tokenization) and form one row.
  At most 4 libraries are counted at once over all requests (`PER_VALUE_CONCURRENCY`), as the
  endpoint is public.
- **Included passages of a collection** (`POST /api/analytics/collection/passages`, #807;
  readers of the collection): the passages included in the collection, not every chunk of its
  documents. Without a dimension it returns their total and detected language; with one of the
  configured classifications, only that one, so changing the chart never recounts the
  language. Every configured value is listed in vocabulary order, then stored values outside it
  (`configured: false`); a value differing only in case or whitespace is listed as stored, not
  merged, since merging would count a passage twice. A passage counts once per value it holds.
  `without_value_count` is the total minus the passages matching any *configured* value, not
  necessarily the passages without any stored value. Because the classifications are
  `word`-tokenized (#533), it is exact only while every stored value is configured; a stored
  value outside the vocabulary sets `without_value_approximate`.
- **Ranked results** (`POST /api/analytics/results/distributions`, public, a collection needs
  read access): per year, library and language of the ranking's documents; `members` returns
  each result's values in ranking order. A request without a text query or naming an id twice
  is 422, and more ids than the mode's limit is 400.

## Ownership and compatibility

- **Frontend:** `features/explore/` owns criteria, URL and history, the collection hand-off,
  passage retrieval and the Visualizations view; `features/search/` the page, result cards and
  the filter editors; `features/analytics/` the corpus overview and the chart components shared
  with Explore and the collection Overview tab.
- **Backend:** `features/search/` has the two retrieval endpoints and the scoped retrievers the
  chats use ([CHAT](CHAT.md#scopes)); `features/analytics/` the counts; the shared criteria and
  document browsing live in `features/documents/`. There is no backend Explore feature, and no
  generic query endpoint.
- **Compatibility:** `/corpus`, `GET /api/analytics/corpus/overview` and `POST /api/search` stay.
  `POST /api/search` is kept as an API for existing clients, with the configured filters
  ([SEARCH_FILTERS](SEARCH_FILTERS.md#4-applying-filters-in-search)) and optional AI titles and
  summaries ([Summarisation](AI_SERVICES.md#search-titles-and-summaries)). Its
  retrieval implementation (`search.service.retrieve`) is shared in process: RAG's
  public-corpus retriever calls it through `features/search/scoped.py`, never the HTTP route. Whether
  `/corpus` remains a statistics page is to be decided later.
- **Outside this contract:** user collections, tags, annotations and their analytics
  ([#311](https://github.com/DCGM/semant-demo/issues/311)), RAG workflows, the document reader,
  and speculative graph or map features.
