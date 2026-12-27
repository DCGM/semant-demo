"""The corpus-wide entity store (#944): ``Entity`` (an identity, e.g. a person) and ``Mention``
(one located occurrence in a document, linked to at most one identity).

Both collections are single-tenant, without vectors and without references: ids are ``uuid``
properties filtered by value. This module defines them and the import record ``EntityImport``
(``create_entity_collections``, used by the schema command ``maintenance/entity_schema.py`` and the
test stores) and reads them; the application never creates or changes them and writes nothing here
(the import, #945, writes through ``adapters/weaviate/entity_import.py``).

Access: identities are public, so reads of ``Entity`` and the statistics of an entity's mentions
(``stats``, ``name_variants``) select nothing by document. Reads that return mentions or their
documents select ``documentPublic == true`` inside the query (before sorting, paging and
counting); an absent value is not public.

A store without the two collections (an existing store before the schema command has run) reads
as one without entities: ``available`` is checked per read until both exist.
"""
import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.aggregate import GroupByAggregate
from weaviate.classes.config import Configure, DataType, Property, StopwordsPreset, Tokenization
from weaviate.classes.query import Filter, MetadataQuery, Metrics, Sort

from semant_demo.adapters.weaviate.names import CollectionNames

logger = logging.getLogger(__name__)

GROUP_LIMIT = 10_000
"""The most groups (documents, name variants) one grouped aggregate reads; a result that reaches
it is reported as incomplete, never silently cut."""

READ_BATCH = 500
"""Ids per ``contains_any`` read of entities."""

SEARCH_WINDOW = 1_000
"""The best matches of a text search that can be paged through (``search``)."""

SEARCHED = ("name^3", "aliases^2", "description")
"""The text properties of ``Entity`` a lookup searches, with their BM25 weights."""


def _keyword(name: str) -> Property:
    """A text matched as a whole value: filterable, not searchable."""
    return Property(name=name, data_type=DataType.TEXT, tokenization=Tokenization.FIELD,
                    index_filterable=True, index_searchable=False)


def _lookup_text(name: str, data_type: DataType = DataType.TEXT) -> Property:
    """A text of an identity, found by words without regard to case or diacritics ("Novak" finds
    "Novák"). No stopwords: the preset would drop words that are also names ("Will"). Neither
    can be changed once the property exists."""
    return Property(name=name, data_type=data_type, text_analyzer=Configure.text_analyzer(
        ascii_fold=True, stopword_preset=StopwordsPreset.NONE))


def _text(name: str) -> Property:
    """Document text, indexed as an annotation's (``spans.py``)."""
    return Property(name=name, data_type=DataType.TEXT)


def _number(name: str) -> Property:
    return Property(name=name, data_type=DataType.INT, index_range_filters=True)


ENTITY_PROPERTIES = (
    _keyword("type"),
    _lookup_text("name"),
    _lookup_text("aliases", DataType.TEXT_ARRAY),
    _lookup_text("description"),
    _number("birthYear"),
    _number("deathYear"),
    _keyword("wikidataId"),
    _keyword("nkcrId"),
    _keyword("peoplegatorId"),
    _keyword("source"),
    _keyword("runId"),
)

MENTION_PROPERTIES = (
    Property(name="entityId", data_type=DataType.UUID),
    _keyword("entityType"),
    Property(name="documentId", data_type=DataType.UUID),
    Property(name="chunkId", data_type=DataType.UUID),
    Property(name="start", data_type=DataType.INT),
    Property(name="end", data_type=DataType.INT),
    _number("documentStartChar"),
    _number("documentEndChar"),
    _number("documentStartWord"),
    _number("documentEndWord"),
    _text("text"),
    _text("leftContext"),
    _text("rightContext"),
    _number("yearIssued"),
    Property(name="documentPublic", data_type=DataType.BOOL, index_filterable=True),
    Property(name="confidence", data_type=DataType.NUMBER),
    _keyword("source"),
    _keyword("runId"),
)


ENTITY_IMPORT_PROPERTIES = (
    _keyword("source"),
    _keyword("identityInstance"),
    Property(name="documentId", data_type=DataType.UUID),
    _keyword("runId"),
    _keyword("producerCommit"),
    _keyword("producerModel"),
    _keyword("producerConfiguration"),
    _keyword("runTime"),
    _keyword("inputFingerprint"),
    _keyword("textFingerprint"),
    _keyword("status"),
    _keyword("importedAt"),
    Property(name="mentions", data_type=DataType.INT),
    Property(name="linked", data_type=DataType.INT),
    Property(name="unresolved", data_type=DataType.INT),
    Property(name="skipped", data_type=DataType.INT),
    Property(name="identities", data_type=DataType.INT),
)
"""One import of one document from one source (#945, ``maintenance/entity_import``): what was
imported and from what text; never read by the application."""


