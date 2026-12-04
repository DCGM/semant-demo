"""Document-scoped retrieval (#842): the checked document scope, search within one document,
ranges by order and merged hit contexts, with in-memory fakes.

A scope is a public document (all its chunks) or a document in a collection the caller can read,
of which only the chunks linked to that collection count (ADR 0006). Every read stays inside it.
"""
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.documents import service
from semant_demo.features.documents.schemas import Document, DocumentChunk
from semant_demo.features.documents.service import DocumentScope
from semant_demo.features.search import service as search_service
from semant_demo.features.search.schemas import ChunkQuery, Op, SearchResultChunk, SearchType
from semant_demo.features.search.scoped import RESULTS_SEARCH_UNAVAILABLE, ResultsRetriever
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.search.vectors import SearchVector, SearchVectors
from semant_demo.features.user_collections.access import AuthenticationRequired

OWNER, SHARED, OTHER = (SimpleNamespace(id=uuid4(), is_superuser=False) for _ in range(3))
COLLECTION, OTHER_COLLECTION = uuid4(), uuid4()
PUBLIC_DOC, RESTRICTED_DOC, OUTSIDE_DOC = uuid4(), uuid4(), uuid4()


class FakeCollections:
    async def read_access_record(self, cid):
        return {COLLECTION: (OWNER.id, {SHARED.id}), OTHER_COLLECTION: (OTHER.id, set())}.get(cid)

    async def document_in_collection(self, document_id, cid):
        return cid == COLLECTION and document_id in (PUBLIC_DOC, RESTRICTED_DOC)


def chunks_of(document_id, count, text=lambda order: f"chunk {order} " * 2):
    return [DocumentChunk(id=uuid4(), document=document_id, order=order, text=text(order)) for order in range(count)]


class FakeDocuments:
    """``count`` chunks of RESTRICTED_DOC (orders 0..count-1); ``in_collection`` are the orders
    linked to COLLECTION (default: all)."""

    def __init__(self, count=10, in_collection=None, text=None):
        self.chunks = chunks_of(RESTRICTED_DOC, count, **({"text": text} if text else {}))
        self.foreign = chunks_of(OUTSIDE_DOC, 1)[0]
        self.in_collection = set(range(count) if in_collection is None else in_collection)
        self.order_reads: list[tuple[list[int], object]] = []
        self.id_reads: list[list] = []

    async def is_public(self, document_id):
        return document_id in (PUBLIC_DOC, OUTSIDE_DOC)

    async def read(self, document_id):
        return Document(id=document_id, title="Kronika")

    async def read_chunk_orders(self, document_id, chunk_ids):
        self.id_reads.append(list(chunk_ids))
        return {c.id: c.order for c in [*self.chunks, self.foreign] if c.id in chunk_ids and c.document == document_id}

    async def read_chunks_at_orders(self, document_id, orders, collection_id=None):
        orders = sorted(set(orders))
        self.order_reads.append((orders, collection_id))
        return [c for c in self.chunks if c.document == document_id and c.order in orders
                and (collection_id is None or (collection_id == COLLECTION and c.order in self.in_collection))]


SCOPE = DocumentScope(RESTRICTED_DOC, COLLECTION)


##################
# Document scope #
##################

async def test_a_public_document_is_its_own_scope_anonymously():
    scope = await service.document_scope(FakeDocuments(), FakeCollections(), None, str(PUBLIC_DOC))

    assert scope == DocumentScope(PUBLIC_DOC, None)


@pytest.mark.parametrize("user", [OWNER, SHARED])
async def test_a_restricted_document_is_scoped_by_a_readable_collection(user):
    scope = await service.document_scope(FakeDocuments(), FakeCollections(), user, RESTRICTED_DOC, str(COLLECTION))

    assert scope == DocumentScope(RESTRICTED_DOC, COLLECTION)


