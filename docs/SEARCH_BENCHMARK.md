# Search relevance benchmark (#712)

A reproducible benchmark of semANT passage retrieval: a frozen dataset of real corpus chunks,
information needs phrased in Czech, English and German, and graded relevance judgements
(qrels), searched in a Weaviate owned by the benchmark with configurable embedding models and
search settings, and reported offline.

| Stage | Issue | Command | Reads | Writes |
|---|---|---|---|---|
| Generator | [#726](https://github.com/DCGM/semant-demo/issues/726) | `python -m semant_demo.benchmarks.search_relevance.generate` | a semANT store (read only), models | a **dataset** directory |
| Dataset v1 | [#730](https://github.com/DCGM/semant-demo/issues/730) | the generator, run once and frozen | production (read only) | dataset `v1`, outside Git |
| Runner | [#727](https://github.com/DCGM/semant-demo/issues/727) | `python -m semant_demo.benchmarks.search_relevance.runner` | a dataset, embedding endpoints | a **run** directory |
| Reports | [#728](https://github.com/DCGM/semant-demo/issues/728) | `python -m semant_demo.benchmarks.search_relevance.report` | datasets and runs | Markdown, plots, JSON/CSV |

The stages are separate commands that exchange only the files below
(`semant_demo/benchmarks/search_relevance/contracts.py`). None imports another stage, and none
builds on a maintenance tool (`chunk_ingest`, `data_tools/embedder`, `db_benchmark`). They share
only libraries: `LlmGateway`, the passage search (`features/search/service.py`), the embedding
clients, `connect_weaviate`, `CollectionNames` and `Config`, and the benchmark's own
`contracts`, `store_api`, `llm` and `languages` modules. The benchmark changes none of the
application's code: what the application does not offer (hybrid fusion, BM25 boosts, scores,
batched document embeddings) lives in the benchmark package (`search.py`, `embeddings.py`).

Production-derived corpus text, queries and grades stay **outside Git**. The tests use the
synthetic fixture `tests/search_benchmark_fixture.py`
(`python -m tests.search_benchmark_fixture OUT` writes it).

## Worked example

One information need followed through every stage. The values are the synthetic fixture's
(`tests/search_benchmark_fixture.py`), so they can be reproduced with
`python -m tests.search_benchmark_fixture OUT`; a real dataset has thousands of chunks and
hundreds of needs, but the same records.

```text
 corpus (sampled chunks) ─► intent (need + source chunk) ─► queries (ces, eng, deu)
        │                                                        │
        │                       pooling: several searches propose candidate chunks
        │                                                        │
        └────────────────► qrels: each (intent, chunk) graded 0/1/2 once ◄──┘
                                          │                  frozen dataset
 runner: each configuration searches each query ─► ranked chunk ids (results.jsonl)
                                          │
 reports: rankings against the qrels ─► nDCG@10, P@10, Hit@10, … per language pair
```

**1. Sample (corpus).** The generator draws chunks **at random** from the source store, balanced
across the corpus languages (and spread over documents, periods and types). Sampling looks for
nothing: it does not search for related chunks. The fixture's whole corpus, nine chunks:

| chunk | language | text |
|---|---|---|
| 1 | ces | Dne 12. března vyhořela v obci Lhota stodola sedláka Nováka. |
| 2 | ces | Na trhu v Brně se prodávalo obilí za vyšší ceny než loni. |
| 3 | ces | Obecní rada rozhodla o stavbě nové školy u kostela. |
| 4 | eng | A fire destroyed the barn of farmer Novak in the village of Lhota on 12 March. |
| 5 | eng | Grain prices at the Brno market rose above last year's level. |
| 6 | eng | The railway between Prague and Vienna was opened to passengers. |
| 7 | deu | Am 12. März brannte in Lhota die Scheune des Bauern Novak nieder. |
| 8 | deu | Die Eisenbahn zwischen Prag und Wien wurde für Reisende eröffnet. |
| 9 | deu | Der Gemeinderat beschloss den Bau einer neuen Schule bei der Kirche. |

The chunks are not translations of each other: the benchmark never translates chunks, only
queries (step 3). This small fixture is written so that some topics recur across languages
(chunks 1, 4 and 7 report the same fire, as a Czech chronicle and a German newspaper may), so
the example can show relevant chunks in other languages than the query's. In a random sample
of a real corpus such matches are rarer: in `v1-preview`, 76% of the 210 needs had no chunk
graded relevant (2) besides their source, though 63% had at least one other chunk graded partly
relevant (1).

**2. Intent.** A model is shown one sampled chunk, picked at random: the **source chunk** (here chunk 1). It
writes an **information need**: what a user wants to find, in one English sentence, plus a query
in the source chunk's language in a requested **style** (`keywords`, `question`, `entity`, …):

```json
{"intent_id": "fire-lhota", "style": "question",
 "need": "Where and when did farmer Novak's barn burn down?",
 "source_chunk_ids": ["…-000000000001"], "source_language": "ces"}
```

**3. Queries.** The need's query is translated into the other query languages, keeping the need
(not the words). Each query is one formulation of the intent in one language:

| query_id | language | origin | text |
|---|---|---|---|
| fire-lhota.ces | ces | generated | Kdy vyhořela stodola v Lhotě? |
| fire-lhota.eng | eng | translated | When did the barn in Lhota burn? |
| fire-lhota.deu | deu | translated | Wann brannte die Scheune in Lhota? |

**4. Pooling.** Grading every chunk for every need is too expensive, so a few searches propose
**candidates**: each pooling method (here `bm25` and `vector`) searches every query of the
intent, and their top results, together with the source chunk, form the intent's pool.
`pooled_by` records who proposed each candidate.

**5. Grading (qrels).** A model grades each (intent, candidate) pair once against the **need**:
2 relevant, 1 partly relevant, 0 not relevant. The grade belongs to the intent, so its three
queries share it. A pair may also be graded per query language (`language_grades`); `consistent`
says whether those agree:

| chunk | grade | pooled_by | language_grades | consistent |
|---|---|---|---|---|
| 1 | 2 | source, bm25 | – | true |
| 4 | 2 | vector | – | true |
| 7 | 1 | vector | ces 2, eng 1, deu 1 | false |
| 2 | 0 | bm25 | – | true |

Chunks 4 and 7 answer the same need in English and German: the grades of other chunks than the
source are what make cross-language results measurable. Chunks nobody proposed (3, 5, 6, …)
have **no qrel**: they are *unjudged*, not known to be irrelevant.

**6. Run.** The frozen dataset is loaded into the benchmark store, and the runner searches every
query in every configuration and saves the ranked chunk ids. For the English query:

| configuration | ranked chunks | embed_ms | search_ms |
|---|---|---|---|
| bm25 | 4, 5, 6 | – | 2.0 |
| vector | 1, 4, 7, 2, 3 | 5.0 | 3.0 |

**7. Report.** The rankings are scored against the qrels, with the query's own language grade
where one exists (chunk 7 counts as 1 for the English query, 2 for the Czech one). The best
possible ranking for the English query is 1, 4, 7 (grades 2, 2, 1):

| configuration | query | nDCG@10 | P@10 | Hit@10 | unjudged@10 |
|---|---|---|---|---|---|
| bm25 | fire-lhota.eng | 0.556 | 0.1 | 0 | 0.667 |
| vector | fire-lhota.eng | 1.000 | 0.3 | 1 | 0.200 |
| bm25 | fire-lhota.ces | 0.469 | 0.1 | 1 | 0.333 |
| vector | fire-lhota.ces | 1.000 | 0.3 | 1 | 0.200 |

BM25 finds only same-language words: for the English query it ranks English chunks, finds the
relevant chunk 4 but misses the Czech source chunk (Hit@10 0), and two of its three results are
unjudged. The vector search ranks all relevant chunks first in both languages. The report averages
such per-query values per configuration, by query language × source language and by same vs
cross language, with confidence intervals that resample whole intents (the three translations of
a need are not independent).

## Dataset

```text
dataset/
  manifest.json   identity, provenance, file hashes and counts, pooling methods, judges, limitations
  corpus.jsonl    CorpusChunk: one sampled chunk per line, with its text
  intents.jsonl   Intent: an information need, its style and source chunk(s)
  queries.jsonl   Query: one formulation of an intent in one language
  qrels.jsonl     Qrel: the graded relevance of a chunk to an intent
```

| Record | Fields |
|---|---|
| `CorpusChunk` | `chunk_id`, `document_id`, `order` (as in the source corpus), `language` (ISO 639-3), `text`, `title` (the chunk's, if any), `document` (`title`, `year`, `document_type`), `attributes` (sampling and slicing values: `stratum`, `period`, `ocr_quality`, `context_of`, …) |
| `Intent` | `intent_id`, `style` (`keywords`, `question`, `entity`, …), `need` (the information need in a sentence; what the judge grades against), `source_chunk_ids`, `source_language`, `origin` (`generated`, `imported`) |
| `Query` | `query_id`, `intent_id`, `language`, `text`, `origin` (`generated`, `translated`, `imported`), `translated_from` |
| `Qrel` | `intent_id`, `chunk_id`, `grade` (0 not relevant, 1 partly, 2 relevant), `judge` (a judge id of the manifest), `pooled_by` (pooling method ids; `source` for a source chunk), `language_grades` (when judged per query language), `consistent` (false when those disagree) |

Grades belong to an **intent**: its translations share them. When the generator judges
per query language, `language_grades` keeps those grades, `grade` is their documented aggregate
and `consistent: false` marks a disagreement (exactly then: the contract refuses a `consistent` that
contradicts the per-language grades).

The manifest (`DatasetManifest`) holds `schema_version` (`search-benchmark-dataset/1`),
`dataset_id`, `version`, `created`, the generator and its configuration with its SHA-256,
`seeds`, `source` (never a credential), `languages`, `styles`, model provenance by role,
`pooling` methods, `judges`, the `store_schema` pooled in, `files` (SHA-256 and record count of
each file), `counts`, automated `checks` and `limitations`.

## Generator (#726)

```sh
cd semant_demo_backend
python -m semant_demo.benchmarks.search_relevance.generate budget CONFIG [--work WORK] [--source-* as for run]   # no model call; only the steps run would redo
python -m semant_demo.benchmarks.search_relevance.generate run CONFIG --work WORK [--out DATASET] \
    [--from STEP] [--until STEP] [--force] [--source-host H --source-port P --source-grpc-port G]
python -m semant_demo.benchmarks.search_relevance.generate validate DATASET   # load_dataset + summary
```

One YAML configuration (`benchmarks/search_relevance/config.py`; unknown keys are refused;
example: `semant_demo/configs/search_benchmark_generator.yaml`, the shape of v1) holds the
seeds, sizes, languages, styles and their shares, pooling methods, judge settings and a
`models` catalog in the `ModelCatalog` format declaring `search_benchmark_intents`,
`search_benchmark_translation` and `search_benchmark_judge`. Provider endpoints and keys come
from the environment, as for the backend. The source store is the config's `source`, the
`--source-*` options or the environment (`WEAVIATE_HOST`, …); the options are part of the
`sample` step's inputs, so another store reruns the sampling. The manifest describes the source
by `source.description` and never names its host. A pooling endpoint's `api_key_env` is the
*name* of an environment variable (`[A-Za-z_][A-Za-z0-9_]*`; a pasted key is refused at load),
and `run` refuses (exit 2) to pool while a named variable is not set. A `text` pooling method
takes no `vector` or `endpoint`, and methods sharing a vector `id` must give the same whole
`VectorSpec`. The steps write to the work directory:

| Step | Does | Output (`WORK/<step>/`) |
|---|---|---|
| `sample` | Reads the source store **read only** and, by default, **only chunks of public documents**: a chunk counts only when its `documentPublic` (#793) is `true` (false or missing withholds it, and a store without the property is refused); the scan drops other chunks before any text is read, and neighbours and imported chunks follow the same rule. `source.include_restricted_documents: true` includes restricted documents, but only with `source.restricted_documents_models` naming every model that receives chunk text (the generator refuses otherwise), and the dataset then says it contains restricted texts. One scan over every chunk's id and language (exact language counts; about 6 minutes for 8.3 M chunks), keeping per corpus language a uniform random sample of `oversample` × its target ids (reservoir sampling with the seed), so a rare language is sampled from all its chunks; the sampled ids are read in full; per language toward its target, round-robin over (period, document type) strata, at most `max_per_document` per document (raise `oversample` if the cap leaves a language short); neighbours of a share of the chunks as context (`attributes.context_of`); near-duplicates kept and marked; mixed/unknown/other languages, short and documentless chunks excluded and counted (neighbours and imported chunks outside `languages` too, unless `sample.other_languages`) | `corpus.jsonl` |
| `intents` | Spreads `count` intents evenly over the corpus languages and by style shares; the model writes the `need` (one English sentence) and a query in the source language; a query repeating more than `max_copied_words` consecutive passage words is regenerated once, then the intent moves to a spare chunk. Optional `import` of JSONL intents (`question`/`query`, `language`, optional `corpus_id`, `need`, `style`; e.g. #41), whose source chunks the sample adds (the selected ids are part of the `sample` step's inputs, so a changed file, `limit`, intents seed or query languages resamples; a source chunk without text, document or a usable language is reported in `imported_sources_missing`) | `intents.jsonl`, `queries.jsonl` |
| `translate` | Each query into the other query languages; flags a translation equal to its source, a doubtful language (stopword/diacritic heuristic) and, for `back_translate_fraction`, a low back-translation word overlap; drops an intent missing a language (`require_all_languages`) | `intents.jsonl`, `queries.jsonl` |
| `pool` | Loads the corpus into the benchmark store (`store_api`), ensures the methods' vectors, searches every query with every method; per intent the union with its source chunks, capped (sources kept, then by best rank and number of methods) and fitted to `max_judgments` (refused when the source chunks alone exceed it) | `pools.jsonl` |
| `judge` | Grades every (intent, candidate) 0/1/2 against the need and the source-language query, with the document title and the text cut at `max_chars` (the prompt says so); `per_language_fraction` of intents per query language (`language_grades`, `consistent`; `grade` is their median, the lower one of an even count, or `min`/`source`); every failed judgement (intent, chunk, language) is counted in `failed_judgements`; when only some languages fail, `language_grades`, `grade` and `consistent` cover the judged languages and the pair counts as `per_language.incomplete` (a manifest limitation), except that with `aggregation: source` a pair without its source-language grade is unjudged; unjudged pairs are left out and counted; an intent whose source chunk stays unjudged is dropped; a source graded 0 is flagged | `qrels.jsonl` |
| `write` | `write_dataset` with the manifest (config and SHA-256, git revision, seeds, source, models and prompt versions by role, pooling methods, judge, `store_schema`, checks, usage and limitations) and `summary.md` | `--out` |

Each step records the hash of its inputs (its configuration, models, prompt versions and the
outputs of the earlier steps) in `WORK/<step>/state.json` and is skipped while they and its
outputs are unchanged; `--from STEP` reruns a step and the later ones, `--force` all. Every model
call is cached in `WORK/calls/<feature>.jsonl` by the SHA-256 of its prompt version, model and
messages (a judgement thus by need, query, chunk text and judge), so a rerun asks nothing it
asked before; identical asks in flight at once share one call. `budget --work` counts a step as
done only when `run` would skip it (the same `state.json` check, against the models the
environment and catalog give now, after only up-to-date steps): a changed judge model, for
example, estimates the judge calls again. The work directory and the dataset hold corpus text: keep them outside Git.
Prompts and their versions are in `benchmarks/search_relevance/prompts.py`; changing a prompt
changes its version.

## Run

```text
runs/<run_id>/
  manifest.json   the dataset (id, version, manifest SHA-256), configurations, environment, file hashes
  results.jsonl   RunResult: the ranked chunks of one query in one configuration
```

A `RunConfiguration` names its `mode` (`text`, `vector`, `hybrid`), `alpha` and `fusion`
(`relativeScore`, `ranked`) for hybrid, the `vector` searched (`VectorSpec`: model, named
vector, query prefix, document template), the BM25 `properties` with boosts, the `depth`
kept and the `query_normalizer` of its keyword query (#1068; set when its BM25 properties name an
[extra field](#extra-fields-and-cost)). A `RunResult` has the `hits` (chunk id and score, best first, each chunk once), the query
embedding, search and query preprocessing (`preprocess_ms`, 0 without a normalizer, absent in runs
saved before #1068) times in milliseconds, or an `error` (a class or short reason, never text)
and no hits. `environment` records the git revision, Weaviate version, store schema,
embedding endpoints, the extra fields' ingestion (`fields`) and the store's size on disk
(`index_size`).

## Guarantees

- Every file is written before its manifest, and the manifest names each file's SHA-256 and
  record count: a directory without a manifest is incomplete, and a file changed afterwards is
  refused when it is loaded (`load_dataset`, `load_run`).
- Records are validated when written and read; unknown fields are refused, so a newer schema
  needs newer code.
- A dataset is referentially complete: every source chunk, graded chunk and query intent exists,
  every intent has a query, every source chunk is graded, each (intent, chunk) is graded once,
  and every judge and pooling method is declared.
- A run names the exact dataset manifest it ran on; loading it with another version, or with a
  dataset changed since, is refused.

## Benchmark store

`store_api.py` declares the Weaviate the generator pools in and the runner searches: owned by the
benchmark (an ownership marker and token; it never drops, resets or writes to another
instance), the application's collections, one dataset's corpus with its original ids, one named
vector per model with document embeddings cached on disk, and the application's own passage
search per configuration (fusion type and BM25 properties included). The schema is the test
schema's shape, not production's exact one (#128); `describe()` records it in the manifests.

`store.py` implements it (`open_store(spec)`):

- **Instance.** With `StoreSpec.host`, that instance; otherwise the container `spec.name` with the
  volume `<name>-data`, both labelled `org.semant.purpose=search-benchmark`, on loopback ports
  (the spec's, or free ones), reused when it exists (`container.py`). A container or volume of
  that name without the label, or with another image, is refused. Nothing deletes it: recreate a
  store with `docker rm -f <name> && docker volume rm <name>-data`.
- **Ownership.** The token is in `spec.token_file` (created with mode 0600); the marker collection
  `SemantSearchBenchmarkStore` holds its SHA-256 and the store's records (dataset, vectors). Only
  an instance without any collection is claimed, and every write checks the marker first.
- **Corpus.** `Chunks` keep the chunk's text, title, order, language and document year, and
  `documentPublic: true` (anonymous search selects it, #793); the page properties a search hit
  requires are made up (a UUID page id, page 1), searchable as in the application's schema so
  BM25 searches the same properties. `Documents` keep title, year and type, `public: true`. The
  store's dataset identity is the dataset id, version and the SHA-256 of `corpus.jsonl`, so the
  generator's corpus-only dataset and the final dataset with the same corpus are one load.
- **Vectors.** `ensure_vector` adds the named vector (self-provided, HNSW, cosine) and embeds
  `VectorSpec.document_template` rendered with `{text}` and `{title}` (the chunk's own title,
  empty without one) through the OpenAI-compatible endpoint, in batches with bounded concurrency
  and retries (transport errors, 429, 5xx). A batch the server refuses for its input (400, 413,
  422, e.g. one text over the model's length) is resent one text at a time, so only the refused
  texts go without a vector. `VectorSpec.max_input_tokens` lets the server cut longer documents
  (vLLM's `truncate_prompt_tokens`) instead of refusing them; it is for pooling models such as
  E5 (512 tokens), not for compared models, whose measurement it would change. Embeddings are
  cached in `cache_dir` by (model, dimensions, template, `max_input_tokens` when set) and the
  SHA-256 of the rendered text; only chunks without the vector are embedded or written, a failed
  chunk gets none and is counted by failure class.
- **Search.** `searcher` runs `search_passages` anonymously without filters, with the
  configuration's mode, alpha, fusion, BM25 `properties` (`name^boost`), query prefix and depth
  (the retrieval limit), and reads the first 20 passages in full, as the application's first page.
  Scores are Weaviate's (BM25, hybrid) or the cosine similarity (vector), recorded by the search
  benchmark's `BenchmarkChunkSearch` (`search.py`); `embed_ms` is the query embedding, `search_ms`
  the rest. `BenchmarkChunkSearch` is the application's `ChunkSearchRepository` with only the
  ranking query replaced (adding fusion, BM25 properties and score metadata); the access filter
  and everything else stay the application's. A unit test checks that with default settings it
  sends Weaviate the same query as the application, so a change of the application's ranking
  shows up as a failing test. Document embeddings use the benchmark's batched client
  (`embeddings.py`), query embeddings the application's own client.

Its integration tests (`tests/integration/test_search_benchmark_store.py`) run against the test
run's throwaway Weaviate, telling `open_store` to tolerate the tests' own marker
(`tolerated_collections`); one test starts its own container when Docker already has the image.

## Runner

`runner.py` (#727) searches every selected query of a frozen dataset with every configuration of
an experiment config in the benchmark store, and writes a run directory:

```sh
cd semant_demo_backend
CONFIG=semant_demo/configs/search_benchmark/runner.example.yaml
python -m semant_demo.benchmarks.search_relevance.runner list-configurations --config $CONFIG
python -m semant_demo.benchmarks.search_relevance.runner run --config $CONFIG --dry-run   # touches no store
python -m semant_demo.benchmarks.search_relevance.runner run --config $CONFIG --run-id ID [--out RUNS_DIR] \
    [--configurations ID,...] [--retry-failed]
```

It opens the store, loads the dataset (a no-op when it is loaded), ensures one named vector per
vector used (document embeddings are cached in `cache_dir`; the query prefix never changes them),
stops when a vector has chunks that could not be embedded (a chunk without a vector is never found, so
the comparison would be unfair; give no `dimensions` to a vLLM server of a model without Matryoshka
support, it answers HTTP 400), then runs the searches with at most `budget.concurrency` in flight and at most `budget.max_qps`
started per second. With several searches in flight their times include contention: take
latency figures from a separate run with `budget.concurrency: 1`, and say so in the report. Each result keeps the hits (truncated to the depth, each chunk once), the
query embedding and search times, or the failure's exception class (never its message or the
query). The manifest's `environment` records the git revision (never the machine's name), the config file's path and
SHA-256, the store spec and `describe()` (Weaviate version, schema), the embedding endpoints
(the key's variable name, never a key), load and vector reports, the budget, start and end
times, and `sessions`: the environments of earlier sessions of the same run, an interrupted one
marked `interrupted: true` (each session's environment is saved once the store is ready, before
its first search; a session that cannot open the store or ensure a vector leaves the run as it was). A dry run only
reads the run directory.

### Experiment config

`runner_config.py` defines the fields; `semant_demo/configs/search_benchmark/runner.example.yaml`
is a complete example. Relative paths (also `store.token_file`) are relative to the config file; unknown fields are refused.

```yaml
dataset: ~/semant-search-benchmark/datasets/v1
runs_dir: ~/semant-search-benchmark/runs
cache_dir: ~/.cache/semant-demo/search-benchmark/embeddings
store: {name: semant-search-benchmark}          # store_api.StoreSpec
endpoints:                                      # by vector id; a key only by its variable's name
  qwen: {base_url: "http://localhost:8000/v1", api_key_env: null, timeout: 60, batch_size: 32, concurrency: 4}
vectors:                                        # one named vector each
  qwen:
    model: Qwen/Qwen3-Embedding-0.6B
    target_vector: Qwen3_Embedding_0_6B
    document_template: "{text}"                 # another template needs another vector
    query_prefixes: {instruct: "Instruct: ...\nQuery:", none: ""}   # variants of one vector
bm25_properties: {default: null, text-title: {text: 1.0, title: 2.0}}
depth: 100
grid:
  modes: [text, vector, hybrid]
  alphas: [0.25, 0.5, 0.75]
  fusions: [relativeScore, ranked]
  query_prefixes: {qwen: [instruct, none]}      # default: every variant
  properties: [default, text-title]
configurations:                                 # by hand, in addition to the grid
  - {configuration_id: vector.qwen.depth-20, mode: vector, vector: qwen, query_prefix: instruct, depth: 20}
budget: {languages: null, intents: null, max_intents: null, max_queries: null, seed: 0, concurrency: 4, max_qps: 20}
```

Grid configurations get ids from their settings, so adding a value to the grid never renames
one: `text`, `text.b-text-title`, `vector.qwen.p-instruct`,
`hybrid.qwen.a0.5.ranked.p-instruct`, `hybrid.qwen.a0.5.ranked.p-instruct.b-text-title`
(`b-` only for a non-default BM25 property set). The same id with other settings, or the same
settings under two ids, is refused. The budget's subsets are deterministic for a seed: whole
intents first (`intents`, `max_intents`, so translations stay together), then `languages`, then
`max_queries`. Metadata filters are not configurable: the benchmark measures relevance only.

### Extra fields and cost

What a configuration costs to store and to prepare (#1068), for lexical variants such as a folded,
stemmed or lemmatized text field (#880). `fields` declares extra searchable text fields of the
chunks, each a chunk property (`source`: `text` or `title`) normalized at ingestion by a named
normalizer (`benchmarks/search_relevance/normalizers.py`; `main` has only `lowercase`, #880 adds
its normalizers with `register`):

```yaml
fields:
  text_lower: {source: text, normalizer: lowercase}
bm25_properties:
  lower: {text_lower: 1.0}      # its configurations normalize the query with `lowercase` too
```

- **Ingestion.** After loading and the vectors, `ensure_field` adds the property (tokenized as its
  source) and writes every chunk's normalized text, timing the normalizer alone; the store records
  the field (source, normalizer and version, chunks, time) in its marker, so a later session or
  run reports the time measured when the field was written. Another normalizer or version under
  the same name is refused: use another field name or recreate the store.
- **Queries.** A configuration whose BM25 properties name extra fields normalizes its keyword query
  with their normalizer (fields of different normalizers in one property set are refused); the
  vector part of a hybrid search embeds the query as written. The time is each result's
  `preprocess_ms`, not part of `embed_ms` or `search_ms`.
- **Default properties.** The application's default BM25 properties (`default`) never include an
  extra field, so adding one changes no other configuration's ranking.
- **Index size.** After loading the corpus, vectors and fields, before searching, the runner lists
  the files of the store container's volume (`docker exec <name> find /var/lib/weaviate -type f
  -exec stat -c '%s %n' {} +`, read only) and attributes them (`sizes.py`) to each collection: its
  objects, vector indexes, property indexes and other files, and the index buckets of each
  searchable text field (`<collection>/<shard>/lsm/property_<name>[_searchable|…]`). A field whose
  buckets are not found is listed in `unseparated` and counted in the collection total only; a
  field's values kept in the object store are not attributed to it. A store given by
  `store.host` (also the tests' instance) is never read: `index_size` says why it is unavailable.

`semant_demo/configs/search_benchmark/czech_morphology_880.fixture.yaml` runs the synthetic fixture
with one extra `lowercase` field. The report's Cost section shows the numbers.

### Incremental runs

A run is identified by its run id (`--run-id`, required) under the runs directory; the runner prints whether it starts a new run or continues one.
While it runs, each finished search is appended to `results.partial.jsonl`, and
`run.partial.json` names the dataset and configurations. Running again with the same run id:

- skips every (configuration, query) already in the run or the partial log, so an interrupted
  run resumes where it stopped (a line cut short by the interruption is dropped);
- adds configurations new to the config, or those named with `--configurations`, to the run;
- searches failed queries again only with `--retry-failed`;
- refuses a run (or partial log) of another dataset or dataset version, and a configuration id
  whose settings changed: give a changed configuration a new id, or start a new run.

The run is then written again with all its results through `write_run` (hashes and counts
stay right) and the partial files are removed. Nothing to do opens no store.

### Safety

- The runner reaches Weaviate only through `BenchmarkStore` (`store.open_store`), which writes
  only to an instance holding the benchmark's ownership marker; never point `store.host` at a
  development, test or production instance.
- Keys are given as environment variable names; a missing variable stops the run before the
  store is opened. Neither keys nor query text are written to errors, logs or the manifest.
- Datasets, runs and the embedding cache hold production-derived text: keep them outside Git.
- `--dry-run` and `list-configurations` read only the config and the dataset.
- The tests use a fake store (`tests/test_search_benchmark_runner.py`); they need no Weaviate,
  model or network.

## Reports

`semant_demo/benchmarks/search_relevance/report.py` (#728) renders reports from a dataset and
saved runs only: no Weaviate, model or network. Plots need `matplotlib` (a development
dependency, `requirements-dev.txt`).

```sh
cd semant_demo_backend
python -m semant_demo.benchmarks.search_relevance.report report \
    --dataset DATASET --run RUN [--run RUN2 ...] --out OUT [--exclude-inconsistent] [--examples 2]
python -m semant_demo.benchmarks.search_relevance.report compare \
    --dataset DATASET --run RUN [--run RUN2] --a CONFIG --b CONFIG --out OUT
```

Every run must be of exactly the dataset given (id, version and manifest SHA-256); another is
refused. A configuration is named by its id, or `run_id/configuration_id` when several runs
share an id. `--bootstrap N` (default 2000, 0: no CIs) and `--seed` (default 728) set the
bootstrap; the same inputs and seed give the same numbers.

- `report` writes `report.md` (summary; a Conclusions section that only says conclusions are
  written by people in a separate document, never generated; provenance, configurations, metric definitions, overall table with CIs, the query language ×
  source language matrices, same/cross language, query style, source chunk properties such as
  `ocr_quality` or a chunk title, latency, cost, limitations; configurations are shown by readable
  names such as "Hybrid bge-m3, α=0.75, relativeScore fusion", with their ids in the
  Configurations table), `examples.md` (the best and worst intents per configuration, with
  their top chunks and grades; the overall section also shows how unjudged chunks move each
  configuration: its standard and condensed rank), `plots/*.png|svg` (nDCG@10 by configuration, language matrices, latency), `report.json`
  (everything), `summary.csv` (every slice and metric), `queries.csv` (every query's status and
  metrics), `latency.csv` and `cost.csv` (index sizes and preprocessing times per configuration).
- `compare` writes `comparison.md`, `comparison.json`, `comparison.csv` and plots: A and B side
  by side with the delta B − A and its paired CI, overall and per slice, sample sizes, judged
  coverage and the latency trade-off.

The reports quote corpus text in their examples: write production-derived reports outside Git.

### Metrics

A query is scored against the qrels of its intent (its translations share them; the shared
`grade` is used also when `consistent` is false).

| Metric | Definition |
|---|---|
| nDCG@10 (primary) | DCG of the top 10 with gain 2^grade − 1 and discount log2(rank + 1), over the DCG of the ideal ranking of **all** the intent's qrels |
| P@10, P@10 (grade 2) | share of the 10 slots holding a chunk graded ≥ 1 (≥ 2); missing slots count as misses |
| Hit@10 (source) | 1 when one of `Intent.source_chunk_ids` is in the top 10 |
| Recall@20, Recall@50 | share of the intent's judged relevant chunks (grade ≥ 1) in the top 20 / 50 |
| unjudged@10 | share of the returned top-10 chunks without a qrel for the intent |

An intent without a relevant qrel has no nDCG, P or recall, and one without a source chunk no
Hit@10; those values are left out of the means and counted. Failed searches
(`RunResult.error`) and queries missing from a run are counted per configuration and left out
of the means. A query is scored with its own language's grade where a qrel was judged per query
language, otherwise with the intent's `grade`; the examples show the same grades.
`--exclude-inconsistent` leaves out intents with a `consistent: false` qrel; the report always
says how many such intents there are and how many were left out.

**Unjudged results.** Pooled, LLM-judged qrels are incomplete. The **standard** variant
(primary) counts an unjudged chunk as not relevant; the **condensed** variant removes unjudged
chunks from the ranking before scoring. Both are scores based on incomplete pooled judgements,
not bounds: grading a relevant chunk that was missed raises the ideal ranking (the nDCG
denominator) and the recall denominator, so the complete-judgement nDCG or recall can be lower
or higher than either. Only P@10's standard value is a lower bound (an unjudged chunk is a miss
against a fixed 10). Both are reported with the unjudged share, which shows how incomplete the
judgements of a configuration's results are.

**Uncertainty.** A mean is over the scored queries. Its 95% CI is a percentile bootstrap that
resamples **intents** with replacement, keeping all formulations of an intent together, since
its translations are not independent. `compare` pairs the queries both configurations scored
and bootstraps the mean delta over the same resampled intents. Latency is reported as p50 and
p95 of `embed_ms`, `search_ms` and their sum over successful searches; it is measured on the
benchmark's isolated store and does not predict production-scale latency.

**Cost.** Per configuration: the chunks collection's size on disk (the run's store, shared by its
configurations), its extra fields with their index size and its share of the `text` field's index,
the ingestion normalization time of those fields per 1,000 chunks (0 without extra fields) and the
query normalization time p50 and p95 over the report's scored queries, as latency (0 without a
query normalizer; "–" without a successful search), plus each run's store by collection and
field. A resumed or extended run takes the fields any of its sessions wrote (a later record
wins) and the latest session's size measurement (the latest one that could read the disk), so a
session that only finishes the run, or runs a config without the field, loses nothing. Sizes come from the benchmark's small isolated store after loading and do not
predict production index size exactly (#374, #128). A run saved before #1068 still reports: its
Cost section says the numbers were not recorded.