def collection_properties(names: CollectionNames) -> dict[str, tuple[Property, ...]]:
    """The properties of each collection, by its configured name."""
    return {names.entity_collection_name: ENTITY_PROPERTIES, names.mention_collection_name: MENTION_PROPERTIES,
            names.entity_import_collection_name: ENTITY_IMPORT_PROPERTIES}


async def create_entity_collections(client: WeaviateAsyncClient, names: CollectionNames,
                                    only: Sequence[str] | None = None) -> None:
    """Create the empty ``Entity``, ``Mention`` and ``EntityImport`` collections (or those named in ``only``), without
    vectors: an explicit self-provided vector (flat index) that nothing writes, so the server's
    default vectorizer module never applies."""
    for name, properties in collection_properties(names).items():
        if only is not None and name not in only:
            continue
        await client.collections.create(
            name, properties=list(properties),
            vector_config=Configure.Vectors.self_provided(vector_index_config=Configure.VectorIndex.flat()))


@dataclass(frozen=True)
class EntityFilter:
    """Which identities a list selects: all given conditions hold. An identity without a year
    never matches a range of it."""
    type: str | None = None
    words: tuple[str, ...] = ()
    """Each occurs as a whole word in the name, an alias or the description, not necessarily all
    in the same one ("Čapek spisovatel")."""
    prefix: bool = False
    """The last of ``words`` may also be the beginning of a word of the name or an alias (typing);
    not of the description, where "nov" would find every "novinář"."""
    ids: tuple[UUID, ...] = ()
    """Only these identities; empty: any."""
    birth_year_min: int | None = None
    birth_year_max: int | None = None
    death_year_min: int | None = None
    death_year_max: int | None = None


@dataclass(frozen=True)
class EntityRecord:
    id: UUID
    type: str | None
    name: str | None
    aliases: tuple[str, ...]
    description: str | None
    birth_year: int | None
    death_year: int | None
    wikidata_id: str | None
    nkcr_id: str | None
    peoplegator_id: str | None


@dataclass(frozen=True)
class MentionRecord:
    id: UUID
    entity_id: UUID | None
    entity_type: str | None
    document_id: UUID
    chunk_id: UUID
    start: int
    end: int
    document_start_char: int | None
    document_end_char: int | None
    document_start_word: int | None
    document_end_word: int | None
    text: str
    left_context: str
    right_context: str
    year_issued: int | None
    confidence: float | None


@dataclass(frozen=True)
class Groups:
    """Mentions per distinct value of one property, most mentions first."""
    counts: list[tuple[Any, int]]
    complete: bool
    """False when ``GROUP_LIMIT`` cut off further values."""


@dataclass(frozen=True)
class DocumentMentions:
    """An entity's visible mentions in one document."""
    count: int
    first: MentionRecord
    """The first by position in the document."""


@dataclass(frozen=True)
class MentionFigures:
    """An entity's mentions in all documents, public or not, without their documents."""
    mentions: int
    first_year: int | None
    last_year: int | None


@dataclass(frozen=True)
class MentionStats:
    """An entity's mentions in all documents, public or not."""
    mentions: int
    documents: int
    first_year: int | None
    last_year: int | None
    complete: bool
    """False when the documents reached ``GROUP_LIMIT`` (``documents`` is then a lower bound)."""


def _uuid(value: Any) -> UUID | None:
    return None if value is None else UUID(str(value))


def _int(value: Any) -> int | None:
    return None if value is None else int(value)


def _entity(obj) -> EntityRecord:
    p = obj.properties
    return EntityRecord(
        id=UUID(str(obj.uuid)), type=p.get("type"), name=p.get("name"), aliases=tuple(p.get("aliases") or ()),
        description=p.get("description"), birth_year=_int(p.get("birthYear")), death_year=_int(p.get("deathYear")),
        wikidata_id=p.get("wikidataId"), nkcr_id=p.get("nkcrId"), peoplegator_id=p.get("peoplegatorId"))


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
        end=int(p["end"]), document_start_char=_int(p.get("documentStartChar")),
        document_end_char=_int(p.get("documentEndChar")), document_start_word=_int(p.get("documentStartWord")),
        document_end_word=_int(p.get("documentEndWord")), text=p.get("text") or "",
        left_context=p.get("leftContext") or "", right_context=p.get("rightContext") or "",
        year_issued=_int(p.get("yearIssued")), confidence=None if confidence is None else float(confidence))


