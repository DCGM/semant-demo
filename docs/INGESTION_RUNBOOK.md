# Appending new data: runbook

A checklist for appending new text chunks to a populated store, from the preflight to the
run's record (#884, #560). It uses only existing commands, each a separate step; nothing here
wraps or schedules them. Each tool's behaviour, options and refusals are in its section of
[DATA_MAINTENANCE.md](DATA_MAINTENANCE.md), linked from every step; this page says in which
order to run them, what to expect and what to check before going on.

```mermaid
flowchart LR
  pre["1 Preflight<br/>(read-only)"] --> ing["2 chunk_ingest<br/>check, write, check"]
  ing --> meta["3 metadata_sync"]
  meta --> yv["4 chunk_year,<br/>chunk_document_public"]
  meta --> tit["5 chunk_titles"]
  ing --> emb["6 embedder"]
  yv --> cls["7 classifier"]
  cls --> sum["8 chunk_summaries"]
  sum --> st["9 import_status"]
  tit --> st
  emb --> st
  st -- "incomplete" --> meta
  st -- "exit 0" --> rec["10 API sample,<br/>run record"]
```

An arrow means that a step uses the result of the previous one; steps without an arrow
between them are independent. This runbook is the one place that defines the order.
`chunk_year` and `chunk_summaries` must not run alongside another chunk writer, so run the
steps one at a time.

## Before you start

