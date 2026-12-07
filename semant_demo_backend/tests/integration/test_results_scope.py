"""Retrieval limited to a search's results (#930) on the real test store: a search within the scope
ranks only the results, under the search's access and filters; a result's neighbours are read as its
context even when they are no results; a collection or a restricted document is never widened, and
there is no fallback to the public corpus. The public corpus retriever of the Chat assistant (#932)
never reads a restricted document and narrows only.

Fixture (tests/fixtures/corpus.json): chronicle (public; chronicle_1 "Roku 1848 … hejtman Jan Novák",
chronicle_2, chronicle_3 "Požár v roce 1850 …"; orders 0-2), letters (public; letters_1, letters_2)
and gazette (public; gazette_1, gazette_2); every chunk "ces". Collections: "chronicles" (owner,
shared with annotator; chunks chronicle_1, chronicle_2 and the letters') and "newspapers" (owner
only; chronicle_3 and the gazette's).
"""
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
import yaml

from semant_demo.bootstrap import load_search_vectors
from semant_demo.adapters.weaviate.search import ChunkSearchRepository
from semant_demo.config import Config
from semant_demo.core.errors import InvalidRequestError
from semant_demo.features.documents.criteria import ChunkFilters, SearchCriteria
from semant_demo.features.search import service
from semant_demo.features.search.filters import generate_default_filters
from semant_demo.features.search.schemas import SearchType
from semant_demo.features.search.scoped import Narrowing, PublicCorpusRetriever, ResultsRetriever
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.user_collections.access import AuthenticationRequired, ResourceNotFound
from tests.fake_providers import create_fake_provider_app

pytestmark = pytest.mark.integration

FILTERS = generate_default_filters(languages=["ces", "deu"])
LIMIT = 1000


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
def update(seeded_store, collection_names, corpus):
    """Changes stored properties of a fixture chunk or document, by key."""
    async def run(key, **properties):
        if key in corpus.chunks:
            uuid, name = corpus.chunks[key]["id"], collection_names.chunks_collection_name
        else:
            uuid, name = corpus.documents[key]["id"], collection_names.document_collection_name
        await seeded_store.collections.get(name).data.update(uuid=uuid, properties=properties)
    return run


@pytest.fixture
def retriever(backends, documents, ids):
    """A retriever over the results ``keys`` (fixture chunk keys) of a search with ``criteria``."""
    async def build(keys, principal=None, criteria=SearchCriteria(text_query="Lhota"), collection=None):
        # The ids as text, as a route receives them from the client.
        scope = await service.results_scope(backends, principal, [ids.chunk[key] for key in keys], criteria,
                                            collection and ids.col[collection], FILTERS, None, LIMIT)
        return ResultsRetriever(documents, backends, scope)
    return build


def keys_of(ids, chunk_ids):
    by_id = {UUID(value): key for key, value in ids.chunk.items()}
    return [by_id[chunk_id] for chunk_id in chunk_ids]


def passages(ids, contexts):
    return [keys_of(ids, [chunk.id for chunk in passage.chunks]) for passage in contexts.passages]


###########################
# Only the search results #
###########################

@pytest.mark.parametrize("mode", [SearchType.text, SearchType.hybrid])
async def test_a_search_ranks_only_the_results(retriever, backends, ids, mode):
    scope = (await retriever(["chronicle_1", "letters_1"])).scope

    # "Požár" is only in chronicle_3, which is not a result: never returned, not even by hybrid search.
    fire = await service.search_result_passages(backends, scope, "Požár v roce 1850", mode=mode)
    novak = await service.search_result_passages(backends, scope, "hejtman Jan Novák", mode=mode)

    assert set(keys_of(ids, fire)) <= {"chronicle_1", "letters_1"}
    assert "chronicle_3" not in keys_of(ids, fire)
    assert keys_of(ids, novak)[0] == "chronicle_1"


async def test_a_result_that_no_longer_matches_the_filters_is_not_searched(retriever, update, ids):
    await update("chronicle_3", language="deu")
    german = SearchCriteria(text_query="Lhota", chunk_filters=ChunkFilters(languages=["deu"]))
    scope_retriever = await retriever(["chronicle_1", "chronicle_3"], criteria=german)

    found = await scope_retriever.search("Novák Požár", 10)

    # chronicle_1 is "ces": a client may send it, but the search's own filters leave it out.
    assert keys_of(ids, found) == ["chronicle_3"]


async def test_the_neighbours_of_a_result_are_read_as_its_context_though_they_are_no_results(retriever, update, ids):
    await update("chronicle_3", language="deu")
    german = SearchCriteria(text_query="Lhota", chunk_filters=ChunkFilters(languages=["deu"]))
    scope_retriever = await retriever(["chronicle_1", "chronicle_3"], criteria=german)

    contexts = await scope_retriever.contexts([UUID(ids.chunk["chronicle_3"]), UUID(ids.chunk["chronicle_1"])],
                                              1, 1, 10_000)

    # chronicle_2 ("ces", no result) is context of chronicle_3. chronicle_1 does not match the
    # filter, so it is no result to expand (omitted), and too far from chronicle_3 to be its context.
    assert passages(ids, contexts) == [["chronicle_2", "chronicle_3"]]
    assert contexts.passages[0].anchor_chunk_ids == [UUID(ids.chunk["chronicle_3"])]
    assert contexts.omitted_chunk_ids == [UUID(ids.chunk["chronicle_1"])]