def _where(selected: EntityFilter) -> Filter | None:
    """The Weaviate filter of ``selected``; None selects every identity."""
    conditions: list[Any] = []
    if selected.ids:
        conditions.append(Filter.by_id().contains_any(list(selected.ids)))
    if selected.type is not None:
        conditions.append(Filter.by_property("type").equal(selected.type))
    for name, minimum, maximum in (("birthYear", selected.birth_year_min, selected.birth_year_max),
                                   ("deathYear", selected.death_year_min, selected.death_year_max)):
        if minimum is not None:
            conditions.append(Filter.by_property(name).greater_or_equal(minimum))
        if maximum is not None:
            conditions.append(Filter.by_property(name).less_or_equal(maximum))
    # BM25's own "all words" operator wants them all in one property, so this is a filter.
    properties = [weighted.partition("^")[0] for weighted in SEARCHED]
    for i, word in enumerate(selected.words):
        places = [Filter.by_property(p).equal(word) for p in properties]
        if selected.prefix and i == len(selected.words) - 1:  # words are letters and digits: no wildcard of their own
            places += [Filter.by_property(p).like(f"{word}*") for p in ("name", "aliases")]
        conditions.append(Filter.any_of(places))
    return Filter.all_of(conditions) if conditions else None


def visible() -> Filter:
    """Mentions in public documents only (#793's fail-closed flag: an absent value is not public)."""
    return Filter.by_property("documentPublic").equal(True)


