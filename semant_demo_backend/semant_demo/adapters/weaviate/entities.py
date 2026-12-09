"""The corpus-wide entity store (#944): ``Entity`` (an identity, e.g. a person) and ``Mention``
(one located occurrence in a chunk, linked to at most one entity).

Both collections are single-tenant, without vectors and without references: ids are ``uuid``
properties filtered by value (ADR 0013). This module defines them (``create_entity_collections``,
used by the schema command ``maintenance/entity_schema.py`` and the test stores) and reads them;
the application never creates or changes them and writes nothing here (the import is #945).

Access: every mention read selects ``documentPublic == true`` inside the query (before sorting,
paging and counting); an absent value is not public. Entity reads take only mentions with a
current link (``LINKED_STATES``): a ``rejected`` link is kept so that a re-import does not link it
again, but it is not a mention of that entity. Whether a document's mentions may be read at all is
decided by the caller (``features/entities/service.py``).

A store without the two collections (an existing store before the schema command has run) reads
as one without entities: ``available`` is checked per read until both exist.
"""
import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.aggregate import GroupByAggregate
from weaviate.classes.config import Configure, DataType, Property, Tokenization
from weaviate.classes.query import Filter, Metrics, Sort

from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.adapters.weaviate.paging import fetch_all_excluding

logger = logging.getLogger(__name__)

GROUP_LIMIT = 10_000
"""The most groups (entities, documents, name variants) one grouped aggregate reads; a result
that reaches it is reported as incomplete, never silently cut."""

READ_BATCH = 500
"""Ids per ``contains_any`` read of entities."""

LINKED_STATES = ("automatic", "manual", "verified")
"""The ``Mention.linkState`` values that count as a mention of the linked entity."""

ATTRIBUTE_PROPERTIES = (
    Property(name="birthYear", data_type=DataType.INT),
    Property(name="deathYear", data_type=DataType.INT),
)
"""The nested properties of ``Entity.attributes`` (Weaviate declares every nested property)."""


def _keyword(name: str) -> Property:
    """A text matched as a whole value: filterable, not searchable."""
    return Property(name=name, data_type=DataType.TEXT, tokenization=Tokenization.FIELD,
                    index_filterable=True, index_searchable=False)


def _unindexed_text(name: str) -> Property:
    return Property(name=name, data_type=DataType.TEXT, index_filterable=False, index_searchable=False)


ENTITY_PROPERTIES = (
    _keyword("type"),
    Property(name="name", data_type=DataType.TEXT),
    Property(name="aliases", data_type=DataType.TEXT_ARRAY),
    _keyword("wikidataId"),
    _keyword("nkcrId"),
    _keyword("peoplegatorId"),
    Property(name="attributes", data_type=DataType.OBJECT, nested_properties=list(ATTRIBUTE_PROPERTIES)),
    _keyword("status"),
    Property(name="mergedInto", data_type=DataType.UUID),
    _keyword("origin"),
    _keyword("runId"),
    _keyword("dataVersion"),
)

MENTION_PROPERTIES = (
    Property(name="entityId", data_type=DataType.UUID),
    _keyword("entityType"),
    Property(name="documentId", data_type=DataType.UUID),
    Property(name="chunkId", data_type=DataType.UUID),
    Property(name="start", data_type=DataType.INT),
    Property(name="end", data_type=DataType.INT),
    Property(name="docStart", data_type=DataType.INT, index_range_filters=True),
    Property(name="docEnd", data_type=DataType.INT, index_range_filters=True),
    Property(name="text", data_type=DataType.TEXT),
    _unindexed_text("leftContext"),
    _unindexed_text("rightContext"),
    Property(name="documentPublic", data_type=DataType.BOOL, index_filterable=True),
    Property(name="yearIssued", data_type=DataType.INT, index_range_filters=True),
    _keyword("linkState"),
    Property(name="confidence", data_type=DataType.NUMBER),
    _keyword("origin"),
    _keyword("runId"),
    Property(name="createdAt", data_type=DataType.DATE),
    Property(name="reviewedBy", data_type=DataType.UUID),
    Property(name="reviewedAt", data_type=DataType.DATE),
)


def collection_properties(names: CollectionNames) -> dict[str, tuple[Property, ...]]:
    """The properties of each collection, by its configured name."""
    return {names.entity_collection_name: ENTITY_PROPERTIES, names.mention_collection_name: MENTION_PROPERTIES}


async def create_entity_collections(client: WeaviateAsyncClient, names: CollectionNames,
                                    only: Sequence[str] | None = None) -> None:
    """Create the empty ``Entity`` and ``Mention`` collections (or those named in ``only``), without
    vectors: an explicit self-provided vector (flat index) that nothing writes, so the server's
    default vectorizer module never applies."""
    for name, properties in collection_properties(names).items():
        if only is not None and name not in only:
            continue
        await client.collections.create(
            name, properties=list(properties),
            vector_config=Configure.Vectors.self_provided(vector_index_config=Configure.VectorIndex.flat()))


