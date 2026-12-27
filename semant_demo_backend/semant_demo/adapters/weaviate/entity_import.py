"""Reads and writes of the entity import (#945, ``maintenance/entity_import``).

Reads a document (visibility, year), its chunks (text, positions, ``layoutStart``; never
vectors), the mentions one source has imported into it, identities by id and the import records
of a source. Writes are whole objects with deterministic ids: an insert of an existing id
replaces it (Weaviate's batch upsert), so a property left out is removed. Collection names are
resolved through aliases by the caller. Never creates, drops or alters a collection.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.aggregate import GroupByAggregate
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from semant_demo.adapters.weaviate.documents import LAYOUT_START
from semant_demo.adapters.weaviate.paging import fetch_all_excluding

PAGE_SIZE = 500
GROUP_LIMIT = 10_000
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
        page_size=PAGE_SIZE, return_properties=["order", "text", "startChar", "startWord", "wordOpenAtStart"]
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
        client.collections.get(mentions), page_size=PAGE_SIZE, return_properties=list(MENTION_FIELDS),
        filters=Filter.by_property("documentId").equal(document_id) & Filter.by_property("source").equal(source))
    return {o.uuid: plain(o.properties, MENTION_FIELDS) for o in objects}


async def read_entities(client: WeaviateAsyncClient, entities: str, ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
    """The existing identities among ``ids``."""
    found: dict[UUID, dict[str, Any]] = {}
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), PAGE_SIZE):
        part = ids[start:start + PAGE_SIZE]
        response = await client.collections.get(entities).query.fetch_objects(
            filters=Filter.by_id().contains_any(part), limit=len(part), return_properties=list(ENTITY_FIELDS))
        found.update((o.uuid, plain(o.properties, ENTITY_FIELDS)) for o in response.objects)
    return found


async def read_imports(client: WeaviateAsyncClient, imports: str, source: str) -> dict[UUID, dict[str, Any]]:
    """The import records of ``source``, by document id."""
    objects = await fetch_all_excluding(client.collections.get(imports), page_size=PAGE_SIZE,
                                        filters=Filter.by_property("source").equal(source))
    return {UUID(str(o.properties["documentId"])): {**o.properties, "documentId": str(o.properties["documentId"])}
            for o in objects if o.properties.get("documentId") is not None}


async def source_documents(client: WeaviateAsyncClient, mentions: str, source: str) -> list[UUID]:
    """The documents that have mentions of ``source``."""
    response = await client.collections.get(mentions).aggregate.over_all(
        filters=Filter.by_property("source").equal(source),
        group_by=GroupByAggregate(prop="documentId", limit=GROUP_LIMIT), total_count=True)
    found = [UUID(str(g.grouped_by.value)) for g in response.groups]
    if len(found) >= GROUP_LIMIT:
        raise RuntimeError(f"more than {GROUP_LIMIT} documents have mentions of {source}; give --document-ids")
    return found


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
    for start in range(0, len(ids), PAGE_SIZE):
        part = ids[start:start + PAGE_SIZE]
        result = await client.collections.get(collection).data.delete_many(where=Filter.by_id().contains_any(part))
        if result.failed:
            raise RuntimeError(f"{result.failed} objects of {collection} were not deleted")
