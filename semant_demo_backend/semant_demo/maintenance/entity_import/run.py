"""The entity import itself: plan, check, write and clear (see the package docstring)."""
import json
from bisect import bisect_right
from collections import Counter
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from weaviate import WeaviateAsyncClient

from semant_demo.adapters.filesystem.page_assets import InvalidManifest, PageAssetStore
from semant_demo.adapters.weaviate import entity_import as store
from semant_demo.adapters.weaviate import entity_lists
from semant_demo.adapters.weaviate.document_cleanup import resolve_collection
from semant_demo.adapters.weaviate.entities import ENTITY_IMPORT_PROPERTIES
from semant_demo.adapters.weaviate.layout_anchors import layout_start_state
from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.features.annotations.derivation import (
    CONTEXT_CHARS, MissingChunkPositions, SpanSource, check_positions, derive,
)
from semant_demo.features.entities.membership import ChunkText, StaleMentions
from semant_demo.features.entities.membership import derive as derive_lists
from semant_demo.maintenance import entity_ids
from semant_demo.maintenance.chunk_year import _append, _now, _progress, _retrying, _write_json, manifest_path
from semant_demo.maintenance.entity_import.locate import (
    AMBIGUOUS_ANCHOR, NO_EXACT_ANCHOR, Document, Located, Skipped, line_map, locate_all,
)
from semant_demo.maintenance.entity_import.source import (
    ImportManifest, Identities, SourceMention, SourcePage, identities, parse_page,
)

# Document outcomes.
PLANNED, IMPORTED, CLEARED = "planned", "imported", "cleared"
MISSING_DOCUMENT, MISSING_INPUT, INCOMPLETE_INPUT = "missing_document", "missing_input", "incomplete_input"
NO_PAGES, NO_CHUNK_POSITIONS, FAILED = "no_pages", "no_chunk_positions", "failed"
NOT_IMPORTED, NOT_STALE = "not_imported", "not_stale"
NO_EXACT_ANCHORS, BLOCKED = "no_exact_anchors", "blocked"
DONE = (PLANNED, IMPORTED, CLEARED)
STATUSES = (PLANNED, IMPORTED, CLEARED, MISSING_DOCUMENT, MISSING_INPUT, INCOMPLETE_INPUT, NO_PAGES,
            NO_CHUNK_POSITIONS, FAILED, NOT_IMPORTED, NOT_STALE, NO_EXACT_ANCHORS, BLOCKED)

# Import record states and audit findings.
COMPLETE, STALE, INCOMPLETE, OUTDATED_COPIES = "complete", "stale", "incomplete", "outdated_copies"
IMPORTING = "importing"
"""A record written before anything else of an import: it names the identity instance at once, and
a document whose import did not finish keeps it."""


QUERY_TIMEOUT = 600
DOCUMENT_PAGE = 100
"""Documents whose import records are read in one query (an audit, a clearing)."""


class Refused(LookupError):
    """The run is refused before anything is written."""


def entity_uuid(source: str, peoplegator_id: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"{source}:{peoplegator_id}")


def mention_uuid(source: str, document_id: UUID, start: int, end: int) -> UUID:
    return uuid5(NAMESPACE_URL, f"{source}:{document_id}:{start}:{end}")


def record_uuid(source: str, document_id: UUID) -> UUID:
    return uuid5(NAMESPACE_URL, f"{source}:import:{document_id}")


def text_fingerprint(chunks: Sequence[store.StoredChunk]) -> str:
    """SHA-256 over the chunks in ``order`` as (``chunkId``, ``startChar``, ``text``): new text and
    re-chunking (new chunk ids) both change it."""
    digest = sha256()
    for chunk in chunks:
        digest.update(json.dumps([str(chunk.id), chunk.start_char, chunk.text], ensure_ascii=False).encode() + b"\n")
    return "sha256:" + digest.hexdigest()


@dataclass(frozen=True)
class Stores:
    documents: str
    chunks: str
    entities: str
    mentions: str
    imports: str
    lists: entity_ids.Stores | None
    """None when the entity store is not complete (a check only)."""
    with_anchor: bool
    missing: tuple[str, ...] = ()
    """The entity collections that do not exist yet (a check reads them as empty)."""


