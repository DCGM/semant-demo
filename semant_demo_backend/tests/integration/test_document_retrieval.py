"""Document-scoped retrieval (#842) on the real test store: search within one document, ranges by
order and merged hit contexts, for a public document and for a document's chunks in a collection.

Fixture (tests/fixtures/corpus.json): chronicle (public) has chronicle_1 and chronicle_2 (orders
0, 1) in "chronicles" (owner, shared with annotator) and chronicle_3 (order 2, "Požár v roce
1850 …") in "newspapers" (owner only). A long public document of ``LONG`` chunks is added where a
test needs one; only its chunk at ``LATE`` holds the word ``hejtmanství``.
"""
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
import yaml
from weaviate.classes.data import DataObject

from semant_demo.adapters.weaviate.search import ChunkSearchRepository
from semant_demo.bootstrap import load_search_vectors
from semant_demo.config import Config
from semant_demo.core.errors import NotFoundError
from semant_demo.features.documents import service
from semant_demo.features.documents.service import DocumentScope
from semant_demo.features.search import service as search_service
from semant_demo.features.search.schemas import SearchType
from semant_demo.features.search.service import SearchBackends
from tests.fake_providers import create_fake_provider_app
from tests.fakes import fake_embedding

pytestmark = pytest.mark.integration

LONG, LATE = 5200, 5150
LONG_DOC = UUID("5e3a0000-0000-4000-8000-0000000d0842")
LATE_TEXT = "V tomto roce bylo zřízeno okresní hejtmanství v Lhotě."


def user(corpus, key):
    return SimpleNamespace(id=UUID(corpus.users[key]["id"]), is_superuser=False)


@pytest.fixture
def backends(seeded_store, collection_names, collections, tmp_path, corpus) -> SearchBackends:
    """Search on the seeded store; query embeddings from the fake embedding provider."""
    path = tmp_path / "search_vectors.yaml"
    path.write_text(yaml.safe_dump({"default": "gemma", "vectors": [
        {"id": "gemma", "name": "Gemma", "target_vector": "default",
         "embedding": {"provider": "embedding_service", "base_url": "http://fake"}}]}))
    vectors = load_search_vectors(Config(environ={"SEARCH_VECTORS_CONFIG": str(path)}),
                                  httpx.ASGITransport(app=create_fake_provider_app(corpus)))
    return SearchBackends(chunks=ChunkSearchRepository(seeded_store, collection_names), collections=collections,
                          vectors=vectors)


@pytest.fixture
async def long_document(seeded_store, collection_names) -> dict[int, UUID]:
    """A public document of ``LONG`` chunks (no collection); chunk ids by order."""
    await seeded_store.collections.get(collection_names.document_collection_name).data.insert(
        uuid=LONG_DOC, properties={"title": "Dlouhá kronika", "public": True})
    ids = {order: uuid4() for order in range(LONG)}
    chunks = seeded_store.collections.get(collection_names.chunks_collection_name)
    for start in range(0, LONG, 1000):
        objects = []
        for order in range(start, min(start + 1000, LONG)):
            text = LATE_TEXT if order == LATE else f"Zápis číslo {order} o počasí a úrodě."
            objects.append(DataObject(uuid=ids[order], properties={
                "text": text, "order": order, "language": "ces", "end_paragraph": True, "documentPublic": True},
                references={"document": str(LONG_DOC)}, vector={"default": fake_embedding(text)}))
        result = await chunks.data.insert_many(objects)
        assert not result.has_errors, result.errors
    return ids


#######################
# A very long document #
#######################

@pytest.mark.parametrize("mode", [SearchType.text, SearchType.hybrid, SearchType.vector])
async def test_a_hit_near_the_end_of_a_long_document_is_found(backends, documents, collections, long_document, mode):
    scope = await service.document_scope(documents, collections, None, LONG_DOC)
    query = LATE_TEXT if mode == SearchType.vector else "hejtmanství"

    result = await search_service.search_document_passages(backends, scope, query, mode=mode, limit=3)

    assert result.hits[0].id == long_document[LATE]
    assert result.hits[0].order == LATE
    assert {hit.document for hit in result.hits} == {LONG_DOC}


async def test_an_order_range_keeps_only_its_orders(backends, documents, collections, long_document):
    scope = await service.document_scope(documents, collections, None, LONG_DOC)

    before = await search_service.search_document_passages(backends, scope, "hejtmanství", mode=SearchType.text,
                                                           order_range=(0, 999))
    around = await search_service.search_document_passages(backends, scope, "hejtmanství", mode=SearchType.text,
                                                           order_range=(LATE - 10, LATE + 10))

    assert before.hits == []
    assert [hit.order for hit in around.hits] == [LATE]