@pytest.mark.parametrize("user, document_id, collection_id, error", [
    (None, RESTRICTED_DOC, None, NotFoundError),  # restricted without a collection
    (OWNER, RESTRICTED_DOC, None, NotFoundError),  # signing in is not enough
    (None, RESTRICTED_DOC, COLLECTION, AuthenticationRequired),
    (OTHER, RESTRICTED_DOC, COLLECTION, NotFoundError),  # no access to the collection
    (OTHER, RESTRICTED_DOC, OTHER_COLLECTION, NotFoundError),  # own collection without the document
    (OWNER, OUTSIDE_DOC, COLLECTION, NotFoundError),  # a public document outside the collection
    (None, uuid4(), None, NotFoundError),
    (None, "not-a-uuid", None, NotFoundError),
])
async def test_no_scope_without_access(user, document_id, collection_id, error):
    with pytest.raises(error):
        await service.document_scope(FakeDocuments(), FakeCollections(), user, document_id, collection_id)


##########
# Ranges #
##########

async def test_a_range_of_a_public_document_reads_one_order_more_to_tell_whether_it_continues():
    documents = FakeDocuments()
    documents.chunks = chunks_of(PUBLIC_DOC, 10)

    result = await service.read_document_range(documents, DocumentScope(PUBLIC_DOC), 7, 2)

    assert [c.order for c in result.chunks] == [7, 8]
    assert (result.start_order, result.next_order, result.has_more) == (7, 9, True)
    assert documents.order_reads == [([7, 8, 9], None)]


async def test_a_range_at_the_end_of_a_long_document_reads_only_its_orders():
    documents = FakeDocuments(count=6000)

    result = await service.read_document_range(documents, SCOPE, 5995, 10)

    assert [c.order for c in result.chunks] == [5995, 5996, 5997, 5998, 5999]
    assert result.has_more is False
    assert sorted(len(orders) for orders, _ in documents.order_reads) == [1, 10]


async def test_a_collection_range_holds_only_the_collections_chunks_and_may_be_empty():
    documents = FakeDocuments(in_collection={0, 1, 5})

    first = await service.read_document_range(documents, SCOPE, 0, 3)
    gap = await service.read_document_range(documents, SCOPE, 2, 3)

    assert ([c.order for c in first.chunks], first.has_more) == ([0, 1], True)
    assert ([c.order for c in gap.chunks], gap.next_order, gap.has_more) == ([], 5, True)
    assert ([], COLLECTION) not in documents.order_reads  # every scoped read names the collection
    assert all(collection == COLLECTION for orders, collection in documents.order_reads if len(orders) > 1)


@pytest.mark.parametrize("start, limit", [(-1, 5), (0, 0), (0, service.MAX_RANGE_CHUNKS + 1),
                                          (service.MAX_ORDER + 1, 5), (2 ** 63, 5)])
async def test_ranges_are_bounded(start, limit):
    with pytest.raises(InvalidRequestError):
        await service.read_document_range(FakeDocuments(), SCOPE, start, limit)


################
# Hit contexts #
################

def orders(passage):
    return [c.order for c in passage.chunks]


async def test_overlapping_and_adjacent_windows_merge_into_one_passage_each_chunk_once():
    documents = FakeDocuments(count=20)
    c = documents.chunks

    result = await service.read_hit_contexts(documents, SCOPE, [c[5].id, c[3].id, c[9].id, c[15].id], 1, 1)

    assert [orders(p) for p in result.passages] == [[2, 3, 4, 5, 6], [8, 9, 10], [14, 15, 16]]
    assert result.passages[0].anchor_chunk_ids == [c[5].id, c[3].id]  # request (priority) order
    assert (result.omitted_chunk_ids, result.truncated) == ([], False)
    assert (len(documents.id_reads), len(documents.order_reads)) == (1, 1)  # one read each, for every window


@pytest.mark.parametrize("before, after, expected", [(0, 3, [5, 6, 7, 8]), (5, 1, [0, 1, 2, 3, 4, 5, 6]),
                                                     (0, 0, [5])])
async def test_context_sides_are_asymmetric_and_stop_at_the_documents_bounds(before, after, expected):
    documents = FakeDocuments(count=10)

    result = await service.read_hit_contexts(documents, SCOPE, [documents.chunks[5].id], before, after)

    assert [orders(p) for p in result.passages] == [expected]


async def test_neighbours_stop_at_a_gap_of_the_collection():
    documents = FakeDocuments(count=10, in_collection={2, 3, 5, 6, 7})

    result = await service.read_hit_contexts(documents, SCOPE, [documents.chunks[5].id], 3, 1)

    assert [orders(p) for p in result.passages] == [[5, 6]]