async def open_stores(client: WeaviateAsyncClient, names: CollectionNames, *, write: bool) -> Stores:
    """The collections (aliases resolved). Raises ``Refused`` without documents or chunks, and for
    a write also without the entity collections or identity lists, which a check reads as empty."""
    resolved = [await resolve_collection(client, name) for name in (
        names.document_collection_name, names.chunks_collection_name, names.entity_collection_name,
        names.mention_collection_name, names.entity_import_collection_name)]
    missing = tuple([c for c in resolved if not await client.collections.exists(c)])
    if set(missing) & set(resolved[:2]):
        raise Refused(f"Collection {missing[0]} does not exist")
    lists = None
    if not missing:
        try:
            lists = await entity_ids.open_stores(client, names)
        except LookupError as e:
            if write:
                raise Refused(str(e)) from e
    if write and missing:
        raise Refused(f"Collection {missing[0]} does not exist; python -m semant_demo.maintenance.entity_schema "
                      "--apply creates the entity collections. Nothing was written")
    with_anchor = await layout_start_state(client, resolved[1]) == "declared"
    if write and not with_anchor:
        raise Refused(f"{resolved[1]} does not declare layoutStart, so no mention can be located exactly "
                      "(page_import adds the anchors). Nothing was written")
    return Stores(*resolved, lists=lists, with_anchor=with_anchor, missing=missing)


# --- the snapshot ---


@dataclass(frozen=True)
class DocumentPages:
    """One document's PAGE files in the snapshot."""
    covered: bool
    """The manifest names the document."""
    pages: list[SourcePage] | None
    """The readable PAGE files; None when the document's folder is missing."""
    unreadable: list[str]
    """The PAGE files that could not be read, each with why."""


def read_pages(folder: Path, document_id: UUID) -> DocumentPages:
    """The PAGE files of one document (``<folder>/<documentId>/page_xml/<pageId>.xml``)."""
    directory = folder / str(document_id) / "page_xml"
    if not directory.is_dir():
        return DocumentPages(True, None, [])
    pages, unreadable = [], []
    for path in sorted(directory.glob("*.xml")):
        try:
            pages.append(parse_page(path.read_bytes(), path.stem))
        except Exception as e:  # e.g. not XML, an unknown encoding: this document only
            unreadable.append(f"{path.name}: {type(e).__name__}: {e}")
    return DocumentPages(True, pages, unreadable)


SNAPSHOT_PROGRESS = 1000
"""Documents between two progress lines of the first pass over the snapshot."""


@dataclass
class Snapshot:
    """A snapshot read in two passes (#1043), so that memory does not grow with its text: the first
    (``read_snapshot``) keeps only the identity values, voted over every covered document; ``pages``
    parses one document's PAGE files again when it is planned."""
    folder: Path
    manifest: ImportManifest
    identities: Identities
    covered: frozenset[UUID]

    def pages(self, document_id: UUID) -> DocumentPages:
        if document_id not in self.covered:
            return DocumentPages(False, None, [])
        return read_pages(self.folder, document_id)


def read_snapshot(folder: Path, manifest: ImportManifest, progress: Callable[[str], None] = _progress) -> Snapshot:
    """The first pass: the values of every identity over the PAGE files of every covered document,
    read one document at a time (an unreadable file gives no values; a document listed twice votes once)."""
    documents = list(dict.fromkeys(manifest.document_ids()))

    def mentions():
        for number, document_id in enumerate(documents, 1):
            for page in read_pages(folder, document_id).pages or ():
                yield from page.mentions
            if number % SNAPSHOT_PROGRESS == 0:
                progress(f"snapshot: identities of {number} of {len(documents)} documents")
    return Snapshot(folder, manifest, identities(mentions()), frozenset(documents))


# --- one document ---


