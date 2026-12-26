"""User collections: metadata, sharing record, and document/chunk membership.

Membership is stored twice: chunk -> collection references (``userCollection``) and
document -> collection references (``collection``). Sharing is the ``shared_with`` list of
user ids on the collection. Users themselves live in SQL; callers look them up there.
"""
import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from weaviate import WeaviateAsyncClient
from weaviate.classes.data import DataReference
from weaviate.classes.query import Filter, QueryReference, Sort

from semant_demo.adapters.weaviate.document_properties import DocumentProperties
from semant_demo.adapters.weaviate.documents import LAYOUT_START, chunk_properties
from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.adapters.weaviate.paging import fetch_all, fetch_all_excluding
from semant_demo.adapters.weaviate.writes import delete_collection_cascade, step_failure
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.core.errors import NotFoundError
from semant_demo.features.user_collections.schemas import CollectionChunk, Collection, CollectionStats, PatchCollection, PostCollection
from semant_demo.features.documents.schemas import Document, DocumentStats
from semant_demo.features.annotations.schemas import AnnotationChunk, SpanType
from semant_demo.core.outcomes import StepFailure, WriteResult, outcome_of

logger = logging.getLogger(__name__)

DOCUMENT_CHUNK_PAGE = MAX_QUERY_RESULTS
"""Chunks per query of the reads of one document's chunks (``paging.fetch_all_excluding``): a
document may have more chunks than one query can reach (#939)."""
REFERENCE_BATCH = 1000
"""Chunk links per batch request when a collection's membership is copied (#901)."""


def _ref_ids(obj, link: str) -> set[UUID]:
    refs = obj.references.get(link) if obj.references else None
    return {ref.uuid for ref in (refs.objects if refs else [])}


def _by_order(objects: list) -> list:
    """Chunk objects sorted by order, then by id (several chunks may share an order)."""
    return sorted(objects, key=lambda obj: (obj.properties["order"], obj.uuid))


def _shared_with(props) -> list[UUID]:
    return [UUID(str(uid)) for uid in (props.get("shared_with") or [])]


def to_collection(obj) -> Collection:
    props = obj.properties
    return Collection(
        id=obj.uuid,
        name=props.get("name"),
        owner=props.get("owner"),
        description=props.get("description"),
        created_at=props.get("created_at"),
        updated_at=props.get("updated_at"),
        color=props.get("color"),
    )


def to_chunk(obj, in_collection: bool) -> CollectionChunk:
    props = obj.properties
    return CollectionChunk(
        id=obj.uuid,
        text=props["text"],
        order=props["order"],
        title=props.get("title"),
        end_paragraph=props.get("end_paragraph", True) is not False,
        start_page_id=props.get("start_page_id"),
        from_page=props.get("from_page"),
        to_page=props.get("to_page"),
        in_collection=in_collection,
        layoutStart=chunk_properties(props).get(LAYOUT_START),
    )