async def test_the_end_of_a_long_document_is_read_without_its_beginning(documents, collections, long_document):
    scope = await service.document_scope(documents, collections, None, LONG_DOC)

    end = await service.read_document_range(documents, scope, LONG - 3, 10)
    contexts = await service.read_hit_contexts(documents, scope, [long_document[LATE], long_document[LATE + 2]], 1, 2)

    assert ([c.order for c in end.chunks], end.next_order, end.has_more) == ([LONG - 3, LONG - 2, LONG - 1],
                                                                            LONG + 7, False)
    assert [[c.order for c in p.chunks] for p in contexts.passages] == [list(range(LATE - 1, LATE + 5))]
    assert contexts.passages[0].anchor_chunk_ids == [long_document[LATE], long_document[LATE + 2]]


######################
# Collection scopes  #
######################

async def test_a_collection_scope_holds_only_the_collections_chunks(backends, documents, collections, corpus, ids):
    owner = user(corpus, "owner")
    chronicles = await service.document_scope(documents, collections, owner, ids.doc["chronicle"],
                                              ids.col["chronicles"])
    newspapers = await service.document_scope(documents, collections, owner, ids.doc["chronicle"],
                                              ids.col["newspapers"])

    # chronicle_3 ("Požár v roce 1850") is in newspapers only.
    in_chronicles = await search_service.search_document_passages(backends, chronicles, "Požár 1850",
                                                                  mode=SearchType.text)
    in_newspapers = await search_service.search_document_passages(backends, newspapers, "Požár 1850",
                                                                  mode=SearchType.text)
    hybrid = await search_service.search_document_passages(backends, chronicles, "Požár 1850", limit=10)
    whole = await service.read_document_range(documents, chronicles, 0, 10)
    contexts = await service.read_hit_contexts(documents, chronicles, [ids.chunk["chronicle_2"],
                                                                       ids.chunk["chronicle_3"]], 2, 2)

    assert [h.id for h in in_chronicles.hits] == []
    assert [h.id for h in in_newspapers.hits] == [UUID(ids.chunk["chronicle_3"])]
    assert {str(h.id) for h in hybrid.hits} <= {ids.chunk["chronicle_1"], ids.chunk["chronicle_2"]}
    assert ([c.order for c in whole.chunks], whole.has_more) == ([0, 1], False)
    assert [[c.order for c in p.chunks] for p in contexts.passages] == [[0, 1]]  # stops at the gap (order 2)
    assert contexts.omitted_chunk_ids == [UUID(ids.chunk["chronicle_3"])]


@pytest.mark.parametrize("user_key, document, collection", [
    ("annotator", "chronicle", "newspapers"),  # the collection is not shared with them
    ("outsider", "chronicle", "chronicles"),
    ("owner", "gazette", "chronicles"),  # the document is not in the collection
])
async def test_no_scope_without_access_to_the_collection_and_the_document(documents, collections, corpus, ids,
                                                                          user_key, document, collection):
    with pytest.raises(NotFoundError):
        await service.document_scope(documents, collections, user(corpus, user_key), ids.doc[document],
                                     ids.col[collection])


async def test_a_restricted_document_has_no_public_scope(seeded_store, collection_names, documents, collections, ids):
    await seeded_store.collections.get(collection_names.document_collection_name).data.update(
        uuid=ids.doc["letters"], properties={"public": False})

    with pytest.raises(NotFoundError):
        await service.document_scope(documents, collections, None, ids.doc["letters"])


async def test_a_public_scope_reads_only_its_document(backends, documents, collections, ids):
    scope = await service.document_scope(documents, collections, None, ids.doc["chronicle"])
    foreign = ids.chunk["gazette_1"]

    hits = await search_service.search_document_passages(backends, scope, "Novák Požár Prahy rodinu Slavia trh",
                                                         mode=SearchType.text, limit=10)
    contexts = await service.read_hit_contexts(documents, scope, [foreign, ids.chunk["chronicle_2"]], 1, 1)

    assert {str(h.document) for h in hits.hits} == {ids.doc["chronicle"]}
    assert scope == DocumentScope(UUID(ids.doc["chronicle"]))
    assert [[c.order for c in p.chunks] for p in contexts.passages] == [[0, 1, 2]]
    assert contexts.omitted_chunk_ids == [UUID(foreign)]