@dataclass
class Plan:
    """What importing one document means: the objects to store and how they differ from the store."""
    document_id: UUID
    status: str
    reason: str | None = None
    fingerprint: str | None = None
    mentions: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    entities: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    existing_mentions: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    existing_entities: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    skipped: list[Skipped] = field(default_factory=list)
    unplaced_chunks: int = 0
    ambiguous_chunks: int = 0
    sources: dict[UUID, SourceMention] = field(default_factory=dict)
    """The source mention of each planned mention."""

    def changed_entities(self) -> dict[UUID, dict[str, Any]]:
        return {i: p for i, p in self.entities.items() if self.existing_entities.get(i) != p}

    def changed_mentions(self) -> dict[UUID, dict[str, Any]]:
        return {i: p for i, p in self.mentions.items() if self.existing_mentions.get(i) != p}

    def removed_mentions(self) -> list[UUID]:
        return [i for i in self.existing_mentions if i not in self.mentions]

    def summary(self) -> dict[str, Any]:
        linked = sum(1 for p in self.mentions.values() if "entityId" in p)
        return {
            "document": str(self.document_id), "status": self.status, "reason": self.reason,
            "mentions": {"imported": len(self.mentions), "linked": linked, "unresolved": len(self.mentions) - linked,
                         "added": sum(i not in self.existing_mentions for i in self.mentions),
                         "changed": sum(i in self.existing_mentions for i in self.changed_mentions()),
                         "removed": len(self.removed_mentions())},
            "identities": {"referenced": len(self.entities),
                           "added": sum(i not in self.existing_entities for i in self.entities),
                           "changed": sum(i in self.existing_entities for i in self.changed_entities())},
            "skipped": dict(Counter(s.reason for s in self.skipped)),
            "skipped_mentions": [{"page": s.mention.page_id, "mention": s.mention.mention_id, "reason": s.reason,
                                  "detail": s.detail, "name": s.mention.name} for s in self.skipped],
            "unplaced_chunks": self.unplaced_chunks, "ambiguous_chunks": self.ambiguous_chunks}


def _window(chunks: Sequence[store.StoredChunk], anchor: int, end: int) -> SpanSource:
    """The chunks around ``chunks[anchor]`` that a span ending at local unit ``end`` and its context need."""
    low = anchor
    while low > 0 and sum(len(c.text) for c in chunks[low:anchor]) <= CONTEXT_CHARS + 1:
        low -= 1
    high = anchor + 1
    while high < len(chunks) and sum(len(c.text) for c in chunks[anchor:high]) <= end + CONTEXT_CHARS + 1:
        high += 1
    return SpanSource(chunks[low:high], anchor - low, low == 0, high == len(chunks))


def _mention(located: Located, chunks: Sequence[store.StoredChunk], starts: list[int],
             document: store.StoredDocument, document_id: UUID, source: str, run_id: str) -> dict[str, Any]:
    # The anchor: the last chunk starting at or before the mention that has text there.
    anchor = bisect_right(starts, located.start) - 1
    while not chunks[anchor].text:
        anchor -= 1
    start, end = located.start - chunks[anchor].start_char, located.end - chunks[anchor].start_char
    derived = derive(_window(chunks, anchor, end), start, end)
    assert (derived.start_char, derived.end_char) == (located.start, located.end)
    peoplegator_id = located.mention.peoplegator_id
    return store.plain({
        "entityId": str(entity_uuid(source, peoplegator_id)) if peoplegator_id else None,
        "entityType": located.mention.entity_type, "documentId": str(document_id), "chunkId": str(chunks[anchor].id),
        "start": start, "end": end, "documentStartChar": derived.start_char, "documentEndChar": derived.end_char,
        "documentStartWord": derived.start_word, "documentEndWord": derived.end_word, "text": derived.text,
        "leftContext": derived.left_context, "rightContext": derived.right_context,
        "yearIssued": document.year_issued, "documentPublic": document.public, "source": source, "runId": run_id,
    }, store.MENTION_FIELDS)


def _entity(peoplegator_id: str, values: dict[str, Any], source: str, run_id: str) -> dict[str, Any]:
    return store.plain({**values, "type": values.get("type") or "person", "peoplegatorId": peoplegator_id,
                        "source": source, "runId": run_id}, store.ENTITY_FIELDS)