- **Authorization.** Writing to the shared test store or production needs explicit
  authorization for that task, and so do the models a run uses (a GPU model, an API model, the
  application's paid tiers). Practise the whole runbook on
  [a copy of the development snapshot](DATA_MAINTENANCE.md#practising-on-a-copy-of-the-development-snapshot)
  first. The [safety rules](DATA_MAINTENANCE.md#safety-rules-all-commands) apply to every step.
- **Working directory.** Start from the repository root, with the repository's `.venv`
  active. Backend commands run from `semant_demo_backend/`; steps 6 and 7 change directories
  in subshells, so the backend working directory is restored afterwards. `HOST:PORT` is the
  configured Weaviate endpoint, which the commands print.
- **One directory per import.** Keep the reports, checkpoints and their sidecars together in a
  new directory outside the repository. Use absolute paths for the input files. The variables
  below are used throughout the runbook; substitute the actual run directory (its parent must
  exist). On resumption, set them to the original directory and checkpoint, not a new one.
  Never reuse a checkpoint name for a different import (#641).
- **Record as you go.** Keep every report, checkpoint and manifest, and fill in the
  [run record](#run-record) step by step.
- **Plan the time.** Year propagation and document summaries now read only the listed
  documents and their chunks (#909); do not run the full-corpus modes during an incremental
  import. In the pilot on a copy of production (8.3 M chunks, #907), full scans took about
  3.5 h before this change. A fresh `haveVector` audit, if needed, and the embedder's first
  check on a sufficiently large input can still scan the whole corpus. Record actual durations.

```bash
# From the repository root, in the same shell throughout:
REPO_ROOT="$(pwd -P)"
RUN_DIR=/absolute/path/to/ingest-2026-12-01
mkdir "$RUN_DIR"                         # must be new for a new import; skip on resumption
CHECKPOINT="$RUN_DIR/ingest.json"
cd "$REPO_ROOT/semant_demo_backend"
```

Exit codes: 0 done, 1 something is left or was reported (read the summary). Read the command's
reason for exit 2: a refusal before the run writes nothing, but `chunk_ingest` can also exit 2
with `InputChanged` after earlier pages were written and checkpointed. Keep the checkpoint
and sidecars and follow [resumption](#after-an-interruption); the exit code alone does not
prove that nothing was written.

## 1. Preflight (read-only)

| Check | Command or source | Expect |
| --- | --- | --- |
| The target | the endpoint each command prints; the aliases and collections of `Chunks` and `Documents` | the store you are authorized to write, with both collections already present: no supported command creates them (#128), and `chunk_ingest` refuses a missing collection or property |
| Classification status declared | `python -m semant_demo.maintenance.classification_provenance_schema` | exit 0 ([status](DATA_MAINTENANCE.md#chunk-classification-status-classification_provenance_schema-590); production: #832) |
| Stored vectors listed | the collection schema (`GET /v1/schema/Chunks`): `haveVector` and the target named vector in `vectorConfig`; the last successful audit of this store and vector | `haveVector` declared as `text[]`, the vector present, and a successful audit ([`haveVector`](DATA_MAINTENANCE.md#stored-named-vectors-on-chunks-chunk_have_vector-805)) |
| Summary properties declared | `python -m semant_demo.maintenance.chunk_summary_schema` | exit 0 ([summaries](DATA_MAINTENANCE.md#document-chunk-value-summaries-chunk_summary_schema-chunk_summaries-529)) |
| Model configurations | `data_tools/embedder/config.qwen.yaml`, a `chunk_titles` catalog (`configs/chunk_titles_vllm.yaml` or `_ollama.yaml`), `data_tools/meta_data_enrichment/config.yaml` | each config's endpoint and `collection` name the target; the models are the authorized ones |
| Backup | a `backup-filesystem` backup id, or an offline copy | taken now, before the import (rules: #602) |
| No other writers | ingestion, metadata edits, embedder or classifier runs, uploads | none running until step 9 |

Run a fresh `haveVector` audit only if there is no recent successful audit for the same store
and vector, or an inconsistency is suspected (e.g. after a restore or manual change):

```bash
python -m semant_demo.maintenance.chunk_have_vector --check "$RUN_DIR/have_vector.json"  # expect exit 0
```

This is a full-corpus scan of stored vectors, not a routine prerequisite for each incremental
import. Record the audit used in the run record. Read its counts, not only the exit code. An
audit can exit 1 even when its pass found every chunk `consistent`, because its
`search_counts` did not match the pass. On the copy of production, the `contains_none` count
stayed above the number of chunks in the collection, while a fetch with the same filter returned
nothing (#907).

## 2. Import (`chunk_ingest`)

[Chunk import](DATA_MAINTENANCE.md#chunk-import-chunk_ingest-313).

```bash
python -m semant_demo.maintenance.chunk_ingest --check "$RUN_DIR/ingest-check.json" INPUT...
python -m semant_demo.maintenance.chunk_ingest --write "$CHECKPOINT" --confirm-endpoint HOST:PORT \
    --backup-id BACKUP INPUT...                                                    # or --offline-backup NOTE
python -m semant_demo.maintenance.chunk_ingest --check "$RUN_DIR/ingest-after.json" INPUT...
```

- **Input:** only the new data, the source files minus what the store already holds. A chunk
  already stored is never written again: a fully stored document is `replayed`, and one whose
  stored chunks differ from the input is rejected (`conflict`). But every input document is read
  from the store, and a write lists `replayed` documents in `CHECKPOINT.documents.txt` too, so
  steps 3–9 would treat them as part of this import. A list of what the store holds is no proof:
  in the pilot, 6 of the 100 documents taken from such a difference were already stored
  (#907). The check counts `replayed` documents but does not name them. If they stay in the
  input, step 5 also titles their untitled chunks, and step 9 counts those chunks as
  incomplete until then. Record the input's source and version in the
  [run record](#run-record).
- **Check:** read the counts (`new`, `append`, `replayed`, `rejected`) and
  `$RUN_DIR/ingest-check.json.manifest.jsonl`. Exit 1 means rejected or invalid documents: fix the
  input, or accept that they stay out, before writing.
- **Write:** exit 0, or 1 when documents are `blocked` (run the same command again to retry
  them) or, as in the check, rejected or invalid. An interrupted run resumes the same way; a
  finished run with nothing blocked is refused if repeated (exit 2). The summary gives
  `CHECKPOINT.documents.txt` and its count.
- **Check again** with another new name: expect only `replayed` (rejected documents aside).
- **Word counts:** where `Chunks` declares `wordCount` (#756), the import writes each new chunk's
  count with its position. Where it does not, nothing is written and nothing refuses; the
  counts come later from a separately authorized
  [`chunk_positions --write --word-counts`](DATA_MAINTENANCE.md#chunk-positions-and-word-counts-chunk_positions-463-756),
  which this runbook does not run. A `chunk_positions --write` without `--word-counts` (for
  `positions_missing`) leaves them alone.

## 3. Document metadata (`metadata_sync`)

[Kramerius metadata sync](DATA_MAINTENANCE.md#kramerius-metadata-sync-metadata_sync-257).

```bash
python -m semant_demo.maintenance.metadata_sync --report "$RUN_DIR/metadata.json" --document-ids "$CHECKPOINT.documents.txt" \
    --infer-library-from-pages --prefer-library-with-metadata --library-priority nkp,mzk \
    --inferred "$RUN_DIR/inferred.csv"                                               # read-only
python -m semant_demo.maintenance.metadata_sync --apply "$RUN_DIR/metadata.json" --confirm-endpoint HOST:PORT
```

- Before `--apply`: check the `unresolved` documents and sample the inferred libraries
  (`inferred.csv`). `--apply` refuses unresolved documents unless `--accept-incomplete` is
  given; an unresolved document stays not public.
- Choose the library source by the evidence: `--infer-library-from-pages`, a verified
  `--library-map`, or `--infer-library-from-mirror` for documents without page evidence.
- A document's pages can reach several libraries. Production chose among them with
  `--prefer-library-with-metadata` and the priority `nkp,mzk` (#259). Without these two options,
  9 of the pilot's 100 documents stayed unresolved; with them, all were resolved.
- `--apply` also sets `documentPublic` on the chunks of the documents it writes (#793).
- A second `--apply` with a new report after a successful one exits 1 (nothing eligible).

## 4. Year and visibility on chunks

[`chunk_year`](DATA_MAINTENANCE.md#document-year-on-chunks-chunk_year-153),
[`chunk_document_public`](DATA_MAINTENANCE.md#document-visibility-on-chunks-chunk_document_public-793).

```bash
python -m semant_demo.maintenance.chunk_year --write "$RUN_DIR/year.json" --confirm-endpoint HOST:PORT \
    --document-ids "$CHECKPOINT.documents.txt"
python -m semant_demo.maintenance.chunk_document_public --write "$RUN_DIR/public.json" --confirm-endpoint HOST:PORT \
    --document-ids "$CHECKPOINT.documents.txt"
python -m semant_demo.maintenance.chunk_year --check "$RUN_DIR/year_after.json" \
    --document-ids "$CHECKPOINT.documents.txt"  # expect exit 0
```

Both after step 3. Step 3 has already made the chunks of public documents public;
`chunk_document_public` verifies every listed document and writes only what differs. In the
pilot it verified 100 documents and wrote nothing. Until both steps have run, a chunk may lack
its year or visibility. Both year commands are scoped to the import's document list (#909);
only differing chunk years are written. The final `chunk_year --check` must exit 0. On a copy
of production, a document of 23,009 chunks took 21.6 s to write and 1.8 s to check (#936),
compared with about 27 min for each former full-corpus pass (#907).

## 5. Chunk titles (`chunk_titles`)

[Chunk titles](DATA_MAINTENANCE.md#chunk-titles-chunk_titles-575).

```bash
python -m semant_demo.maintenance.chunk_titles --check --models-config semant_demo/configs/chunk_titles_vllm.yaml \
    --documents-from "$CHECKPOINT.documents.txt"
python -m semant_demo.maintenance.chunk_titles --write --confirm-endpoint HOST:PORT \
    --models-config semant_demo/configs/chunk_titles_vllm.yaml --documents-from "$CHECKPOINT.documents.txt" \
    --report "$RUN_DIR/titles.json"
```

- After step 3 (it uses the document titles). Always give `--documents-from`: without it the
  command selects every untitled chunk in the store, including the backlog outside the import
  (#87), and sends them all to the model. With it, the chunks of `replayed` documents (step 2)
  are selected too if they have no title. The check reports the selection: expect at most the
  import's chunks.
- Both modes need the catalog tier's provider settings, the check included: for the vLLM catalog
  this means `OPENAI_API_KEY` (the catalog's header says which value).
- A vLLM server needs the model's recommended sampling. `Qwen/Qwen3.5-9B` ships no generation
  config, so vLLM falls back to neutral defaults. With them, 1.7 % of the pilot's titles
  contained fragments in another script; with the model card's non-thinking settings there were
  none (#907). Start the server with these settings, e.g.
  `--override-generation-config '{"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5}'`,
  and check that its log says the default sampling parameters were overridden.
- Exit 1 with only these reasons is expected:
  - `deferred_restricted_document`: the chunks of documents that are not public are deferred
    unless `--include-restricted-documents` is given (only for a model that may receive their
    text);
  - `deferred_no_document_title`: the chunks of documents without a title (step 3 found none)
    wait until the document has a title, or are titled without one using
    `--allow-missing-document-title`.

  Any other reason: run `--write` again.

## 6. Vectors (`data_tools/embedder`)

[Embedder README](../data_tools/embedder/README.md),
[`haveVector`](DATA_MAINTENANCE.md#stored-named-vectors-on-chunks-chunk_have_vector-805).

```bash
(
  cd "$REPO_ROOT/data_tools/embedder" || exit 1
  python run.py config.qwen.yaml --check                                # exit 1: vectors to compute
)
```

It selects the chunks whose `haveVector` lacks the vector's name, whichever import added them;
it takes no document list. `--confirm-endpoint` confirms the host and port, not the
collection: check `collection` in the config too. Compare the check's `selected` count with the `chunks_inserted`
of step 2's write summaries. A larger count warns of older chunks in the selection, but an
equal or smaller count does not prove import-only processing (e.g. some new chunks may
already have the vector on resumption). **Before the write, explicitly authorize the
potentially store-wide selection**, including any older eligible chunks, the model's permitted
inputs and resource use, and record the decision and check counts in the run record.
If this broader scope is not authorized, stop; the command cannot be limited to the import
list.

Only after that decision:

```bash
(
  cd "$REPO_ROOT/data_tools/embedder" || exit 1
  python run.py config.qwen.yaml --confirm-endpoint HOST:PORT
  python run.py config.qwen.yaml --check                                # expect exit 0
)
```
Until it runs, the new chunks are missing from vector and hybrid search.
Chunks with empty text get no vector: every run skips them and reports them as empty inputs,
and the check does not count them, so it exits 0. Step 9 reports them in `vectors`.
While more than `max_excluded` chunks are to embed, the check reads the whole collection. On
8.3 M chunks that took 20 min; the check after the write took seconds.

## 7. Classification (`data_tools/meta_data_enrichment`)

[Chunk classification](DATA_MAINTENANCE.md#chunk-classification-data_toolsmeta_data_enrichment-590).

```bash
(
  cd "$REPO_ROOT/data_tools/meta_data_enrichment" || exit 1
  python run.py config.yaml --check                                     # chunks still UNPROCESSED
)
```

- After step 4: an API model without `include_restricted_documents` selects only public
  chunks, and the import created every new chunk not public. As for the embedder,
  `--confirm-endpoint` confirms the host and port, not the collection.
- Like the embedder it takes no import document list: it selects `UNPROCESSED` chunks across
  the store subject to configured filters and document rights, including older chunks.
  Compare `selected` with step 2's `chunks_inserted` as a warning heuristic, not as proof
  of scope. An equal or smaller count can still include older chunks because restricted
  or already classified new chunks may be excluded.
- **Before the write, explicitly authorize the potentially store-wide selection**, including
  any older eligible chunks, provider permissions and model costs, and record the decision
  and check counts. If that scope is not authorized, stop. Before approving work outside the
  import, plan how to identify affected documents for the separate summary refresh in step 8.
- By default a local model can also classify chunks of documents that are not public. An API
  model leaves them `UNPROCESSED`, and its check does not count them (it counts what a run would
  select), unless restricted input is explicitly enabled for an approved provider; step 9
  reports remaining gaps.

Only after that decision:

```bash
(
  cd "$REPO_ROOT/data_tools/meta_data_enrichment" || exit 1
  python run.py config.yaml --confirm-endpoint HOST:PORT
  python run.py config.yaml --check                                     # expect none selected
)
```

Keep the run summary (including the model's fingerprint) for the record.

## 8. Document summaries (`chunk_summaries`)

[Summaries](DATA_MAINTENANCE.md#document-chunk-value-summaries-chunk_summary_schema-chunk_summaries-529).

```bash
python -m semant_demo.maintenance.chunk_summaries --write "$RUN_DIR/summaries.json" --confirm-endpoint HOST:PORT \
    --document-ids "$CHECKPOINT.documents.txt"
python -m semant_demo.maintenance.chunk_summaries --dry-run "$RUN_DIR/summaries_after.json" \
    --document-ids "$CHECKPOINT.documents.txt"  # expect exit 0
```

The final write, after step 7: it summarizes the classifications and other supported values
of all chunks of each listed document, including its previously stored chunks. Only documents
whose summaries differ or were never computed are written; unchanged summaries retain their
`chunk_summaries_computed_at` and update time, even in a deliberate full-corpus run (#909).
The final dry run must exit 0. On a copy of production, each scoped command took about 2.7 s
for one document of 23,009 chunks (#936); the former full-corpus commands took 40–47 min (#907).

If step 7 classified chunks of documents outside the import list, their stored summaries may
now be stale. Identify those affected documents using the separately verified scope of the
classification work, and run a separately authorized `chunk_summaries --write` and
`--dry-run` with their document-ID list and fresh report names. If the affected IDs cannot
be established, record the unresolved summary refresh and agree on a separate maintenance
plan. Do not silently drop `--document-ids` or treat step 9 as verification of those other
documents.

## 9. Final check (`import_status`)

[Import status](DATA_MAINTENANCE.md#import-status-import_status-884).

```bash
python -m semant_demo.maintenance.import_status --report "$RUN_DIR/status.json" --document-ids "$CHECKPOINT.documents.txt" \
    [--titles-included-restricted] [--classifier-skipped-restricted]
```

Give the options that match how steps 5 and 7 ran; the command cannot tell:

| Steps 5 and 7 ran with | Options |
| --- | --- |
| `chunk_titles` without `--include-restricted-documents`, a local classifier model | none |
| `chunk_titles --include-restricted-documents` | `--titles-included-restricted` |
| an API classifier model without `include_restricted_documents` | `--classifier-skipped-restricted` |

- **Exit 0:** every stage reached the listed documents (expected gaps aside) and the index
  found every sampled chunk. Go on to step 10.
- **Exit 1, a stage incomplete:** `stages.STAGE.incomplete_ids` names the documents or chunks
  and the reasons. Run that stage's step again, then the steps after it (e.g. new titles change
  nothing downstream, a new classification needs step 8 again), then this report with a new
  file name. Chunks with empty text stay incomplete in `vectors` (step 6): record their ids
  instead of running the embedder again. The same holds for `titles`: chunks of documents that
  step 5 deferred, and untitled chunks of `replayed` documents that step 5 did not cover,
  stay `untitled`. Record them.
- **Exit 1, index misses** (`index.missed_ids`): `no_stored_vector` means Weaviate did not
  return the named vector (or the chunk itself) despite the name being listed in `haveVector`.
  This is an unexpected inconsistency: investigate before proceeding. The normal embedder
  writes the vector and its name together; rerunning it skips chunks already listing the name.
  `not_in_top_k` is a *self-retrieval miss*, not
  proof of a missing index entry: right after step 6 the vector may still be queued for
  indexing, and many chunks with an identical vector can crowd a correctly indexed chunk out of
  the top K. Run the report again later; if the same chunks still miss, record them and
  investigate (e.g. their duplicates) before treating the import as complete.
- **Exit 2:** refused before reading the chunks; the message says why.

## 10. Through the API, and the record

Read a few new documents through the API the way users do, anonymously, without generated
titles or summaries (which would call a model). `API` is the semant-demo backend the web app
calls: the deployment's `BACKEND_URL` (requests go to `BACKEND_URL/api/...`,
[DEPLOYMENT.md](DEPLOYMENT.md#frontend-environment); `http://localhost:8000` locally). `DOC` a new
public document of the list, `HIDDEN` an unresolved or restricted one (or one outside the
import if the list has none), `YEAR` and `LANG` the year and chunk language of `DOC`, `PHRASE` a
distinctive passage of one of its chunks: a rare name or a whole sentence. With millions of
chunks, a few common words often bring other chunks to the top 10, for imported and older chunks
alike (#907). Vector and hybrid search embed the query with the deployment's query model, so a
backend with fake AI providers cannot check them.

```bash
curl -s "$API/api/document/$DOC"                                        # 200, with its title, year, public
curl -s -o /dev/null -w '%{http_code}\n' "$API/api/document/$HIDDEN"    # 404: not readable anonymously
NOGEN='"search_title_generate":false,"search_summary_generate":false,"search_results_summary_generate":false'
for type in text vector hybrid; do
  curl -s -X POST "$API/api/search" -H 'Content-Type: application/json' \
    -d "{\"query\":\"$PHRASE\",\"type\":\"$type\",\"limit\":10,$NOGEN}"
done                                                                     # DOC among results[].document
curl -s -X POST "$API/api/search/documents" -H 'Content-Type: application/json' \
  -d "{\"criteria\":{\"document_filters\":{\"year_min\":$YEAR,\"year_max\":$YEAR},\"chunk_filters\":{\"languages\":[\"$LANG\"]}}}"
                                                                         # DOC among items[].document.id
```

`HIDDEN` must not appear in any search either. If `DOC` is missing from vector or hybrid
search only, check step 6; from the document search with a chunk filter, step 8.

### Run record

Post it on the issue of the import (not in these docs), with the reports attached or linked:

```markdown
**Import run:** INPUT (files, size, source and version) → TARGET (endpoint, collections), by WHO, DATE

- Authorization: link
- Backup: id or offline copy note
- `haveVector` audit: date, target, vector, report link (new or previous)
- Models: embedder (config, model), chunk_titles (catalog, model, prompt hash), classifier (config, provenance, fingerprint)

| Step | Command (mode) | Exit | Counts | Notes |
| --- | --- | --- | --- | --- |
| 2 chunk_ingest | check / write / check | | new, append, replayed, rejected, blocked; documents listed | |
| 3 metadata_sync | report / apply | | resolved, unresolved, libraries inferred | |
| 4 chunk_year, chunk_document_public | write / check | | documents verified, chunks updated, missing documents, failures | |
| 5 chunk_titles | check / write | | selected, titled, deferred, failed | |
| 6 embedder | check / run / check | | selected (vs. chunks inserted), embedded, empty inputs | broader selection authorization |
| 7 classifier | check / run / check | | selected (vs. chunks inserted), classified, left UNPROCESSED | broader selection authorization, affected-document tracking |
| 8 chunk_summaries | write / dry-run | | never computed, changed, unchanged, written, failed, missing documents | separate refresh for documents affected outside the import, if needed |
| 9 import_status | report | | incomplete per stage, gaps, index sampled / missed | |
| 10 API sample | | | documents checked | |

- Failures and their handling:
- Remaining work (with issues):
```

## After an interruption

For an ordinary interruption with unchanged input, rerun the step without deleting or
repairing anything first. Some take a new file name, as the table says; `chunk_ingest` takes
the same `CHECKPOINT` and the original input.

If `chunk_ingest` stopped with `InputChanged` (exit 2), earlier pages remain stored. Preserve
the checkpoint and its sidecars. Restore the original input files at their recorded paths,
matching `CHECKPOINT.inputs.jsonl`, before resuming the same checkpoint. If the original input
cannot be recovered or must change, stop and review the already stored pages and a new input
plan; that new input needs new reports and a new checkpoint. Do not edit the checkpoint or
its recorded hashes to force a resume.

| Step | Running it again |
| --- | --- |
| 2 `chunk_ingest --write` | the same command with the same `CHECKPOINT` resumes and retries `blocked` documents |
| 3 `metadata_sync --apply` | writes only where the stored values still equal the report's; a new `--report` plans the rest |
| 4 `chunk_year`, `chunk_document_public` | the same command with the same checkpoint and document list resumes and retries failures; a finished checkpoint is refused, so a new pass takes a new name. Only differing chunks of the listed documents are written |
| 5 `chunk_titles` | the same command with the same `--documents-from` list selects the listed documents' chunks still untitled (no checkpoint) |
| 6 embedder | recheck and confirm the authorized selection; selects eligible chunks still without the vector, also outside the import |
| 7 classifier | recheck and confirm the authorized selection; selects eligible chunks still `UNPROCESSED`, also outside the import |
| 8 `chunk_summaries` | run it again with the same document list and a new report: it recomputes only the listed documents' summaries and writes only changed or previously uncomputed summaries |
| 9 `import_status` | read-only; a new report file name |