async def test_requested_chunks_outside_the_scope_are_omitted():
    documents = FakeDocuments(count=10, in_collection={1, 2, 3})
    c = documents.chunks
    unknown = uuid4()

    result = await service.read_hit_contexts(documents, SCOPE, [c[8].id, documents.foreign.id, unknown, c[2].id], 1, 1)

    assert [orders(p) for p in result.passages] == [[1, 2, 3]]
    assert result.omitted_chunk_ids == [c[8].id, documents.foreign.id, unknown]


async def test_the_budget_takes_requested_chunks_first_then_nearest_neighbours():
    documents = FakeDocuments(count=20, text=lambda order: "x" * 10)
    c = documents.chunks

    # Room for 5 chunks: both hits, then the nearest neighbours by priority: 4, 6, 11 (13 does not fit).
    result = await service.read_hit_contexts(documents, SCOPE, [c[5].id, c[12].id], 2, 2, max_chars=50)

    assert [orders(p) for p in result.passages] == [[4, 5, 6], [11, 12]]
    assert (result.omitted_chunk_ids, result.truncated) == ([], True)


async def test_a_requested_chunk_beyond_the_budget_is_omitted():
    documents = FakeDocuments(count=20, text=lambda order: "x" * 10)
    c = documents.chunks

    result = await service.read_hit_contexts(documents, SCOPE, [c[5].id, c[12].id], 0, 0, max_chars=15)

    assert [orders(p) for p in result.passages] == [[5]]
    assert (result.omitted_chunk_ids, result.truncated) == ([c[12].id], True)


PUBLIC_SCOPE = DocumentScope(PUBLIC_DOC)


def with_public_document(documents, count=10):
    """``documents`` with a public document of ``count`` chunks besides RESTRICTED_DOC (orders 0..count-1)."""
    public = chunks_of(PUBLIC_DOC, count, text=lambda order: "y" * 10)
    documents.chunks.extend(public)
    return public


async def test_hits_in_several_documents_are_grouped_by_document_never_merged_across_them():
    documents = FakeDocuments(count=10)
    r = documents.chunks[:]
    p = with_public_document(documents)

    result = await service.read_scoped_hit_contexts(
        documents, [(PUBLIC_SCOPE, p[5].id), (SCOPE, r[5].id), (PUBLIC_SCOPE, p[6].id)], 1, 1)

    # The same orders in two documents stay apart; documents in the order of their first hit.
    assert [(p_.chunks[0].document, orders(p_)) for p_ in result.passages] == [
        (PUBLIC_DOC, [4, 5, 6, 7]), (RESTRICTED_DOC, [4, 5, 6])]
    assert result.passages[0].anchor_chunk_ids == [p[5].id, p[6].id]
    assert (result.omitted_chunk_ids, result.truncated) == ([], False)


async def test_the_budget_is_shared_by_the_documents_in_priority_order():
    documents = FakeDocuments(count=10, text=lambda order: "x" * 10)
    r = documents.chunks[:]
    p = with_public_document(documents)

    # Room for 3 chunks: both hits, then the first hit's nearest neighbour before it.
    result = await service.read_scoped_hit_contexts(documents, [(PUBLIC_SCOPE, p[5].id), (SCOPE, r[5].id)],
                                                    1, 1, max_chars=30)

    assert [(p_.chunks[0].document, orders(p_)) for p_ in result.passages] == [
        (PUBLIC_DOC, [4, 5]), (RESTRICTED_DOC, [5])]
    assert result.truncated


async def test_a_hit_paired_with_another_documents_scope_is_omitted():
    documents = FakeDocuments(count=10)
    p = with_public_document(documents)

    result = await service.read_scoped_hit_contexts(documents, [(SCOPE, p[5].id)], 1, 1)

    assert (result.passages, result.omitted_chunk_ids) == ([], [p[5].id])


async def test_a_chunk_whose_order_changed_between_the_reads_is_omitted():
    documents = FakeDocuments(count=10)
    moved = documents.chunks[4]
    read_orders = documents.read_chunk_orders

    async def stale_orders(document_id, chunk_ids):  # the order before a re-import moved the chunk
        return {**await read_orders(document_id, chunk_ids), moved.id: 7}
    documents.read_chunk_orders = stale_orders
    documents.chunks[4] = moved.model_copy(update={"order": 40})

    result = await service.read_hit_contexts(documents, SCOPE, [moved.id, documents.chunks[2].id], 0, 0)

    assert [orders(p) for p in result.passages] == [[2]]
    assert (result.omitted_chunk_ids, result.truncated) == ([moved.id], False)