def _chunk_problem(chunks: Sequence[store.StoredChunk]) -> str | None:
    """Why the chunks' positions cannot be used, None when they can."""
    if not chunks:
        return "the document has no chunks"
    orders = [c.order for c in chunks]
    if None in orders or orders != list(range(orders[0], orders[0] + len(orders))):
        return "the chunk orders are not consecutive"
    try:
        check_positions(chunks, at_document_start=True)
    except MissingChunkPositions as e:
        return str(e)
    return None


async def _other_sources_problem(client: WeaviateAsyncClient, stores: Stores, document_id: UUID,
                                 chunks: Sequence[store.StoredChunk], own: set[UUID]) -> str | None:
    """Why the document's identity lists cannot be rebuilt whatever this source writes: mentions of
    other sources that do not fit its current text. None when they fit."""
    others = [m for m in await _retrying(lambda: entity_lists.read_mentions(client, stores.mentions, document_id))
              if m.id not in own]
    try:
        derive_lists(others, [ChunkText(c.id, c.start_char, c.text) for c in chunks])
    except StaleMentions as e:
        return f"mentions of another source do not fit the current text ({e}); import or clear them first"
    return None


async def _fit(client: WeaviateAsyncClient, stores: Stores, document_id: UUID, chunks: Sequence[store.StoredChunk],
               ids: set[UUID]) -> bool:
    """Whether the document's mentions with these ids fit its current text."""
    own = [m for m in await _retrying(lambda: entity_lists.read_mentions(client, stores.mentions, document_id))
           if m.id in ids]
    try:
        derive_lists(own, [ChunkText(c.id, c.start_char, c.text) for c in chunks])
    except StaleMentions:
        return False
    return True


async def plan_document(client: WeaviateAsyncClient, stores: Stores, assets: PageAssetStore, snapshot: Snapshot,
                        document_id: UUID) -> Plan:
    """Read what importing the document needs and compare the result with the store."""
    manifest = snapshot.manifest
    read = snapshot.pages(document_id)
    source_pages = read.pages
    if source_pages is None:
        return Plan(document_id, MISSING_INPUT, "the snapshot has no page_xml folder for the document" if read.covered
                    else "the snapshot does not cover the document")
    if read.unreadable:
        return Plan(document_id, INCOMPLETE_INPUT, "unreadable PAGE files: " + "; ".join(read.unreadable))
    document = await _retrying(lambda: store.read_document(client, stores.documents, document_id))
    if document is None:
        return Plan(document_id, MISSING_DOCUMENT, "no such document")
    try:
        page_manifest = assets.read_manifest(document_id)
    except InvalidManifest as e:
        return Plan(document_id, NO_PAGES, f"invalid page manifest ({e})")
    if page_manifest is None:
        return Plan(document_id, NO_PAGES, "no page manifest in the page asset store")
    page_order = [str(p.pageId) for p in page_manifest.pages]
    given = {page.page_id for page in source_pages}
    absent = [p for p in page_manifest.pages if p.layout and str(p.pageId) not in given]
    if absent:
        return Plan(document_id, INCOMPLETE_INPUT,
                    f"{len(absent)} pages with a layout have no PAGE file, e.g. {absent[0].pageId}")
    layouts = {}
    for page in page_manifest.pages:
        if not page.layout:
            continue
        path = assets.asset_file(document_id, page.pageId, "layout")
        if path is None:  # its mentions would be skipped and the earlier ones removed
            return Plan(document_id, INCOMPLETE_INPUT, f"page {page.pageId} has no layout file in the page asset store")
        layouts[str(page.pageId)] = json.loads(path.read_bytes())
    chunks = await _retrying(lambda: store.read_chunks(client, stores.chunks, document_id, stores.with_anchor))
    if problem := _chunk_problem(chunks):
        return Plan(document_id, NO_CHUNK_POSITIONS, problem)

    lines = line_map(layouts, page_order, chunks)
    if not lines.segments and any(page.mentions for page in source_pages):
        return Plan(document_id, NO_EXACT_ANCHORS, "no chunk is anchored exactly in the page layouts"
                    + (f" ({lines.ambiguous_chunks} have conflicting anchors)" if lines.ambiguous_chunks else "")
                    + ", so no mention can be located (page_import adds the anchors)")
    rank = {page_id: i for i, page_id in enumerate(page_order)}
    ordered = sorted(source_pages, key=lambda p: (rank.get(p.page_id, len(rank)), p.page_id))
    located, skipped = locate_all(ordered, lines, Document(chunks))
    # Nothing located because of anchors (even if other mentions are skipped for their own reasons):
    # never replace the earlier mentions with none.
    unanchored = sum(s.reason in (NO_EXACT_ANCHOR, AMBIGUOUS_ANCHOR) for s in skipped)
    if not located and unanchored:
        return Plan(document_id, NO_EXACT_ANCHORS, f"no mention is located; {unanchored} of {len(skipped)} are in no "
                    "chunk anchored exactly" + (f" ({lines.ambiguous_chunks} chunks have conflicting anchors)"
                                                if lines.ambiguous_chunks else ""))
    starts = [c.start_char for c in chunks]
    plan = Plan(document_id, PLANNED, fingerprint=text_fingerprint(chunks), skipped=skipped,
                unplaced_chunks=lines.unplaced_chunks, ambiguous_chunks=lines.ambiguous_chunks)
    for item in located:
        mention_id = mention_uuid(manifest.source, document_id, item.start, item.end)
        plan.mentions[mention_id] = _mention(item, chunks, starts, document, document_id, manifest.source,
                                             manifest.runId)
        plan.sources[mention_id] = item.mention
    values = snapshot.identities.values
    for peoplegator_id in sorted({i.mention.peoplegator_id for i in located if i.mention.peoplegator_id}):
        plan.entities[entity_uuid(manifest.source, peoplegator_id)] = _entity(
            peoplegator_id, values.get(peoplegator_id, {}), manifest.source, manifest.runId)
    if stores.mentions not in stores.missing:
        plan.existing_mentions = await _retrying(
            lambda: store.read_source_mentions(client, stores.mentions, document_id, manifest.source))
        if problem := await _other_sources_problem(client, stores, document_id, chunks, set(plan.existing_mentions)):
            return Plan(document_id, BLOCKED, problem, fingerprint=plan.fingerprint)
    if stores.entities not in stores.missing:
        plan.existing_entities = await _retrying(
            lambda: store.read_entities(client, stores.entities, list(plan.entities)))
    return plan


