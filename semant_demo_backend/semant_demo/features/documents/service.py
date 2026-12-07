"""Corpus document reads and the document access rule (#279, ADR 0007).

A document is readable in one of two ways, decided by ``readable_document`` before any
other read:

* **public**: ``Documents.public`` is true. Readable by anyone, also anonymously, without
  a collection (the public document view, Search, Explore, RAG, MCP).
* **through a collection**: the request names a collection the user can read (owner or
  shared user, ``features/user_collections/access.py``) and the document is linked to it.
  Then also a restricted (``public`` false) or unknown (no value) document is readable, with
  all its chunks. Signing in alone never is enough, and neither is a document or chunk id.

A document that is not readable is "not found", as one that does not exist, so restricted
ids are not confirmed. Corpus-wide reads (browse, counts) without a collection cover only
public documents (``DocumentRepository``). ``user`` is the authenticated user or ``None``;
malformed ids are "not found".
"""
import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.user_collections import access
from semant_demo.features.user_collections.access import Principal
from semant_demo.features.documents.criteria import (
    ChunkFilters, ChunkVocabulary, Condition, DocumentFilters, document_level_conditions)
from semant_demo.features.documents.schemas import DocumentChunk, AdjacentChunks, Document, DocumentBrowse, DocumentChunkWindow, DocumentDetail, \
    DocumentViewChunk, ContextPassage, DocumentRange, HitContexts

Id = str | UUID


async def readable_document(documents: DocumentRepository, collections: UserCollectionRepository,
                            user: Principal | None, document_id: Id, collection_id: Id | None = None) -> UUID:
    """The id of a document the caller may read (the module's rule); "not found" otherwise.

    With ``collection_id``: read access to the collection (its errors propagate: login needed,
    "not found") and the document's link to it. Without: the document must be public."""
    doc = access.parse_id(document_id, "Document")
    if collection_id is not None:
        grant = await access.require_collection_read(collections, user, collection_id)
        return await access.require_document_in_collection(collections, doc, grant.collection_id)
    if not await documents.is_public(doc):
        raise NotFoundError(f"Document with id {document_id} not found")
    return doc


async def read_document(documents: DocumentRepository, collections: UserCollectionRepository,
                        user: Principal | None, document_id: Id, collection_id: Id | None = None) -> Document:
    """A readable corpus document (``readable_document``)."""
    doc = await readable_document(documents, collections, user, document_id, collection_id)
    document = await documents.read(doc)
    if document is None:
        raise NotFoundError(f"Document with id {document_id} not found")
    return document


async def count_chunks(documents: DocumentRepository, collections: UserCollectionRepository,
                       user: Principal | None, document_id: Id, collection_id: Id | None = None) -> int:
    """The number of chunks of a readable corpus document. 0 for an unknown document and, without
    a collection, also for one that is not public (neither is confirmed); a malformed id is "not
    found". With a collection, its access and membership errors propagate."""
    doc = access.parse_id(document_id, "Document")
    if collection_id is None:
        return await documents.count_chunks(doc) if await documents.is_public(doc) else 0
    doc = await readable_document(documents, collections, user, doc, collection_id)
    return await documents.count_chunks(doc)


MAX_WINDOW_SIDE = 50
"""Most chunks read on either side of the anchor chunk in one passage request."""


def _check_window_side(*sides: int) -> None:
    if not all(0 <= side <= MAX_WINDOW_SIDE for side in sides):
        raise InvalidRequestError(f"before, after and limit must be between 0 and {MAX_WINDOW_SIDE}")


async def _read_anchor(documents: DocumentRepository, doc_id: UUID, document_id: Id, chunk_id: Id) -> DocumentChunk:
    """The chunk, which must belong to the (readable) document ``doc_id`` (otherwise "not found")."""
    anchor = await documents.read_chunk(access.parse_id(chunk_id, "Chunk"))
    if anchor is None or anchor.document != doc_id:
        raise NotFoundError(f"Chunk with id {chunk_id} not found in document {document_id}")
    return anchor