class UserCollectionRepository:
    def __init__(self, client: WeaviateAsyncClient, collectionNames: CollectionNames, spans):
        self.client = client
        self.collectionNames = collectionNames
        self.link = collectionNames.user_collection_link_name
        self.spans = spans
        """The ``SpanRepository``: statistics count, and deletion removes, the collection's tenant."""
        self._document_properties = DocumentProperties(client, collectionNames.document_collection_name)
        """What ``read_all_documents`` returns (``document_properties``): never ``entityIds``."""

    def _collections(self):
        return self.client.collections.get(self.collectionNames.user_collection_name)

    def _documents(self):
        return self.client.collections.get(self.collectionNames.document_collection_name)

    def _chunks(self):
        return self.client.collections.get(self.collectionNames.chunks_collection_name)

    async def _require(self, collection_id: UUID, properties: list[str] | None = None):
        obj = await self._collections().query.fetch_object_by_id(collection_id, return_properties=properties)
        if obj is None:
            raise NotFoundError("Collection not found")
        return obj

    async def _read_existing(self, collection_id: UUID) -> Collection:
        collection = await self.read(collection_id)
        if collection is None:
            raise NotFoundError("Collection not found")
        return collection

    ############
    # Metadata #
    ############

    async def create(self, collection: PostCollection, owner_id: UUID, owner_name: str | None) -> Collection:
        now = datetime.now(timezone.utc)
        new_id = await self._collections().data.insert(properties={
            "name": collection.name,
            "owner": owner_name,
            "user_id": owner_id,
            "description": collection.description,
            "color": collection.color,
            "created_at": now,
            "updated_at": now,
        })
        return Collection(id=new_id, name=collection.name, owner=owner_name, description=collection.description,
                          created_at=now, updated_at=now, color=collection.color)

    async def read(self, collection_id: UUID) -> Collection | None:
        """The collection with this id, or None if it does not exist."""
        obj = await self._collections().query.fetch_object_by_id(collection_id)
        return to_collection(obj) if obj is not None else None

    async def read_access_record(self, collection_id: UUID) -> tuple[UUID | None, set[UUID]] | None:
        """
        Owner id and shared-with user ids of a collection, or None if it does not exist.
        Read directly by id; used for authorization.
        """
        obj = await self._collections().query.fetch_object_by_id(
            collection_id, return_properties=["user_id", "shared_with"])
        if obj is None:
            return None
        owner = obj.properties.get("user_id")
        return (UUID(str(owner)) if owner else None, set(_shared_with(obj.properties)))

    async def read_all(self, user_id: UUID) -> list[Collection]:
        """Collections the user owns or that are shared with them."""
        filters = (
            Filter.by_property("user_id").equal(user_id)
            | Filter.by_property("shared_with").contains_any([user_id])
        )
        result = []
        for obj in await fetch_all(self._collections(), filters=filters, page_size=1000):
            shared_with = _shared_with(obj.properties)
            result.append(to_collection(obj).model_copy(update={
                "shared_with_count": len(shared_with),
                "is_shared_with_me": user_id in shared_with,
            }))
        return result

    async def update(self, collection_id: UUID, patch: PatchCollection) -> Collection:
        """Sets the fields that were sent (PATCH). Raises ``NotFoundError`` for an unknown collection."""
        await self._require(collection_id, [])
        properties = patch.model_dump(exclude_unset=True)
        properties["updated_at"] = datetime.now(timezone.utc)
        await self._collections().data.update(uuid=collection_id, properties=properties)
        return await self._read_existing(collection_id)

    async def set_owner(self, collection_id: UUID, owner_id: UUID, owner_name: str | None) -> Collection:
        """Raises ``NotFoundError`` for an unknown collection."""
        await self._require(collection_id, [])
        await self._collections().data.update(uuid=collection_id, properties={
            "owner": owner_name,
            "user_id": owner_id,
            "updated_at": datetime.now(timezone.utc),
        })
        return await self._read_existing(collection_id)

    async def delete(self, collection_id: UUID) -> None:
        """
        Deletes the collection with its tags and its annotation tenant, after removing all
        chunk and document links. Raises ``NotFoundError`` for an unknown collection and
        ``IncompleteWriteError`` if a step fails.
        """
        await self._require(collection_id, [])
        await delete_collection_cascade(self.client, self.collectionNames, self.spans, collection_id)

    ###########
    # Sharing #
    ###########

    async def read_shared_user_ids(self, collection_id: UUID) -> list[UUID]:
        """Raises ``NotFoundError`` for an unknown collection."""
        return _shared_with((await self._require(collection_id, ["shared_with"])).properties)

    async def _set_shared_with(self, collection_id: UUID, shared_with: set[UUID]) -> Collection:
        await self._collections().data.update(uuid=collection_id, properties={
            "shared_with": list(shared_with),
            "updated_at": datetime.now(timezone.utc),
        })
        return await self._read_existing(collection_id)

    async def share(self, collection_id: UUID, user_id: UUID) -> Collection:
        """Adds the user to the collection's shared-with list (no change if already there)."""
        shared_with = set(await self.read_shared_user_ids(collection_id))
        return await self._set_shared_with(collection_id, shared_with | {user_id})

    async def unshare(self, collection_id: UUID, user_id: UUID) -> Collection:
        """Removes the user from the collection's shared-with list (no change if not there)."""
        shared_with = set(await self.read_shared_user_ids(collection_id))
        return await self._set_shared_with(collection_id, shared_with - {user_id})

    #########
    # Reads #
    #########

    async def read_collection_stats(self, collection_id: UUID) -> CollectionStats | None:
        """Aggregate counts for one collection, or None if it does not exist."""
        if await self._collections().query.fetch_object_by_id(collection_id, return_properties=[]) is None:
            return None
        names = self.collectionNames

        async def count(collection, filters) -> int:
            return (await collection.aggregate.over_all(total_count=True, filters=filters)).total_count or 0

        tags = self.client.collections.get(names.tag_collection_name)
        # One annotation = one approved span of the collection whose chunk belongs to it; its
        # unresolved AI suggestions are counted alike (#770). The counts are independent.
        documents, chunks, tags_count, approved, suggestions = await asyncio.gather(
            count(self._documents(), Filter.by_ref("collection").by_id().equal(collection_id)),
            count(self._chunks(), Filter.by_ref(self.link).by_id().equal(collection_id)),
            count(tags, Filter.by_ref("userCollection").by_id().equal(collection_id)),
            self.spans.count_approved(collection_id),
            self.spans.count_of_type(collection_id, SpanType.auto),
        )
        return CollectionStats(
            collection_id=collection_id,
            documents_count=documents,
            chunks_count=chunks,
            tags_count=tags_count,
            annotations_count=approved,
            suggestions_count=suggestions,
        )

    async def read_all_documents(self, collection_id: UUID) -> list[Document]:
        """All documents linked to the collection."""
        objects = await fetch_all(self._documents(), filters=Filter.by_ref("collection").by_id().equal(collection_id),
                                  return_properties=await self._document_properties())
        return [Document(id=obj.uuid, **obj.properties) for obj in objects]

    async def document_in_collection(self, document_id: UUID, collection_id: UUID) -> bool:
        """
        Whether the document is linked to the collection (the document -> collection
        reference that the collection's document list uses). One small lookup,
        independent of the document's size.
        """
        response = await self._documents().query.fetch_objects(
            filters=Filter.by_id().equal(document_id) & Filter.by_ref("collection").by_id().equal(collection_id),
            limit=1,
            return_properties=[],
        )
        return bool(response.objects)

    async def read_document_rights(self, document_id: UUID) -> tuple[bool | None, set[UUID]] | None:
        """The document's ``public`` value and the collections it is linked to (#279); None if
        the document does not exist."""
        doc = await self._documents().query.fetch_object_by_id(
            document_id, return_properties=["public"], return_references=[QueryReference(link_on="collection")])
        if doc is None:
            return None
        return doc.properties.get("public"), _ref_ids(doc, "collection")

    async def read_chunk_document(self, chunk_id: UUID) -> tuple[bool, UUID | None]:
        """Whether the chunk exists, and its document (None without one)."""
        chunk = await self._chunks().query.fetch_object_by_id(
            chunk_id, return_properties=[], return_references=[QueryReference(link_on="document", return_properties=[])])
        if chunk is None:
            return False, None
        documents = list(_ref_ids(chunk, "document"))
        return True, documents[0] if documents else None

    async def chunk_ids_in_collection(
        self, chunk_ids: list[UUID], collection_id: UUID, document_id: UUID | None = None,
    ) -> set[UUID]:
        """The subset of ``chunk_ids`` that belong to the collection (and to the document, when given)."""
        if not chunk_ids:
            return set()
        filters = Filter.by_id().contains_any(list(chunk_ids)) & Filter.by_ref(self.link).by_id().equal(collection_id)
        if document_id is not None:
            filters = filters & Filter.by_ref("document").by_id().equal(document_id)
        response = await self._chunks().query.fetch_objects(filters=filters, limit=len(chunk_ids), return_properties=[])
        return {o.uuid for o in response.objects}

    async def read_all_chunks_by_document(self, document_id: UUID, collection_id: UUID) -> list[CollectionChunk]:
        """The document's chunks that belong to the collection, in order (then by id), any number
        of them (#939). Sorted here: a server-side sort loads every chunk of the document (#376)."""
        objects = await fetch_all_excluding(
            self._chunks(),
            filters=Filter.by_ref("document").by_id().equal(document_id)
            & Filter.by_ref(self.link).by_id().equal(collection_id),
            page_size=DOCUMENT_CHUNK_PAGE,
        )
        return [to_chunk(obj, in_collection=True) for obj in _by_order(objects)]

    async def read_chunk_texts_in_collection(self, document_id: UUID, collection_id: UUID) -> list[AnnotationChunk]:
        """The document's chunks that belong to the collection: id, order and text only, in no
        particular order (no server-side sort, which loads every chunk of the document, #376), any
        number of them (#939)."""
        objects = await fetch_all_excluding(
            self._chunks(),
            filters=Filter.by_ref("document").by_id().equal(document_id)
            & Filter.by_ref(self.link).by_id().equal(collection_id),
            page_size=DOCUMENT_CHUNK_PAGE,
            return_properties=["order", "text"])
        return [AnnotationChunk(id=o.uuid, document_id=document_id, order=o.properties["order"],
                                text=o.properties.get("text") or "") for o in objects]

    async def get_chunks_in_range(self, document_id: UUID, collection_id: UUID,
                                  order_gt: int | None, order_lt: int | None) -> list[CollectionChunk]:
        """
        The document's chunks with order strictly greater than ``order_gt`` and strictly
        less than ``order_lt`` (each bound optional), in order (then by id), marked with
        membership; any number of them (#939). Sorted here, as ``read_all_chunks_by_document``.
        """
        filters = Filter.by_ref("document").by_id().equal(document_id)
        if order_gt is not None:
            filters = filters & Filter.by_property("order").greater_than(order_gt)
        if order_lt is not None:
            filters = filters & Filter.by_property("order").less_than(order_lt)
        objects = await fetch_all_excluding(
            self._chunks(),
            filters=filters,
            page_size=DOCUMENT_CHUNK_PAGE,
            return_references=[QueryReference(link_on=self.link)],
        )
        return [to_chunk(obj, in_collection=collection_id in _ref_ids(obj, self.link)) for obj in _by_order(objects)]

    async def get_neighbour_chunk(self, document_id: UUID, collection_id: UUID,
                                  direction: str, boundary_order: int) -> CollectionChunk | None:
        """
        The chunk immediately before (``prev``) or after (``next``) ``boundary_order`` in
        the document, marked with membership; None if there is none.
        """
        if direction == "prev":
            order_filter = Filter.by_property("order").less_than(boundary_order)
            sort = Sort.by_property("order", ascending=False)
        else:
            order_filter = Filter.by_property("order").greater_than(boundary_order)
            sort = Sort.by_property("order", ascending=True)
        response = await self._chunks().query.fetch_objects(
            filters=Filter.by_ref("document").by_id().equal(document_id) & order_filter,
            limit=1,
            sort=sort,
            return_references=[QueryReference(link_on=self.link)],
        )
        if not response.objects:
            return None
        obj = response.objects[0]
        return to_chunk(obj, in_collection=collection_id in _ref_ids(obj, self.link))

    async def read_document_stats(self, collection_id: UUID, document_id: UUID) -> DocumentStats:
        """
        Per-document statistics within the collection: chunks in the collection, all
        chunks, approved annotations of the collection whose chunk belongs to it, the
        number of distinct tags they use, and its unresolved AI suggestions counted alike.
        """
        async def count(collection, filters) -> int:
            return (await collection.aggregate.over_all(filters=filters, total_count=True)).total_count or 0

        document_filter = Filter.by_ref("document").by_id().equal(document_id)
        # Independent counts, read together (#770); the distinct tags only when there are
        # approved annotations to take them from.
        in_collection, total, annotations_count, suggestions = await asyncio.gather(
            count(self._chunks(), document_filter & Filter.by_ref(self.link).by_id().equal(collection_id)),
            count(self._chunks(), document_filter),
            self.spans.count_approved(collection_id, document_id),
            self.spans.count_of_type(collection_id, SpanType.auto, document_id),
        )
        distinct_tags = await self.spans.approved_tag_ids(collection_id, document_id) if annotations_count else set()

        return DocumentStats(
            document_id=str(document_id),
            collection_id=str(collection_id),
            chunks_in_collection=in_collection,
            total_chunks=total,
            annotations_count=annotations_count,
            distinct_tags_count=len(distinct_tags),
            suggestions_count=suggestions,
        )

    ##############
    # Membership #
    ##############

    async def add_chunk(self, chunk_id: UUID, collection_id: UUID) -> WriteResult:
        """
        Links a chunk to a collection, then links the chunk's document to it.

        Best effort: completed links are kept; a failed document link is reported as a
        partial outcome. Links that already exist count as done. Raises
        ``NotFoundError`` if the chunk does not exist.
        """
        chunks = self._chunks()
        chunk_obj = await chunks.query.fetch_object_by_id(
            chunk_id,
            return_properties=[],
            return_references=[QueryReference(link_on="document"), QueryReference(link_on=self.link)],
        )
        if chunk_obj is None:
            raise NotFoundError("Chunk not found")
        document_ids = list(_ref_ids(chunk_obj, "document"))

        succeeded: list[str] = []
        failed: list[StepFailure] = []
        try:
            if collection_id not in _ref_ids(chunk_obj, self.link):
                await chunks.data.reference_add(from_uuid=chunk_id, from_property=self.link, to=collection_id)
            succeeded.append(str(chunk_id))
        except Exception as e:
            failed.append(step_failure("link_chunk", chunk_id, e))
            # The document link would claim a membership that the chunk link did not establish.
            return WriteResult(outcome=outcome_of(0, 1, len(document_ids)), failed=failed,
                               unattempted=[str(d) for d in document_ids])

        for document_id in document_ids:
            try:
                await self._link_document(document_id, collection_id)
                succeeded.append(str(document_id))
            except Exception as e:
                failed.append(step_failure("link_document", document_id, e))
        return WriteResult(outcome=outcome_of(len(succeeded), len(failed)), succeeded=succeeded, failed=failed)

    async def _document_collections(self, document_id: UUID) -> set[UUID]:
        doc = await self._documents().query.fetch_object_by_id(
            document_id, return_properties=[], return_references=[QueryReference(link_on="collection")])
        if doc is None:
            raise NotFoundError("Document not found")
        return _ref_ids(doc, "collection")

    async def _link_document(self, document_id: UUID, collection_id: UUID) -> None:
        """Adds the document -> collection reference unless it already exists."""
        if collection_id not in await self._document_collections(document_id):
            await self._documents().data.reference_add(from_uuid=document_id, from_property="collection",
                                                       to=collection_id)

    async def _unlink_document(self, document_id: UUID, collection_id: UUID) -> None:
        """Removes the document -> collection reference if it exists."""
        if collection_id in await self._document_collections(document_id):
            await self._documents().data.reference_delete(from_uuid=document_id, from_property="collection",
                                                          to=collection_id)

    async def remove_chunk(self, chunk_id: UUID, collection_id: UUID) -> None:
        """
        Removes the chunk -> collection link. Removing a link that does not exist is a
        no-op. The chunk's document stays linked. Raises ``NotFoundError`` if the chunk
        does not exist; storage errors propagate.
        """
        chunks = self._chunks()
        chunk_obj = await chunks.query.fetch_object_by_id(
            chunk_id, return_properties=[], return_references=[QueryReference(link_on=self.link)])
        if chunk_obj is None:
            raise NotFoundError("Chunk not found")
        if collection_id in _ref_ids(chunk_obj, self.link):
            await chunks.data.reference_delete(from_uuid=chunk_id, from_property=self.link, to=collection_id)

    async def _document_chunks(self, document_id: UUID, collection_id: UUID | None = None) -> list:
        """All chunks of a document (optionally only those in the collection), with their collection
        refs, any number of them (#939), in no particular order.

        Listed completely before any write, so writes cannot change the pages being read.
        """
        chunk_filter = Filter.by_ref("document").by_id().equal(document_id)
        if collection_id is not None:
            chunk_filter = chunk_filter & Filter.by_ref(self.link).by_id().equal(collection_id)
        return await fetch_all_excluding(self._chunks(), filters=chunk_filter, page_size=DOCUMENT_CHUNK_PAGE,
                                         return_properties=[], return_references=[QueryReference(link_on=self.link)])

    async def add_document(self, document_id: UUID, collection_id: UUID) -> WriteResult:
        """
        Adds a document to a collection and also links all its chunks to that collection.

        Best effort: each chunk link is attempted and failures are reported; links that
        already exist count as done. The document itself is linked unless every chunk
        link failed. Raises ``NotFoundError`` if the document does not exist.
        """
        if await self._documents().query.fetch_object_by_id(document_id, return_properties=[]) is None:
            raise NotFoundError("Document not found")
        chunks = self._chunks()

        succeeded: list[str] = []
        failed: list[StepFailure] = []
        document_chunks = await self._document_chunks(document_id)
        for chunk in document_chunks:
            try:
                if collection_id not in _ref_ids(chunk, self.link):
                    await chunks.data.reference_add(from_uuid=chunk.uuid, from_property=self.link, to=collection_id)
                succeeded.append(str(chunk.uuid))
            except Exception as e:
                failed.append(step_failure("link_chunk", chunk.uuid, e))

        if document_chunks and not succeeded:
            return WriteResult(outcome=outcome_of(0, len(failed), 1), failed=failed, unattempted=[str(document_id)])
        try:
            await self._link_document(document_id, collection_id)
            succeeded.append(str(document_id))
        except Exception as e:
            failed.append(step_failure("link_document", document_id, e))
        return WriteResult(outcome=outcome_of(len(succeeded), len(failed)), succeeded=succeeded, failed=failed)

    async def copy_membership(self, source_id: UUID, target_id: UUID) -> tuple[int, int, int]:
        """Links ``target_id`` to exactly the chunks of ``source_id`` and their documents, which
        are not copied (the PR preview seed, #901). ``add_document`` would link every chunk of a
        document, while a collection may hold only some. A document is linked only once its
        chunks are. Returns (documents linked, chunks linked, links refused)."""
        documents = chunks = refused = 0
        for document in await self.read_all_documents(source_id):
            members = await self._document_chunks(document.id, source_id)
            if not members:
                continue
            failed = 0
            for start in range(0, len(members), REFERENCE_BATCH):
                result = await self._chunks().data.reference_add_many([
                    DataReference(from_uuid=chunk.uuid, from_property=self.link, to_uuid=target_id)
                    for chunk in members[start:start + REFERENCE_BATCH]])
                failed += len(result.errors or {})
            refused += failed
            chunks += len(members) - failed
            if failed == len(members):
                continue
            await self._link_document(document.id, target_id)
            documents += 1
        return documents, chunks, refused

    async def remove_document(self, document_id: UUID, collection_id: UUID) -> WriteResult:
        """
        Removes a document's chunks from a collection, then the document itself.

        Best effort: each chunk unlink is attempted and failures are reported. The
        document stays linked while any of its chunks could not be unlinked, so the
        collection keeps showing it and the removal can be retried. Removing a document
        that is not in the collection is a no-op. Raises ``NotFoundError`` if the
        document does not exist.
        """
        await self._document_collections(document_id)
        chunks = self._chunks()
        succeeded: list[str] = []
        failed: list[StepFailure] = []
        for chunk in await self._document_chunks(document_id, collection_id):
            try:
                await chunks.data.reference_delete(from_uuid=chunk.uuid, from_property=self.link, to=collection_id)
                succeeded.append(str(chunk.uuid))
            except Exception as e:
                failed.append(step_failure("unlink_chunk", chunk.uuid, e))

        if failed:
            return WriteResult(outcome=outcome_of(len(succeeded), len(failed), 1), succeeded=succeeded,
                               failed=failed, unattempted=[str(document_id)])
        try:
            await self._unlink_document(document_id, collection_id)
            succeeded.append(str(document_id))
        except Exception as e:
            failed.append(step_failure("unlink_document", document_id, e))
        return WriteResult(outcome=outcome_of(len(succeeded), len(failed)), succeeded=succeeded, failed=failed)