def _record(manifest: ImportManifest, plan: Plan, status: str) -> dict[str, Any]:
    linked = sum(1 for p in plan.mentions.values() if "entityId" in p)
    fingerprint = next((d.inputFingerprint for d in manifest.documents if d.documentId == plan.document_id), None)
    return store.plain({
        "source": manifest.source, "identityInstance": manifest.identityInstance, "documentId": str(plan.document_id),
        "runId": manifest.runId, "producerCommit": manifest.producer.commit, "producerModel": manifest.producer.model,
        "producerConfiguration": manifest.producer.configuration, "runTime": manifest.producer.runTime,
        "inputFingerprint": fingerprint, "textFingerprint": plan.fingerprint, "status": status, "importedAt": _now(),
        "mentions": len(plan.mentions), "linked": linked, "unresolved": len(plan.mentions) - linked,
        "skipped": len(plan.skipped), "identities": len(plan.entities),
    }, [prop.name for prop in ENTITY_IMPORT_PROPERTIES])


async def _rebuild(client: WeaviateAsyncClient, stores: Stores, document_id: UUID) -> str | None:
    """Rebuild the document's identity lists; why they are not complete, None when they are."""
    outcome = (await entity_ids.rebuild(client, stores.lists, [document_id], write=True))[0]
    return None if outcome.complete else f"identity lists {outcome.status}: {outcome.reason}"


