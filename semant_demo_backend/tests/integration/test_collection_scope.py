"""Retrieval limited to one user collection (#247) on the real test store: a search ranks only the
collection's chunks, a hit's neighbours are only the collection's chunks of its document, chunks of
other collections or the public corpus are never read (no fallback), and the scope needs read access.

Fixture: see tests/integration/test_results_scope.py. "chronicles" (owner, shared with annotator)
holds chronicle_1, chronicle_2 and the letters' chunks; "newspapers" (owner only) holds chronicle_3
and the gazette's.
"""
from uuid import UUID

import pytest

from semant_demo.features.search import service
from semant_demo.features.search.schemas import SearchType
from semant_demo.features.search.scoped import CollectionRetriever
from semant_demo.features.user_collections.access import AuthenticationRequired, ResourceNotFound
from tests.integration.test_results_scope import backends, keys_of, passages, update, user  # noqa: F401 (fixtures)

pytestmark = pytest.mark.integration


@pytest.fixture
def retriever(backends, documents, ids):  # noqa: F811
    """A retriever over the collection ``collection`` for ``principal``."""
    async def build(collection, principal):
        return CollectionRetriever(documents, backends, await service.collection_scope(
            backends, principal, ids.col[collection]))
    return build


@pytest.mark.parametrize("mode", [SearchType.text, SearchType.hybrid])
async def test_a_search_ranks_only_the_collections_chunks(retriever, backends, corpus, ids, mode):
    scope = (await retriever("chronicles", user(corpus, "owner"))).scope

    # "Požár" is only in chronicle_3, which is in "newspapers": never returned.
    fire = await service.search_collection_passages(backends, scope, "Požár v roce 1850", mode=mode)
    novak = await service.search_collection_passages(backends, scope, "hejtman Jan Novák", mode=mode)

    assert set(keys_of(ids, fire)) <= {"chronicle_1", "chronicle_2", "letters_1", "letters_2"}
    assert keys_of(ids, novak)[0] == "chronicle_1"


async def test_neighbours_are_only_the_collections_chunks_and_other_chunks_are_omitted(retriever, corpus, ids):
    chronicles = await retriever("chronicles", user(corpus, "owner"))

    contexts = await chronicles.contexts([UUID(ids.chunk["chronicle_2"]), UUID(ids.chunk["chronicle_3"]),
                                          UUID(ids.chunk["gazette_1"])], 1, 1, 10_000)

    # chronicle_3 (the next chunk of the chronicle) and the gazette are in "newspapers".
    assert passages(ids, contexts) == [["chronicle_1", "chronicle_2"]]
    assert set(keys_of(ids, contexts.omitted_chunk_ids)) == {"chronicle_3", "gazette_1"}


async def test_a_shared_collection_is_readable_by_the_shared_user(retriever, corpus, ids):
    chronicles = await retriever("chronicles", user(corpus, "annotator"))

    assert keys_of(ids, await chronicles.search("Prahy Marie", 5))[0] == "letters_1"


@pytest.mark.parametrize("principal, collection, error", [
    (None, "chronicles", AuthenticationRequired),
    ("outsider", "chronicles", ResourceNotFound),
    ("annotator", "newspapers", ResourceNotFound),
])
async def test_no_scope_without_access_to_the_collection(retriever, corpus, principal, collection, error):
    with pytest.raises(error):
        await retriever(collection, principal and user(corpus, principal))


async def test_restricted_documents_are_read_in_their_collection_and_public_ones_not_outside_it(
        retriever, update, corpus, ids):  # noqa: F811
    await update("chronicle", public=False)
    await update("chronicle_1", documentPublic=False)
    owner = user(corpus, "owner")
    chronicles = await retriever("chronicles", owner)
    newspapers = await retriever("newspapers", owner)

    assert keys_of(ids, await chronicles.search("hejtman Jan Novák", 5))[0] == "chronicle_1"
    # No public fallback: the public chronicle_1 is not in "newspapers".
    assert "chronicle_1" not in keys_of(ids, await newspapers.search("hejtman Jan Novák", 5))
