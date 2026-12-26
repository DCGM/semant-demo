"""The identities of documents and chunks: ``Documents.entityIds`` and ``Chunks.entityIds`` (#995).

``text[]``, ``field`` tokenization, filterable, not searchable: entity ids matched as whole values
(``contains_any``). What they hold is derived from ``Mention`` (``features/entities/membership.py``).

Writes are merges of the single property: text, vectors, references and other properties are kept.
Collection names are resolved through aliases by the caller. Never creates, drops or alters a
collection; ``add_property`` only adds the property, on explicit request.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.query import Filter

from semant_demo.adapters.weaviate.entities import ENTITY_IDS as PROPERTY, entity_ids_property
from semant_demo.adapters.weaviate.paging import fetch_all_excluding
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.features.entities.membership import ChunkText, LocatedMention

DOCUMENT_LINK = "document"
DOCUMENT_CHUNK_PAGE = MAX_QUERY_RESULTS
"""Mentions or chunks per query of one document's reads (``paging.fetch_all_excluding``): every
query excludes the ids already read, so the work grows with the square of the number of pages."""
ID_BATCH = 500
"""Ids per query (``contains_any``)."""


async def add_property(client: WeaviateAsyncClient, collection: str) -> None:
    """Declare ``entityIds`` on ``collection`` (a real collection name, not an alias); existing
    objects have no value."""
    await client.collections.get(collection).config.add_property(entity_ids_property())


def _uuid(value) -> UUID | None:
    return None if value is None else UUID(str(value))


def _listed(obj) -> tuple[str, ...]:
    """The stored list, empty when absent."""
    return tuple(obj.properties.get(PROPERTY) or ())


@dataclass(frozen=True)
class StoredChunk:
    chunk: ChunkText
    listed: tuple[str, ...]


async def read_mentions(client: WeaviateAsyncClient, collection: str, document_id: UUID) -> list[LocatedMention]:
    """All mentions of the document, linked or not, whatever their source and visibility."""
    objects = await fetch_all_excluding(
        client.collections.get(collection), filters=Filter.by_property("documentId").equal(document_id),
        page_size=DOCUMENT_CHUNK_PAGE,
        return_properties=["entityId", "chunkId", "documentStartChar", "documentEndChar", "text"])
    return [LocatedMention(id=o.uuid, entity_id=_uuid(p.get("entityId")), chunk_id=_uuid(p.get("chunkId")),
                           start_char=p.get("documentStartChar"), end_char=p.get("documentEndChar"),
                           text=p.get("text"))
            for o in objects for p in (o.properties,)]


async def read_chunks(client: WeaviateAsyncClient, collection: str, document_id: UUID) -> list[StoredChunk]:
    """All chunks of the document, in no particular order."""
    objects = await fetch_all_excluding(
        client.collections.get(collection), filters=Filter.by_ref(DOCUMENT_LINK).by_id().equal(document_id),
        page_size=DOCUMENT_CHUNK_PAGE, return_properties=["startChar", "text", PROPERTY])
    return [StoredChunk(ChunkText(o.uuid, o.properties.get("startChar"), o.properties.get("text") or ""), _listed(o))
            for o in objects]


async def read_listed(client: WeaviateAsyncClient, collection: str, ids: Sequence[UUID]) -> dict[UUID, tuple[str, ...]]:
    """The stored lists of the objects with these ids that exist."""
    found: dict[UUID, tuple[str, ...]] = {}
    for start in range(0, len(ids), ID_BATCH):
        part = list(ids[start:start + ID_BATCH])
        response = await client.collections.get(collection).query.fetch_objects(
            filters=Filter.by_id().contains_any(part), limit=len(part), return_properties=[PROPERTY])
        found.update((o.uuid, _listed(o)) for o in response.objects)
    return found


async def write_listed(client: WeaviateAsyncClient, collection: str, object_id: UUID,
                       entity_ids: Sequence[str]) -> None:
    """Replace the list of a document or chunk (a merge: everything else is kept)."""
    await client.collections.get(collection).data.update(uuid=object_id, properties={PROPERTY: list(entity_ids)})


# --- every document with mentions or lists: cursor passes over whole collections, because the
# deployed collections have no null-state index to select the objects that have a list ---


async def mentioned_documents(client: WeaviateAsyncClient, mentions: str, after: UUID | None,
                              limit: int) -> tuple[list[UUID], UUID | None]:
    """The documents of up to ``limit`` mentions following ``after`` in id order, and the last
    mention's id (None after the last page)."""
    response = await client.collections.get(mentions).query.fetch_objects(
        limit=limit, after=after, return_properties=["documentId"])
    found = [_uuid(o.properties.get("documentId")) for o in response.objects]
    return [i for i in found if i is not None], _cursor(response.objects, limit)


async def listing_documents(client: WeaviateAsyncClient, documents: str, after: UUID | None,
                            limit: int) -> tuple[list[UUID], UUID | None]:
    """Those of up to ``limit`` documents following ``after`` whose list is not empty, and the cursor."""
    response = await client.collections.get(documents).query.fetch_objects(
        limit=limit, after=after, return_properties=[PROPERTY])
    return [o.uuid for o in response.objects if _listed(o)], _cursor(response.objects, limit)


def _cursor(objects: list, limit: int) -> UUID | None:
    return objects[-1].uuid if len(objects) == limit else None
