"""Retrieval limited to the public documents (#991) on the real test store: the Chat assistant's
Standard strategy searches and reads only public documents' chunks, with their neighbours, and never
a restricted document, whoever asks (the scope has no user).

Fixture: see tests/integration/test_results_scope.py (every document public until a test changes it).
"""
from uuid import UUID

import pytest

from semant_demo.core.errors import InvalidRequestError
from semant_demo.features.search import service
from semant_demo.features.search.schemas import SearchType
from semant_demo.features.search.scoped import ScopeRetriever
from tests.integration.test_results_scope import backends, keys_of, passages, update  # noqa: F401 (fixtures)

pytestmark = pytest.mark.integration


@pytest.fixture
async def retriever(backends, documents):  # noqa: F811
    return ScopeRetriever.of_public(documents, backends, await service.public_scope(backends))


async def restrict_chronicle(update):  # noqa: F811
    """The chronicle and its chunks become restricted (``documentPublic`` is the chunks' copy, #793)."""
    await update("chronicle", public=False)
    for key in ("chronicle_1", "chronicle_2", "chronicle_3"):
        await update(key, documentPublic=False)


@pytest.mark.parametrize("mode", [SearchType.text, SearchType.hybrid])
async def test_a_search_ranks_the_public_chunks(retriever, backends, ids, mode):
    found = await service.search_scope_passages(backends, retriever.scope, "Požár v roce 1850", mode=mode)

    assert keys_of(ids, found)[0] == "chronicle_3"


async def test_a_hit_is_read_with_its_neighbours(retriever, ids):
    contexts = await retriever.contexts([UUID(ids.chunk["chronicle_2"])], 1, 1, 10_000)

    assert passages(ids, contexts) == [["chronicle_1", "chronicle_2", "chronicle_3"]]
    assert contexts.omitted_chunk_ids == []


async def test_a_restricted_document_is_never_searched_or_read(retriever, update, ids):  # noqa: F811
    await restrict_chronicle(update)

    found = await retriever.search("hejtman Jan Novák Požár", 10)
    # An id as text (a citation from the client) is read like a UUID.
    contexts = await retriever.contexts([ids.chunk["chronicle_1"], UUID(ids.chunk["letters_1"])], 1, 1, 10_000)

    assert not {"chronicle_1", "chronicle_2", "chronicle_3"} & set(keys_of(ids, found))
    assert passages(ids, contexts) == [["letters_1", "letters_2"]]
    assert contexts.omitted_chunk_ids == [UUID(ids.chunk["chronicle_1"])]


async def test_an_unknown_vector_is_refused(backends):  # noqa: F811
    with pytest.raises(InvalidRequestError):
        await service.public_scope(backends, "no-such-vector")