async def _adjacent(documents: DocumentRepository, anchor: DocumentChunk, direction: str,
                    count: int) -> tuple[list[DocumentChunk], bool]:
    """Up to ``count`` chunks next to the anchor (document order) and whether more follow."""
    if anchor.order is None:
        return [], False
    # One more than requested tells whether the document continues.
    chunks = await documents.read_adjacent_chunks(anchor.document, anchor.order, direction, count + 1)
    if direction == "before":
        return chunks[max(len(chunks) - count, 0):], len(chunks) > count
    return chunks[:count], len(chunks) > count


async def read_chunk_window(documents: DocumentRepository, collections: UserCollectionRepository,
                            user: Principal | None, document_id: Id, chunk_id: Id, before: int, after: int,
                            collection_id: Id | None = None) -> DocumentChunkWindow:
    """
    A passage of a readable corpus document (``readable_document``): the chunk and up to
    ``before``/``after`` (at most ``MAX_WINDOW_SIDE``) chunks around it, with the document
    metadata and chunk count. The chunk must belong to the document.
    """
    _check_window_side(before, after)
    doc_id = await readable_document(documents, collections, user, document_id, collection_id)
    anchor = await _read_anchor(documents, doc_id, document_id, chunk_id)
    document = await documents.read(doc_id)
    if document is None:
        raise NotFoundError(f"Document with id {document_id} not found")
    preceding, has_before = await _adjacent(documents, anchor, "before", before)
    following, has_after = await _adjacent(documents, anchor, "after", after)
    return DocumentChunkWindow(
        document=document,
        chunks=[*preceding, anchor, *following],
        anchor_chunk_id=anchor.id,
        has_before=has_before,
        has_after=has_after,
        total_chunks=await documents.count_chunks(anchor.document),
    )


async def read_adjacent_chunks(documents: DocumentRepository, collections: UserCollectionRepository,
                               user: Principal | None, document_id: Id, chunk_id: Id, direction: str, limit: int,
                               collection_id: Id | None = None) -> AdjacentChunks:
    """
    Up to ``limit`` (at most ``MAX_WINDOW_SIDE``) chunks before or after a chunk of a readable
    corpus document (``readable_document``), to extend a passage. Reads only the rights, the
    chunk and its neighbours: no document metadata, no chunk count. The chunk must belong to
    the document.
    """
    if direction not in ("before", "after"):
        raise InvalidRequestError("direction must be 'before' or 'after'")
    _check_window_side(limit)
    doc_id = await readable_document(documents, collections, user, document_id, collection_id)
    anchor = await _read_anchor(documents, doc_id, document_id, chunk_id)
    chunks, has_more = await _adjacent(documents, anchor, direction, limit)
    return AdjacentChunks(chunks=chunks, has_more=has_more)


async def browse(documents: DocumentRepository, collections: UserCollectionRepository, user: Principal | None,
                 collection_id: Id | None = None, filters: DocumentFilters | None = None,
                 chunk_filters: ChunkFilters | None = None, vocabulary: ChunkVocabulary | None = None,
                 **options) -> DocumentBrowse:
    """
    One page of public corpus documents, or of one collection's documents (any rights), which
    needs read access to it. ``filters`` and ``chunk_filters`` are the shared search criteria (the
    same documents as Analytics counts for them); chunk filters apply per dimension to the
    documents' chunk-value summaries and are checked against ``vocabulary`` before anything is
    read (``InvalidChunkFilterError``). ``options`` are the repository's paging, sorting and
    substring filter options.
    """
    scope, conditions = await browse_scope(collections, user, collection_id, filters, chunk_filters, vocabulary)
    return await documents.browse(collection_id=scope, conditions=conditions, **options)


async def browse_by_year(documents: DocumentRepository, collections: UserCollectionRepository,
                         user: Principal | None, collection_id: Id | None = None,
                         filters: DocumentFilters | None = None, chunk_filters: ChunkFilters | None = None,
                         vocabulary: ChunkVocabulary | None = None, limit: int = 50, offset: int = 0,
                         ) -> DocumentBrowse:
    """``browse`` in a stable order for paging (Explore Documents, #606): publication year,
    oldest first, then id, the documents without a year last. The same access, criteria and
    chunk-filter rules; no substring filters."""
    scope, conditions = await browse_scope(collections, user, collection_id, filters, chunk_filters, vocabulary)
    return await documents.browse_by_year(collection_id=scope, conditions=conditions, limit=limit, offset=offset)