async def apply(client: WeaviateAsyncClient, stores: Stores, manifest: ImportManifest, plan: Plan) -> Plan:
    """Write the plan: a provisional ``importing`` record, the identities, the mentions (stored, then
    the obsolete deleted), the identity lists, and the ``complete`` record last. A failure leaves the
    provisional record, so the audit reports the document and the same write repeats every step."""
    record = record_uuid(manifest.source, plan.document_id)
    try:
        await _retrying(lambda: store.upsert(client, stores.imports, {record: _record(manifest, plan, IMPORTING)}))
        if changed := plan.changed_entities():
            await _retrying(lambda: store.upsert(client, stores.entities, changed))
        if changed := plan.changed_mentions():
            await _retrying(lambda: store.upsert(client, stores.mentions, changed))
        if removed := plan.removed_mentions():
            await _retrying(lambda: store.delete(client, stores.mentions, removed))
        if reason := await _rebuild(client, stores, plan.document_id):
            plan.status, plan.reason = FAILED, reason
            return plan
        await _retrying(lambda: store.upsert(client, stores.imports, {record: _record(manifest, plan, COMPLETE)}))
        plan.status = IMPORTED
    except Exception as e:  # what was written stays; the same write continues
        plan.status, plan.reason = FAILED, f"{type(e).__name__}: {e}"
    return plan


# --- stale documents ---


async def _audit_document(client: WeaviateAsyncClient, stores: Stores, source: str, record: dict[str, Any] | None,
                          document_id: UUID) -> dict[str, Any] | None:
    """The audit's finding for one document (see ``audit``), None when there is none."""
    line = {"document": str(document_id), "run": record.get("runId") if record else None}
    document = await _retrying(lambda: store.read_document(client, stores.documents, document_id))
    if record is not None:
        if record.get("status") == IMPORTING:
            return line | {"status": INCOMPLETE, "reason": "an import did not finish"}
        if record.get("status") == STALE:
            return line | {"status": CLEARED}
        if document is None:
            return line | {"status": STALE, "reason": "the document no longer exists"}
        chunks = await _retrying(lambda: store.read_chunks(client, stores.chunks, document_id, False))
        if text_fingerprint(chunks) != record.get("textFingerprint"):
            return line | {"status": STALE, "reason": "the text or its chunks changed"}
    if stores.mentions in stores.missing:
        return None
    mentions = await _retrying(lambda: store.read_source_mentions(client, stores.mentions, document_id, source))
    runs = {m.get("runId") for m in mentions.values()}
    if mentions and record is None:
        return line | {"status": INCOMPLETE, "reason": "mentions without an import record"}
    if record is not None and runs - {record.get("runId")}:
        return line | {"status": INCOMPLETE, "reason": f"mentions of another run than the record's "
                                                       f"({sorted(map(str, runs))})"}
    if record is not None and stores.lists is not None:
        outcome = (await entity_ids.rebuild(client, stores.lists, [document_id], write=False))[0]
        if outcome.status != entity_ids.CONSISTENT:
            return line | {"status": INCOMPLETE, "reason": f"identity lists {outcome.status}"}
    if document is not None and any(m.get("documentPublic") is not document.public
                                    or m.get("yearIssued") != document.year_issued for m in mentions.values()):
        return line | {"status": OUTDATED_COPIES,
                       "reason": "documentPublic or yearIssued of mentions differ from the document's"}
    return None


