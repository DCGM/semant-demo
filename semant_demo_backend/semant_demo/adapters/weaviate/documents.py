"""Corpus documents and their chunks."""
import asyncio
import logging
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from weaviate import WeaviateAsyncClient
from weaviate.classes.query import BM25Operator, Filter, QueryReference, Sort

from semant_demo.adapters.weaviate import criteria
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.core.errors import InvalidRequestError
from semant_demo.adapters.weaviate.document_cleanup import resolve_collection
from semant_demo.adapters.weaviate.entity_lists import PROPERTY as ENTITY_IDS
from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.adapters.weaviate.paging import fetch_all_excluding
from semant_demo.features.annotations.schemas import AnnotationChunk
from semant_demo.features.documents.criteria import CategoryIn, Condition
from semant_demo.features.documents.schemas import (
    DocumentChunk, Document, DocumentBrowse, DocumentDetail, DocumentViewChunk, LayoutStart)

logger = logging.getLogger(__name__)

YEAR = "yearIssued"
"""The ``Documents`` property of the publication year, the order of ``browse_by_year``."""
_LOWEST_YEAR = -(2 ** 63)
"""Every stored year is at least this (``int`` is 64-bit in Weaviate): ``>=`` it means "has a year"."""

METADATA_PROPERTIES = {"title": 2, "subtitle": 1, "author": 1, "publisher": 1}
"""The bibliographic ``Documents`` properties a text query matches as metadata (#607), with their
BM25 weights: a word in the title counts double. Only those the store declares as searchable
text are queried (stores differ, #312)."""

PUBLIC = "public"
"""The ``Documents`` property of the source-library rights (#279): only ``true`` is readable
outside an authorized collection; ``false`` and a missing value are restricted."""


def public_documents():
    """The filter on ``Documents`` that only a public document (``public`` is true) satisfies."""
    return Filter.by_property(PUBLIC).equal(True)


LAYOUT_START = "layoutStart"
"""The ``Chunks`` object property of a chunk's start on the page scans (#541)."""


def chunk_properties(props: dict) -> dict:
    """A chunk's stored properties for a chunk projection: ``layoutStart`` is parsed, and an
    anchor that does not parse is left out (logged), so one bad value never fails a read."""
    value = props.get(LAYOUT_START)
    if value is None:
        return props
    try:
        anchor = LayoutStart.model_validate(value)
    except ValidationError:
        logger.warning("Ignoring an invalid stored chunk layoutStart")
        anchor = None
    return {**props, LAYOUT_START: anchor}


def _document_id(obj) -> UUID | None:
    docs = (obj.references or {}).get("document")
    return docs.objects[0].uuid if docs and docs.objects else None


def _to_text_chunk(obj, document_id: UUID) -> DocumentChunk:
    return DocumentChunk(**{**chunk_properties(obj.properties), "id": obj.uuid, "document": document_id})


ID_BATCH = 200
"""Ids per query of reads by many ids."""
DOCUMENT_CHUNK_PAGE = MAX_QUERY_RESULTS
"""Chunks per query of ``read_chunks`` (``paging.fetch_all_excluding``): a document may have
more chunks than one query can reach (#939)."""
SCOPE_PAGE = 2000
"""Chunks per page of ``read_scope_orders``; ``MAX_QUERY_RESULTS`` is a multiple of it."""


class ScopeTooLong(InvalidRequestError):
    """A document scope has more chunks than one filtered read can reach (``read_scope_orders``)."""

POSITION_PROPERTIES = {"startChar": "start_char", "startWord": "start_word", "wordOpenAtStart": "word_open_at_start"}
"""``Chunks`` properties of a chunk's absolute position in its document (#463), by field of
``AnnotationChunk`` / ``ChunkPosition``."""
WORD_COUNT = "wordCount"
"""``Chunks`` property (``int``): the words that start in the chunk (#756,
``positions.word_count``). Declared without filter or range indexes: it is read and summed,
not filtered on. Not a position property: annotations do not need it."""


def _to_chunk_text(obj, document_id: UUID | None = None) -> AnnotationChunk:
    props = obj.properties
    return AnnotationChunk(id=obj.uuid, document_id=document_id or _document_id(obj), order=props["order"],
                           text=props.get("text") or "",
                           **{field: props.get(name) for name, field in POSITION_PROPERTIES.items()})