async def browse_scope(collections: UserCollectionRepository, user: Principal | None, collection_id: Id | None,
                        filters: DocumentFilters | None, chunk_filters: ChunkFilters | None,
                        vocabulary: ChunkVocabulary | None) -> tuple[UUID | None, list[Condition]]:
    """The collection a browse reads (read access checked) and its criteria predicates on
    ``Documents``; the chunk filters are checked first, before anything is read. Also the
    eligibility of documents for a text query (#607)."""
    _, conditions = document_level_conditions(filters, chunk_filters, vocabulary)
    scope = None
    if collection_id is not None:
        scope = (await access.require_collection_read(collections, user, collection_id)).collection_id
    return scope, conditions


async def read_chunks_in_collection(documents: DocumentRepository, collections: UserCollectionRepository,
                                    user: Principal | None, document_id: Id, collection_id: Id) -> DocumentDetail:
    """
    The document with all its chunks, each marked with membership in the collection. Needs
    read access to the collection, and the document must belong to it.
    """
    grant = await access.require_collection_read(collections, user, collection_id)
    document = await access.require_document_in_collection(collections, document_id, grant.collection_id)
    detail = await documents.read_chunks(document_id=document, collection_id=grant.collection_id)
    if detail is None:
        raise NotFoundError(f"Document with id {document_id} not found")
    return detail


#########################################
# Document-scoped reads (#842, #248)    #
#########################################

@dataclass(frozen=True)
class DocumentScope:
    """The chunks of one document a caller may read, checked by ``document_scope`` (build it only
    there): a public document (``collection_id`` None, all its chunks), or a document in a
    collection the caller can read, of which only the chunks linked to that collection count
    (ADR 0006: the scope of the document chat and summary), never the whole document (#279)."""
    document_id: UUID
    collection_id: UUID | None = None


async def document_scope(documents: DocumentRepository, collections: UserCollectionRepository,
                         user: Principal | None, document_id: Id, collection_id: Id | None = None) -> DocumentScope:
    """The scope of ``document_id`` for ``user`` (``readable_document``'s rule); "not found" when the
    document is not readable, and the collection's access errors propagate."""
    if collection_id is None:
        return DocumentScope(await readable_document(documents, collections, user, document_id))
    grant = await access.require_collection_read(collections, user, collection_id)
    doc = await access.require_document_in_collection(collections, access.parse_id(document_id, "Document"),
                                                      grant.collection_id)
    return DocumentScope(doc, grant.collection_id)


async def document_scopes(documents: DocumentRepository, collections: UserCollectionRepository,
                          user: Principal | None, document_ids: Sequence[UUID], collection_id: Id | None = None,
                          ) -> dict[UUID, DocumentScope | None]:
    """``document_scope`` of each of ``document_ids`` (e.g. the documents of search results, #930),
    with the collection's read access checked once (its errors propagate); a document that is not
    readable, or not in the collection, maps to None."""
    grant = None if collection_id is None else await access.require_collection_read(collections, user, collection_id)

    async def scope_of(document_id: UUID) -> DocumentScope | None:
        try:
            if grant is None:
                return DocumentScope(await readable_document(documents, collections, user, document_id))
            return DocumentScope(await access.require_document_in_collection(collections, document_id,
                                                                             grant.collection_id),
                                 grant.collection_id)
        except NotFoundError:
            return None

    return dict(zip(document_ids, await asyncio.gather(*map(scope_of, document_ids))))


MAX_ORDER = 10_000_000
"""The highest chunk order a document-scoped read or search accepts: far above any real document
(the longest have thousands of chunks), and far below the store's 64-bit integer, which a larger
value would overflow (a store error instead of an invalid request)."""
MAX_RANGE_CHUNKS = 50
"""Most orders one ``read_document_range`` covers."""
MAX_CONTEXT_HITS = 25
"""Most chunks one ``read_hit_contexts`` call expands."""
MAX_CONTEXT_SIDE = 10
"""Most neighbours read on either side of each chunk in ``read_hit_contexts``."""


