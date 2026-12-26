"""Reads and writes of the entity import (#945, ``maintenance/entity_import``).

Reads a document (visibility, year), its chunks (text, positions, ``layoutStart``; never
vectors), the mentions one source has imported into it, identities and import records by id, and
the documents a source has recorded or mentions in (cursor passes over whole collections: their
size is not bounded, #1043). Writes are whole objects with deterministic ids: an insert of an
existing id replaces it (Weaviate's batch upsert), so a property left out is removed. Collection
names are resolved through aliases by the caller. Never creates, drops or alters a collection.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from semant_demo.adapters.weaviate.documents import LAYOUT_START
from semant_demo.adapters.weaviate.paging import fetch_all_excluding
from semant_demo.config import MAX_QUERY_RESULTS

DOCUMENT_CHUNK_PAGE = MAX_QUERY_RESULTS
"""Chunks or mentions per query of one document's reads (``paging.fetch_all_excluding``): every
query excludes the ids already read, so the work grows with the square of the number of pages."""
ID_BATCH = 500
"""Ids per query (``contains_any``)."""
SCAN_PAGE = 1000
"""Objects per page of a cursor pass."""
WRITE_BATCH = 200

MENTION_FIELDS = ("entityId", "entityType", "documentId", "chunkId", "start", "end", "documentStartChar",
                  "documentEndChar", "documentStartWord", "documentEndWord", "text", "leftContext", "rightContext",
                  "yearIssued", "documentPublic", "confidence", "source", "runId")
ENTITY_FIELDS = ("type", "name", "aliases", "description", "birthYear", "deathYear", "wikidataId", "nkcrId",
                 "peoplegatorId", "source", "runId")


@dataclass(frozen=True)
class StoredDocument:
    public: bool
    """``Documents.public`` is exactly true."""
    year_issued: int | None


@dataclass(frozen=True)
class StoredChunk:
    id: UUID
    order: int | None
    text: str
    start_char: int | None
    start_word: int | None
    word_open_at_start: bool | None
    layout_start: dict[str, Any] | None


def plain(properties: dict[str, Any], fields: Sequence[str]) -> dict[str, Any]:
    """The given fields as comparable values (UUIDs as strings, absent and None left out)."""
    found = {}
    for name in fields:
        value = properties.get(name)
        if value is None or value == []:
            continue
        found[name] = str(value) if isinstance(value, UUID) else value
    return found


async def read_document(client: WeaviateAsyncClient, documents: str, document_id: UUID) -> StoredDocument | None:
    obj = await client.collections.get(documents).query.fetch_object_by_id(
        document_id, return_properties=["public", "yearIssued"])
    if obj is None:
        return None
    year = obj.properties.get("yearIssued")
    return StoredDocument(public=obj.properties.get("public") is True, year_issued=None if year is None else int(year))


async def read_chunks(client: WeaviateAsyncClient, chunks: str, document_id: UUID,
                      with_anchor: bool) -> list[StoredChunk]:
    """Every chunk of the document, in ``order``. ``with_anchor``: ``layoutStart`` is declared."""
    objects = await fetch_all_excluding(
        client.collections.get(chunks), filters=Filter.by_ref("document").by_id().equal(document_id),
        page_size=DOCUMENT_CHUNK_PAGE, return_properties=["order", "text", "startChar", "startWord", "wordOpenAtStart"]
        + ([LAYOUT_START] if with_anchor else []))
    found = [StoredChunk(id=o.uuid, order=o.properties.get("order"), text=o.properties.get("text") or "",
                         start_char=o.properties.get("startChar"), start_word=o.properties.get("startWord"),
                         word_open_at_start=o.properties.get("wordOpenAtStart"),
                         layout_start=o.properties.get(LAYOUT_START)) for o in objects]
    return sorted(found, key=lambda c: (c.order is None, c.order or 0))


async def read_source_mentions(client: WeaviateAsyncClient, mentions: str, document_id: UUID,
                               source: str) -> dict[UUID, dict[str, Any]]:
    """The mentions ``source`` has imported into the document, by id."""
    objects = await fetch_all_excluding(
        client.collections.get(mentions), page_size=DOCUMENT_CHUNK_PAGE, return_properties=list(MENTION_FIELDS),
        filters=Filter.by_property("documentId").equal(document_id) & Filter.by_property("source").equal(source))
    return {o.uuid: plain(o.properties, MENTION_FIELDS) for o in objects}


async def read_entities(client: WeaviateAsyncClient, entities: str, ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
    """The existing identities among ``ids``."""
    found: dict[UUID, dict[str, Any]] = {}
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), ID_BATCH):
        part = ids[start:start + ID_BATCH]
        response = await client.collections.get(entities).query.fetch_objects(
            filters=Filter.by_id().contains_any(part), limit=len(part), return_properties=list(ENTITY_FIELDS))
        found.update((o.uuid, plain(o.properties, ENTITY_FIELDS)) for o in response.objects)
    return found


async def read_records(client: WeaviateAsyncClient, imports: str, ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
    """The existing import records among these record ids, by record id (``documentId`` as a string)."""
    found: dict[UUID, dict[str, Any]] = {}
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), ID_BATCH):
        part = ids[start:start + ID_BATCH]
        response = await client.collections.get(imports).query.fetch_objects(
            filters=Filter.by_id().contains_any(part), limit=len(part))
        found.update((o.uuid, {**o.properties, "documentId": str(o.properties.get("documentId"))})
                     for o in response.objects)
    return found


async def other_instance(client: WeaviateAsyncClient, imports: str, source: str, instance: str) -> str | None:
    """The identity instance of one import record of ``source`` minted by another than ``instance``,
    None when there is none."""
    response = await client.collections.get(imports).query.fetch_objects(
        filters=Filter.by_property("source").equal(source) & Filter.by_property("identityInstance").not_equal(instance),
        limit=1, return_properties=["identityInstance"])
    return next((str(o.properties.get("identityInstance")) for o in response.objects), None)


async def _documents_of(client: WeaviateAsyncClient, collection: str, source: str, after: UUID | None,
                        limit: int) -> tuple[set[UUID], UUID | None]:
    """The documents of the objects of ``source`` among up to ``limit`` objects of ``collection``
    following ``after`` in id order (a cursor takes no filter), and the cursor (None after the last page)."""
    response = await client.collections.get(collection).query.fetch_objects(
        limit=limit, after=after, return_properties=["documentId", "source"])
    found = {UUID(str(o.properties["documentId"])) for o in response.objects
             if o.properties.get("source") == source and o.properties.get("documentId") is not None}
    return found, response.objects[-1].uuid if len(response.objects) == limit else None


async def recorded_documents(client: WeaviateAsyncClient, imports: str, source: str, after: UUID | None,
                             limit: int) -> tuple[set[UUID], UUID | None]:
    """One page of a pass over all import records: the documents recorded by ``source``."""
    return await _documents_of(client, imports, source, after, limit)


async def source_documents(client: WeaviateAsyncClient, mentions: str, source: str, after: UUID | None,
                           limit: int) -> tuple[set[UUID], UUID | None]:
    """One page of a pass over all mentions: the documents with mentions of ``source``."""
    return await _documents_of(client, mentions, source, after, limit)


async def upsert(client: WeaviateAsyncClient, collection: str, objects: dict[UUID, dict[str, Any]]) -> None:
    """Store these objects whole (an existing one is replaced); raises on any error."""
    items = list(objects.items())
    for start in range(0, len(items), WRITE_BATCH):
        result = await client.collections.get(collection).data.insert_many(
            [DataObject(uuid=i, properties=p) for i, p in items[start:start + WRITE_BATCH]])
        if result.errors:
            error = next(iter(result.errors.values()))
            raise RuntimeError(f"{len(result.errors)} objects of {collection} were not written: {error.message}")


async def delete(client: WeaviateAsyncClient, collection: str, ids: Sequence[UUID]) -> None:
    """Delete these objects; raises when some could not be."""
    ids = list(ids)
    for start in range(0, len(ids), ID_BATCH):
        part = ids[start:start + ID_BATCH]
        result = await client.collections.get(collection).data.delete_many(where=Filter.by_id().contains_any(part))
        if result.failed:
            raise RuntimeError(f"{result.failed} objects of {collection} were not deleted")