async def missing_position_properties(client: WeaviateAsyncClient, names: CollectionNames) -> list[str]:
    """The chunk position properties (#463) the ``Chunks`` collection does not declare."""
    config = await client.collections.get(names.chunks_collection_name).config.get()
    declared = {p.name for p in config.properties}
    return [name for name in POSITION_PROPERTIES if name not in declared]


class DocumentRepository:
    def __init__(self, client: WeaviateAsyncClient, collectionNames: CollectionNames):
        self.client = client
        self.collectionNames = collectionNames
        self._metadata_properties: list[str] | None = None
        self._chunk_properties: set[str] | None = None
        self.positions = False
        """``Chunks`` declares the position properties (#463): chunk text reads return them
        (set at startup; a property that is not declared cannot be read)."""

    def _chunks(self):
        return self.client.collections.get(self.collectionNames.chunks_collection_name)

    def _text_properties(self) -> list[str]:
        return ["order", "text", *(POSITION_PROPERTIES if self.positions else ())]

    async def read(self, document_id: UUID) -> Document | None:
        """The document with this id, or None if it does not exist."""
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        response = await documents.query.fetch_object_by_id(document_id)
        if response is None:
            return None
        return Document(id=response.uuid, **response.properties)

    async def read_chunks(self, document_id: UUID, collection_id: UUID) -> DocumentDetail | None:
        """
        The document and all its chunks, any number of them (#939), in no particular order, each
        marked with membership in the collection. None if the document does not exist.
        """
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        document_response = await documents.query.fetch_object_by_id(document_id)
        if document_response is None:
            return None

        document = Document(id=document_response.uuid, **document_response.properties)

        link = self.collectionNames.user_collection_link_name
        chunk_objects = await fetch_all_excluding(
            self.client.collections.get(self.collectionNames.chunks_collection_name),
            filters=Filter.by_ref("document").by_id().equal(document_id),
            page_size=DOCUMENT_CHUNK_PAGE,
            return_references=[QueryReference(link_on=link)],
        )
        chunks = []
        for chunk_obj in chunk_objects:
            refs = chunk_obj.references.get(link) if chunk_obj.references else None
            chunks.append(DocumentViewChunk(
                id=chunk_obj.uuid,
                **chunk_properties(chunk_obj.properties),
                document=document_response.uuid,
                in_user_collection=collection_id in {ref.uuid for ref in (refs.objects if refs else [])},
            ))
        return DocumentDetail(document=document, chunks=chunks)

    async def is_public(self, document_id: UUID) -> bool:
        """Whether the document exists and is public (``public`` is true, #279); false for a
        restricted (``false``), unknown (missing) or absent document."""
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        response = await documents.query.fetch_object_by_id(document_id, return_properties=[PUBLIC])
        return response is not None and response.properties.get(PUBLIC) is True

    async def read_chunks_covering_page(self, document_id: UUID, page: int, limit: int) -> list[DocumentChunk]:
        """Up to ``limit`` chunks of the document whose ``from_page``..``to_page`` includes
        ``page``, in ``order``."""
        response = await self._chunks().query.fetch_objects(
            filters=Filter.by_ref("document").by_id().equal(document_id)
            & Filter.by_property("from_page").less_or_equal(page)
            & Filter.by_property("to_page").greater_or_equal(page),
            sort=Sort.by_property("order", ascending=True),
            limit=limit,
        )
        return [_to_text_chunk(o, document_id) for o in response.objects]

    async def read_chunk_text(self, chunk_id: UUID) -> AnnotationChunk | None:
        """The chunk's document, order, text and position, or None if it does not exist."""
        obj = await self._chunks().query.fetch_object_by_id(
            chunk_id, return_properties=self._text_properties(),
            return_references=[QueryReference(link_on="document", return_properties=[])])
        return _to_chunk_text(obj) if obj is not None else None

    async def read_chunk_texts(self, chunk_ids: list[UUID]) -> dict[UUID, AnnotationChunk]:
        """The existing chunks among ``chunk_ids`` with their document, order, text and position,
        read in batches of ``ID_BATCH``."""
        chunks: dict[UUID, AnnotationChunk] = {}
        ids = list(dict.fromkeys(chunk_ids))
        for first in range(0, len(ids), ID_BATCH):
            batch = ids[first:first + ID_BATCH]
            response = await self._chunks().query.fetch_objects(
                filters=Filter.by_id().contains_any(batch), limit=len(batch),
                return_properties=self._text_properties(),
                return_references=[QueryReference(link_on="document", return_properties=[])])
            chunks.update({o.uuid: _to_chunk_text(o) for o in response.objects})
        return chunks

    async def read_chunk_documents(self, chunk_ids: list[UUID]) -> dict[UUID, UUID]:
        """The document of each existing chunk among ``chunk_ids`` (no text), in batches of
        ``ID_BATCH``."""
        documents: dict[UUID, UUID] = {}
        ids = list(dict.fromkeys(chunk_ids))
        for first in range(0, len(ids), ID_BATCH):
            batch = ids[first:first + ID_BATCH]
            response = await self._chunks().query.fetch_objects(
                filters=Filter.by_id().contains_any(batch), limit=len(batch), return_properties=[],
                return_references=[QueryReference(link_on="document", return_properties=[])])
            documents.update({o.uuid: document_id for o in response.objects
                              if (document_id := _document_id(o)) is not None})
        return documents

    async def read_chunk_orders(self, document_id: UUID, chunk_ids: Sequence[UUID]) -> dict[UUID, int | None]:
        """The order of each chunk among ``chunk_ids`` that exists and belongs to the document (no
        text), in batches of ``ID_BATCH``; chunks of other documents are left out."""
        orders: dict[UUID, int | None] = {}
        ids = list(dict.fromkeys(chunk_ids))
        for first in range(0, len(ids), ID_BATCH):
            batch = ids[first:first + ID_BATCH]
            response = await self._chunks().query.fetch_objects(
                filters=Filter.all_of([Filter.by_id().contains_any(batch),
                                       Filter.by_ref("document").by_id().equal(document_id)]),
                limit=len(batch), return_properties=["order"])
            orders.update({o.uuid: o.properties.get("order") for o in response.objects})
        return orders

    async def read_scope_orders(self, document_id: UUID, collection_id: UUID | None = None
                                ) -> list[tuple[UUID, int | None]]:
        """Every chunk of the document (with ``collection_id``, only those linked to that collection)
        as (id, order), without text or vectors, in no particular order, read in pages of
        ``SCOPE_PAGE``. Offset paging reaches at most ``MAX_QUERY_RESULTS`` objects (Weaviate's
        ``QUERY_MAXIMUM_RESULTS``; a filtered read has no cursor): a scope that fills them raises
        ``ScopeTooLong`` rather than being read in part. Documents with more chunks exist (#939)."""
        filters = Filter.by_ref("document").by_id().equal(document_id)
        if collection_id is not None:
            filters &= Filter.by_ref(link_on=self.collectionNames.user_collection_link_name).by_id().equal(collection_id)
        objects: list = []
        while True:
            response = await self._chunks().query.fetch_objects(
                filters=filters, limit=SCOPE_PAGE, offset=len(objects), return_properties=["order"])
            objects.extend(response.objects)
            if len(response.objects) < SCOPE_PAGE:
                return [(UUID(str(o.uuid)), o.properties.get("order")) for o in objects]
            if len(objects) >= MAX_QUERY_RESULTS:
                raise ScopeTooLong(f"The document has {MAX_QUERY_RESULTS} or more passages here, more than can be "
                                   "read at once.")

    async def _read_orders(self, document_id: UUID, first: int, last: int, **query) -> list:
        """The document's chunk objects with ``first <= order <= last``, sorted by order;
        several chunks with one order are all returned.

        No server-side sort (which loads every chunk of the document, #376), and the orders
        are listed rather than bounded: without a range index Weaviate evaluates ``>=`` and
        ``<=`` over every chunk on either side of the bound, so the cost would grow with
        the length of the document; equality lookups of the few orders do not.
        """
        if last < first:
            return []
        return await self._read_order_list(document_id, range(first, last + 1), **query)

    async def _read_order_list(self, document_id: UUID, orders: Sequence[int], collection_id: UUID | None = None,
                               **query) -> list:
        """The document's chunk objects whose order is one of ``orders`` (and, with
        ``collection_id``, that are linked to that collection), sorted by order. As
        ``_read_orders``: equality lookups of the listed orders, no server-side sort."""
        if not orders:
            return []
        filters = [Filter.by_ref("document").by_id().equal(document_id),
                   Filter.by_property("order").contains_any(list(orders))]
        if collection_id is not None:
            filters.append(Filter.by_ref(link_on=self.collectionNames.user_collection_link_name)
                           .by_id().equal(collection_id))
        response = await self._chunks().query.fetch_objects(
            filters=Filter.all_of(filters),
            # A margin over the orders, so that duplicate orders are seen rather than cut off.
            limit=2 * len(orders),
            **query)
        return sorted(response.objects, key=lambda o: o.properties["order"])

    async def read_chunks_at_orders(self, document_id: UUID, orders: Sequence[int],
                                    collection_id: UUID | None = None) -> list[DocumentChunk]:
        """The document's chunks whose order is one of ``orders``, in document order; with
        ``collection_id`` only those linked to that collection (ADR 0006). Several chunks with
        one order are all returned."""
        objects = await self._read_order_list(document_id, sorted(set(orders)), collection_id)
        return [_to_text_chunk(o, document_id) for o in objects]

    async def read_chunk_texts_in_range(self, document_id: UUID, first: int, last: int) -> list[AnnotationChunk]:
        """The document's chunks with ``first <= order <= last`` (order, text, position), in
        order; several chunks with one order are all returned."""
        objects = await self._read_orders(document_id, first, last, return_properties=self._text_properties())
        return [_to_chunk_text(o, document_id) for o in objects]

    async def read_many(self, document_ids: list[UUID]) -> dict[UUID, Document]:
        """The existing documents among ``document_ids``."""
        if not document_ids:
            return {}
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        response = await documents.query.fetch_objects(
            filters=Filter.by_id().contains_any(list(document_ids)), limit=len(document_ids))
        return {UUID(str(o.uuid)): Document(id=o.uuid, **o.properties) for o in response.objects}

    async def read_chunk(self, chunk_id: UUID) -> DocumentChunk | None:
        """The chunk with its stored properties, or None if it (or its document link) does not exist."""
        obj = await self._chunks().query.fetch_object_by_id(
            chunk_id, return_references=[QueryReference(link_on="document", return_properties=[])])
        document_id = _document_id(obj) if obj is not None else None
        return _to_text_chunk(obj, document_id) if document_id is not None else None

    async def read_adjacent_chunks(self, document_id: UUID, order: int, direction: str, limit: int) -> list[DocumentChunk]:
        """
        Up to ``limit`` chunks of the document directly before (``direction="before"``) or
        after (``"after"``) the chunk with ``order``, nearest first, returned in document order.

        Reads the ``limit`` orders next to ``order`` (#376). Since a document's orders are
        consecutive (ADR 0009), fewer chunks than ``limit`` indicates a boundary for
        valid documents. Gaps and duplicates violate the model; no recovery is attempted
        and results for such documents are not guaranteed.
        """
        before = direction == "before"
        first, last = (order - limit, order - 1) if before else (order + 1, order + limit)
        chunks = [_to_text_chunk(o, document_id) for o in await self._read_orders(document_id, first, last)]
        # Duplicate orders may return more than ``limit``: keep the nearest.
        return chunks[max(len(chunks) - limit, 0):] if before else chunks[:limit]

    async def count_chunks(self, document_id: UUID) -> int:
        """The number of chunks of the document (0 for an unknown document)."""
        chunks = self.client.collections.get(self.collectionNames.chunks_collection_name)
        response = await chunks.aggregate.over_all(
            filters=Filter.by_ref("document").by_id().equal(document_id),
            total_count=True,
        )
        return response.total_count or 0

    async def browse(
        self,
        collection_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        sort_by: str | None = None,
        sort_desc: bool = False,
        title: str | None = None,
        author: str | None = None,
        publisher: str | None = None,
        document_type: str | None = None,
        conditions: Sequence[Condition] = (),
    ) -> DocumentBrowse:
        """One page of documents, optionally only those of a collection and matching filters:
        the substring filters (``title``, ...) and the search criteria ``conditions`` (rendered
        as Analytics renders them, so both match the same documents). Raises
        ``criteria.UnavailableFilter`` for a condition on a property the store does not declare."""
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        filters = await self._browse_filter(collection_id, conditions, title=title, author=author,
                                            publisher=publisher, documentType=document_type)
        sort = Sort.by_property(sort_by, ascending=not sort_desc) if sort_by else None

        count_response = await documents.aggregate.over_all(filters=filters, total_count=True)
        response = await documents.query.fetch_objects(
            filters=filters, limit=limit + 1, offset=offset, sort=sort)

        objects = response.objects
        has_more = len(objects) > limit
        return DocumentBrowse(
            items=[Document(id=obj.uuid, **obj.properties) for obj in objects[:limit]],
            has_more=has_more,
            next_offset=(offset + limit) if has_more else None,
            total_count=count_response.total_count or 0,
        )

    async def browse_by_year(self, collection_id: UUID | None = None, limit: int = 50, offset: int = 0,
                             conditions: Sequence[Condition] = (), author_words: Sequence[str] = (),
                             newest_first: bool = False) -> DocumentBrowse:
        """One page of the documents of ``browse`` (without its substring filters; ``author_words``:
        texts that must each occur inside a word of the authors, ``like *word*``) in a stable
        order: publication year, oldest first (``newest_first``: newest first), then id; the
        documents without a year follow all dated ones, by id.

        Weaviate sorts a missing value first in ascending order and last in descending order,
        and filtering by a missing value needs ``indexNullState``, which the stores do not
        enable (measured on 1.40). So the dated documents are counted, read in ascending order
        with a filter that only a year satisfies, and the undated ones are read past the dated
        ones of the descending order (``YEAR``, then id ascending). Two counts and at most two
        reads per page; ``offset + limit`` stays within ``QUERY_MAXIMUM_RESULTS`` for the
        caller to ensure. A document whose year changes between those reads may be missed or
        repeated on that page, never shown as undated."""
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        filters = await self._browse_filter(collection_id, conditions)
        parts = [*([filters] if filters is not None else []),
                 *(Filter.by_property("author").like(f"*{word}*") for word in author_words)]
        filters = Filter.all_of(parts) if len(parts) > 1 else (parts[0] if parts else None)
        dated = Filter.by_property(YEAR).greater_or_equal(_LOWEST_YEAR)
        dated_filters = dated if filters is None else Filter.all_of([filters, dated])
        total = (await documents.aggregate.over_all(filters=filters, total_count=True)).total_count or 0
        dated_total = 0
        if total:
            dated_total = (await documents.aggregate.over_all(filters=dated_filters, total_count=True)).total_count or 0

        objects = []
        if offset < dated_total:
            response = await documents.query.fetch_objects(
                filters=dated_filters, limit=min(limit, dated_total - offset), offset=offset,
                sort=Sort.by_property(YEAR, ascending=not newest_first).by_property("_id", ascending=True))
            objects.extend(response.objects)
        undated_offset = max(offset, dated_total)
        undated_limit = offset + limit - undated_offset
        if undated_limit > 0 and undated_offset < total:
            response = await documents.query.fetch_objects(
                filters=filters, limit=undated_limit, offset=undated_offset,
                sort=Sort.by_property(YEAR, ascending=False).by_property("_id", ascending=True))
            objects.extend(o for o in response.objects if o.properties.get(YEAR) is None)

        has_more = offset + limit < total
        return DocumentBrowse(
            items=[Document(id=obj.uuid, **obj.properties) for obj in objects],
            has_more=has_more,
            next_offset=(offset + limit) if has_more else None,
            total_count=total,
        )

    async def browse_of_entity(self, entity_id: UUID, *, offset: int, limit: int) -> tuple[int, list[Document]]:
        """The number of public documents whose identity list (``entityIds``, #995) has the
        identity, and a page of them by ``yearIssued`` (those without a year first), title and id;
        only the title, library and year are read. Raises ``criteria.UnavailableFilter`` when the
        store does not declare the lists."""
        name = self.collectionNames.document_collection_name
        types, tokenizations = await criteria.declared(self.client, name)
        listed = criteria.where([CategoryIn(ENTITY_IDS, (str(entity_id),))], types, tokenizations)
        filters = public_documents() & listed
        documents = self.client.collections.get(name)
        total, response = await asyncio.gather(
            documents.aggregate.over_all(filters=filters, total_count=True),
            documents.query.fetch_objects(
                filters=filters, offset=offset, limit=limit,
                sort=Sort.by_property(YEAR).by_property("title").by_property("_id"),
                return_properties=[p for p in ("title", "library", YEAR) if p in types]))
        return total.total_count or 0, [Document(id=o.uuid, **o.properties) for o in response.objects]

    async def count(self, collection_id: UUID | None = None, conditions: Sequence[Condition] = ()) -> int:
        """The number of documents of ``browse`` (without its substring filters): of the collection,
        if given, and matching ``conditions``. Raises ``criteria.UnavailableFilter``."""
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        filters = await self._browse_filter(collection_id, conditions)
        return (await documents.aggregate.over_all(filters=filters, total_count=True)).total_count or 0

    async def metadata_ranked_ids(self, text: str, limit: int, collection_id: UUID | None = None,
                                  conditions: Sequence[Condition] = ()) -> list[UUID]:
        """Ids of the top ``limit`` documents of ``count`` whose bibliographic metadata
        (``METADATA_PROPERTIES``) holds every word of ``text``, by BM25 relevance (#607); no
        properties are read. Every word is required (BM25 ``and``): a single common word of a
        longer query does not make a title a match. Empty when the store has none of the
        properties."""
        properties = await self._searchable_metadata()
        if not properties:
            return []
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        response = await documents.query.bm25(
            query=text, query_properties=properties, operator=BM25Operator.and_(), limit=limit,
            filters=await self._browse_filter(collection_id, conditions), return_properties=[])
        return [obj.uuid for obj in response.objects]

    async def read_eligible(self, document_ids: Sequence[UUID], collection_id: UUID | None = None,
                            conditions: Sequence[Condition] = (), include_restricted: bool = False,
                            ) -> dict[UUID, Document]:
        """The documents among ``document_ids`` that ``count`` counts (of the collection, matching
        ``conditions``); the others, also those that do not exist, are left out.
        ``include_restricted`` drops the public-only rule of a read without a collection: for a
        caller whose ids already come from an authorized collection (its annotations)."""
        if not document_ids:
            return {}
        documents = self.client.collections.get(self.collectionNames.document_collection_name)
        by_ids = Filter.by_id().contains_any(list(document_ids))
        scope = await self._browse_filter(collection_id, conditions, include_restricted=include_restricted)
        response = await documents.query.fetch_objects(
            filters=by_ids if scope is None else Filter.all_of([by_ids, scope]), limit=len(document_ids))
        return {UUID(str(o.uuid)): Document(id=o.uuid, **o.properties) for o in response.objects}

    async def _declared_chunk_properties(self) -> set[str]:
        """The properties the ``Chunks`` collection declares; read once, then cached (a schema
        change needs a restart)."""
        if self._chunk_properties is None:
            config = await self._chunks().config.get()
            self._chunk_properties = {p.name for p in config.properties}
        return self._chunk_properties

    async def read_chunk_metadata(self, chunk_ids: Sequence[UUID], properties: Sequence[str]
                                  ) -> dict[UUID, dict[str, Any]]:
        """The stored ``properties`` of the existing chunks among ``chunk_ids`` (one query), e.g. their
        language and classifications. Properties the store does not declare are not read (a chunk
        has no value for them); a chunk that does not exist is absent."""
        if not chunk_ids:
            return {}
        declared = await self._declared_chunk_properties()
        wanted = [p for p in properties if p in declared]
        response = await self._chunks().query.fetch_objects(
            filters=Filter.by_id().contains_any(list(chunk_ids)), limit=len(chunk_ids), return_properties=wanted)
        return {UUID(str(o.uuid)): {p: o.properties.get(p) for p in wanted} for o in response.objects}

    async def _searchable_metadata(self) -> list[str]:
        """``METADATA_PROPERTIES`` the store declares as searchable text, with their weights; read
        once, then cached (a schema change needs a restart)."""
        if self._metadata_properties is None:
            config = await self.client.collections.get(
                await resolve_collection(self.client, self.collectionNames.document_collection_name)
            ).config.get()
            searchable = {p.name for p in config.properties
                          if p.data_type.value in ("text", "text[]") and p.index_searchable is not False}
            self._metadata_properties = [name if weight == 1 else f"{name}^{weight}"
                                         for name, weight in METADATA_PROPERTIES.items() if name in searchable]
        return self._metadata_properties

    async def _browse_filter(self, collection_id: UUID | None, conditions: Sequence[Condition] = (),
                             include_restricted: bool = False, **substrings: str | None):
        """The filter of a browse: the collection or, without one, only public documents (#279;
        the caller has authorized the collection), the substring filters (stored property ->
        text) and the search criteria ``conditions``; None without any."""
        name = self.collectionNames.document_collection_name
        parts = []
        if collection_id is not None:
            parts.append(Filter.by_ref("collection").by_id().equal(collection_id))
        elif not include_restricted:
            parts.append(public_documents())
        for prop, value in substrings.items():
            if value:
                parts.append(Filter.by_property(prop).like(f"*{value}*"))
        if conditions:
            types, tokenizations = await criteria.declared(self.client, name)
            parts.extend(criteria.parts(conditions, types, tokenizations))
        return Filter.all_of(parts) if len(parts) > 1 else (parts[0] if parts else None)