@dataclass(frozen=True)
class EntityRecord:
    id: UUID
    type: str | None
    name: str | None
    aliases: tuple[str, ...]
    wikidata_id: str | None
    nkcr_id: str | None
    peoplegator_id: str | None
    attributes: dict[str, Any]
    status: str | None
    merged_into: UUID | None


@dataclass(frozen=True)
class MentionRecord:
    id: UUID
    entity_id: UUID | None
    entity_type: str | None
    document_id: UUID
    chunk_id: UUID
    start: int
    end: int
    doc_start: int | None
    doc_end: int | None
    text: str
    left_context: str
    right_context: str
    year_issued: int | None
    link_state: str | None
    confidence: float | None
    origin: str | None
    run_id: str | None
    created_at: datetime | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None


@dataclass(frozen=True)
class Groups:
    """Mentions per distinct value of one property, most mentions first."""
    counts: list[tuple[Any, int]]
    complete: bool
    """False when ``GROUP_LIMIT`` cut off further values."""


@dataclass(frozen=True)
class MentionStats:
    mentions: int
    documents: int
    first_year: int | None
    last_year: int | None
    per_document: Groups
    """Mentions per document id, most first."""

    @property
    def complete(self) -> bool:
        """False when the documents reached ``GROUP_LIMIT`` (``documents`` is then a lower bound)."""
        return self.per_document.complete


def _uuid(value: Any) -> UUID | None:
    return None if value is None else UUID(str(value))


def _entity(obj) -> EntityRecord:
    p = obj.properties
    attributes = {k: v for k, v in (p.get("attributes") or {}).items() if v is not None}
    return EntityRecord(
        id=UUID(str(obj.uuid)), type=p.get("type"), name=p.get("name"), aliases=tuple(p.get("aliases") or ()),
        wikidata_id=p.get("wikidataId"), nkcr_id=p.get("nkcrId"), peoplegator_id=p.get("peoplegatorId"),
        attributes=attributes, status=p.get("status"), merged_into=_uuid(p.get("mergedInto")))


REQUIRED_MENTION_PROPERTIES = ("documentId", "chunkId", "start", "end")


def _mentions(objects) -> list[MentionRecord]:
    """The mentions of ``objects``; one lacking a required property cannot be located and is left
    out (logged), so one faulty import row does not fail a whole page."""
    records = []
    for obj in objects:
        missing = [name for name in REQUIRED_MENTION_PROPERTIES if obj.properties.get(name) is None]
        if missing:
            logger.warning("Mention %s lacks %s; left out", obj.uuid, ", ".join(missing))
            continue
        records.append(_mention(obj))
    return records


def _mention(obj) -> MentionRecord:
    p = obj.properties
    confidence = p.get("confidence")
    return MentionRecord(
        id=UUID(str(obj.uuid)), entity_id=_uuid(p.get("entityId")), entity_type=p.get("entityType"),
        document_id=UUID(str(p["documentId"])), chunk_id=UUID(str(p["chunkId"])), start=int(p["start"]),
        end=int(p["end"]), doc_start=p.get("docStart"), doc_end=p.get("docEnd"), text=p.get("text") or "",
        left_context=p.get("leftContext") or "", right_context=p.get("rightContext") or "",
        year_issued=p.get("yearIssued"), link_state=p.get("linkState"),
        confidence=None if confidence is None else float(confidence), origin=p.get("origin"), run_id=p.get("runId"),
        created_at=p.get("createdAt"), reviewed_by=_uuid(p.get("reviewedBy")), reviewed_at=p.get("reviewedAt"))


def visible() -> Filter:
    """Mentions in public documents only (#793's fail-closed flag: an absent value is not public)."""
    return Filter.by_property("documentPublic").equal(True)


def linked_to(entity_ids: Sequence[UUID]) -> Filter:
    """Visible mentions with a current link to one of ``entity_ids``."""
    return (visible() & Filter.by_property("entityId").contains_any(list(entity_ids))
            & Filter.by_property("linkState").contains_any(list(LINKED_STATES)))


def _groups(response, limit: int) -> Groups:
    counts = sorted(((g.grouped_by.value, g.total_count or 0) for g in response.groups),
                    key=lambda item: (-item[1], str(item[0])))
    return Groups(counts=counts, complete=len(counts) < limit)


