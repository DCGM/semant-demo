# Data maintenance

Reviewed, explicitly run commands that audit or correct stored data. Nothing here runs at
application startup, during requests or as part of a deployment.

The commands live in `semant_demo_backend/semant_demo/maintenance/` and run from
`semant_demo_backend/` with the repository `.venv`. Each module docstring (`--help`) is the
authoritative reference for its options, report fields and refusal rules; this page gives
the purpose, the safety requirements and the usual sequence. Detailed notes and the dated
2026 run results are [archived](archive/data-maintenance-2026/RUN_RECORDS.md).

## Safety rules (all commands)

- The default mode only reads. Every write needs a separate, explicit step with
  `--confirm-endpoint HOST:PORT` equal to the configured `WEAVIATE_HOST` /
  `WEAVIATE_REST_PORT` (and to the endpoint recorded in the report or checkpoint).
- Verify the endpoint before running anything that writes. A name such as "test" does not make
  an endpoint safe; the deployed test Weaviate is shared by `test-main` and all PR previews.
- Writing to the shared test or production stores needs explicit authorization for that task.
  Practise on a copy of the development snapshot first (below).
- Back up first (`backup-filesystem` backup or an offline copy); `document_cleanup --delete`
  refuses to run without a verified backup id. Production also has daily scheduled backups
  (weekly full, incremental in between; ids `auto-…`, the newest in `last_status`):
  [Weaviate backup](../deploy/README.md#weaviate-backup-469). An incremental backup is a valid
  `--backup-id`; Weaviate restores it through its base backups.
- Run while nothing else writes the affected data (ingestion, metadata edits): the checks and
  the writes are not atomic. Checkpointed runs resume by running the same command again.
- Keep the reports, checkpoints and manifests; record outcomes (counts, backup ids, failures)
  on the GitHub issue or PR, not in these docs.

The scripts in `weaviate_utils/` are older standalone tools; several drop collections or
delete data (for example `delete_*.py`, `build_db/create_schema.py`) and connect to a
hard-coded or configured endpoint. The same rules apply.

## Chunk tag references (removed, #733)

The chunk tag audit (`chunk_tag_audit`) and its repair were removed with the chunk tag
references themselves ([ADR 0013](adr/0013-no-chunk-tag-references.md)). Existing stores keep
the `automaticTag` / `positiveTag` / `negativeTag` properties and references, inert; do not
clear or drop them without a separately reviewed issue. Earlier audits and repairs (#422) are
recorded in the [run records](archive/data-maintenance-2026/RUN_RECORDS.md).

## Documents without chunks (`document_cleanup`, #281)

Finds documents that no chunk references. `--audit CHECKPOINT` is read-only and resumable; it
writes `CHECKPOINT.candidates.jsonl`, the manifest of candidate UUIDs with their collection ids.
Collection membership does not protect a document; documents created less than
`--min-age-hours` (default 24) before the audit, failed lookups and documents with other
incoming references are never candidates.

```bash
python -m semant_demo.maintenance.document_cleanup --audit audit.json
python -m semant_demo.maintenance.document_cleanup --delete audit.json \
  --confirm-endpoint HOST:PORT --backup-id BACKUP
```

Set the actual endpoint and verified backup id before running; optional `--limit N` and
`--rate N` control the scope and load.
Deleting refuses to start unless the audit finished on the same endpoint and schema, the total
chunk count is unchanged (checked again before every batch) and `BACKUP` holds documents,
chunks and user collections. Each document is re-checked before deletion and read back after;
affected collections are verified at the end. A removed document is restored by importing its chunks
again with the same UUIDs ([`chunk_ingest`](#chunk-import-chunk_ingest-313)) and then its metadata
(`metadata_sync`); collection memberships are not restored automatically (the manifest lists them).

## Kramerius metadata sync (`metadata_sync`, #257)

Copies document metadata from the Kramerius PostgreSQL mirror (`meta_records`, maintained
by the `librarymetadata` project) to `Documents`. The field mapping is in
[DATABASE.md](DATABASE.md#document-metadata-from-the-kramerius-mirror).

**Source library only.** Each document takes values only from the mirror row of its own
library, `(id, library)`, never from another library's row. The library comes from, in order:
an approved correction (`--library-override`), a verified map (`--library-map`), chunk
start-page ancestry in the mirror (`--infer-library-from-pages`), the stored `library` (unless
`--distrust-stored`), and, for documents without page evidence, the mirror
(`--infer-library-from-mirror`). Among several candidate libraries, `--prefer-library-with-metadata`
and then `--library-priority` decide. Documents without a decidable library are `unresolved`.
`library` and `public` always follow the selected row; other values are filled when empty and
replaced only with `--overwrite`; nothing is cleared. `public` decides who can read the document
(#279, [ADR 0007](adr/0007-access-and-collaboration.md#corpus-document-rights-279-decided-2026-11-18)):
a sync that changes it to `false` (or leaves it without a value) removes the document from
unscoped Search, Explore, RAG, MCP and the corpus counts at once, while collections that hold it
can still read it. Review a sync's `public` transitions before writing it; never set `public`
to `true` to make documents searchable without checking the source library's rights.

Modes:

- `--report FILE` (default, read-only), with `--inferred FILE` to sample inferred libraries;
- `--add-library-property --confirm-endpoint HOST:PORT`: declares the text `library` property
  (a reviewed, additive schema change required by the writing modes);
- `--apply REPORT --confirm-endpoint HOST:PORT [--accept-incomplete]`: writes a reviewed report,
  only where the stored values still equal the report's, and reads them back;
- `--sync --confirm-endpoint HOST:PORT --checkpoint FILE`: plans and writes one page of 100
  documents at a time, resumable, with a manifest of unresolved and failed ids (#259).

A changed `yearIssued` reaches the search only after `chunk_year --write` (below).

**Chunk visibility (#793).** Where `Chunks.documentPublic` is declared, `--apply` and `--sync`
keep it in step with a changed `public`, failing closed: before writing a document that stops
being public they set its chunks to `false` and verify them (if that fails, the document is not
written and is retried); after a document is verified `public=true` they set its chunks to
`true`. A failure there leaves the chunks `false` (not searchable) and is listed in the manifest
or result as `chunks_pending` (exit 1); repair it with `chunk_document_public --write
--document-ids` ([below](#document-visibility-on-chunks-chunk_document_public-793)). Without the
property, only documents are written and the run says so.

Prerequisites: the PostgreSQL driver (`../.venv/bin/pip install "psycopg[binary]"`, not an
application dependency) and `KRAMERIUS_METADATA_DSN`, a SQLAlchemy URL such as
`postgresql+psycopg://librarymetadata_all@127.0.0.1:5888/librarymetadata_all` through an SSH
tunnel you are authorized to use. Keep passwords out of command lines and the repository; the
command only reads the mirror and never prints the password.

Known metadata limitations, including mirror rows without MODS metadata, are tracked
on [#259](https://github.com/DCGM/semant-demo/issues/259).

## Document page lists (`page_order`, #571)

Exports, read-only, each document's pages from the Kramerius mirror as JSON lines: page ids in
mirror `order`, the printed label (`number`), the page type and the stored image and PAGE XML
paths. The PAGE XML converter (#540), the page manifest (#541) and the page asset import
(#542) use it, because PAGE XML zips carry no page order.

The same document id often exists in several libraries, each with its own page ids. The
export takes the library whose page rows have real paths (neither empty nor the mirror's
`not_found` marker), preferring real PAGE XML paths. Supplied PAGE XML file names
(`--page-xml-dir`) and, with `--check-start-pages`, the chunks' `start_page_id` values
(read from the configured Weaviate) must belong to that library; otherwise the document is
reported as a conflict and no pages are exported. The start-page check reads every chunk of
the document (keyset paging on `order`, 1,000 chunks per query); when that read fails or is
incomplete (a chunk without `order`, 1,000 or more chunks sharing one `order`, a chunk count
that changed during the read), the document is `start_pages_unchecked`, also without pages,
never a passing check. Undecidable documents are `ambiguous`. Null or duplicate orders and
missing images or PAGE XML are reported, never fixed. The exit code is 1 when any document
was not exported.

The mirror's `page_xml_path` is often null although the archive exists (12 of the 14 example
documents in `./data`). With `--source-root DIR` (e.g.
`/mnt/matylda0/ihradis/digiknihovna_public`), pages of an exported document without a stored
path are looked up in `DIR/<library>/<document>.page_xml.zip`, for the chosen library only.
Every file name in that archive must be a page of the library; otherwise the document is
`page_xml_conflict` without pages. The pages it contains get it as `pageXmlPath`
(`page_xml_from_source_root`); a missing or unreadable archive is reported
(`source_page_xml_missing`, `source_page_xml_unreadable`) and nothing is guessed. Stored paths
are never replaced. This is the only place where archive paths are resolved; `page_import`
uses the exported paths as they are.

Memory does not grow with the corpus: page rows are read 100 documents per query, each JSON
line is written when its document is done (in input order, duplicates removed), and the
summary is kept as running counts. Only the document id list is held. With `--output` the
lines are written to `<output>.partial` and renamed when the run completes, so an interrupted
run leaves no complete-looking file.

Prerequisites are those of `metadata_sync` (the PostgreSQL driver and
`KRAMERIUS_METADATA_DSN`). The mirror is read in a read-only transaction; stored paths are
reported as stored, not checked on disk.

## Page layout files and anchors (`page_layout`, #540)

Converts PERO PAGE XML (`<document>.page_xml.zip` or `<document>/` folders) into one layout
file per page and a `layoutStart` anchor per chunk; the format and the matching rules are in
[PAGE_LAYOUT.md](PAGE_LAYOUT.md). It reads and writes only files: no database or network
access, and it writes nothing to any store. Give it the page lists from the `page_order`
export (#571) with `--page-order`; without them it uses the file names' order, which is
wrong for many documents, and says so. `--chunks` takes the chunks to anchor (JSON lines; the corpus import, `page_import`
below, passes the stored chunks directly); without it the regenerated chunks are anchored, which checks the
converter against itself. The chunking parameters (`--line-confidence`, `--min-chunk-chars`,
`--max-chunk-chars`) default to the legacy 0.6/768/1152 and are recorded in every output,
including each anchor line, so an import can check that anchors and page files belong
together. The output directory must be empty unless `--overwrite`; then each converted
document's page folder is replaced as a whole (no page files of an earlier page list stay),
other documents' folders are kept, and `chunks.jsonl`, `anchors.jsonl` and `report.json`
cover only this run's documents. The exit code is 1 when any
document failed or any non-empty chunk lacks an exact anchor; read `report.json`.

## Page scans, layouts and anchors for the existing corpus (`page_import`, #542)

Fills the page asset store (`PAGE_ASSETS_DIR`, [PAGE_LAYOUT](PAGE_LAYOUT.md#page-asset-store-and-reads-541))
and adds verified `layoutStart` anchors to the **existing** chunks. It never changes chunk
text, ids, order, positions, vectors, page fields or annotations. It also never re-chunks,
re-embeds or runs OCR. Two separate steps:

```bash
python -m semant_demo.maintenance.page_order --document-ids ids.txt --check-start-pages \
    --source-root /mnt/matylda0/ihradis/digiknihovna_public --output pages.jsonl
python -m semant_demo.maintenance.page_import assets --page-order pages.jsonl --assets-dir DIR --report assets.json
python -m semant_demo.maintenance.page_import anchors --check check.json --assets-dir DIR          # read-only
python -m semant_demo.maintenance.page_import anchors --write write.json --assets-dir DIR --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.page_import anchors --check check_after.json --assets-dir DIR    # expect exit 0
```

- **Inputs.** The `page_order` export names each page's scan (`imagePath`) and PAGE XML zip
  (`pageXmlPath`, resolved by `page_order --source-root` where the mirror lacks it); the files
  are read from there, so run on a machine where they are mounted. A page without
  `pageXmlPath` has no OCR and gets an empty layout. A named archive that cannot be read
  (missing, e.g. an unmounted share, or damaged) makes the document `page_xml_unavailable`:
  nothing of it is written, so its earlier layouts, manifest and anchor plan stay and a later
  `anchors --write` does not clear verified anchors. Rerun when the source is back.
  A document that was not exported (ambiguous, conflicting) is reported as `not_exported`.
  The chunking parameters default to the legacy 0.6/768/1152; they are recorded in the
  manifest and every plan line.
- **`assets`** writes only files, and reads the chunks read-only from the configured Weaviate
  (a document may have any number of chunks, read in queries of at most `QUERY_MAXIMUM_RESULTS`,
  #939). Per document, in input order, it runs the converter (#540) against the stored chunks, then
  per page:
  - makes the stored scan, a **derived viewing JPEG**, from the original source JPEG with the
    fixed import profile v1 (below). The originals stay in source storage, and a stored scan
    is never derived again from itself. The source must decode as a JPEG; otherwise
    `corrupt_image`;
  - writes the layout file, its pixel geometry scaled to the stored scan, when it differs;
  - makes a JPEG thumbnail (at most 256 px wide) from the stored scan when it is missing or
    older than the scan.

  **Import profile v1** (`page_import/scan_profile.py`, #594). The 10th percentile (linear
  interpolation) of the layout lines' `above + below` heights, in original pixels; lines
  without valid heights are ignored. Below 20 px keeps the original size; from 20 px the scan
  is reduced so the percentile becomes 18 px, at most 3 times in each dimension
  (`reduction = min(3, h10 / 18)`; aspect ratio kept, never enlarged). These values were set
  on 2026-11-04 instead of the issue's first proposal (24 px / 22 px). Lanczos resampling, then
  JPEG quality 85 with `optimize`, also for pages kept at their size and pages without usable
  heights (`image_no_heights`). The layout's `image` size, baselines, heights and word starts are
  scaled to the stored JPEG's integer size (rounded; baselines clamped to the image). Ids, text,
  order, chunk text, offsets and anchors are unchanged: anchors are verified on the original
  PAGE geometry before scaling. A page without a stored scan keeps the PAGE geometry. A page
  whose PAGE XML has no valid image size (`unknown_layout_size`) cannot have its geometry
  scaled, so its scan keeps the source's size and is only re-encoded. To change
  the profile, edit it there (and its `version`) and run `assets` again: every scan, layout and
  thumbnail is made again from the originals.

  **When a scan is made again.** `scans.json` next to the manifest (never served) records per
  page the source (path, size, modification time), the profile, the line-height percentile and
  the layout size it was made from, and the stored file's size and pixel size. A scan is kept
  untouched when all of them match; otherwise (also for scans stored by the import before #594,
  which kept the original) it is made again. A source that is missing or unreadable keeps the
  earlier stored scan, and the layout follows that scan.

  The manifest (what actually exists) and the anchor plan (`anchors.jsonl`: chunk id, a hash
  of the stored text, `layoutStart` or null with a reason) come last. Thumbnails need Pillow,
  from the development requirements (`requirements-dev.txt`). It is not an application
  dependency.
- **`anchors`** compares each plan with the stored chunks:
  - it writes only differing anchors (`set`), and clears anchors the plan no longer verifies
    (`clear`). Each write is a merge of `layoutStart` alone, then read back;
  - it skips chunks whose text changed since the plan (`text_changed`) and refuses a plan whose
    parameters differ from the manifest's. A skipped chunk keeps its stored anchor, which the
    viewer then shows as approximate, until `assets` is run again for its document (#593);
  - `--write` declares `Chunks.layoutStart` when it is missing (an additive schema change).
- **Resuming.** Both steps are simply run again with the same arguments and a new report
  name. Files are replaced atomically, so an interrupted page leaves no partial file;
  finished pages are skipped and unchanged chunks are not rewritten. No step is transactional
  across a document: until both steps are done, a document may have scans without anchors,
  which the viewer shows as text-only correspondence.
- **Reports.** `REPORT` holds the totals and is replaced after every document;
  `REPORT.documents.jsonl` has one line per document. They cover:
  - anchors per match level and reason;
  - scans resized, unresized (re-encoded at their size), kept, replaced, missing, corrupt,
    unreadable or failed (`image_derive_failed`), pages without usable heights, and missing
    PAGE XML;
  - per page the original and stored pixel size, bytes, line-height percentile and reduction
    (`scans` in the document line); in the totals the bytes and pixels of sources and stored
    scans (`image_source_bytes`, `image_output_bytes`, `..._pixels`) and their ratios
    (`imageBytesRatio`, `imagePixelsRatio`); the profile (`scanProfile`) in the header;
  - line-id problems and other converter warnings;
  - the page fields compared with the anchors (`start_page_id_differs`, `from_page_differs`,
    `outside_page_range`). These are **reported, never repaired** (decision on #542).

  `assets` exits 0 when every document was imported; `anchors` exits 0 when nothing is left
  to write and no chunk text changed.
- **Disk sizing.** The original scans are about 1.1 MB per page (up to ~5 MB); the stored scans
  are smaller (read `imageBytesRatio` of the report), plus 10 KB per layout file and 25 KB per
  thumbnail. The assets are regenerable and need no backup. The deployed stores are on the
  ZFS pool: `/mnt/zfs1/semant_demo_page_assets/test` (all test instances, mounted read-only by
  `docker-compose.app-test.yml`) and `/mnt/zfs1/semant_demo_page_assets/production`
  ([deploy/README](../deploy/README.md#page-asset-store-594)).
- **Browser cache after a re-import.** Scans and thumbnails are served with
  `Cache-Control: max-age=86400` under unchanged URLs (versioned URLs are #595), while layout
  files are revalidated. For up to a day a browser can show an old scan with the new layout's
  geometry (misaligned lines). Check a re-import in a fresh browser profile, or wait a day
  before visual acceptance. The documents' pages must be
  in the mirror and their files mounted; scans under paths that are not mounted are
  `missing_image`.
- **Verifying a run.** After `anchors --write`, `anchors --check` must exit 0 (nothing left to
  write, no changed text). Read the anchor totals of the `assets` report per document: most
  documents anchor every chunk exactly; a document with many `not_found`/`too_different`
  chunks usually has stored chunks made from another OCR or a page list that repeats pages,
  not a matcher fault (compare a stored chunk with `page_layout` output for the same pages;
  #591). Many `missing_image` pages under one path usually mean an unmounted share: mount it
  and run `assets` again. The expected numbers and the limitations are in
  [PAGE_LAYOUT.md](PAGE_LAYOUT.md#validation-on-real-material-546). To confirm that a write
  changed nothing but `layoutStart`, compare an export of the objects' properties and vectors
  before and after on the rehearsal copy.
- **Prerequisites.** `page_order` needs the PostgreSQL driver and a `postgresql+psycopg://`
  DSN (as for `metadata_sync`, above); a plain `postgresql://` DSN asks for `psycopg2`, which
  is not installed. On 32 documents (1,565 pages) `assets` took 80 s and 220 MB of memory,
  reading the sources over the network share; `anchors --write` took a few seconds.
- **Safety.** Follow the rules above for the `--write` step (endpoint, authorization,
  backup). The `assets` step writes to the asset directory only. Rehearse on a disposable
  copy first; record the results on the issue or PR.

## Document year on chunks (`chunk_year`, #153)

The search filters years on `Chunks.yearIssued`, a copy of the referenced document's
`yearIssued` ([SEARCH_FILTERS](SEARCH_FILTERS.md#4-applying-filters-in-search)). This command
keeps the copy equal to the document's: it sets missing years, replaces differing ones and
removes a chunk's year when its document has none. Chunks without exactly one existing
document and document years that are not whole numbers are listed in the manifest and left
unchanged. It reads only ids, years and the document reference; a write is a merge that keeps
text, vectors, references and other properties.

```bash
python -m semant_demo.maintenance.chunk_year --check check.json             # read-only
python -m semant_demo.maintenance.chunk_year --write write.json --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.chunk_year --check check_after.json       # expect exit 0
# one document list (chunk_ingest's CHECKPOINT.documents.txt)
python -m semant_demo.maintenance.chunk_year --write docs.json --confirm-endpoint HOST:PORT \
    --document-ids ids.txt
python -m semant_demo.maintenance.chunk_year --check docs_after.json --document-ids ids.txt  # expect exit 0
```

`--write` first declares `Chunks.yearIssued` (`int`, range index) when the collection lacks
it, an additive schema change through the alias's collection, then writes only differing
chunks and reads every page's writes back. An existing `yearIssued` without a range index is
refused before any write: its index settings cannot be changed in place, so it needs a separate,
reviewed schema or collection migration. Both modes are checkpointed and resumable (writes
that failed or did not read back are retried first); a finished checkpoint is refused, so every
new check or write takes a new checkpoint file name. A complete pass compares the chunk counts
that the search predicates find for several year ranges with those expected from the
documents; a check exits 0 only when nothing is left to write and every range matches.

**Document mode** (`--document-ids`, #909): reads the years of the listed documents and each
one's chunks through the `document` reference, writes them as the full pass does, then reads
the document's chunks again; a document is verified when nothing is left to write. The
checkpoint also holds a hash of the list (another list is refused) and the documents finished;
documents whose writes failed are retried first. It finds no chunks without a document and
compares no year ranges; the full pass does both. A document may have any number of chunks:
they are read in queries of at most `QUERY_MAXIMUM_RESULTS` (10,000), each leaving out by id
those already read (23,009 chunks in 2.2 s on a copy of production). A listed document that
does not exist is listed in the manifest (`missing_document`) and makes the exit code 1.
`--limit` applies to the full pass only.

Run it on every store before deploying the chunk-year search (a store without the property
answers year-filtered searches with an error), and again after ingesting chunks or changing
document years (for example after `metadata_sync`) until ingestion keeps the copy itself
([#313](https://github.com/DCGM/semant-demo/issues/313)); after an import, the document mode
with the import's list is enough.

## Document visibility on chunks (`chunk_document_public`, #793)

Unscoped search, RAG and Explore select chunks with `Chunks.documentPublic == true` instead of
filtering through the `document` reference to `Documents.public`, which cost about 1.4 s per
query on 8.3 million chunks (#789). The flag is derived from the document's `public` and fails
closed: `true` only for a chunk with exactly one existing document whose `public` is exactly
`true`; `false` for a restricted or unknown document, a chunk without a document (also one whose
document was deleted: Weaviate resolves no dangling reference), or with several documents
([DATABASE](DATABASE.md#collection-chunks)). A chunk without the value is not public.

```bash
python -m semant_demo.maintenance.chunk_document_public --check check.json             # read-only
python -m semant_demo.maintenance.chunk_document_public --write write.json --confirm-endpoint HOST:PORT \
    [--concurrency 16] [--rate N]
python -m semant_demo.maintenance.chunk_document_public --check check_after.json       # expect exit 0
# one document list (chunk_ingest's CHECKPOINT.documents.txt, metadata_sync's chunks_pending ids)
python -m semant_demo.maintenance.chunk_document_public --write docs.json --confirm-endpoint HOST:PORT \
    --document-ids ids.txt
```

- **Schema.** `--write` first declares `Chunks.documentPublic` (`bool`, filterable) through the
  alias's collection when missing: additive, no reindexing of vectors, no copy of other metadata.
  A property of another type is refused before any write.
- **Full pass.** Reads every document's `public`, then every chunk once in id order (ids, the flag
  and the document reference only). It writes only differing chunks (a merge of the one
  property), `false` before `true` within a page; the documents of chunks to become `true` are
  read again just before, and a document no longer public leaves them for the retry. Each page's
  writes are read back. Counts: `reasons` (`public`, `restricted`, `unknown`, `no_document`,
  `missing_document`, `several_documents`), actions `consistent`, `set` (no flag), `change`,
  and `stale_true` (chunks storing `true` that must not).
- **Checkpoint.** Resumable and idempotent like `chunk_year`: the cursor, the counts and the ids
  to retry; a rerun retries those first; a finished checkpoint is refused. `--rate` caps the
  writes per second, `--concurrency` the parallel writes.
- **Audit.** After a complete pass with nothing to retry it counts the chunks the search predicate
  finds (`documentPublic == true`, `== false`, all chunks) and compares them with the pass's
  expectations. **A check exits 0 only when nothing is left to write and `true + false == all`
  with the expected numbers**, which proves that every chunk has the flag. This is a full scan,
  not a sample; on production it reads 8.3 million chunks.
- **Document mode** (`--document-ids`): brings each listed document's chunks to its value through
  the `document` reference and verifies its counts (`sync_document`, also used by
  `metadata_sync`). It does not find chunks without a document; the full pass does.

Run the full `--write` while nothing else changes `Documents.public` or imports chunks (other
chunk writers, such as tagging or titles, only touch other properties and are kept by the merge).
Run it on every store before deploying a search that filters on the flag; a store without the
property answers such a search with an error.

**Rollout order** (#793, #789): declare and backfill (`--write`) → audit (`--check`, exit 0) →
deploy the application whose eligibility filters use the flag → benchmark (`db_benchmark`) →
enable the access policy. From the backfill on, `metadata_sync` and `chunk_ingest` maintain the
flag; run the audit again after other bulk changes to `Documents.public`.

## Chunk titles (`chunk_titles`, #575)

Generates a short title (the prompt asks for a heading, a noun phrase of at most 10 words, in
the excerpt's language, which it names when the chunk's language code is known; a reply over
20 words is refused) for chunks without one and writes only `Chunks.title`. **Run
it after `chunk_ingest` and `metadata_sync`:** the prompt uses the title of the chunk's document, and chunks of documents without a title are deferred
(`deferred_no_document_title`, exit 1) until a later run, or generated without it with
`--allow-missing-document-title` (for documents Kramerius has no title for; the command cannot
tell the two cases apart). It is independent of `chunk_year`, the embeddings (they use only
`text`), the classification and `chunk_summaries`.

**Documents that are not public** (`public` false or absent: restricted library documents and
private uploaded texts, #279, [#785](TEXT_UPLOAD.md)) are deferred (`deferred_restricted_document`,
exit 1) so that their text does not go to the model. `--include-restricted-documents` titles
them; use it only with a model the deployment may send that text to (a self-hosted one, such
as the shipped Ollama and vLLM configurations on the project's own servers).

```bash
python -m semant_demo.maintenance.chunk_titles --check \
    --models-config semant_demo/configs/chunk_titles_ollama.yaml
python -m semant_demo.maintenance.chunk_titles --write --confirm-endpoint HOST:PORT \
    --models-config semant_demo/configs/chunk_titles_ollama.yaml --limit 10000 --report titles.json
```

- **Model.** `--models-config` is required: a tier catalog declaring the `chunk_titles` feature.
  `configs/chunk_titles_ollama.yaml` uses the self-hosted `qwen3.5:9b` at the first `OLLAMA_URLS`
  endpoint; `configs/chunk_titles_vllm.yaml` a vLLM server through its OpenAI-compatible API (set
  its `base_url` and served `model`; `OPENAI_API_KEY` is sent to that server, so give it the
  server's key, never another provider's). The command reads only the model's answer and never
  parses its thinking (the format differs between models): the provider separates it. An Ollama
  tier sets `thinking: off` or `separate` (the shipped file: `off`); a vLLM server runs a
  thinking model with its `--reasoning-parser` or with thinking off (the catalog cannot switch
  it per request, [#585](https://github.com/DCGM/semant-demo/issues/585)), and with a
  `--max-model-len` of at least `max_input_tokens + max_output_tokens`. Thinking left in the
  answer is refused as `invalid_output`. Copy either file for another model. The
  application's `llm_models.yaml` does not declare the feature, so a run never uses the
  application's paid tiers by default; doing so needs authorization for that run. Both modes
  check the catalog and the provider settings before anything else, without a model call;
  `--check` makes no model calls at all.
- **The store is the state.** A chunk with a non-empty `title` is done; an untitled chunk is
  selected again by the next run. Nothing else is kept between runs (no checkpoint): an
  interrupted run, a failed model call, an invalid reply or a failed write is taken up by running
  the command again, which may generate a few titles again.
- **Selection.** By default every chunk without a title, whichever way it was added: a pass over
  all chunks in id order that checks the stored title in the command (no filter on `title`,
  which the `word` tokenization of production's `Chunks.title` refuses for an empty value). On a
  store with older untitled chunks (the backlog,
  [#87](https://github.com/DCGM/semant-demo/issues/87)) the default covers them too, so use it
  only for a deliberate backlog run and read the selection size from `--check` first.
  `--documents`/`--documents-from FILE` (one id per line; a document of any number of chunks,
  #937) and `--chunks`/`--chunks-from` narrow the selection. **After an import, pass the import's
  list** (`--documents-from CHECKPOINT.documents.txt`,
  [runbook](INGESTION_RUNBOOK.md#5-chunk-titles-chunk_titles)), so that the run titles only the
  imported documents' chunks (#956; the default without a list, #596, would title the backlog
  too); `--regenerate` (explicit
  selection only) also replaces existing titles. Chunks that have a title are otherwise skipped,
  so a rerun makes no model calls. If a per-chunk marker of completed stages is introduced
  ([#590](https://github.com/DCGM/semant-demo/issues/590)), the default may select by it
  instead.
- **Bounded runs.** `--limit N` counts only the chunks to title (the model calls); titled,
  deferred and reported chunks are passed over. The run stops before the first chunk beyond the
  limit and reports `next_after`, the last chunk it examined. Continue with `--after` that id:
  successive bounded runs then walk the store, and chunks that keep failing do not take the
  limit of every run. A run without `--after` starts from the beginning and tries the failed
  chunks again. The exit code of an `--after` run covers only the rest of the selection, so the
  last bounded run can exit 0 while a chunk that failed in an earlier one is still untitled.
  Finish with one `--check` without `--after` and `--limit`: it exits 0 only when every
  selected chunk has a title; otherwise run `--write` again without `--after`.
- **Writes.** A merge of `title` alone, read back per page; the schema is never changed (a store
  without `Chunks.title` is refused). Invalid replies (empty, several lines, too long), failed
  calls and failed writes are never written as titles: they are reported and the chunk stays
  untitled.
- **Summary and exit code.** The summary (stdout, JSON) holds the run's provenance (prompt
  version and hash, model, catalog and its hash), `complete`, `next_after`, the counts (also per
  chunk language) and the model usage. `--report FILE` also writes it to `FILE` at the end of
  the run, and the reported and failed chunks (id, status, reason, document ids; never text or
  titles) to `FILE` with the suffix `.chunks.jsonl` (`titles.json`: `titles.chunks.jsonl`),
  one JSON line each as they occur. The run keeps only their counts, so its memory does not
  grow with a large deferred backlog. A run that did not finish leaves no summary file, and the
  lines written so far stay. Exit 0 only when the selection was
  scanned to its end and every selected chunk has a title (a check: nothing to title); 1 when
  the limit stopped the run or a chunk was deferred, reported or failed; 2 when refused.

The older export-based scripts in `weaviate_utils/generate_text_chunk_titles/` (#80) were
retired: they rewrote `order` and changed the schema.

## Document chunk-value summaries (`chunk_summary_schema`, `chunk_summaries`, #529)

Document browsing and Analytics apply chunk filters (chunk language, classifications) per
dimension: a document matches when, for each filter, some chunk of it has one of the values
([EXPLORATION](EXPLORATION.md#shared-criteria-and-matching)). They read summaries on
`Documents`, never the chunks: `chunk_<dimension>` (`text[]`, `field` tokenization, so values
match whole) holds the distinct values of the document's chunks for `language` and each
classification of `TASK_CLASSES`, and `chunk_summaries_computed_at` (`date`) when they were
last written. The summaries describe the document; they do not say that values occur
together on one chunk.

```bash
python -m semant_demo.maintenance.chunk_summary_schema                       # read-only check
python -m semant_demo.maintenance.chunk_summary_schema --apply --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.chunk_summaries --dry-run dry.json          # read-only
python -m semant_demo.maintenance.chunk_summaries --write write.json --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.chunk_summaries --dry-run dry_after.json    # expect exit 0
# one document list (chunk_ingest's CHECKPOINT.documents.txt)
python -m semant_demo.maintenance.chunk_summaries --write docs.json --confirm-endpoint HOST:PORT \
    --document-ids ids.txt
python -m semant_demo.maintenance.chunk_summaries --dry-run docs_after.json --document-ids ids.txt  # exit 0
```

- **Schema.** `chunk_summary_schema --apply` adds the missing properties to the collection
  behind the alias (an additive schema change) and is repeatable. A property already declared
  differently (e.g. word-tokenized) is refused before anything is added; it needs a separate,
  reviewed migration.
- **Recomputation.** `chunk_summaries` reads every chunk once (ids, the dimension values and the
  document reference; no text or vectors) and keeps one bit per (dimension, value) per
  document, so memory grows with the documents, not the chunks. It then **replaces** the
  summaries of every document that was never recomputed or whose summaries differ, removing
  values that no longer occur (a document without chunks gets empty ones), sets the
  recomputation time to the start of the run and reads each page of writes back. A document
  whose summaries are unchanged is not written (#909), so its update time and
  `chunk_summaries_computed_at` keep saying when it last changed; when it was last checked is
  in the run's report. `--dry-run` compares without writing (`never_computed`, `changed`,
  `unchanged`). Chunks without exactly one document, and documents whose write failed, are
  listed in the manifest. An interrupted run is simply rerun (with a new report); a rerun over
  unchanged chunks reports every document `unchanged`. `--write` refuses a store without the
  properties.
- **Document mode** (`--document-ids`, #909): reads only the listed documents and each one's
  chunks through the `document` reference, and compares and writes them as the full pass does.
  Summaries depend only on the document's own chunks, so after an import the import's list is
  enough. It finds no chunks without a document. A document may have any number of chunks, read
  as in `chunk_year`'s document mode. A listed document that does not exist is listed in the
  manifest (`missing_document`) and makes the exit code 1.
- **Staleness.** There is no write-time or incremental synchronization: after ingesting,
  deleting, editing or classifying chunks, the summaries are stale until the next run, and
  responses carry no staleness warning (accepted on #529). A document never recomputed has no
  summaries and matches no chunk filter; a store without the properties answers chunk filters
  on document endpoints with 422.
- **Timing.** On the test-owned Weaviate (local Docker, 2026-11-01;
  `tests/integration/test_chunk_summary_benchmark.py`), 150,000 synthetic chunks of 5,000
  documents were read at about 4,800 chunks/s and the documents written and read back at about
  450/s. At that rate the production store (about 8.3M chunks, 300,000 documents) would need
  roughly 30 minutes for the chunk pass and 11 for the writes; a production run needs explicit
  authorization and a reviewed plan.

## Annotation migration (`annotation_migration`, #327)

Copies the spans of the legacy single-tenant `Span` collection into the multi-tenant
`Annotation` collection, one tenant per user collection, keeping every span's UUID, tag,
anchor chunk, offsets, type and AI metadata ([DATABASE.md](DATABASE.md#collection-annotation-multi-tenant-327)).
A release with #327 reads and writes **only** `Annotation`: deployed on a store that was not
migrated, it shows no annotations and cannot save any (startup logs an error). The legacy
collection is only read and stays unchanged for rollback.

```bash
python -m semant_demo.maintenance.annotation_migration backfill --state dry.json          # read-only
python -m semant_demo.maintenance.annotation_migration backfill --state run.json --execute \
  --confirm-endpoint HOST:PORT --offline-backup /path/of/the/copy    # or --backup-id BACKUP
python -m semant_demo.maintenance.annotation_migration verify --report verify.json        # read-only
```

The dry run is the inventory: legacy and per-collection counts (`would_copy`,
`anchor_not_in_collection`), skipped records by reason (no or several tag/chunk references —
Weaviate 1.40 returns no reference to a deleted object, so spans of deleted tags or chunks
appear here —, tags without exactly one collection, chunks without a document, unknown types,
offsets that are not `0 <= start < end`) with their ids, and the tag inventory. Skipped spans
are never assigned to a guessed collection; review them before the cutover.

`--execute` creates `Annotation` when missing and the tenants it needs, inserts only spans
absent from their tenant (a differing copy is a reported `conflict`, never overwritten), saves
its cursor after every batch and resumes from `STATE`; run the same command again after an
interruption. `verify` compares every valid legacy span with its copy and lists the tenants'
spans without a legacy original. The module docstring (`--help`) is the reference.

### Cutover of a store still on `Span`

Production and the shared test store were migrated in October 2026 (records on #327); this is
the procedure for any other store that still holds annotations only in `Span`, such as one
restored from an older backup. Needs explicit authorization for the store. The deployed Weaviate instances enable the
`backup-filesystem` module (`--backup-id`); an offline copy of the data directory, or an
existing backup recorded with `--offline-backup`, also qualifies. Production serves `Chunks`,
`Tag`, `Documents`, `UserCollection` and `Span` as aliases of `*_test` collections: the
backfill creates `Annotation` itself (no alias), with its `text_chunk` reference targeting the
collection behind `Chunks`, since Weaviate refuses a reference to an alias.

1. Before the pause, on the running store: `backfill --state dry.json`. Review the skipped records, the tag inventory
   and the counts; expect the pause to take about as long as the dry run plus writing (the
   rehearsal wrote ~16,000 spans/s into existing tenants and created ~16 tenants/s).
2. **Write pause:** identify the target store and stop every app instance that uses it, and
   check that they are stopped. The `./update.sh` commands in these steps are the production
   examples (`app-down`, `database-down` act on the `semant-demo` project only); the shared
   test store is used by `test-main` and every PR preview and is stopped with
   `test-database-down`, and a separately restored store needs its own commands. Topicer and maintenance commands
   must not write either. The release with #327 must not be started before the backfill
   finished: until then it cannot read annotations, and once `Annotation` exists it writes there.
3. Back up the target store: stop its Weaviate (production: `./update.sh database-down`), copy
   its data directory, start it again, and record where the copy is.
4. With the new release's code (its image or a checkout with its `.venv`) and `WEAVIATE_*` set
   to the store: `backfill --state run.json --execute --confirm-endpoint HOST:PORT
   --offline-backup PATH`, until it exits 0 (`failed` and `conflict` empty).
5. `verify --report verify.json` must report no `missing`, `different`, `target_only` or
   `orphan_tenants`.
6. Deploy and start the new release. Check the document view (annotations, AI suggestions,
   approve/reject), collection statistics and a span discussion.
7. Keep `Span`, the copy, the state and the reports; record counts, the copy
   and the outcome on the issue.

**Rollback.** Before any annotation was written in the new store, redeploy the previous
release: it reads `Span`, which the migration did not change (`Annotation` can stay; the old
release ignores it). After writes in the new store, switching back would lose them: run
`verify --report`, which lists the spans created (`target_only`), changed (`different`) and
deleted (`missing`) since the cutover, and reconcile them into `Span` in a separately reviewed
step (no tool is provided), or roll forward. Restoring the offline
copy also returns to the pre-migration state, losing every later write in all collections.

**Rehearsed** on disposable Weaviate 1.40.1 (2026-10-18; `tests/integration/test_annotation_migration.py`
and a command-line run on a bind-mounted store): dry run, refusal without a backup, execute,
idempotent rerun, interrupted and resumed backfill, conflicts, verify before and after
application writes, an offline copy of a migrated store with active and inactive tenants
(restored with their statuses and spans), and the pre-migration copy as rollback target. The
dry run of step 1 gives a store's own counts and inventory time; the write itself takes longer
and was not measured at production size.

## Chunk positions and word counts (`chunk_positions`, #463, #756)

Annotation text, context and positions are derived from the anchor chunk's stored position
in its document (`Chunks.startChar`, `startWord`, `wordOpenAtStart`,
[DATABASE.md](DATABASE.md#collection-chunks)) and the chunks next to it, never from the whole
document. Chunks without positions leave every new or moved annotation on them with failed
derived data (`derive_annotation`), so run this command on a store before deploying #463 there.
New chunks get their positions when they are inserted ([`chunk_ingest`](#chunk-import-chunk_ingest-313),
which needs this backfill done first: it continues from the stored tail).

With `--word-counts` the same command also checks and fills `Chunks.wordCount` (#756), the
words that start in each chunk, whose sum is the document's word count (#755). Without it, it
handles the positions alone, as before #756: it neither reads, declares nor writes `wordCount`,
and an undeclared `wordCount` does not affect the exit code, so a positions repair (e.g. before
an import) never turns into a corpus-wide migration. Filling the word counts is a migration of
its own that needs separate operator approval. Nothing needs them yet, and the backend starts
without them. Chunks inserted while the property is declared get it from the upload or the
import; chunks inserted before are filled by the next `--write --word-counts`.

```bash
python -m semant_demo.maintenance.chunk_positions --check check.json             # read-only
python -m semant_demo.maintenance.chunk_positions --write write.json --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.chunk_positions --check check_after.json       # expect exit 0
# the word counts, separately approved:
python -m semant_demo.maintenance.chunk_positions --check words.json --word-counts
python -m semant_demo.maintenance.chunk_positions --write words_write.json --word-counts --confirm-endpoint HOST:PORT
```

It goes through the documents in id order; for each one it counts the chunks and their least
and greatest `order`, reads the chunks in windows of 200 orders (order, text, positions and, with `--word-counts`,
word counts; never vectors), and computes them in order with the shared calculator
(`features/documents/positions.py`, the one the import and the upload use). The word counts
need the text: the stored `startWord` differences cannot give a document's last chunk and are
themselves checked by this pass. Only a fully valid document is written, and only the values
its chunks lack:

- `consistent` / `missing`: every chunk stores the computed position (and word count) / some
  store no position (or no word count) (written; counted in `chunks_missing` and
  `word_counts_missing`);
- `conflict`: a chunk stores a different or partial position (or a different word count) —
  reported with the first such chunk, nothing of the document written, never overwritten;
- `nonconsecutive`: a gap or a duplicate `order` — reported, nothing written; such a document
  violates the text model and is not renumbered or split (non-append resegmentation is
  [#354](https://github.com/DCGM/semant-demo/issues/354));
- `no_chunks`: a document without chunks ([#281](https://github.com/DCGM/semant-demo/issues/281)).

`--write` first declares the missing properties (`startChar`, `startWord` `int`;
`wordOpenAtStart` `boolean`; with `--word-counts` `wordCount` `int` without filter and range
indexes, since it is read and summed, not filtered on), an additive schema change through the
alias's collection that rebuilds no index; a handled property declared with another type is
refused before any write. A write is a merge of these properties alone: text, references, vectors, memberships and
annotations are not touched,
and annotations are neither rewritten nor re-embedded (on documents with consecutive orders
their #328 positions are already the absolute ones). Written positions are read back. Both
modes are checkpointed per page of documents and resumable (documents whose read or write
failed are planned again first); a finished checkpoint is refused. Reported documents go to
`CHECKPOINT.manifest.jsonl`. A complete pass compares the chunks reached through documents
with all chunks of the collection (`chunks_not_reached`: chunks without a valid `document`
reference are not positioned). Exit 0 only when every chunk was reached and stores its
computed position (and word count), nothing is left to retry and no document was reported.
A checkpoint records whether the run handles word counts; resuming it with the other setting
is refused. A checkpoint of a run from before #756 resumes without `--word-counts` only (it did
not check the word counts of the documents before its cursor).

Throughput, measured with `tests/integration/test_chunk_word_count_benchmark.py` (a local
Weaviate 1.40.1, 200 synthetic documents of 50 chunks of 600 characters, positioned and without
`wordCount`, `--word-counts`, default concurrency 8): `--check` about 5,500 chunks/s, `--write`
about 700 chunks/s (one merge per chunk, read back). These are lower bounds on the time, not
estimates: the benchmark collection has no vectors and none of the indexed properties of the
production `Chunks`, while a merge rewrites the whole stored object, vectors included, so a
production write is slower and grows the store's disk temporarily. On millions of chunks a
check takes minutes and a write hours or more; measure time and disk use on a copy of the
target before scheduling it.

Procedure on a shared store (authorized per task): back up, stop every writer of chunks (no
import, no backend writing annotations during `--write`), rehearse on a copy of the
development snapshot and compare its counts with a `--check` of the target, run `--check`,
`--write`, then `--check` again with a new checkpoint, and restart the backend: it reads the
positions only when `Chunks` declares them at startup (`bootstrap.detect_chunk_positions`).
Record counts, reported documents and the backup id on the issue. A development store seeded
before #463 or #756 is completed by the same command, or by `make dev-reset`.

## Chunk classification status (`classification_provenance_schema`, #590)

`Chunks.classification_provenance` (`text`, `field` tokenization, filterable) says whether a
chunk still needs classification: `UNPROCESSED` on every chunk that
[`chunk_ingest`](#chunk-import-chunk_ingest-313) inserts, the classifier's model/version
identifier once the chunk is classified. Chunks stored before the property was declared have
no value and are never selected for classification: declaring it rewrites no chunk, so it needs
no backup. A read-only pass over production on 2026-11-10 found no chunk with a missing
classification field, so no existing chunk needs marking; marking chunks `UNPROCESSED` later
would be a separate, explicit step.

```bash
python -m semant_demo.maintenance.classification_provenance_schema           # read-only check
python -m semant_demo.maintenance.classification_provenance_schema --apply --confirm-endpoint HOST:PORT
```

- `--apply` adds the property to the collection behind the alias (Weaviate adds properties only
  by the collection's name, not through an alias) and is repeatable. A property already declared
  differently (another type, tokenization or filter index) is refused before anything is added;
  it needs a separate, reviewed migration.
- Exit code 0 when the property is declared as expected, 1 when the check finds it missing, 2
  when refused.
- Run it once before the first chunk import into a store: `chunk_ingest` refuses a store without
  the property.

## Entity and mention collections (`entity_schema`, #944)

Creates the corpus-wide `Entity` and `Mention` collections
([DATABASE.md](DATABASE.md#collections-entity-and-mention-944)) and the import record `EntityImport`
([#945](#peoplegator-snapshot-import-entity_import-945)) in an existing store and declares the
[identity lists](DATABASE.md#identity-lists-entityids-995) `Documents.entityIds` and
`Chunks.entityIds` (#995). Additive only: it creates whichever of them is missing, empty, and
changes no other collection, property or object, so it needs no backup. Until it has run, the
application starts normally and the entity endpoints answer as for a store without entities
(startup logs a warning). No restart is needed afterwards: until both `Entity` and `Mention`
exist the application checks for them again on every entity request, and from then on keeps them
as present (hence the restart after a rollback, below).

```bash
python -m semant_demo.maintenance.entity_schema           # read-only check
python -m semant_demo.maintenance.entity_schema --apply --confirm-endpoint HOST:PORT
```

- Repeatable: applying again creates nothing. An existing `Entity`, `Mention` or `EntityImport` is refused before
  anything is created when it lacks one of the properties, declares one differently (type,
  tokenization, indexes, text analysis), is multi-tenant or has a vectorizer module; so is an
  `entityIds` declared differently. Each needs a separate, reviewed migration.
- A development store that got the collections from a draft of #988 (with `mergedInto` or
  `linkState`) is refused too. Nothing has filled them yet, so check that they are empty, delete the
  two and apply again.
- Exit code 0 when everything exists as expected, 1 when the check finds something missing, 2
  when refused.
- A store that has `Entity` and `Mention` from before #945 gets only `EntityImport`.
- Rollback: delete the three collections, then restart the application: it keeps them as present
  once it has seen them. `entityIds` cannot be removed from a collection. Empty it first if it
  was filled: delete all mentions, run `entity_ids --write`, then delete the collections.
- New test stores create them with the rest of the schema (`tests/weaviate_store.py`); the legacy
  `weaviate_utils/build_db/create_schema.py` does not and points here.

## Identity lists (`entity_ids`, #995)

`Documents.entityIds` and `Chunks.entityIds` list the identities mentioned in a document and in a
chunk, for filtering; they are derived from `Mention` alone
([rules](DATABASE.md#identity-lists-entityids-995)). The PeopleGator import (#945) rebuilds the lists of
the documents it replaces; this command checks them and rebuilds them by hand: for existing
data and to recover from an interrupted import.

```bash
python -m semant_demo.maintenance.entity_ids --check check.json                 # read-only
python -m semant_demo.maintenance.entity_ids --write write.json --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.entity_ids --check check_after.json           # expect exit 0
# only some documents (one UUID per line)
python -m semant_demo.maintenance.entity_ids --write docs.json --confirm-endpoint HOST:PORT --document-ids ids.txt
```

- **Schema.** Declare the properties with `entity_schema --apply` first; without them both modes
  are refused (exit 2) before anything is written.
- **Scope.** The listed documents, or every document that has a mention or a nonempty list of its
  own. Finding the latter passes once over the document ids of all mentions and once over the lists
  of all documents (no chunks, no text). Chunk lists are found through their document, because the
  rebuild keeps a document's list nonempty whenever one of its chunks has a list (below). A list
  written on a chunk by anything else while its document's list is empty is found only with
  `--document-ids`, and one on a chunk without a document not at all.
- **Writing.** Replaces only the lists that differ, also emptying one that should be, and reads them
  back. A merge of the one property: text, vectors, references and other properties are kept. A
  nonempty document list is written (and read back) before the chunk lists, an empty one only after
  the chunk lists have read back; when the first step fails, the second is not done. So a rebuild
  that stops halfway, even followed by deleting the document's mentions, leaves its chunk lists
  findable. Run it while nothing else writes mentions or chunks.
- **Report** (a new file name for each run): `REPORT` holds the endpoint, the collections and the
  counts, and is replaced after each page of 100 documents; every document that did not end
  `consistent` is a line of `REPORT.manifest.jsonl`, appended as its page finishes, with the reason:
  - `differs` (check), `written` (write);
  - `needs_import`: a mention does not match the document's current text, or a position is
    missing. The lists are **left as they are**, because old offsets would name the wrong chunks:
    import the document's mentions again (`chunk_positions` for missing chunk positions), then rebuild;
  - `missing_document`: mentions of, or a listed id of, a document that does not exist;
  - `failed`: a read or write failed. Run the same again (with a new report): it writes only what is
    still missing.
- Exit code 0 when every list is as derived, 1 when something differs, failed or was reported, 2
  when refused (also for an existing `REPORT` or `REPORT.manifest.jsonl`).

## PeopleGator snapshot import (`entity_import`, #945)

Imports the identities and the exactly located person mentions of a versioned PeopleGator snapshot
into `Entity` and `Mention` ([DATABASE.md](DATABASE.md#collections-entity-and-mention-944)) for
explicitly listed documents. PeopleGator runs outside semANT; there is no synchronization and no
local editing: a newer snapshot is imported the same way and replaces what the same source
imported into the same documents. Development and test stores only for now; corpus-scale and
production imports are #87.

```bash
# read-only: plan per document and audit of earlier imports (exit 0: everything importable, nothing stale)
python -m semant_demo.maintenance.entity_import --check check.json --source peoplegator:tb-local-v3 \
    --snapshot SNAPSHOT --manifest manifest.json [--document-ids ids.txt]
# import (needs entity_schema --apply first)
python -m semant_demo.maintenance.entity_import --write write.json --confirm-endpoint HOST:PORT \
    --source peoplegator:tb-local-v3 --snapshot SNAPSHOT --manifest manifest.json --document-ids ids.txt
# audit only: which earlier imports are stale or did not finish
python -m semant_demo.maintenance.entity_import --check audit.json --source peoplegator:tb-local-v3
# remove the mentions of documents whose text changed and that no snapshot fits
python -m semant_demo.maintenance.entity_import --write clear.json --confirm-endpoint HOST:PORT \
    --source peoplegator:tb-local-v3 --clear-stale --document-ids ids.txt
```

It reads the page manifests and layout files of the page asset store (`PAGE_ASSETS_DIR`), the
documents' chunks (text, positions, `layoutStart`; no vectors) and only the PAGE files and the
manifest of the snapshot; never the run's Pickle checkpoints. The snapshot is read **twice**: a
first pass over every covered document keeps only the identity values (below), and each document's
PAGE files are parsed again right before it is planned and dropped after, so memory grows with the
number of identities, not with the text (#1043).

- **Snapshot.** `SNAPSHOT/<documentId>/page_xml/<pageId>.xml`: PeopleGator's PAGE text mentions
  ([format at 33ccb72](https://github.com/LIBCAS/PeopleGator/blob/33ccb724bc690c700facf6c32b33d418d9bb0f82/docs/OUTPUT_FORMATS.md#page-text-mentions)),
  read as they are; the run folder is never written. A file's name is its semANT page id.
- **Manifest.** A small JSON file, written once for the snapshot and kept outside the run folder
  (the run's own manifest is free-form):

  ```json
  {"schema": "semant.entity-import-manifest", "version": 1,
   "source": "peoplegator:tb-local-v3",
   "identityInstance": "PeopleGatorApp 1f6bcdb (compose.dev.yaml), volume peoplegator-id3_postgres-data",
   "runId": "semant-run-2026-12-12",
   "producer": {"commit": "PeopleGator 8fe8b7e", "model": "...", "configuration": "files and digests",
                "runTime": "2026-12-12/13"},
   "documents": [{"documentId": "<uuid>", "inputFingerprint": "sha256:..."}]}
  ```

  `source` is the namespace of the identity ids (it must equal `--source`); `identityInstance` the
  identity database that minted them. A snapshot whose instance differs from the one recorded for
  earlier imports of the same `source` is **refused**: the same person would get two identities.
  Give another instance its own namespace or a fresh store. Nothing in the PAGE files identifies
  the instance, so the manifest must say it truthfully. `documents` are the documents covered.
- **Mapping.** One `Entity` per `peoplegator_id`, id uuid5 of `<source>:<peoplegator_id>`: `name`
  (the identity's, else the occurrence's), `description` (else `short_description`), `birthYear` /
  `deathYear` (the year of a `YYYY`, `YYYY-MM` or `YYYY-MM-DD` date that exists, else absent),
  `wikidataId` / `nkcrId` (`other_ids.wikidata_id` / `nlcr_authority_id`), `peoplegatorId`,
  `source`, `runId`; no aliases (OCR surface forms are noisy and the name variants come from the
  mentions). When occurrences disagree, the most frequent non-null value wins (one vote per
  occurrence, ties by the lower value), over **all documents of the snapshot**, so a partial import
  gives the same values as a full one; the report counts the conflicts. Only the identities the
  imported mentions link are written; none is ever deleted. One `Mention` per located occurrence,
  id uuid5 of `<source>:<documentId>:<documentStartChar>:<documentEndChar>`: `entityId` (empty when
  the occurrence has no `peoplegator_id` or no `page_identity`), `entityType`, the anchor chunk and
  offsets, text, contexts and positions as for an annotation, `yearIssued` and `documentPublic`
  (true only for `Documents.public` exactly true) copied from the document, `source`, `runId`.
  `confidence` is not copied. The page-local `mention_id` only groups the fragments of one
  occurrence: it is an export ordinal, different in another export.
- **Exact locations.** A fragment (page, line, code points of the line's text) is placed through
  the chunks whose `layoutStart` is `exact`, by the walk the frontend does from an anchor, and its
  text must equal the canonical text there (and the line's text must be semANT's). The fragments of a multipart occurrence become one
  mention when they follow each other in the text, separated only by a line or region separator,
  spaces or a hyphenation mark (at a chunk boundary, where chunks are joined without the separator, by
  spaces or a hyphenation mark alone). Everything else is **skipped, never placed approximately**, with
  one of these reasons in the report: `page_not_in_manifest`, `line_not_in_layout` (e.g. a line
  dropped for low OCR confidence), `duplicate_line_id` (the line's id occurs twice on its page), `no_exact_anchor`,
  `ambiguous_anchor` (the fragment is in the walk of an exactly anchored chunk whose walk overlaps another's
  on a line, e.g. chunks `Jan Jan` and `Jan Jan X` anchored at 0 and 4 of the line `Jan Jan Jan X`: chunks
  are disjoint in the text, so one anchor is wrong and neither chunk places anything; the report counts them
  as `ambiguous_chunks`), `fragment_text_mismatch`, `unsupported_span`,
  `incomplete_fragments`, `invalid_fragments`, `duplicate_span` (the same span as an earlier
  occurrence; the first is kept). A line break at a chunk boundary has no separator in the
  canonical text, so such a mention's text reads e.g. `vonPichler`.
- **Writing** (per document, in this order): a provisional `EntityImport` record (status
  `importing`, so the identity instance is known from the start), its identities (only those that
  differ), its mentions (those that differ; then this source's other mentions of the document are
  deleted), its identity lists (`entity_ids`), and last the `complete` record: source, identity instance,
  run and producer, input fingerprint, the **canonical-text fingerprint** (SHA-256 over its chunks
  in order as chunk id, `startChar`, text), `status` and the counts. A document with no mentions
  gets a record too, which tells it apart from one never imported. The same snapshot imported again
  writes no identities, mentions or lists; only each document's record is rewritten, with a new
  `importedAt`. A newer one updates links on the same mention ids, adds and removes mentions and
  clears stale list entries. Other documents and other sources are untouched.
- **Document outcomes.** `planned` (check) or `imported`, else not imported: `missing_input` (the
  snapshot does not cover it: never an empty replacement), `incomplete_input` (a page with a layout
  has no PAGE file or no layout file, or a PAGE file is unreadable, e.g. a line's `text_entities` is not an
  array of objects: never read as a page without mentions), `missing_document`, `no_pages` (no page manifest),
  `no_chunk_positions` (run `chunk_positions`), `no_exact_anchors` (it has mentions but no chunk is
  anchored exactly, or none is located and some are in no exactly anchored chunk: never an empty
  replacement), `blocked` (mentions of **another** source do not
  fit its current text, so its identity lists cannot be rebuilt; import or clear those first) or
  `failed` (a read or write failed; the other documents go on). A write is refused when `Chunks`
  does not declare `layoutStart`.
- **Audit** (`--check`): the listed documents or, without `--document-ids`, the snapshot's, every
  recorded one and every one with mentions of this source (found by one pass over all import records
  and one over all mentions, ids and source only: any number of documents). Records are read by id,
  100 documents at a time. It reports `stale` (the text or
  chunking changed since the recorded import, or the document no longer exists), `cleared`
  (stale and already cleared; reported only), `incomplete` (see below) and `outdated_copies` (the
  document's `public` or `yearIssued` changed after the import, so the mentions' copies differ:
  import it again, which rewrites them; visibility is not synchronized otherwise, #994).
- **Changed text.** Mentions are only valid for the text they were located in, and the application
  keeps returning a stale document's mentions until a write. Import a snapshot for it again (each
  fragment is checked against the new text), or, without a fitting snapshot, `--clear-stale` it:
  its mentions of this source are deleted, its lists rebuilt (unless the document is gone) and its
  record marked `stale`.
- **Interruptions.** Nothing is swapped atomically across documents. A write that stops leaves the
  documents it finished complete and the current one without a new record; the audit reports it
  (`incomplete`: a record still `importing`, mentions without a record or of another run, or lists
  not as derived). Run the same
  write again: each step is repeated and converges.
- **Report** (a new file name for each run): `REPORT` holds the endpoint, the manifest, the counts
  of documents, mentions and identities, the identity value conflicts and the counts of audit
  findings, and is replaced after each document; it does not grow with the documents. Each document
  (its mention and identity additions, changes and removals, the skipped mentions with page,
  `mention_id`, reason and name) and each audit finding is a line of `REPORT.manifest.jsonl`
  (`"kind": "document"` or `"audit"`), appended as it finishes. Exit code 0 when everything was (or
  would be) imported and the audit found nothing, 1 otherwise, 2 when refused: a missing collection
  (a write), another `--source` than the manifest's, another identity instance, another
  `--confirm-endpoint`, a write without `--document-ids` or an existing `REPORT` or
  `REPORT.manifest.jsonl`.

## Stored named vectors on chunks (`chunk_have_vector`, #805)

`Chunks.haveVector` (`text[]`, `field` tokenization, filterable, not searchable) lists the named
vectors stored on a chunk, so an embedder can select the chunks lacking one with
`haveVector contains_none([name])` (#560); `data_tools/embedder` does since #816 and refuses a
store without the property. `chunk_have_vector` declares the property if missing
and adds the name (default `Qwen3_Embedding_0_6B`) to every chunk that actually stores that
vector. It reads the vector of each chunk only to learn whether it is stored.

```bash
python -m semant_demo.maintenance.chunk_have_vector --check check.json [--limit N]   # read-only
python -m semant_demo.maintenance.chunk_have_vector --write write.json --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.chunk_have_vector --check check_after.json         # expect exit 0
```

- A chunk without the vector is left without the name and reported (`no_vector`): the embedder
  selects it. A chunk listing the name without the vector is reported (`listed_without_vector`)
  and left as it is.
- Other names already listed are kept. The write is a merge of the single property, read back
  per page. The checkpoint resumes and retries failed ids, like `chunk_year`.
- After a complete pass, the counts of `contains_any([name])`, `contains_none([name])` and all
  chunks are compared with the pass; exit code 0 only when they match, nothing is
  `listed_without_vector` and, for a check, nothing is left to set. 1 otherwise, 2 when refused.
- Run it while no embedder or import writes chunks: an update replaces the whole list.
- A property-only merge does not re-index the vectors: during the #793 and #805 runs (8.3 M
  merges each), the HNSW commit log and the compressed-vector segments gained no data. Each merge
  rewrites the whole object into `lsm/objects`, so that bucket grows by about its live size until
  the segment cleanup (`PERSISTENCE_LSM_SEGMENTS_CLEANUP_INTERVAL_HOURS`) rewrites it.
- Runs on 2026-11-19 (#805), without a separate backup (the nightly backup had run): the shared test
  store (3 260 chunks) and production (8 280 272 chunks, 2 h 34 min at about 890 writes/s). Every
  chunk stored the vector, so every chunk got the name; the checks afterwards exited 0. On
  production, the count right after the last write found more `contains_none` chunks than the
  collection held (8 759 358); a few minutes later it was 0, so the comparison counts again on a
  mismatch, and a selection should use a filtered fetch, not a count taken right after a bulk write.

## Chunk classification (`data_tools/meta_data_enrichment`, #590)

The offline classifier fills the classification fields of the chunks that await
classification. It is a standalone tool with its own YAML configuration and model
([README](../data_tools/meta_data_enrichment/README.md)), not a backend command.

```bash
cd data_tools/meta_data_enrichment
python run.py config.yaml --check                                 # read-only: what a run would select
python run.py config.yaml --confirm-endpoint HOST:PORT            # classify
```

- **Selection:** only chunks whose `classification_provenance` is `UNPROCESSED` (optionally
  narrowed by the config's `filters`). Chunks without a value and chunks already classified are
  never selected.
- **Documents that are not public** (`public` false or absent: restricted library documents and
  private uploaded texts, [#785](TEXT_UPLOAD.md)): selected when `include_restricted_documents`
  is true; unset, for a local model only, never for an API model (`APIModel`), whose provider
  would receive their text. Set it to true for an API model only when that provider is approved
  for this text (a self-hosted vLLM). The run summary's `restricted_documents` says which applied.
  Needs the collection's `document` reference.
- **Writes:** per chunk, only the mapped fields it is missing (absent, `null` or `[]`), and
  only when every one of them got a valid result (a non-empty list of the task's labels),
  together with `classification_provenance` = the config's `provenance` identifier, in one
  update. Existing non-empty values are never overwritten. A chunk that fails is not written
  and stays `UNPROCESSED`; running the command again retries it. No checkpoint: the status is
  the state.
- **Model identity:** `provenance` is required (`mmbert-multitask-2026-07-15` for the converted
  model, named by its earliest known copy) and must change with the model. It is not checked
  against the model; the run summary records the model's fingerprint (SHA-256 of the local
  model's files, or the API endpoint, model name and prompt hashes). Keep the summary with
  the run's record on the issue.
- **Refusals (exit 2, nothing written):** a `--confirm-endpoint` other than the configured
  endpoint, an invalid configuration, a missing collection, a missing or non-`text[]` mapped
  field, a missing or differently declared `classification_provenance` (the schema is never
  changed), a filter on a written field, a mapped task the model has no classes for.
- **Stop:** after `max_consecutive_failures` failed chunks in a row (e.g. an unreachable model)
  or `max_failures` failed chunks in the run (default 1000; their ids are excluded from every
  query). Reading has no offset, so `QUERY_MAXIMUM_RESULTS` does not limit a run.
- Exit code 0 when nothing selected is left `UNPROCESSED`, 1 when chunks remain, 2 when refused.
- The model runs where the config says (a local GPU model or an OpenAI-compatible endpoint):
  a run on a shared store, and the choice of the model, are authorized per task.

## Chunk import (`chunk_ingest`, #313)

The one supported way to add text chunks: append-only, into the **existing** collections. It
only inserts absent `Chunks` objects and, before the first chunk of a new document, an absent
`Documents` object without properties. It never updates or deletes an existing object and
only reads the schema (a missing collection, property or type is refused before any write;
the schema itself is #128). Every inserted chunk gets `classification_provenance=UNPROCESSED`;
both modes refuse a store without that property, so declare it first
([`classification_provenance_schema`](#chunk-classification-status-classification_provenance_schema-590)).
The status is not compared with the input: a chunk classified since its import still replays.

```bash
python -m semant_demo.maintenance.chunk_ingest --check check.json chunks/             # read-only plan
python -m semant_demo.maintenance.chunk_ingest --write write.json --confirm-endpoint HOST:PORT \
    --backup-id BACKUP chunks/                                                         # or --offline-backup NOTE
```

**Input.** One JSON object per line and chunk; files are read in sorted path order.

- Each input is a file or a directory, which stands for its `*.jsonl` files (not those of its
  subdirectories; the other entries are counted and skipped). Instead of a list file, give a directory
  of symlinks: it selects files from anywhere, and a large set does not hit the command-line length
  limit. A file named twice, also through a directory or a symlink, is read once; a missing file (a
  broken symlink too) or a directory without `*.jsonl` files is refused (exit 2).
- Required: `id` (chunk UUID), `document` (document UUID), `order` (int) and `text` (may be empty).
- Optional source fields, each only if `Chunks` declares it with that type: `start_page_id`, `language`
  (str), `from_page`, `to_page` (int), `end_paragraph` (bool). A chunk stored without
  `end_paragraph` reads as ending a paragraph (#798).
- Ignored and counted (`ignored_fields`), never written:
  - the document description of the old `db_insert_jsonl.py` format (`title`, `year`, `author`, `date`,
    `source`, ...);
  - precomputed vectors (`vector`, `vector_index`).
- Anything else rejects the whole document: an unknown key, a position property, an invalid value, a
  duplicate chunk id, or orders that are not consecutive in input order.

**Plan per document**, from what is stored (never from the checkpoint alone):

- `new`: no chunks stored. A missing document object is created empty, and the chunks get
  positions from the document start; the first order may be any integer.
- `append`: the input continues the stored chunks `s..m`; it may repeat their suffix `a..m`,
  which must equal what is stored, including the computed positions. Chunks after `m` get
  positions computed from the stored tail with the shared calculator
  (`features/documents/positions.py`), so their `order` is exactly the previous one + 1.
- `replayed`: everything is stored; nothing is written. Repeating a completed import inserts nothing.
- `rejected` (reported, nothing of the document is written):
  - `gap`, `before_start`;
  - `conflict` (another text, source field, position, document or order);
  - `nonconsecutive_store` (every stored order is checked: a duplicate cannot hide a gap);
  - `positions_missing` (run `chunk_positions --write` first);
  - `dangling_document`;
  - `invalid_input`.

**Writing.**

- Each chunk is inserted on its own: Weaviate's single-object insert refuses an existing id,
  while a batch insert would silently replace it. A chunk is read back before the next chunk of
  its document; documents are written in parallel (`--concurrency`).
- `--bulk` is for a **new store** whose chunk collection is empty at the start (refused otherwise,
  before any write):
  - it batch-inserts the chunks in rounds of one next chunk from each of up to `--batch` (800)
    documents of the page, each round read back before the next; a finished document leaves its
    place to the next document of the page;
  - documents are still created with single inserts, because a batch insert could replace an
    existing document with its metadata;
  - an interrupted bulk run is finished without `--bulk`: by then the collection is no longer empty,
    so nothing already stored is ever written in a batch.
- Documents are planned, written and checkpointed in pages of `--page` documents (100, with
  `--bulk` 2000). A larger page needs more memory and repeats more checks after an interruption;
  with `--bulk` it keeps the batches full while the short documents finish. A resumed run may use
  another page.
- The input is read twice, so the chunk texts are held for one page only. A single pass would have
  to hold them all (about 2.65 GB of memory per GB of input): nothing is written before the whole
  input is validated (a duplicate chunk id may be in another file, a document's lines may be spread
  over several files), and the pages go in document-id order, which the checkpoint's cursor relies
  on, not in file order.
  - The first pass validates every line (duplicate chunk ids across all files too) and keeps only
    where each document's lines are (about 40 bytes per chunk at its peak).
  - Each page reads its documents' lines again. If an input file changes during the run, the run
    stops (`InputChanged`, exit 2) before writing anything from the changed lines.
- A failed or uncertain write blocks only the rest of that document (`blocked`); running the same
  command again retries it, planned again from the store.
- A document may hold any number of chunks: the store is read in windows of 200 orders or ids (the
  count and the least and greatest order by an aggregation), so a query asks for at most 400
  objects; with `--bulk`, the read-back of a round asks for up to `--batch` (800). A server whose
  [`QUERY_MAXIMUM_RESULTS`](https://docs.weaviate.io/deploy/configuration/env-vars#QUERY_MAXIMUM_RESULTS)
  (default 10,000) is lower refuses such a read, and the document is `blocked`: before its writes
  with nothing written, or with `--bulk` after its round was inserted. A rerun plans it again from
  the store.
- A created document whose chunks did not all arrive is listed as `incomplete_document` and never
  deleted (#281).
- The checkpoint holds the endpoint, the resolved collections, the number of input files and the
  SHA-256 of their listing, the cursor, the blocked documents and, for every write run, its backup,
  its page and whether it used `--bulk` with its batch (`runs`), recorded before anything is written.
  The listing (each file's resolved path, size and SHA-256) is written once to
  `CHECKPOINT.inputs.jsonl`, so the checkpoint stays small for any number of files. A finished
  checkpoint, or one for other input, is refused; the refusal names the files that differ from the
  listing.
- A new checkpoint is refused next to a leftover `CHECKPOINT.manifest.jsonl` or, for `--write`,
  `CHECKPOINT.documents.txt` of an earlier run with the same name, which the new run would append
  to (#641). Nothing is written or deleted; give a new checkpoint file name or move the files.
- Backups:
  - `--backup-id` must be a successful `backup-filesystem` backup holding the chunks and documents
    collections; this is checked.
  - `--offline-backup NOTE` describes an offline copy of the data directory made with Weaviate stopped;
    it is recorded as given and not checked.
  - `--check` takes neither, nor `--bulk` or `--batch`.
- Reported documents and invalid lines go to `CHECKPOINT.manifest.jsonl`.
- A write run lists the input documents whose chunks are all stored in `CHECKPOINT.documents.txt`
  (one document id per line, the format of `metadata_sync --document-ids` and
  `page_order --document-ids`), appended after each page; the summary gives its path and count.
  - Listed: `new` and `append` documents after their writes are read back, `replayed` ones, and a
    `blocked` document once a rerun finishes it. Rejected documents are never listed; a check
    writes no list.
  - `replayed` documents are listed because a document written just before an interruption is
    `replayed` in the resumed run. A document stored before the import and repeated in its input
    is listed too; `metadata_sync` treats it like any other document (empty values filled,
    `library` and `public` following the mirror row), and its report shows any change before
    `--apply`.
  - A page repeated after an interruption may list a document twice; both readers ignore the
    repetition. A line cut off by a killed run is removed when the run resumes.
- Exit 0 only when nothing was rejected, invalid or blocked.

**Afterwards.** The import writes no document metadata, chunk years or visibility, titles,
vectors, classifications or document summaries; until the follow-up commands run, the new
chunks are missing from year filters, vector and hybrid search and the chunk filters of
document browsing, and the new documents stay not public. The order of those commands, the
preflight, the checks after each step, resumption and the run record are the
[ingestion runbook](INGESTION_RUNBOOK.md); each command's behaviour is in its section here.
Two of them take no document list and can also process older eligible chunks: the embedder
(`data_tools/embedder`, [README](../data_tools/embedder/README.md); it selects chunks whose
[`haveVector`](#stored-named-vectors-on-chunks-chunk_have_vector-805) lacks the vector's name)
and the [classifier](#chunk-classification-data_toolsmeta_data_enrichment-590); their
`--confirm-endpoint` confirms the host and port, not the collection, so check `collection` in
their configs too.

The import changes nothing of existing annotations: their positions stay valid, and context
near the former document end keeps its old right boundary. Scans and anchors for newly
imported documents are not covered yet: `page_order --document-ids` exports their page lists,
but `page_import` was built for the existing corpus (#542; open questions in
[#591](https://github.com/DCGM/semant-demo/issues/591)).

`semant_demo_backend/tests/integration/test_append_pipeline.py` (#798) runs the runbook's order
on the disposable test store with fake models, as a smoke test of the hand-offs: a new
document, one missing from the Kramerius mirror and chunks appended to an existing document go
through every step. It checks that the new public chunks are searchable, that the unresolved
document stays hidden and is not sent to an API model, that the existing corpus keeps its data,
and that a replay of every step writes nothing.

## Import status (`import_status`, #884)

An exit code 0 of each step after an import does not prove that every imported document and
chunk was enriched. `import_status` reads only the documents of the import's list and their
chunks, writes nothing (no `--confirm-endpoint`) and reports per step how many are complete,
with the ids of the incomplete ones (the first 100 per step; the counts are complete).

```bash
python -m semant_demo.maintenance.import_status --report status.json --document-ids CHECKPOINT.documents.txt \
    [--vector-name Qwen3_Embedding_0_6B] [--coverage-sample 100] [--coverage-k 10] [--seed 884] \
    [--titles-included-restricted] [--classifier-skipped-restricted]
```

| Stage | Unit | Complete when |
| --- | --- | --- |
| `chunks` | document | it has chunks |
| `metadata` | document | `public` is a bool (else `unresolved`) and `library` is set (`metadata_sync`) |
| `year` | chunk | `yearIssued` equals the document's year, absent when it has none (`chunk_year`) |
| `visibility` | chunk | `documentPublic` is `true` exactly when the document's `public` is (`chunk_document_public`) |
| `titles` | chunk | a non-empty `title` (`chunk_titles`) |
| `vectors` | chunk | `haveVector` lists `--vector-name` (the embedder) |
| `classification` | chunk | `classification_provenance` other than `UNPROCESSED` (the classifier) |
| `summaries` | document | the summaries equal a recomputation from its chunks and were computed (`chunk_summaries`) |

- **Expected gaps** are counted apart, not as incomplete. The chunks of a document that is not
  public (`public` false or absent, #785) follow each step's defaults; tell the command when a
  run differed:
  - untitled ones are a gap (`deferred_restricted_document`), as `chunk_titles` defers them;
    after a run with `--include-restricted-documents`, give `--titles-included-restricted`;
  - `UNPROCESSED` ones are incomplete, as the repository's classifier (a local model) classifies
    them; after an API model without `include_restricted_documents`, give
    `--classifier-skipped-restricted` (gap `skipped_restricted_document`).

  Chunks without `classification_provenance` were stored before the property existed, e.g. the
  earlier chunks of a document the import appends to (the import sets `UNPROCESSED` on every
  chunk it inserts): gap `stored_before_status`. Documents without a title or a year are counted
  in `documents_without`: the source may have none.
- **Vector index:** up to `--coverage-sample` chunks are sampled among the imported documents'
  chunks that list the vector, with the checks of [`db_benchmark inventory`](DB_BENCHMARK.md),
  whose whole-collection sample rarely includes new chunks:
  - a query with the chunk's own stored vector must find it in the top `--coverage-k`. A chunk
    missing there is queried again with the top 10 × K (`retried`), since chunks with duplicate
    text share a vector and the graph search is approximate. Only a miss there too counts, as a
    *self-retrieval miss* (`not_in_top_k`): a sign, not proof, that the chunk is missing from the
    graph that search walks, since a correctly indexed chunk among many identical vectors can
    miss too. Investigate such misses ([runbook](INGESTION_RUNBOOK.md#9-final-check-import_status))
    rather than treat them as missing index entries;
  - a query restricted to its id must find it. Weaviate answers so selective a filter by a flat
    (brute-force) search ([`flatSearchCutoff`](https://docs.weaviate.io/weaviate/config-refs/indexing/vector-index)),
    so this shows only that the vector is stored and readable.

  A miss right after the embedder may be a vector still queued for indexing: run the report
  again later. `--coverage-sample 0` skips the check.
- **Exit codes:** 0 when no step is incomplete (expected gaps aside) and the index found every
  sampled chunk; 1 otherwise; 2 when refused: an existing report, a missing, empty or invalid
  document list, a listed document that does not exist, a missing collection, a missing chunk
  property of a step (`yearIssued`, `documentPublic`, `title`, `haveVector`,
  `classification_provenance`), missing summary properties, a missing named vector, or
  `--coverage-sample` below 0 or `--coverage-k` below 1.
- It reads the listed documents in batches of 100 and the chunks of each document through the
  `document` reference (ids and the properties above, never text; vectors only of the sampled
  chunks). A document may have any number of chunks: they are read in queries of at most
  `QUERY_MAXIMUM_RESULTS` (10,000), each leaving out by id those already read (#937). Run it
  while nothing writes the imported documents.

`semant_demo_backend/tests/integration/test_import_status.py` runs it after the order of
runbook's steps on the [append test's](#chunk-import-chunk_ingest-313) data and after leaving out
each step.

## Annotation derived data (`annotation_enrichment`, #328)

Span creates and offset changes store the span's text, context, positions and contextual
vector ([DATABASE.md](DATABASE.md#collection-annotation-multi-tenant-327)) once the
`Annotation` collection has the derived properties. Spans saved before, spans whose
derivation or embedding failed, and vectors of another `ANNOTATION_VECTOR_CONFIG` `id` are
completed by this explicit command.

```bash
python -m semant_demo.maintenance.annotation_enrichment add-schema                      # dry run: what is missing
python -m semant_demo.maintenance.annotation_enrichment add-schema --execute --confirm-endpoint HOST:PORT
python -m semant_demo.maintenance.annotation_enrichment status [--collection ID ...]     # read-only counts
python -m semant_demo.maintenance.annotation_enrichment backfill --limit 500 [--collection ID ...] \
  [--no-vectors] --execute --confirm-endpoint HOST:PORT                                 # without --execute: status
```

- `add-schema` adds the missing derived properties, the sort keys of #666 (`leftSortKey`,
  `rightSortKey`, `textSortKey`, `sortKeyVersion`, `sortKeyRevision`) and the named vector
  (`target_vector` of the configured vector) to the existing collection; it changes no object
  and is idempotent.
  Restart the backend afterwards: it decides at startup what it stores and logs an error while
  properties or the vector are missing.
- Contextual annotation vectors may set `max_input_chars` to limit the rendered embedding input.
  The Qwen config uses a 2048-character limit. Inputs under the limit are unchanged; longer
  inputs shorten context first, then the end of the span while keeping its start and markers.
  Existing successful vectors remain current. Failed or incomplete vectors can be retried during
  the next scheduled annotation enrichment maintenance; no immediate backfill is required.
- `status` counts each tenant's spans by text state (`current`, `outdated` derivation policy,
  `missing`, `failed`, `invalid`), vector state (`current`, `pending`, `failed`, `stale`) and
  sort key state (`current`, `missing`, `stale`: another collator or revision, `pending`: written
  with text that is not current yet; `unconfigured` without the properties), and `incomplete`
  (what a backfill would write); `sort_key_version` is the collator of the running code. Reading
  a tenant activates it.
- `backfill` writes only derived properties of at most `--limit` incomplete spans, never offsets,
  chunk, tag, type or revision, and deletes nothing. It reports `processed`, `text_written`,
  `vector_written`, `sort_keys_written`, `not_processed` (incomplete spans skipped because of `--limit`),
  `remaining_incomplete` (every span still incomplete for the configured vector when the run
  ended, read again afterwards: not processed ones, failed steps and, with `--no-vectors`, vectors
  still to embed) and `failed`. Text re-derived under a new derivation policy marks its vector
  `pending`, so `--no-vectors` never leaves an old vector counted as current. Each document is read
  once per tenant; each vector is one call to the configured embedding provider (with
  `--no-vectors`, none). `invalid` spans (offsets that no longer describe the document's text,
  or whose chunk is gone) are recorded once and left for review, not repaired. Exits 1 when
  steps failed (`failed`); run it again to retry.
- The revision check before each backfill write is atomic only within the command's own process,
  not against a running backend (`superseded` counts only the changes it happens to see). **Run
  `backfill` only while nothing else writes the annotation store.**

Rollout on an existing store (needs authorization for that store). The application stays
**stopped for the whole procedure**:

1. Stop every writer of the target annotation store: all backend instances (also other app or
   preview instances configured for the same Weaviate), Topicer-driven suggestion runs and any
   other background job or script. Confirm that none is running.
2. Back up the store (`backup-filesystem` backup or an offline copy, [safety rules](#safety-rules-all-commands))
   and record the backup id or path.
3. `add-schema` (dry run), then `add-schema --execute --confirm-endpoint HOST:PORT` if anything is
   missing.
4. `status`, then `backfill --limit N --execute --confirm-endpoint HOST:PORT` **with vectors**
   (not `--no-vectors`) in bounded runs until it reports `remaining_incomplete: 0` and no
   `failed`; retry failed steps by running it again.
5. Verify with `status`: `incomplete: 0` for every tenant; review any `invalid` spans separately.
6. Only then start the new application release.

The same procedure applies to a later change of `DERIVATION_VERSION` or of the vector
configuration `id`: readers treat older derived data as absent until the backfill has completed.
Rolling back the release needs no data change (older releases ignore the
derived properties). Rehearsed only on disposable Weaviate 1.40.1
(`tests/integration/test_annotation_enrichment.py`); production counts and duration are unknown
until `status` runs there.

### Czech sort keys (#666)

The text and context sorts of the workspace read the sort keys stored on each annotation
([DATABASE.md](DATABASE.md#collection-annotation-multi-tenant-327)); they are computed by ICU
(PyICU against the image's system ICU). Until a collection has the properties, the backend sorts
the annotated text in Weaviate's code-point order and refuses the context sorts (503); once it
has them, new and edited annotations get their keys, and existing annotations get theirs from
the backfill. Until then they are listed as "not sortable yet" (first ascending, last
descending). Nothing else changes: text, vectors and `derivationVersion` stay as they are, so
search keeps working during the whole procedure.

- **Run the commands with the release's image**, not with a development `.venv`: the keys depend
  on the ICU version, and keys computed by another ICU than the backend's count as `stale` there.
  Use a one-off container of the deployment's `app` service, from its deployment directory
  (`$RUNNER_WORKDIR/semant-demo` for production, `…/semant-demo-test-main` for test-main; see
  [deploy/README.md](../deploy/README.md#runners)), so it gets the release's image, `.env` and
  Weaviate network while the app itself is stopped. The image's entrypoint starts the web server,
  so the command needs `--entrypoint python`; without it the container starts the app instead:

  ```bash
  cd /opt/runner-workdir/semant-demo   # production; test-main: semant-demo-test-main, -p semant-demo-test-main -f docker-compose.app-test.yml
  docker compose -p semant-demo -f docker-compose.app.yaml run --rm --no-deps -T -l traefik.enable=false \
    --entrypoint python app -m semant_demo.maintenance.annotation_enrichment status
  ```

  With plain `docker run`, pass the same `--entrypoint python`, the deployment's environment
  and its Weaviate network.
  `status` prints the `sort_key_version` of the code that runs it; it must equal the one the
  deployed backend logs at startup ("Annotation sort keys: collator …").
- Keys alone need no chunk read and no embedding: on spans with current text, `backfill
  --no-vectors` writes only `leftSortKey`, `rightSortKey`, `textSortKey`, `sortKeyVersion` and
  `sortKeyRevision` (one read and one write per span). Without `--no-vectors` it also embeds
  vectors that are not current, as before.
- Measured on a disposable Weaviate 1.40.1 tenant of 28,000 synthetic annotations (the size of
  the largest production tenant; `tests/integration/test_annotation_sort_benchmark.py`, 2026-11-16,
  development machine): the key backfill of 1,000 spans took 13.5 s including two full reads of
  the tenant (~13 ms per span, so ~6 min for 28,000); the deepest sortable page (rows
  9,950–10,000) of the text, left and right sorts 307–363 ms median, the first page 112–159 ms;
  the attribute sort (12 values) 146–168 ms on the first and the last page; document order
  89–104 ms. Production counts and durations are unknown until `status` runs there.

Rollout on an existing store (operator task; requires authorization for that store).
**Add the schema while the old backend is still running; deploy the new backend normally;
stop writers only for the short backfill; then restart.** The keys of old annotations may
be missing between deployment and backfill, so their text/context ordering is temporarily
incomplete. This does not affect ordinary annotation storage, retrieval or vectors.

1. **Backup and schema, before deploying the new backend.** Verify a recoverable backup
   and record its identifier. Use the candidate/release backend image against the target
   Weaviate store to run `add-schema` as a dry run (check that `missing_properties` lists
   the five sort-key fields), then `add-schema --execute --confirm-endpoint HOST:PORT`.
   Re-run the dry run to verify that no properties remain missing. The old backend keeps
   running and ignores these optional properties; no application shutdown is required
   for this additive schema step. Use an image containing this PR's maintenance command.
2. **Deploy the new backend normally.** Once the schema exists, the new backend detects the
   fields at startup and writes sort keys for newly created or changed annotations.
   Check health and the startup log for the sort-key collator; if the properties were
   added after the backend started, restart it so detection is refreshed. Existing
   annotations still need backfilling.
3. **Stop all annotation writers** (every backend instance, Topicer-driven suggestion jobs
   and other scripts) and confirm they are stopped. Leave Weaviate running so the
   maintenance command can connect. This is the short maintenance window: the backfill's
   revision check and write are not atomic against concurrent edits.
4. **Backfill using the same backend image/ICU as the running release**, with the same
   Weaviate connection configuration:
   `backfill --limit N --no-vectors --execute --confirm-endpoint HOST:PORT`.
   Run in bounded batches as needed, then `status`. Continue until every tenant has
   zero `sort_keys.missing` and zero `sort_keys.stale` and there are no backfill
   failures. `sort_keys.pending` may remain for annotations without current text and
   is not a sort-key-only backfill failure. `remaining_incomplete` can include unrelated
   vectors because `--no-vectors` intentionally skips them.
5. **Start the backend and other writers.** Check health and KWIC ascending/descending
   sorts for *Left context*, *Annotation* and *Right context* (`č` after `c`, `ch` after
   `h`), attribute ordering and page traversal. Recheck `status` if unexpected
   unsortable counts remain.

**Environment order:** For the shared test store, add the properties before merging
because a merge to `main` automatically deploys the new test backend; then stop the
test writers, backfill and verify. For production, add the properties **before creating
the release tag**, because a `v*.*.*` tag automatically deploys production; after
deployment, stop the production writers, run the backfill with that deployed image and
restart. No special deployment checkpoint or concurrent-safe backfill implementation
is required. Do not run the backfill against a live writing backend.

Rolling back the release needs no data change: older releases neither read nor write the sort
keys. Boundary edits made by an older release leave keys of the previous revision, which count as
`stale` (`sortKeyRevision`); after returning to the new release, run step 5 again. The same
applies after any change of the image's ICU (e.g. a new Debian base image): `status` then reports
every key `stale` and the sorts list rows by their old keys until the backfill has run, so plan
step 5 with such an upgrade. Rehearsed only on disposable Weaviate 1.40.1
(`tests/integration/test_annotation_sorting.py`).

## Annotation provenance (`annotation_provenance`, #460)

Span writes record who created, reviewed and last changed each annotation, its origin and an
`editVersion` that refuses writes based on an outdated copy
([DATABASE.md](DATABASE.md#collection-annotation-multi-tenant-327)), once the `Annotation`
collection has the provenance properties. Collections created by the migration have them; an
existing collection gets them from this command:

```bash
python -m semant_demo.maintenance.annotation_provenance add-schema                      # dry run: what is missing
python -m semant_demo.maintenance.annotation_provenance add-schema --execute --confirm-endpoint HOST:PORT
```

- `add-schema` adds the missing properties; it changes no object and is idempotent. Existing
  annotations keep `origin` unknown (no actor or time) and version 0: no backfill, nothing is
  invented.
- Until the properties exist and the backend has been restarted, it records no provenance and
  checks no versions (it logs an error at startup). Adding properties does not disturb a
  running backend, so no write pause is needed; restart every backend instance afterwards.
- The version check runs under a per-span lock within one backend process: with several
  processes a conflicting write is detected but the check and write are not atomic (as for the
  revision check, [ADR 0009](adr/0009-derived-annotation-data.md)).

Rolling back the release needs no data change (older releases ignore the properties).
Rehearsed only on disposable Weaviate 1.40.1 (`tests/integration/test_annotation_provenance.py`).

## Collection attributes (`annotation_attributes`, #331)

Accepted attribute values are stored on each annotation (`attributeValues`, `attributeVersion`;
[ADR 0011](adr/0011-collection-attributes.md)) once the `Annotation` collection has the
properties. Collections created by the migration have them; an existing collection gets them
from this command (definitions live in SQL and need nothing):

```bash
python -m semant_demo.maintenance.annotation_attributes add-schema                      # dry run: what is missing
python -m semant_demo.maintenance.annotation_attributes add-schema --execute --confirm-endpoint HOST:PORT
```

- `add-schema` adds the missing properties; it changes no object and is idempotent. Existing
  annotations have no accepted values and version 0: no backfill.
- Until the properties exist and the backend has been restarted, attribute definitions work but
  assignments are refused (503; the backend logs an error at startup). Adding properties does not
  disturb a running backend; restart every instance afterwards.
- Back up the SQLite database together with Weaviate: the definitions (names of attributes and
  values) and the change records exist only there.

Rolling back the release needs no data change (older releases ignore the properties and tables).
Rehearsed only on disposable Weaviate 1.40.1 (`tests/integration/test_annotation_attributes.py`).
Applied to production (`localhost:8080`) and the shared test store (`localhost:8082`) on
2026-10-25, before the backends with #331 started (`v0.1.30`, `test-main`), so no extra restart
was needed; both added `attributeValues` and `attributeVersion` and the SQL tables appeared at startup.

## Annotation tenants (`annotation_tenants`, #327)

Lists the annotation tenants with their status and last recorded use, and deactivates idle
ones. An inactive tenant keeps its data on disk; the next read or write activates it again.

```bash
python -m semant_demo.maintenance.annotation_tenants status [--counts]       # read-only
python -m semant_demo.maintenance.annotation_tenants deactivate-idle         # dry run
python -m semant_demo.maintenance.annotation_tenants deactivate-idle --execute --confirm-endpoint HOST:PORT
```

The backend and the maintenance commands record each tenant use in the SQL table
`annotation_tenant_activity`, so the command needs the application's `SQL_DB_URL` (the same
SQLite file as the backend). `--execute` is refused unless
`ANNOTATION_TENANT_DEACTIVATION_ENABLED=true` and the idle time
(`ANNOTATION_TENANT_IDLE_SECONDS`, default 3600, or `--idle-seconds`) is at least three
`ANNOTATION_TENANT_TOUCH_SECONDS`. A tenant without a record gets one and is deactivated only a
full idle time later; each candidate's record is read again right before it is deactivated; a
request that starts in that instant can still meet a deactivating tenant (it fails or waits for
the activation and can be repeated). `status --counts` activates every tenant it counts.

**Keep deactivation disabled** until backup and restore of active and inactive tenants have
been rehearsed on the deployed store's version and a measurement shows a benefit. Rehearsed on
disposable Weaviate 1.40.1 (2026-10-18, 32 cores; `tests/integration/test_annotation_tenants.py`
and the `benchmark` test `test_annotation_tenant_rehearsal.py`, `-m benchmark`):

- filesystem backup and restore keep active and inactive tenants with their spans and
  statuses (1,007 tenants, 953 inactive, 42,007 spans: backup 2.0 s, restore 1.0 s); an
  offline data-directory copy does too (above);
- reads and writes activate an inactive tenant: first read 10–21 ms for tenants of 0 to 30,000
  spans, 50 concurrent activations of small tenants 196 ms median, 368 ms max; deactivation
  15–98 ms;
- creating a tenant takes 60–150 ms (~16/s in batches of 100);
- container memory grew from ~120 MiB (5 tenants, 41,000 spans) to ~357 MiB with 1,000 more
  small active tenants and did **not** decrease within 20 s after deactivating them.

These are single-machine measurements, not capacity limits; no claim is made for many more
tenants (for example 100,000) from them.

## Practising on a copy of the development snapshot

Never run a writing step against the only copy of `local_data/weaviate_semant_test/`.
`make test-integration` does not use `local_data/`.

1. Stop the development Weaviate (`docker stop semant-weaviate-dev`) so the files are
   consistent, check free disk space, and copy the snapshot through a container (some files
   are owned by the container's root user):

   ```bash
   COPY=$(mktemp -d "$(pwd)/local_data/maintenance-copy-XXXXXX")
   docker run --rm --entrypoint sh \
     --mount type=bind,source="$(pwd)/local_data/weaviate_semant_test",target=/src,readonly \
     --mount type=bind,source="$COPY",target=/dst \
     cr.weaviate.io/semitechnologies/weaviate:1.40.12 -c 'cp -a /src/. /dst/'
   ```

2. Restart the development Weaviate and start the copy as a second instance with the
   [DEVELOPMENT.md](DEVELOPMENT.md#53-start-the-snapshot-weaviate) command, changing only
   `--name semant-weaviate-maintenance-copy -p 127.0.0.1:18080:8080 -p 127.0.0.1:15051:50051`
   and the mount source `"$COPY"`. Check `curl localhost:18080/v1/.well-known/ready` and the
   object counts.
3. In `semant_demo_backend/`:
   `export WEAVIATE_HOST=localhost WEAVIATE_REST_PORT=18080 WEAVIATE_GRPC_PORT=15051`.
4. Run the read-only step and review its report (counts, unresolved or `unknown_or_error`
   entries, samples of the planned changes).
5. Run the writing step with `--confirm-endpoint localhost:18080`, then its documented
   read-only verification with a fresh report or checkpoint where required, and read the data
   back through the application. A finished checkpointed write may refuse the same checkpoint;
   follow that command's completion and resumption rules.
6. `docker stop semant-weaviate-maintenance-copy`, delete `$COPY`, and confirm the
   development snapshot was not modified.