async def read_document_range(documents: DocumentRepository, scope: DocumentScope, start_order: int,
                              limit: int) -> DocumentRange:
    """The scope's chunks with ``start_order <= order < start_order + limit``, in document order.

    Orders are listed, never compared (``>=``/``<=`` would cost the whole corpus, #376), so a
    long document is read from any point without its beginning. A collection scope may have
    gaps: then the range holds fewer chunks, also none, and ``has_more`` tells whether the
    *document* continues, not whether the scope has more chunks further on (that would need a
    ``>`` query over the whole corpus); a reader of a collection scope should not page to the
    document's end through empty ranges."""
    if not 0 <= start_order <= MAX_ORDER:
        raise InvalidRequestError(f"start_order must be between 0 and {MAX_ORDER}")
    if not 1 <= limit <= MAX_RANGE_CHUNKS:
        raise InvalidRequestError(f"limit must be between 1 and {MAX_RANGE_CHUNKS}")
    end = start_order + limit
    if scope.collection_id is None:
        # One order more tells whether the document continues.
        chunks = await documents.read_chunks_at_orders(scope.document_id, range(start_order, end + 1))
        has_more = any(chunk.order == end for chunk in chunks)
        chunks = [chunk for chunk in chunks if chunk.order != end]
    else:
        chunks, following = await asyncio.gather(
            documents.read_chunks_at_orders(scope.document_id, range(start_order, end), scope.collection_id),
            documents.read_chunks_at_orders(scope.document_id, [end]))
        has_more = bool(following)
    return DocumentRange(start_order=start_order, next_order=end, chunks=chunks, has_more=has_more)


@dataclass(frozen=True)
class ScopeIndex:
    """The scope's chunk orders, ascending, each once; the ids of all its chunks (``chunk_ids``);
    and how many have no order (``unordered``): those cannot be read by order (ADR 0009 gives
    every chunk one), so a reader of the scope must count them as left out. ``total`` counts
    chunks, so several chunks with one order (a damaged import) all count."""
    orders: list[int]
    chunk_ids: frozenset[UUID] = frozenset()
    unordered: int = 0

    @property
    def total(self) -> int:
        return len(self.chunk_ids)


async def read_scope_index(documents: DocumentRepository, scope: DocumentScope) -> ScopeIndex:
    """The scope's chunk orders (no text): how long the scope is and where its beginning, middle and
    end lie, also in a collection scope with gaps (#843). Raises ``ScopeTooLong`` (an invalid
    request) for a scope of ``MAX_QUERY_RESULTS`` chunks or more."""
    pairs = await documents.read_scope_orders(scope.document_id, scope.collection_id)
    return ScopeIndex(orders=sorted({order for _, order in pairs if order is not None}),
                      chunk_ids=frozenset(chunk_id for chunk_id, _ in pairs),
                      unordered=sum(1 for _, order in pairs if order is None))


async def read_scope_chunks(documents: DocumentRepository, scope: DocumentScope, orders: Sequence[int]
                            ) -> list[DocumentChunk]:
    """The scope's chunks at ``orders`` (from ``read_scope_index``), in document order: equality
    lookups of the listed orders (#376), restricted to the scope's collection."""
    if len(orders) > MAX_SCOPE_READ:
        raise InvalidRequestError(f"At most {MAX_SCOPE_READ} orders can be read at once")
    return await documents.read_chunks_at_orders(scope.document_id, orders, scope.collection_id)


async def read_scope_chunk(documents: DocumentRepository, scope: DocumentScope, chunk_id: UUID) -> DocumentChunk | None:
    """The scope's chunk ``chunk_id`` read by its order, or None when it is not the document's. A
    chunk without an order (a damaged import) is read by id, also outside a collection scope: the
    caller checks it against ``ScopeIndex.chunk_ids``."""
    orders = await documents.read_chunk_orders(scope.document_id, [chunk_id])
    if chunk_id not in orders:
        return None
    order = orders[chunk_id]
    if order is None:
        return await documents.read_chunk(chunk_id)
    return next((chunk for chunk in await read_scope_chunks(documents, scope, [order]) if chunk.id == chunk_id), None)