class EntityRepository:
    """Reads of ``Entity`` and ``Mention``; never writes."""

    def __init__(self, client: WeaviateAsyncClient, names: CollectionNames):
        self.client = client
        self.names = names
        self._available = False

    def _entities(self):
        return self.client.collections.get(self.names.entity_collection_name)

    def _mentions(self):
        return self.client.collections.get(self.names.mention_collection_name)

    async def available(self) -> bool:
        """Whether both collections exist; checked again on every call until they do, then kept
        (deleting them again, the rollback, needs an application restart)."""
        if not self._available:
            names = (self.names.entity_collection_name, self.names.mention_collection_name)
            exists = await asyncio.gather(*(self.client.collections.exists(n) for n in names))
            self._available = all(exists)
        return self._available

    async def read_entities(self, entity_ids: Sequence[UUID], entity_type: str | None = None
                            ) -> dict[UUID, EntityRecord]:
        """The existing entities among ``entity_ids`` (of ``entity_type``, if given)."""
        ids = list(dict.fromkeys(entity_ids))
        found: dict[UUID, EntityRecord] = {}
        for i in range(0, len(ids), READ_BATCH):
            batch = ids[i:i + READ_BATCH]
            filters = Filter.by_id().contains_any(batch)
            if entity_type is not None:
                filters = filters & Filter.by_property("type").equal(entity_type)
            response = await self._entities().query.fetch_objects(filters=filters, limit=len(batch))
            found.update((record.id, record) for record in map(_entity, response.objects))
        return found

    async def merged_into_any(self, target_ids: Sequence[UUID]) -> list[EntityRecord]:
        """The entities whose ``mergedInto`` is one of ``target_ids``, any number of them (read
        without offsets, so beyond ``QUERY_MAXIMUM_RESULTS``)."""
        found: list[EntityRecord] = []
        ids = list(dict.fromkeys(target_ids))
        for i in range(0, len(ids), READ_BATCH):
            objects = await fetch_all_excluding(
                self._entities(), filters=Filter.by_property("mergedInto").contains_any(ids[i:i + READ_BATCH]),
                page_size=READ_BATCH)
            found += map(_entity, objects)
        return found

    async def mentions_per_entity(self) -> Groups:
        """Visible, currently linked mentions per entity id."""
        response = await self._mentions().aggregate.over_all(
            filters=visible() & Filter.by_property("linkState").contains_any(list(LINKED_STATES)),
            group_by=GroupByAggregate(prop="entityId", limit=GROUP_LIMIT), total_count=True)
        groups = _groups(response, GROUP_LIMIT)
        return Groups([(UUID(str(v)), n) for v, n in groups.counts if v], groups.complete)

    async def mentions_per_document(self, entity_ids: Sequence[UUID]) -> Groups:
        """The entity's (any of ``entity_ids``) visible mentions per document id."""
        response = await self._mentions().aggregate.over_all(
            filters=linked_to(entity_ids), group_by=GroupByAggregate(prop="documentId", limit=GROUP_LIMIT),
            total_count=True)
        groups = _groups(response, GROUP_LIMIT)
        return Groups([(UUID(str(v)), n) for v, n in groups.counts], groups.complete)

    async def name_variants(self, entity_ids: Sequence[UUID]) -> Groups:
        """The entity's visible mentions per spelling (``text``)."""
        response = await self._mentions().aggregate.over_all(
            filters=linked_to(entity_ids), group_by=GroupByAggregate(prop="text", limit=GROUP_LIMIT),
            total_count=True)
        return _groups(response, GROUP_LIMIT)

    async def stats(self, entity_ids: Sequence[UUID]) -> MentionStats:
        """The entity's visible mentions: their number, documents and first / last ``yearIssued``."""
        totals, documents = await asyncio.gather(
            self._mentions().aggregate.over_all(
                filters=linked_to(entity_ids), total_count=True,
                return_metrics=Metrics("yearIssued").integer(minimum=True, maximum=True)),
            self.mentions_per_document(entity_ids))
        years = totals.properties["yearIssued"]
        return MentionStats(mentions=totals.total_count or 0, documents=len(documents.counts),
                            first_year=_year(years.minimum), last_year=_year(years.maximum),
                            per_document=documents)

    async def count(self, entity_ids: Sequence[UUID]) -> int:
        """The number of the entity's visible mentions."""
        response = await self._mentions().aggregate.over_all(filters=linked_to(entity_ids), total_count=True)
        return response.total_count or 0

    async def entity_mentions(self, entity_ids: Sequence[UUID], *, ascending: bool, offset: int, limit: int
                              ) -> list[MentionRecord]:
        """A page of the entity's visible mentions by ``yearIssued``, then position in the document
        (``docStart``, ``start``; Weaviate cannot sort by a ``uuid``, so mentions of documents of one
        year interleave), then id."""
        response = await self._mentions().query.fetch_objects(
            filters=linked_to(entity_ids), offset=offset, limit=limit,
            sort=Sort.by_property("yearIssued", ascending=ascending).by_property("docStart").by_property("start").by_id())
        return _mentions(response.objects)

    async def document_mentions(self, document_id: UUID, *, offset: int, limit: int
                                ) -> tuple[int, list[MentionRecord]]:
        """The number of the document's visible mentions (any link state) and a page of them by position."""
        filters = visible() & Filter.by_property("documentId").equal(document_id)
        total, response = await asyncio.gather(
            self._mentions().aggregate.over_all(filters=filters, total_count=True),
            self._mentions().query.fetch_objects(
                filters=filters, offset=offset, limit=limit,
                sort=Sort.by_property("docStart").by_property("start").by_id()))
        return total.total_count or 0, _mentions(response.objects)


def _year(value: Any) -> int | None:
    return None if value is None else int(value)