async def _records(client: WeaviateAsyncClient, stores: Stores, source: str,
                   document_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
    """The import records of ``source`` for these documents, by document id: read by their
    deterministic ids, never all of the source's."""
    if stores.imports in stores.missing:
        return {}
    ids = {record_uuid(source, document_id): document_id for document_id in document_ids}
    found = await _retrying(lambda: store.read_records(client, stores.imports, list(ids)))
    return {ids[record_id]: record for record_id, record in found.items()}


async def audit(client: WeaviateAsyncClient, stores: Stores, source: str,
                document_ids: Sequence[UUID]) -> AsyncIterator[dict[str, Any]]:
    """What is wrong with these documents' imports from ``source``, one finding per document that
    has one: ``stale`` (recorded, but the text or its chunks changed since, or the document is gone),
    ``cleared`` (stale and already cleared), ``incomplete`` (the last import did not finish: mentions
    without a record, of another run, or identity lists not as derived) or ``outdated_copies`` (the
    document's visibility or year changed after the import: the mentions' copies differ; import it
    again). The records are read a page of documents at a time."""
    ids = list(dict.fromkeys(document_ids))
    for start in range(0, len(ids), DOCUMENT_PAGE):
        part = ids[start:start + DOCUMENT_PAGE]
        try:
            records = await _records(client, stores, source, part)
        except Exception as e:  # this page's documents fail; the audit goes on
            for document_id in part:
                yield {"document": str(document_id), "status": FAILED, "reason": f"{type(e).__name__}: {e}"}
            continue
        for document_id in part:
            try:
                line = await _audit_document(client, stores, source, records.get(document_id), document_id)
            except Exception as e:  # one document's failure does not stop the audit
                line = {"document": str(document_id), "status": FAILED, "reason": f"{type(e).__name__}: {e}"}
            if line:
                yield line


async def clear_stale(client: WeaviateAsyncClient, stores: Stores, source: str, record: dict[str, Any] | None,
                      document_id: UUID) -> dict[str, Any]:
    """Remove the source's mentions from a document whose text changed since its import (or that no
    longer exists), rebuild its lists and mark its record ``stale``."""
    line = {"document": str(document_id)}
    if record is None:
        return line | {"status": NOT_IMPORTED, "reason": f"no import record of {source}"}
    try:
        document = await _retrying(lambda: store.read_document(client, stores.documents, document_id))
        chunks = await _retrying(lambda: store.read_chunks(client, stores.chunks, document_id, False))
        mentions = await _retrying(lambda: store.read_source_mentions(client, stores.mentions, document_id, source))
        # An unfinished import records the new text's fingerprint before it replaces the mentions,
        # so for it only the mentions themselves tell whether they fit.
        # With none left, an unfinished clear (or import) is finished here.
        if document is not None and text_fingerprint(chunks) == record.get("textFingerprint") and (
                record.get("status") != IMPORTING
                or (mentions and await _fit(client, stores, document_id, chunks, set(mentions)))):
            return line | {"status": NOT_STALE, "reason": "the text is unchanged" + (
                "; an unfinished import is finished by running its write again"
                if record.get("status") == IMPORTING else "")}
        if document is not None and (
                problem := await _other_sources_problem(client, stores, document_id, chunks, set(mentions))):
            return line | {"status": BLOCKED, "reason": problem}
        if mentions:
            await _retrying(lambda: store.delete(client, stores.mentions, list(mentions)))
        if document is not None and (reason := await _rebuild(client, stores, document_id)):
            return line | {"status": FAILED, "reason": reason}
        cleared = {**record, "status": STALE, "mentions": 0, "linked": 0, "unresolved": 0, "importedAt": _now()}
        await _retrying(lambda: store.upsert(client, stores.imports, {record_uuid(source, document_id): cleared}))
        return line | {"status": CLEARED, "removed": len(mentions)} | (
            {} if document is not None else {"reason": "the document no longer exists"})
    except Exception as e:
        return line | {"status": FAILED, "reason": f"{type(e).__name__}: {e}"}


# --- a run ---


async def _scan(read) -> set[UUID]:
    """The documents of every page of a cursor pass (``read(after)`` gives a page and the next
    cursor), each page retried on its own."""
    found: set[UUID] = set()
    after = None
    while True:
        page, after = await _retrying(lambda: read(after))
        found |= page
        if after is None:
            return found


def _count(counts: Counter, line: dict[str, Any]) -> None:
    """Add one document's line to the counts of a run."""
    counts[line["status"]] += 1
    for key, value in (line.get("mentions") or {}).items():
        counts[f"mentions_{key}"] += value
    for key, value in (line.get("identities") or {}).items():
        counts[f"identities_{key}"] += value
    counts["skipped"] += sum((line.get("skipped") or {}).values())


async def run(client: WeaviateAsyncClient, names: CollectionNames, assets: PageAssetStore, *, report: Path,
              endpoint: str, source: str, write: bool, snapshot_folder: Path | None = None,
              manifest: ImportManifest | None = None, document_ids: Sequence[UUID] | None = None,
              clear: bool = False, progress: Callable[[str], None] = _progress) -> dict[str, Any]:
    """One check, import or clearing (the package docstring); returns the report. Raises ``Refused``
    before writing anything."""
    lines_file = manifest_path(report)
    for existing in (report, lines_file):
        if existing.exists():
            raise Refused(f"The report {existing} already exists; give a new file name")
    if write and not document_ids:
        raise Refused("A write needs --document-ids")
    if manifest is not None and manifest.source != source:
        raise Refused(f"--source {source} is not the manifest's source {manifest.source}")
    stores = await open_stores(client, names, write=write)
    if manifest is not None and stores.imports not in stores.missing:
        other = await _retrying(lambda: store.other_instance(client, stores.imports, source,
                                                             manifest.identityInstance))
        if other is not None:
            raise Refused(f"The source {source} holds identities minted by {other}, the snapshot's by "
                          f"{manifest.identityInstance}: the same person would get two identities. Import it under "
                          "its own source namespace or into a fresh store. Nothing was written")
    mode = ("clear-stale" if clear else "write") if write else "check"
    counts: Counter = Counter(skipped=0)
    audit_counts: Counter = Counter()
    state: dict[str, Any] = {
        "endpoint": endpoint, "mode": mode, "source": source, "snapshot": str(snapshot_folder) if snapshot_folder else None,
        "manifest": manifest.model_dump(by_alias=True, mode="json", exclude={"documents"}) if manifest else None,
        "missing_collections": list(stores.missing), "identity_lists": stores.lists is not None,
        "started": _now(), "finished": None, "counts": {}, "audit_counts": {}, "lines": str(lines_file)}

    def save() -> None:
        state["counts"], state["audit_counts"] = dict(sorted(counts.items())), dict(sorted(audit_counts.items()))
        _write_json(report, state)

    def document_done(line: dict[str, Any]) -> None:
        _count(counts, line)
        _append(lines_file, [{"kind": "document", **line}])
        save()
    save()

    if clear:
        selected = list(dict.fromkeys(document_ids or ()))
        for start in range(0, len(selected), DOCUMENT_PAGE):
            part = selected[start:start + DOCUMENT_PAGE]
            try:
                records = await _records(client, stores, source, part)
            except Exception as e:  # this page's documents fail; the others go on
                for document_id in part:
                    document_done({"document": str(document_id), "status": FAILED,
                                   "reason": f"{type(e).__name__}: {e}"})
                continue
            for document_id in part:
                document_done(await clear_stale(client, stores, source, records.get(document_id), document_id))
    elif manifest is not None and snapshot_folder is not None:
        progress("Reading the identities of the snapshot")
        snapshot = read_snapshot(snapshot_folder, manifest, progress)
        state["identity_value_conflicts"] = dict(snapshot.identities.conflicts)
        selected = list(dict.fromkeys(document_ids or manifest.document_ids()))
        for number, document_id in enumerate(selected, 1):
            try:
                plan = await plan_document(client, stores, assets, snapshot, document_id)
            except Exception as e:  # one document's failure does not stop the others
                plan = Plan(document_id, FAILED, f"{type(e).__name__}: {e}")
            if write and plan.status == PLANNED:
                plan = await apply(client, stores, manifest, plan)
            document_done(plan.summary() | ({"fingerprint": plan.fingerprint} if plan.fingerprint else {}))
            progress(f"document {number} of {len(selected)}: {document_id} {plan.status}")
    if not write:
        audited = list(document_ids or ())
        if not audited:  # the snapshot's documents, every recorded one and every one with this source's mentions
            recorded = set() if stores.imports in stores.missing else await _scan(
                lambda after: store.recorded_documents(client, stores.imports, source, after, store.SCAN_PAGE))
            mentioned = set() if stores.mentions in stores.missing else await _scan(
                lambda after: store.source_documents(client, stores.mentions, source, after, store.SCAN_PAGE))
            audited = [*(manifest.document_ids() if manifest else ()), *sorted(recorded | mentioned)]
        async for line in audit(client, stores, source, audited):
            audit_counts[line["status"]] += 1
            _append(lines_file, [{"kind": "audit", **line}])
            save()
    state["finished"] = _now()
    save()
    return state


def exit_code(result: dict[str, Any]) -> int:
    """0 when every document was imported or cleared (a write) or can be imported and nothing is
    stale or incomplete (a check; documents already cleared are reported only); 1 otherwise."""
    return 1 if any(n for status, n in result["audit_counts"].items() if status != CLEARED) \
        or any(result["counts"].get(status) for status in STATUSES if status not in DONE) else 0