async def test_ids_that_are_not_uuids_are_ignored():
    documents = FakeDocuments(count=10)

    result = await service.read_hit_contexts(documents, SCOPE, ["doc3", documents.chunks[4].id, "", 7], 0, 0)

    assert [orders(p) for p in result.passages] == [[4]]
    assert result.omitted_chunk_ids == []
    assert documents.id_reads == [[documents.chunks[4].id]]


@pytest.mark.parametrize("arguments", [
    {"before": service.MAX_CONTEXT_SIDE + 1, "after": 0}, {"before": 0, "after": -1},
    {"before": 0, "after": 0, "max_chars": -1},
])
async def test_contexts_are_bounded(arguments):
    with pytest.raises(InvalidRequestError):
        await service.read_hit_contexts(FakeDocuments(), SCOPE, [uuid4()], **arguments)


async def test_too_many_chunks_are_refused():
    with pytest.raises(InvalidRequestError):
        await service.read_hit_contexts(FakeDocuments(), SCOPE, [uuid4()] * (service.MAX_CONTEXT_HITS + 1), 0, 0)


##########
# Search #
##########

class Embedder:
    async def embed_query(self, text):
        return [0.5, 0.5]


class Chunks:
    def __init__(self, hits):
        self.hits = hits
        self.queries = []

    async def search(self, query):
        self.queries.append(query)
        return self.hits[:query.limit]


def hit(order, text="Roku 1848 při-\njel hejtman."):
    return SearchResultChunk(id=uuid4(), document=RESTRICTED_DOC, order=order, text=text,
                             document_object=Document(id=RESTRICTED_DOC))


def search_backends(chunks):
    vectors = SearchVectors([SearchVector("qwen", "Qwen", "", "Qwen3_Embedding_0_6B", Embedder())], default="qwen")
    return SearchBackends(chunks=chunks, collections=None, vectors=vectors)


async def test_a_collection_scope_searches_only_its_chunks_of_the_document():
    chunks = Chunks([hit(5900), hit(3)])

    result = await search_service.search_document_passages(search_backends(chunks), SCOPE, "hejtman", limit=5)

    [query] = chunks.queries
    assert (query.document_id, query.collection_id, query.readable_collection_id) == (
        RESTRICTED_DOC, COLLECTION, COLLECTION)
    assert (query.mode, query.limit, query.vector, query.target_vector) == (
        SearchType.hybrid, 6, [0.5, 0.5], "Qwen3_Embedding_0_6B")
    assert [h.order for h in result.hits] == [5900, 3]
    assert result.hits[0].text == "Roku 1848 přijel hejtman."  # display text
    assert (result.bounded, result.vector) == (False, "qwen")


async def test_a_public_scope_searches_the_public_document_only():
    chunks = Chunks([])

    await search_service.search_document_passages(search_backends(chunks), DocumentScope(PUBLIC_DOC), "x",
                                                  mode=SearchType.text)

    [query] = chunks.queries
    assert (query.document_id, query.collection_id, query.readable_collection_id) == (PUBLIC_DOC, None, None)
    assert (query.vector, query.target_vector) == (None, None)


async def test_an_order_range_lists_its_orders():
    chunks = Chunks([])

    await search_service.search_document_passages(search_backends(chunks), SCOPE, "x", order_range=(10, 14))

    [condition] = chunks.queries[0].conditions
    assert (condition.field, condition.op, condition.value) == ("order", Op.contains_any, [10, 11, 12, 13, 14])


async def test_a_full_result_is_bounded_and_duplicates_are_returned_once():
    first = hit(1)
    chunks = Chunks([first, first, hit(2), hit(3)])

    result = await search_service.search_document_passages(search_backends(chunks), SCOPE, "x", limit=3)

    assert [h.order for h in result.hits] == [1, 2, 3]
    assert result.bounded is True  # limit + 1 results, duplicates included


