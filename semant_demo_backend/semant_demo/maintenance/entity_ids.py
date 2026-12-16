"""Check, and on explicit request rebuild, the identity lists of documents and chunks (#995).

``Documents.entityIds`` and ``Chunks.entityIds`` hold the identities (``Entity``) mentioned in a
document and in a chunk, so a search can filter by them natively. They are derived from ``Mention``
alone (the rules are in ``features/entities/membership.py``) and can be rebuilt at any time.

``rebuild`` is the one implementation: the PeopleGator import (#945) calls it for the documents it
replaced, this command for the documents listed or for all of them.

Check (read-only, the default)::

    python -m semant_demo.maintenance.entity_ids --check REPORT [--document-ids FILE]

Write::

    python -m semant_demo.maintenance.entity_ids --write REPORT --confirm-endpoint HOST:PORT \\
        [--document-ids FILE]

``FILE`` has one document UUID per line. Without it, every document that has a mention or a nonempty
list (its own or on one of its chunks) is taken; finding them passes once over the ids and lists of
all documents and chunks. Per document it reads the mentions and the chunks' text, positions and
lists (never vectors), and ``--write`` then replaces only the lists that differ, also clearing one
that should be empty, and reads them back. Nothing but ``entityIds`` is changed.

Each document ends as one of:

* ``consistent``: every list is as derived;
* ``differs`` (check) / ``written`` (write): some lists were not as derived;
* ``needs_import``: a mention does not match the document's current text, or a position is missing,
  so the lists cannot be derived and are **left as they are**. Import the document's mentions
  again (or add the chunk positions, ``chunk_positions``), then rebuild;
* ``missing_document``: no such document;
* ``failed``: a read or write failed, or a list did not read back. Run the same again.

``REPORT`` (a new JSON file, replaced after each page of documents) holds the endpoint, the counts
and every document that did not end ``consistent``. A run repeated after an interruption or a failure
writes only what is still missing. Lists of chunks without an existing document are counted
(``chunks_without_document``) and left alone.

Exit code 0 when every list is as derived (a check: nothing differs), 1 otherwise, 2 when refused:
a missing collection or property (``entity_schema`` declares it; this command never changes the
schema), another ``--confirm-endpoint`` or an existing ``REPORT``. Run while nothing else writes
mentions or chunks.
"""
import argparse
import asyncio
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from weaviate import WeaviateAsyncClient

from semant_demo.adapters.weaviate import entity_lists as store
from semant_demo.adapters.weaviate.document_cleanup import resolve_collection
from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.features.entities.membership import StaleMentions, derive
from semant_demo.maintenance.chunk_document_public import read_document_ids
from semant_demo.maintenance.chunk_year import _gather, _now, _progress, _retrying, _write_json
from semant_demo.maintenance.entity_schema import property_differences

CONCURRENCY = 8
"""Documents rebuilt in parallel, and lists written in parallel (of all those documents together)."""
DOCUMENT_PAGE = 100
"""Documents between two updates of the report."""
SCAN_PAGE = 1000
QUERY_TIMEOUT = 600

CONSISTENT, DIFFERS, WRITTEN = "consistent", "differs", "written"
NEEDS_IMPORT, MISSING, FAILED = "needs_import", "missing_document", "failed"
STATUSES = (CONSISTENT, DIFFERS, WRITTEN, NEEDS_IMPORT, MISSING, FAILED)


@dataclass(frozen=True)
class Stores:
    """The collections (aliases resolved) the lists are derived from and stored in."""
    documents: str
    chunks: str
    mentions: str


@dataclass(frozen=True)
class Outcome:
    """How the rebuild of one document ended."""
    document_id: UUID
    status: str
    document: bool = False
    """The document's own list differed."""
    chunks: int = 0
    """Chunk lists that differed."""
    reason: str | None = None

    @property
    def complete(self) -> bool:
        """Every list of the document is stored as derived."""
        return self.status in (CONSISTENT, WRITTEN)


async def open_stores(client: WeaviateAsyncClient, names: CollectionNames) -> Stores:
    """The collections; raises ``LookupError`` for a missing one or one that does not declare
    ``entityIds`` as expected."""
    stores = Stores(*[await resolve_collection(client, name) for name in (
        names.document_collection_name, names.chunks_collection_name, names.mention_collection_name)])
    for collection in (stores.documents, stores.chunks, stores.mentions):
        if not await client.collections.exists(collection):
            raise LookupError(f"Collection {collection} does not exist")
    for collection in (stores.documents, stores.chunks):
        differences = await property_differences(client, collection, (store.entity_ids_property(),))
        if differences:
            raise LookupError(f"{collection} does not declare {store.PROPERTY} as expected "
                              f"({json.dumps(differences)}); if it is missing, run "
                              "python -m semant_demo.maintenance.entity_schema --apply. Nothing was written")
    return stores