def linked_to(entity_id: UUID) -> Filter:
    """The entity's mentions, in public documents or not."""
    return Filter.by_property("entityId").equal(entity_id)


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

    async def read_entities(self, entity_ids: Sequence[UUID]) -> dict[UUID, EntityRecord]:
        """The existing entities among ``entity_ids``."""
        ids = list(dict.fromkeys(entity_ids))
        found: dict[UUID, EntityRecord] = {}
        for i in range(0, len(ids), READ_BATCH):
            batch = ids[i:i + READ_BATCH]
            response = await self._entities().query.fetch_objects(
                filters=Filter.by_id().contains_any(batch), limit=len(batch))
            found.update((record.id, record) for record in map(_entity, response.objects))
        return found

    async def count_entities(self, selected: EntityFilter) -> int:
        """The number of identities ``selected`` selects."""
        response = await self._entities().aggregate.over_all(filters=_where(selected), total_count=True)
        return response.total_count or 0

    async def browse(self, selected: EntityFilter, *, offset: int, limit: int) -> list[EntityRecord]:
        """A page of the selected identities by name, as Weaviate orders text (not Czech collation)."""
        response = await self._entities().query.fetch_objects(
            filters=_where(selected), offset=offset, limit=limit, sort=Sort.by_property("name").by_id())
        return [_entity(obj) for obj in response.objects]

    async def search(self, selected: EntityFilter, *, offset: int, limit: int) -> list[EntityRecord]:
        """A page of the identities matching ``selected.words``, most relevant first, within the
        first ``SEARCH_WINDOW``. Always ranks that whole window and orders equal scores by id:
        Weaviate's own BM25 paging repeats and skips equally relevant results (1.40.1), which
        namesakes are.

        With ``selected.prefix`` the identities that only begin with the last word follow, by name:
        BM25 scores whole words and would not return them."""
        exact = replace(selected, prefix=False)
        response = await self._entities().query.bm25(
            query=" ".join(selected.words), query_properties=list(SEARCHED), filters=_where(exact),
            limit=SEARCH_WINDOW, return_properties=[], return_metadata=MetadataQuery(score=True))
        ranked = sorted(response.objects, key=lambda obj: (-(obj.metadata.score or 0.0), str(obj.uuid)))
        found = [UUID(str(obj.uuid)) for obj in ranked]
        if selected.prefix and len(found) < offset + limit:
            begun = await self._entities().query.fetch_objects(
                filters=_where(selected), limit=SEARCH_WINDOW, sort=Sort.by_property("name").by_id(), return_properties=[])
            found = list(dict.fromkeys([*found, *(UUID(str(obj.uuid)) for obj in begun.objects)]))[:SEARCH_WINDOW]
        page = found[offset:offset + limit]
        records = await self.read_entities(page)
        return [records[i] for i in page if i in records]

    async def _mentions_per(self, prop: str, filters: Filter) -> Groups:
        response = await self._mentions().aggregate.over_all(
            filters=filters, group_by=GroupByAggregate(prop=prop, limit=GROUP_LIMIT), total_count=True)
        return _groups(response, GROUP_LIMIT)

    async def stats(self, entity_id: UUID) -> MentionStats:
        """The number of the entity's mentions and their documents, and the first / last ``yearIssued``."""
        totals, documents = await asyncio.gather(
            self._mentions().aggregate.over_all(
                filters=linked_to(entity_id), total_count=True,
                return_metrics=Metrics("yearIssued").integer(minimum=True, maximum=True)),
            self._mentions_per("documentId", linked_to(entity_id)))
        years = totals.properties["yearIssued"]
        return MentionStats(mentions=totals.total_count or 0, documents=len(documents.counts),
                            first_year=_int(years.minimum), last_year=_int(years.maximum),
                            complete=documents.complete)

    async def figures(self, entity_ids: Sequence[UUID]) -> dict[UUID, MentionFigures]:
        """The number of mentions and the first / last ``yearIssued`` of each of ``entity_ids`` (a page
        of them), in one query; an entity without mentions is left out."""
        ids = list(dict.fromkeys(entity_ids))
        if not ids:
            return {}
        response = await self._mentions().aggregate.over_all(
            filters=Filter.by_property("entityId").contains_any(ids), total_count=True,
            group_by=GroupByAggregate(prop="entityId", limit=len(ids)),
            return_metrics=Metrics("yearIssued").integer(minimum=True, maximum=True))
        return {UUID(str(g.grouped_by.value)): MentionFigures(
            mentions=g.total_count or 0, first_year=_int(g.properties["yearIssued"].minimum),
            last_year=_int(g.properties["yearIssued"].maximum)) for g in response.groups}

    async def name_variants(self, entity_id: UUID) -> Groups:
        """The entity's mentions per spelling (``text``)."""
        return await self._mentions_per("text", linked_to(entity_id))

    async def visible_documents(self, entity_id: UUID) -> Groups:
        """The entity's visible mentions per document id."""
        groups = await self._mentions_per("documentId", visible() & linked_to(entity_id))
        return Groups([(UUID(str(v)), n) for v, n in groups.counts], groups.complete)

    async def mentions_in(self, entity_id: UUID, document_ids: Sequence[UUID]) -> dict[UUID, DocumentMentions]:
        """The entity's visible mentions in each of ``document_ids`` (a page of them); a document
        without any that can be located is left out. Two queries: the counts with the first
        position per document, then the mentions at those positions."""
        ids = list(dict.fromkeys(document_ids))
        if not ids:
            return {}
        filters = visible() & linked_to(entity_id)
        response = await self._mentions().aggregate.over_all(
            filters=filters & Filter.by_property("documentId").contains_any(ids), total_count=True,
            group_by=GroupByAggregate(prop="documentId", limit=len(ids)),
            return_metrics=Metrics("documentStartChar").integer(minimum=True))
        groups = {UUID(str(g.grouped_by.value)): (g.total_count or 0, _int(g.properties["documentStartChar"].minimum))
                  for g in response.groups}
        places = [Filter.by_property("documentId").equal(d) & Filter.by_property("documentStartChar").equal(start)
                  for d, (_, start) in groups.items() if start is not None]
        if not places:
            return {}
        found = await self._mentions().query.fetch_objects(
            filters=filters & Filter.any_of(places), limit=GROUP_LIMIT, sort=Sort.by_property("start").by_id())
        first: dict[UUID, MentionRecord] = {}
        for mention in _mentions(found.objects):
            first.setdefault(mention.document_id, mention)
        return {d: DocumentMentions(count=groups[d][0], first=mention) for d, mention in first.items()}

    async def entity_mentions(self, entity_id: UUID, *, ascending: bool, offset: int, limit: int
                              ) -> tuple[int, list[MentionRecord]]:
        """The number of the entity's visible mentions and a page of them by ``yearIssued``, then
        position in the document (Weaviate cannot sort by a ``uuid``, so mentions of documents of
        one year interleave), then id."""
        return await self._visible_page(
            linked_to(entity_id), offset, limit,
            Sort.by_property("yearIssued", ascending=ascending).by_property("documentStartChar").by_property("start")
            .by_id())

    async def document_mentions(self, document_id: UUID, *, offset: int, limit: int
                                ) -> tuple[int, list[MentionRecord]]:
        """The number of the document's visible mentions, linked or not, and a page of them by position."""
        return await self._visible_page(
            Filter.by_property("documentId").equal(document_id), offset, limit,
            Sort.by_property("documentStartChar").by_property("start").by_id())

    async def _visible_page(self, filters, offset: int, limit: int, sort) -> tuple[int, list[MentionRecord]]:
        filters = visible() & filters
        total, response = await asyncio.gather(
            self._mentions().aggregate.over_all(filters=filters, total_count=True),
            self._mentions().query.fetch_objects(filters=filters, offset=offset, limit=limit, sort=sort))
        return total.total_count or 0, _mentions(response.objects)
