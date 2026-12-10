# Collection export format

A signed-in user can export whole collections they can read (owner or member) from the
Collections page: the export action of a tile or a table row, or *Export* in the selection
bar for the selected table rows (#656). The export is
every annotation of each collection with the text it refers to, for annotator agreement,
backup, data analysis and datasets. It is one ZIP of JSON files. The current
`format_version` is **1**.

This is not the annotation workspace's export of the *filtered* annotations of one collection
(#719, #826): `POST /api/user_collections/{id}/annotations/export` returns CSV or one JSON
document, one row per annotation with its context, for the current filters
([below](#annotation-workspace-export-csv-or-json)). Use the collection ZIP for whole
collections with their passages; use the workspace export for a filtered selection.

## Files

```text
semant-export-<YYYY-MM-DD>.zip
├── manifest.json
└── <name>-<id8>.json        one per collection (the full id when two would share a name)
```

### `manifest.json`

```json
{
  "format_version": 1,
  "exported_at": "2026-11-12T19:51:39.009719+00:00",
  "exported_by": {"id": "…", "name": "Olga Owner", "username": "owner"},
  "collections": [
    {"id": "…", "name": "Kroniky a dopisy", "file": "kroniky-a-dopisy-5e3a0000.json",
     "annotations": 6, "chunks": 4, "missing_chunks": 0, "broken_continuations": 0}
  ],
  "notes": "…"
}
```

- `exported_at` is when the export started.
- The counts equal the lengths of the collection file's `annotations` and `chunks` arrays.
- `missing_chunks` counts chunks that annotations start on but that no longer exist. Those
  annotations cannot be cut from the file.
- `broken_continuations` counts chunks with an annotation whose end lies past a gap in the
  document's chunk orders, a duplicate order or the document's end. Such an annotation can be
  cut only up to there; the application refuses to create such a span, so this marks data
  that breaks the text model.
- The manifest is written last. A download that stops part way is an invalid ZIP, never a
  plausible partial dataset.

### Collection file

One JSON object:

| Field | Content |
|---|---|
| `metadata` | `id`, `name`, `description`, `owner`, `created_at`, `updated_at`, `color` |
| `tags` | `id`, `name`, `shorthand`, `color`, `pictogram`, `definition`, `examples` |
| `attributes` | attribute definitions as the API returns them (`id`, `name`, `description`, `cardinality`, `all_tags`, `tag_ids`, `retired`, `revision`, `values`: `id`, `label`, `description`, `examples`, `kind` (`value` / `unknown` / `not_applicable`), `retired`) |
| `annotations` | see below |
| `chunks` | `id`, `document_id`, `order`, `text`, `in_collection` |
| `people` | `id`, `name`, `username`, `role`: `owner`, `member`, or `former` (named in an annotation's provenance but no longer a member). A deleted account has `name` and `username` `null` |

Each annotation:

| Field | Content |
|---|---|
| `id` | annotation id |
| `chunk_id`, `start`, `end` | position as stored: half-open offsets in **UTF-16 code units** from the start of the chunk's text (see below) |
| `tag_id` | a tag of `tags` |
| `type` | `pos` (approved), `neg` (rejected, kept as a negative example) or `auto` (AI suggestion not reviewed) |
| `origin` | `manual`, `ai` or `unknown` (saved before provenance was recorded) |
| `created_by`, `created_at`, `reviewed_by`, `reviewed_at`, `last_edited_by`, `last_edited_at` | provenance; user ids are in `people` |
| `ai_run_id`, `reason`, `confidence` | the AI suggestion run, and its reason and confidence |
| `edit_version` | span writes since creation |
| `revision` | boundary changes since creation (`null` before #328) |
| `attributes` | `{attribute id: [value id, …]}`, as stored. Values are accepted classifications only on approved (`pos`) annotations whose tag the attribute applies to (ADR 0011). Values kept on other annotations are exported as they are |

Annotations carry no annotated text or context: both are cut from `chunks`. Ids are
canonical lowercase UUIDs, times ISO 8601 with a time zone. Fields the store does not hold
(provenance or attributes on an older store) are `null`, `0` or `{}`.

## Positions and chunks

- `chunks` holds every chunk in the collection (`in_collection: true`).
- An annotation is stored on the chunk where it starts. `end` may exceed that chunk's
  length: the annotation then continues into the following chunks of the same document,
  consecutive by `order` (`order + 1`, `order + 2`, …), whether or not they are in the
  collection.
- Those following chunks, and chunks annotations start on that have left the collection,
  are included with `in_collection: false`. So every annotation can be cut from the file
  alone.
- Offsets count UTF-16 code units (JavaScript `String.length`). They differ from Python
  string indices only for characters outside the Basic Multilingual Plane.

Cutting an annotation in Python:

```python
import json, zipfile

def cut(annotation, chunks):
    by_id = {c["id"]: c for c in chunks}
    by_order = {(c["document_id"], c["order"]): c for c in chunks}
    anchor = by_id[annotation["chunk_id"]]
    text, order = anchor["text"], anchor["order"]
    while len(text.encode("utf-16-le")) // 2 < annotation["end"]:
        order += 1
        text += by_order[(anchor["document_id"], order)]["text"]
    units = text.encode("utf-16-le")
    return units[2 * annotation["start"]:2 * annotation["end"]].decode("utf-16-le")

archive = zipfile.ZipFile("semant-export-2026-11-12.zip")
for entry in json.loads(archive.read("manifest.json"))["collections"]:
    data = json.loads(archive.read(entry["file"]))
    for annotation in data["annotations"]:
        print(annotation["type"], cut(annotation, data["chunks"]))
```

## Starting an export

The browser downloads the file through a one-time link that is valid for 60 seconds, so the
download goes straight to disk. A user has one running export: starting another one ends the
earlier download, which the browser then shows as failed. If the link fails (it expired, or
access was removed in between), no download starts and the app cannot tell; start the export
again.

## How the ZIP is produced

`POST /api/exports/collections` checks read access to each collection and returns a one-time
download path valid for 60 s; the path itself is the credential, so the browser's download
manager can save the file without a sign-in header. The download checks access again. Tickets
and running exports are kept in the backend process (it runs as one process): a user has one
ticket and one running export, and a new request replaces the unused ticket and ends the running
export, so a paused or stalled download never locks the user out. The ZIP is written to a
non-seekable stream (ZIP64, deflate in a worker thread), without buffering the complete archive.
Annotations are read through the tenant's cursor while the collection's tenant is kept in use;
the export retains their distinct anchor ids and contributor ids, then assembles chunk text one
document at a time. Memory therefore grows with those ids and the largest document's exported
text. The response is closed and released however it ends, including a client that went away.

## Consistency

The export is not a snapshot. It reads the collection while others may edit it, so an
annotation changed during the export may appear in either state. An annotation created
during the export may be missing, and one deleted may still be listed. For a consistent
dataset, export when nobody is annotating.

The collection's chunks are found through its documents (a document is linked to the
collection when one of its chunks is added). A chunk linked to the collection whose document
link failed to be written is not listed as a member; it appears only if an annotation needs it,
with `in_collection: false`. A document may have any number of chunks in the collection
(#939). A collection with more than 10,000 documents ends the download unfinished (an invalid
ZIP) instead of being cut short.

## Annotation workspace export (CSV or JSON)

`POST /api/user_collections/{id}/annotations/export` (#719, #826; collection read access) writes
the annotations of one collection, one record per annotation, cross-chunk ones included, as CSV
or as one JSON document. The workspace's *Export* panel offers it; the file being written lives
in the page, so leaving the kept-alive page does not cancel it.

**Scopes.** `selection` exports the given ids (at most 5,000, any status, whatever the filters;
ids that are no annotation of the collection are counted as missing). `filters` exports every
match of the workspace's annotation query: lexical only, or, with a ranking, exactly its top `k`
and as JSON only, because a CSV has no manifest to say the file is a top list. `collection`
exports the chosen statuses with no other filter. Proposals are exported when their status is in
the scope, never by a separate option (#826).

**Resolution, then reading.** Before the first byte, the ids are resolved with the same query as
the workspace, by id queries without offsets so concurrent edits cannot make them skip or repeat
annotations (in batches of whole documents past 10,000 matches). What cannot be resolved
completely (more than 10,000 annotated documents, more than 10,000 matches in one document, or,
beyond 10,000 matches, annotations without a recorded document) is refused with 400, never
truncated. The file holds exactly the resolved annotations; one created later is
not in it. Records are then read by id in pages, with their values at that moment, so the file
is not a snapshot. In CSV, an annotation deleted meanwhile or a failed read aborts the response,
so the browser saves nothing. In JSON, annotations deleted meanwhile are skipped and listed;
a failed read aborts.

**JSON.** `{"manifest": …, "annotations": […], "completion": …}`, with exact values and `null`
for missing metadata. The manifest says what the file is (`result_kind`: selection, complete
filter matches, all of some statuses or top `k`; `snapshot` semantics), repeats the effective
query with every default spelled out, and includes the tag and attribute definitions, so ids are
interpretable without display names, and, for a ranked export, the embedding configuration
(never its endpoint or key). Records hold only **accepted** attribute values (none for proposals
or rejected annotations, nor for an attribute that no longer applies to the tag); with `audit`
the values kept anyway are listed apart with the reason. `completion` is written last
(`complete`, expected and written counts, per-status counts, `missing_ids`); a file without it
was cut off and is not valid JSON, and the frontend rejects it.

**CSV.** UTF-8 with a byte order mark and CRLF records, comma or semicolon separated (semicolon
suits spreadsheets with a decimal comma). The status is `confirmed`, `proposal` or `rejected`.
Text, contexts and positions are given only when the stored text is current (`text_status`
`ready`), never computed at export; positions are half-open UTF-16 offsets in the whole
document's text. Each attribute of the collection is a column with the labels of the accepted
values (several joined by ` | `); values of an attribute that no longer applies to the tag go
to `inapplicable_attribute_values`. Optional groups add the anchor chunk's language and
classifications, the document's metadata (`document_language` is the document's, not the
chunk's) and provenance. Text cells starting with `=`, `+`, `-`, `@`, tab or carriage return
are prefixed with `'` against formula injection, headers included; stored text is unchanged.