async def _write(client: WeaviateAsyncClient, collection: str, lists: dict[UUID, tuple[str, ...]],
                 writes: asyncio.Semaphore) -> str | None:
    """Store the lists and read them back; why some are not stored, None when all are."""
    errors: list[str] = []

    async def write(object_id: UUID) -> None:
        try:
            async with writes:
                await _retrying(lambda: store.write_listed(client, collection, object_id, lists[object_id]))
        except Exception as e:  # may have been written all the same; the read below tells
            errors.append(f"{type(e).__name__}: {e}")
    await asyncio.gather(*(write(i) for i in lists))
    stored = await _retrying(lambda: store.read_listed(client, collection, list(lists)))
    wrong = [i for i in lists if stored.get(i) != lists[i]]
    if not wrong:
        return None
    return f"{len(wrong)} lists of {collection} did not read back, e.g. {wrong[0]}" + (
        f" ({errors[0]})" if errors else "")


async def _rebuild_document(client: WeaviateAsyncClient, stores: Stores, document_id: UUID, write: bool,
                            writes: asyncio.Semaphore) -> Outcome:
    own = await _retrying(lambda: store.read_listed(client, stores.documents, [document_id]))
    if document_id not in own:
        return Outcome(document_id, MISSING)
    mentions = await _retrying(lambda: store.read_mentions(client, stores.mentions, document_id))
    chunks = await _retrying(lambda: store.read_chunks(client, stores.chunks, document_id))
    try:
        expected = derive(mentions, [c.chunk for c in chunks])
    except StaleMentions as e:
        return Outcome(document_id, NEEDS_IMPORT, reason=str(e))

    of_document = {} if own[document_id] == expected.document else {document_id: expected.document}
    of_chunks = {c.chunk.id: expected.chunks[c.chunk.id] for c in chunks if c.listed != expected.chunks[c.chunk.id]}
    if not of_document and not of_chunks:
        return Outcome(document_id, CONSISTENT)
    status, reason = DIFFERS, None
    if write:
        reasons = [await _write(client, stores.chunks, of_chunks, writes) if of_chunks else None,
                   await _write(client, stores.documents, of_document, writes) if of_document else None]
        reason = "; ".join(filter(None, reasons)) or None
        status = FAILED if reason else WRITTEN
    return Outcome(document_id, status, bool(of_document), len(of_chunks), reason)


async def rebuild(client: WeaviateAsyncClient, stores: Stores, document_ids: Sequence[UUID], *, write: bool,
                  concurrency: int = CONCURRENCY) -> list[Outcome]:
    """Bring the lists of these documents and of their chunks to what their mentions say, or
    (without ``write``) tell what would change. One outcome per distinct document, in order.

    Never raises for a document: a failure is its ``failed`` outcome. An import is complete only
    when every outcome is ``complete``."""
    writes = asyncio.Semaphore(concurrency)

    async def one(document_id: UUID) -> Outcome:
        try:
            return await _rebuild_document(client, stores, document_id, write, writes)
        except Exception as e:  # some lists may have been written; a rerun continues
            return Outcome(document_id, FAILED, reason=f"{type(e).__name__}: {e}")
    return await _gather(list(dict.fromkeys(document_ids)), concurrency, one)


async def _scan(read) -> list:
    """Everything a cursor pass returns; ``read(after)`` gives a page and the next cursor."""
    found, after = [], None
    while True:
        page, after = await _retrying(lambda: read(after))
        found += page
        if after is None:
            return found


async def find_documents(client: WeaviateAsyncClient, stores: Stores) -> tuple[list[UUID], list[UUID]]:
    """Every document with a mention or a nonempty list, sorted; and the chunks with a nonempty
    list but no existing document."""
    mentioned = await _scan(lambda after: store.mentioned_documents(client, stores.mentions, after, SCAN_PAGE))
    listing = await _scan(lambda after: store.listing_documents(client, stores.documents, after, SCAN_PAGE))
    chunks = await _scan(lambda after: store.listing_chunks(client, stores.chunks, after, SCAN_PAGE))
    documents = {*mentioned, *listing, *(document for _, document in chunks if document is not None)}
    return sorted(documents), [chunk for chunk, document in chunks if document is None]