MAX_SCOPE_READ = 200
"""Most orders one ``read_scope_chunks`` call lists."""


def uuid_or_none(value: Id) -> UUID | None:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        return None


async def read_hit_contexts(documents: DocumentRepository, scope: DocumentScope, chunk_ids: Sequence[Id],
                            before: int, after: int, max_chars: int | None = None) -> HitContexts:
    """The requested chunks of the scope, each with up to ``before``/``after`` neighbouring chunks
    of the scope, merged into passages of consecutive orders (each chunk once), in document order.

    ``chunk_ids`` are in priority order (e.g. search rank) and come from a client, so each is read
    and kept only when it is a chunk of the scope; the others are ``omitted_chunk_ids``, and ids
    that are not UUIDs at all (e.g. a garbled citation) are ignored rather than failing the call. Neighbours
    stop at a gap of the scope (a chunk outside the collection), so a passage never skips one.
    ``max_chars`` bounds the total text: first the requested chunks by priority, then their
    neighbours by distance (all nearest neighbours, by priority, before any farther one); a chunk
    that does not fit is left out, with the neighbours beyond it on that side (``truncated``). A
    chunk without an order has no neighbours to read and is omitted."""
    if len(chunk_ids) > MAX_CONTEXT_HITS:
        raise InvalidRequestError(f"At most {MAX_CONTEXT_HITS} chunks can be expanded at once")
    requested = [chunk_id for chunk_id in map(uuid_or_none, chunk_ids) if chunk_id is not None]
    return await read_scoped_hit_contexts(documents, [(scope, chunk_id) for chunk_id in requested], before, after,
                                          max_chars)


def check_context_request(count: int, before: int, after: int, max_chars: int | None) -> None:
    """The bounds of a hit-context read (``read_hit_contexts``), checked before any store call."""
    if count > MAX_CONTEXT_HITS:
        raise InvalidRequestError(f"At most {MAX_CONTEXT_HITS} chunks can be expanded at once")
    if not (0 <= before <= MAX_CONTEXT_SIDE and 0 <= after <= MAX_CONTEXT_SIDE):
        raise InvalidRequestError(f"before and after must be between 0 and {MAX_CONTEXT_SIDE}")
    if max_chars is not None and max_chars < 0:
        raise InvalidRequestError("max_chars must not be negative")