async def test_contexts_of_ids_outside_the_results_are_omitted(retriever, ids):
    scope_retriever = await retriever(["chronicle_1"])

    # An id as text (a citation from the client) is read like a UUID.
    contexts = await scope_retriever.contexts([UUID(ids.chunk["gazette_1"]), ids.chunk["chronicle_1"]], 0, 1, 10_000)

    assert passages(ids, contexts) == [["chronicle_1", "chronicle_2"]]
    assert contexts.omitted_chunk_ids == [UUID(ids.chunk["gazette_1"])]


async def test_results_in_several_documents_keep_their_documents_apart(retriever, ids):
    scope_retriever = await retriever(["letters_1", "chronicle_2"])

    contexts = await scope_retriever.contexts([UUID(ids.chunk["letters_1"]), UUID(ids.chunk["chronicle_2"])],
                                              1, 1, 10_000)

    assert passages(ids, contexts) == [["letters_1", "letters_2"], ["chronicle_1", "chronicle_2", "chronicle_3"]]


###########################
# Collections and access  #
###########################

async def test_a_collection_search_reads_only_the_collections_chunks(retriever, corpus, ids):
    owner = user(corpus, "owner")
    scope_retriever = await retriever(["chronicle_1", "chronicle_2", "chronicle_3"], owner, collection="chronicles")

    found = await scope_retriever.search("Požár v roce 1850 Novák", 10)
    contexts = await scope_retriever.contexts([UUID(ids.chunk["chronicle_2"])], 1, 1, 10_000)

    # chronicle_3 is in "newspapers", not "chronicles": neither searched nor read as a neighbour.
    assert "chronicle_3" not in keys_of(ids, found)
    assert passages(ids, contexts) == [["chronicle_1", "chronicle_2"]]


async def test_a_shared_collection_is_readable_by_the_shared_user(retriever, corpus, ids):
    scope_retriever = await retriever(["letters_1"], user(corpus, "annotator"), collection="chronicles")

    assert keys_of(ids, await scope_retriever.search("Prahy Marie", 5)) == ["letters_1"]


@pytest.mark.parametrize("principal, collection, error", [
    (None, "chronicles", AuthenticationRequired),
    ("outsider", "chronicles", ResourceNotFound),
    ("annotator", "newspapers", ResourceNotFound),
])
async def test_no_scope_without_access_to_the_collection(retriever, corpus, principal, collection, error):
    with pytest.raises(error):
        await retriever(["chronicle_1"], principal and user(corpus, principal), collection=collection)


async def test_a_restricted_document_is_not_read_without_its_collection(retriever, update, corpus, ids):
    await update("chronicle", public=False)
    await update("chronicle_1", documentPublic=False)
    await update("chronicle_2", documentPublic=False)
    owner = user(corpus, "owner")
    public = await retriever(["chronicle_1"], owner)
    collection = await retriever(["chronicle_1"], owner, collection="chronicles")

    # No fallback: without the collection the restricted result is simply not there.
    assert await public.search("hejtman Jan Novák", 5) == []
    assert (await public.contexts([UUID(ids.chunk["chronicle_1"])], 1, 1, 10_000)).passages == []
    assert keys_of(ids, await collection.search("hejtman Jan Novák", 5)) == ["chronicle_1"]


@pytest.mark.parametrize("count", [0, LIMIT + 1])
async def test_a_scope_holds_one_to_the_limit_of_results(backends, count):
    with pytest.raises(InvalidRequestError):
        await service.results_scope(backends, None, [uuid4() for _ in range(count)], SearchCriteria(text_query="x"),
                                    None, FILTERS, None, LIMIT)


###########################################
# The public corpus (Chat assistant, #932) #
###########################################

async def test_the_public_corpus_retriever_never_reads_a_restricted_document(backends, update, ids):
    await update("chronicle", public=False)
    await update("chronicle_1", documentPublic=False)
    await update("chronicle_2", documentPublic=False)
    corpus_retriever = PublicCorpusRetriever.of(backends, "gemma")

    found = await corpus_retriever.search("hejtman Jan Novák", limit=10)
    read = await corpus_retriever.chunks([ids.chunk["chronicle_1"], ids.chunk["letters_1"], str(uuid4()), "x"])

    assert "chronicle_1" not in keys_of(ids, [hit.id for hit in found])
    assert keys_of(ids, [hit.id for hit in read]) == ["letters_1"]


async def test_the_public_corpus_retriever_narrows_by_language(backends, update, ids):
    await update("chronicle_1", language="deu")
    corpus_retriever = PublicCorpusRetriever.of(backends, "gemma")

    german = await corpus_retriever.search("Jan Novák", limit=10, mode=SearchType.text,
                                           narrowing=Narrowing(language="deu"))
    czech = await corpus_retriever.search("Jan Novák", limit=10, mode=SearchType.text,
                                          narrowing=Narrowing(language="ces"))

    assert keys_of(ids, [hit.id for hit in german]) == ["chronicle_1"]
    assert keys_of(ids, [hit.id for hit in czech]) == ["chronicle_2"]