async def run(client: WeaviateAsyncClient, names: CollectionNames, *, report: Path, endpoint: str, write: bool,
              document_ids: Sequence[UUID] | None = None, concurrency: int = CONCURRENCY,
              progress=_progress) -> dict[str, Any]:
    """One check or rebuild (see the module docstring) of these documents, or of all; returns the
    report. Raises ``LookupError`` before writing anything when refused."""
    if report.exists():
        raise LookupError(f"The report {report} already exists; give a new file name")
    stores = await open_stores(client, names)
    counts = dict.fromkeys(STATUSES, 0) | {"document_lists": 0, "chunk_lists": 0, "chunks_without_document": 0}
    state: dict[str, Any] = {
        "endpoint": endpoint, **vars(stores), "mode": "write" if write else "check",
        "scope": "all" if document_ids is None else "listed", "started": _now(), "finished": None,
        "total": None, "counts": counts, "reported": []}
    _write_json(report, state)
    if document_ids is None:
        progress("Finding the documents with mentions or lists")
        document_ids, orphans = await find_documents(client, stores)
        counts["chunks_without_document"] = len(orphans)
        state["reported"] += [{"chunk": str(i), "status": "chunk_without_document"} for i in orphans]
    ids = list(dict.fromkeys(document_ids))
    state["total"] = len(ids)
    for start in range(0, len(ids), DOCUMENT_PAGE):
        outcomes = await rebuild(client, stores, ids[start:start + DOCUMENT_PAGE], write=write,
                                 concurrency=concurrency)
        for status, number in Counter(o.status for o in outcomes).items():
            counts[status] += number
        for o in outcomes:
            counts["document_lists"] += o.document
            counts["chunk_lists"] += o.chunks
            if o.status != CONSISTENT:
                state["reported"].append({"document": str(o.document_id), "status": o.status, "reason": o.reason,
                                          "document_list": o.document, "chunk_lists": o.chunks})
        _write_json(report, state)
        progress(f"documents {min(start + DOCUMENT_PAGE, len(ids))} of {len(ids)} "
                 + " ".join(f"{s} {counts[s]}" for s in STATUSES if counts[s]))
    state["finished"] = _now()
    _write_json(report, state)
    return state


def exit_code(result: dict[str, Any]) -> int:
    """0 only when every list is stored as derived."""
    counts = result["counts"]
    return 1 if counts["chunks_without_document"] or any(
        counts[s] for s in STATUSES if s not in (CONSISTENT, WRITTEN)) else 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, metavar="REPORT",
                      help="compare the stored lists with the mentions (read-only)")
    mode.add_argument("--write", type=Path, metavar="REPORT", help="rewrite the lists that differ")
    p.add_argument("--confirm-endpoint", metavar="HOST:PORT", help="with --write: the configured Weaviate endpoint")
    p.add_argument("--document-ids", type=Path, metavar="FILE", help="only these documents (one UUID per line)")
    p.add_argument("--concurrency", type=int, default=CONCURRENCY,
                   help=f"documents, and list writes, in parallel (default {CONCURRENCY})")
    return p


async def _main(argv: list[str]) -> int:
    from semant_demo.adapters.weaviate.client import connect_weaviate
    from semant_demo.config import Config

    args = _parser().parse_args(argv)
    config = Config()
    endpoint = f"{config.WEAVIATE_HOST}:{config.WEAVIATE_REST_PORT}"
    if args.write and args.confirm_endpoint != endpoint:
        print(f"Refusing to write: configured endpoint {endpoint}, --confirm-endpoint {args.confirm_endpoint}",
              file=sys.stderr)
        return 2
    print(f"Weaviate endpoint: {endpoint}", file=sys.stderr)
    ids = read_document_ids(args.document_ids) if args.document_ids else None
    client = await connect_weaviate(config, query_timeout=QUERY_TIMEOUT)
    try:
        result = await run(client, config.collectionNames, report=args.write or args.check, endpoint=endpoint,
                           write=bool(args.write), document_ids=ids, concurrency=args.concurrency)
        print(json.dumps({k: v for k, v in result.items() if k != "reported"}, indent=2))
        return exit_code(result)
    except LookupError as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        await client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