async def read_scoped_hit_contexts(documents: DocumentRepository, hits: Sequence[tuple[DocumentScope, UUID]],
                                   before: int, after: int, max_chars: int | None = None) -> HitContexts:
    """``read_hit_contexts`` for chunks of several document scopes, e.g. search results in many
    documents (#930): each chunk with its neighbours in its own scope, the budget shared by all of
    them in the priority order of ``hits``. Passages are grouped by scope, the scopes in the order
    of their first chunk in ``hits``, each in document order. A chunk that is not one of its
    scope's is omitted. Each document must come in one scope only (one collection per call, as
    ``document_scopes`` gives them): two scopes of one document would read its chunks twice."""
    if len({scope.document_id for scope, _ in hits}) != len({scope for scope, _ in hits}):
        raise ValueError("Each document must come in one scope only")
    check_context_request(len(hits), before, after, max_chars)
    requested = list(dict.fromkeys(hits))
    by_scope: dict[DocumentScope, list[UUID]] = {}
    for scope, chunk_id in requested:
        by_scope.setdefault(scope, []).append(chunk_id)

    async def read(scope: DocumentScope, chunk_ids: list[UUID]) -> tuple[dict[UUID, int], list[DocumentChunk]]:
        ordered = {chunk_id: order for chunk_id, order in
                   (await documents.read_chunk_orders(scope.document_id, chunk_ids)).items() if order is not None}
        orders = {o for order in ordered.values() for o in range(max(order - before, 0), order + after + 1)}
        return ordered, await documents.read_chunks_at_orders(scope.document_id, sorted(orders), scope.collection_id)

    # A chunk or an order is keyed by its scope too: the orders of different documents are unrelated.
    ordered: dict[tuple[DocumentScope, UUID], int] = {}
    by_order: dict[tuple[DocumentScope, int], list[DocumentChunk]] = {}
    for scope, (scope_ordered, chunks) in zip(by_scope, await asyncio.gather(
            *(read(scope, chunk_ids) for scope, chunk_ids in by_scope.items()))):
        ordered.update(((scope, chunk_id), order) for chunk_id, order in scope_ordered.items())
        for chunk in chunks:
            by_order.setdefault((scope, chunk.order), []).append(chunk)
    in_scope = {(scope, chunk.id) for (scope, _), chunks in by_order.items() for chunk in chunks}

    selected: dict[tuple[DocumentScope, UUID], DocumentChunk] = {}
    used, truncated = 0, False
    omitted: list[UUID] = []

    def take(scope: DocumentScope, chunks: list[DocumentChunk]) -> bool:
        """Select ``chunks`` (one order of ``scope``) if they fit; whether they did."""
        nonlocal used
        size = sum(len(chunk.text) for chunk in chunks if (scope, chunk.id) not in selected)
        if max_chars is not None and used + size > max_chars:
            return False
        used += size
        selected.update(((scope, chunk.id), chunk) for chunk in chunks)
        return True

    anchors_kept: list[tuple[DocumentScope, UUID]] = []
    for key in requested:
        scope, chunk_id = key
        if key not in ordered or key not in in_scope:
            omitted.append(chunk_id)
            continue
        # The two reads are not atomic: a chunk whose order changed between them (a re-import or
        # repair) is left out rather than failing the call.
        anchor = next((c for c in by_order.get((scope, ordered[key]), ()) if c.id == chunk_id), None)
        if anchor is None:
            omitted.append(chunk_id)
        elif take(scope, [anchor]):
            anchors_kept.append(key)
        else:
            omitted.append(chunk_id)
            truncated = True
    # Neighbours by distance, in rounds over the kept chunks in priority order (before first).
    stopped: set[tuple[tuple[DocumentScope, UUID], int]] = set()  # (chunk, side: -1 before, 1 after) no longer extended
    for step in range(1, max(before, after) + 1):
        for key in anchors_kept:
            scope = key[0]
            for side, reach in ((-1, before), (1, after)):
                order = ordered[key] + side * step
                if step > reach or (key, side) in stopped:
                    continue
                if (scope, order) not in by_order:  # a gap of the scope or the document's end
                    stopped.add((key, side))
                elif not take(scope, by_order[(scope, order)]):
                    stopped.add((key, side))
                    truncated = True

    passages: list[ContextPassage] = []
    for scope in by_scope:
        previous: int | None = None
        for chunk in sorted((c for (s, _), c in selected.items() if s == scope), key=lambda c: c.order):
            if previous is None or chunk.order > previous + 1:
                passages.append(ContextPassage(chunks=[], anchor_chunk_ids=[]))
            passages[-1].chunks.append(chunk)
            previous = chunk.order
            if (scope, chunk.id) in anchors_kept:
                passages[-1].anchor_chunk_ids.append(chunk.id)
    # Anchors in request order within each passage.
    rank = {chunk_id: i for i, (_, chunk_id) in enumerate(anchors_kept)}
    for passage in passages:
        passage.anchor_chunk_ids.sort(key=rank.__getitem__)
    return HitContexts(passages=passages, omitted_chunk_ids=omitted, truncated=truncated)


def chunks_in_collection(detail: DocumentDetail) -> list[DocumentViewChunk]:
    """The document's chunks that are in the collection, in document order (chunks without
    an order last): the scope of the document summary and the document chat (ADR 0006).
    Raises ``NotFoundError`` when none is."""
    chunks = sorted((chunk for chunk in detail.chunks if chunk.in_user_collection),
                    key=lambda chunk: (chunk.order is None, chunk.order))
    if not chunks:
        raise NotFoundError("The document has no passages in this collection.")
    return chunks