@pytest.mark.parametrize("arguments", [
    {"query": " "}, {"query": "x" * 1001}, {"limit": 0}, {"limit": search_service.MAX_DOCUMENT_SEARCH_RESULTS + 1},
    {"alpha": 1.5}, {"order_range": (5, 4)}, {"order_range": (-1, 3)},
    {"order_range": (0, search_service.MAX_DOCUMENT_ORDER_RANGE)},
    {"order_range": (service.MAX_ORDER, service.MAX_ORDER + 1)}, {"order_range": (2 ** 63, 2 ** 63)},
])
async def test_searches_are_bounded(arguments):
    chunks = Chunks([])

    with pytest.raises(InvalidRequestError):
        await search_service.search_document_passages(search_backends(chunks), SCOPE,
                                                      **{"query": "hejtman", **arguments})
    assert chunks.queries == []


###################################
# A search's results (#930)       #
###################################

class FailingEmbedder:
    def __init__(self, error):
        self.error = error

    async def embed_query(self, text):
        raise self.error


def results_scope(ids, embedder=None):
    vector = SearchVector("qwen", "Qwen", "", "Qwen3_Embedding_0_6B", embedder or Embedder())
    return search_service.ResultsScope(chunk_ids=frozenset(ids),
                                       restrictions=ChunkQuery(text="", mode=SearchType.text, limit=1,
                                                               chunk_ids=frozenset(ids)),
                                       vector=vector)


class NoStore:
    """Any store call fails the test."""
    def __getattr__(self, name):
        raise AssertionError(f"unexpected store call {name}")


@pytest.mark.parametrize("error", [httpx.ConnectError("embedding service down"), ValueError("Expected 1 embedding"),
                                   KeyError("data")])
async def test_an_unusable_embedding_of_a_results_search_is_service_unavailable(error, caplog):
    scope = results_scope([uuid4()], FailingEmbedder(error))
    retriever = ResultsRetriever(NoStore(), SearchBackends(chunks=NoStore(), collections=None, vectors=None), scope)

    with pytest.raises(ServiceUnavailableError) as raised:
        await retriever.search("hejtman", 5)

    assert str(raised.value) == RESULTS_SEARCH_UNAVAILABLE
    assert "hejtman" not in caplog.text


@pytest.mark.parametrize("arguments", [(11, 0, None), (0, -1, None), (0, 0, -1)])
async def test_result_contexts_are_bounded_before_any_store_call(arguments):
    scope = results_scope([uuid4()])

    with pytest.raises(InvalidRequestError):
        await search_service.read_result_contexts(NoStore(), SearchBackends(chunks=NoStore(), collections=NoStore(),
                                                                             vectors=None),
                                                  scope, list(scope.chunk_ids), *arguments)


async def test_result_ids_outside_the_scope_or_not_uuids_read_nothing():
    inside, outside = uuid4(), uuid4()
    scope = results_scope([inside])

    result = await search_service.read_result_contexts(
        NoStore(), SearchBackends(chunks=NoStore(), collections=NoStore(), vectors=None), scope,
        [str(outside), "garbled", 7], 1, 1)

    assert (result.passages, result.omitted_chunk_ids) == ([], [outside])


async def test_result_contexts_count_the_ids_as_given_before_parsing_them():
    scope = results_scope([uuid4()])

    with pytest.raises(InvalidRequestError):
        await search_service.read_result_contexts(
            NoStore(), SearchBackends(chunks=NoStore(), collections=NoStore(), vectors=None), scope,
            ["garbled"] * (service.MAX_CONTEXT_HITS + 1), 0, 0)


async def test_a_failing_store_query_of_a_results_search_is_not_an_unavailable_search():
    class FailingChunks:
        async def ranked_ids(self, query):
            raise ValueError("unknown search type")

    scope = results_scope([uuid4()])
    retriever = ResultsRetriever(NoStore(), SearchBackends(chunks=FailingChunks(), collections=None, vectors=None),
                                 scope)

    with pytest.raises(ValueError, match="unknown search type"):
        await retriever.search("hejtman", 5)


async def test_one_document_in_two_scopes_is_refused():
    documents = FakeDocuments(count=10)

    with pytest.raises(ValueError):
        await service.read_scoped_hit_contexts(documents, [(SCOPE, documents.chunks[1].id),
                                                           (DocumentScope(RESTRICTED_DOC), documents.chunks[2].id)],
                                               0, 0)
