"""A Chat assistant configuration chosen for a side-panel chat (#986): its pipeline reads only the chat's
checked scope (``ScopedChunkRetriever``), never searches the web, and sends only the cited passages."""
from uuid import UUID, uuid4

import pytest

from semant_demo.core.errors import InvalidRequestError, ServiceUnavailableError
from semant_demo.features.chat.schemas import ChatTurn
from semant_demo.features.documents.service import DocumentScope
from semant_demo.features.rag import service as rag_service
from semant_demo.features.rag.pipelines.incremental_rag import IncrementalAdaptiveRagGenerator
from semant_demo.features.rag.registry import RagRegistry
from semant_demo.features.rag.strategy import RagStrategy
from semant_demo.features.search import service as search_service
from semant_demo.features.search.schemas import ChunkQuery, FieldCondition, Op, SearchType
from semant_demo.features.search.scoped import ORDERED, Narrowing, ScopedChunkRetriever
from tests.test_rag_strategy import Answering, Operation, chunk
from tests.test_search_service import FakeChunks, FakeEmbeddings, backends

COLLECTION = UUID(int=7)
RESTRICTIONS = ChunkQuery(text="", mode=SearchType.text, limit=1, collection_id=COLLECTION,
                          readable_collection_id=COLLECTION)


def retriever(chunks: FakeChunks, embeddings: FakeEmbeddings | None = None) -> ScopedChunkRetriever:
    found = backends(chunks, embeddings)
    return ScopedChunkRetriever(found, RESTRICTIONS, found.vectors.resolve(None), "unavailable", "Test")


async def test_a_search_ranks_and_reads_only_within_the_scope_with_display_text():
    inside, outside = chunk("Roz-\ndělené"), chunk("Jinde")
    chunks = FakeChunks([inside, outside])
    chunks.out_of_scope = {outside.id}

    found = await retriever(chunks).search("kronika", limit=5)

    assert [hit.id for hit in found] == [inside.id]
    assert found[0].text == "Rozdělené"
    [ranking] = chunks.queries
    assert (ranking.collection_id, ranking.readable_collection_id, ranking.text) == (COLLECTION, COLLECTION, "kronika")
    [(_, read_scope)] = chunks.read
    assert read_scope.collection_id == COLLECTION


async def test_narrowing_only_adds_conditions_to_the_scope():
    chunks = FakeChunks([chunk("A")])

    await retriever(chunks).search("kronika", limit=5, narrowing=Narrowing(min_year=1900, max_year=1920,
                                                                            language="ces"))

    [ranking] = chunks.queries
    [(_, read_scope)] = chunks.read
    expected = (ORDERED, FieldCondition("yearIssued", Op.greater_or_equal, 1900),
                FieldCondition("yearIssued", Op.less_or_equal, 1920), FieldCondition("language", Op.equal, "ces"))
    assert ranking.conditions == read_scope.conditions == expected
    assert (ranking.collection_id, read_scope.collection_id) == (COLLECTION, COLLECTION)


async def test_a_hyde_query_is_embedded_as_a_document():
    embeddings = FakeEmbeddings()

    await retriever(FakeChunks([chunk("A")]), embeddings).search("Hypotetický úryvek", limit=3, hyde=True)

    assert embeddings.calls == [("document", "Hypotetický úryvek")]


async def test_a_long_or_blank_query_is_cut_or_finds_nothing_rather_than_failing():
    chunks = FakeChunks([chunk("A")])
    scoped = retriever(chunks)

    blank = await scoped.search("   ", limit=5)
    await scoped.search("x" * 4000, limit=500)

    assert blank == []
    [ranking] = chunks.queries
    assert (len(ranking.text), ranking.limit) == (search_service.MAX_TEXT_QUERY_LENGTH,
                                                  search_service.MAX_DOCUMENT_SEARCH_RESULTS)


@pytest.mark.parametrize("build", ["results", "collection", "document"])
def test_every_scope_reads_only_chunks_with_an_order(build):
    """A cited passage can always be shown in the reader: chunks without an order are left out in the
    query itself, so a search still returns ``limit`` of the others."""
    found = backends(FakeChunks())
    vector = found.vectors.resolve(None)
    scoped = {
        "results": lambda: ScopedChunkRetriever.of_results(found, search_service.ResultsScope(
            chunk_ids=frozenset({uuid4()}), restrictions=RESTRICTIONS, vector=vector)),
        "collection": lambda: ScopedChunkRetriever.of_collection(found, search_service.CollectionScope(
            restrictions=RESTRICTIONS, vector=vector)),
        "document": lambda: ScopedChunkRetriever.of_document(found, DocumentScope(UUID(int=3), COLLECTION)),
    }[build]()

    assert scoped.restrictions.conditions.count(ORDERED) == 1


async def test_an_embedding_failure_is_the_scope_s_unavailable_message():
    class Failing(FakeEmbeddings):
        async def embed_query(self, text):
            raise ValueError("bad shape")

    with pytest.raises(ServiceUnavailableError, match="unavailable"):
        await retriever(FakeChunks([chunk("A")]), Failing()).search("kronika", limit=3)


async def test_chunks_are_read_by_id_only_within_the_scope():
    inside, outside = chunk("A"), chunk("B")
    chunks = FakeChunks([inside, outside])
    chunks.out_of_scope = {outside.id}

    found = await retriever(chunks).chunks([str(outside.id), "not-an-id", str(inside.id), str(inside.id)])

    assert [hit.id for hit in found] == [inside.id]
    [(ids, read_scope)] = chunks.read
    assert ids == [outside.id, inside.id]
    assert read_scope.collection_id == COLLECTION and ORDERED in read_scope.conditions
    with pytest.raises(InvalidRequestError):
        await retriever(chunks).chunks([str(uuid4()) for _ in range(search_service.MAX_PUBLIC_CHUNK_IDS + 1)])


def test_a_document_scope_keeps_the_document_and_its_collection():
    scope = DocumentScope(document_id=UUID(int=3), collection_id=COLLECTION)

    restrictions = ScopedChunkRetriever.of_document(backends(FakeChunks()), scope).restrictions

    assert (restrictions.document_id, restrictions.collection_id, restrictions.readable_collection_id) \
        == (scope.document_id, COLLECTION, COLLECTION)


async def chat_events(strategy: RagStrategy) -> list[dict]:
    return [event.model_dump(mode="json") async for event in strategy.events(None, Operation())]


def registry(pipeline) -> RagRegistry:
    return RagRegistry(instances={"basic": pipeline})


async def test_a_chosen_configuration_sends_only_the_cited_passages_and_no_web_search():
    first, second = chunk("A"), chunk("B")
    pipeline = Answering("Druhý [doc 2].", [first, second])
    requests = []
    original = pipeline.rag_request

    async def recording(request, retrieve):
        requests.append(request)
        return await original(request, retrieve)

    pipeline.rag_request = recording
    scoped = retriever(FakeChunks([first, second]))

    events = await chat_events(rag_service.scoped_chat(registry(pipeline), "basic", scoped, "Kdo?", []))

    assert pipeline.retrievers == [scoped]
    assert requests[0].web_search_allowed is False
    [sources] = [event for event in events if event["event"] == "sources"]
    assert [(s["citation"], s["chunk_id"], s["passage"]) for s in sources["sources"]] == [(2, str(second.id), None)]
    assert events[-1]["strategy"] == "basic"


async def test_the_previous_answer_s_sources_are_read_again_only_within_the_scope():
    inside, outside = chunk("A"), chunk("B")
    chunks = FakeChunks([inside, outside])
    chunks.out_of_scope = {outside.id}
    pipeline = Answering("Ano.")
    pipeline.supports_history = pipeline.uses_previous_sources = True
    seen = []
    original = pipeline.rag_request

    async def recording(request, retrieve):
        seen.append(request)
        return await original(request, retrieve)

    pipeline.rag_request = recording
    history = [ChatTurn(role="user", text="Kdo?"),
               ChatTurn(role="assistant", text="On [doc1] a [doc2].", chunk_ids=[outside.id, inside.id])]

    await chat_events(rag_service.scoped_chat(registry(pipeline), "basic", retriever(chunks), "A dál?", history))

    assert [doc.id for doc in seen[0].previous_documents] == [inside.id]
    assert seen[0].history[-1].content == "On  a [doc1]."


def test_an_unknown_configuration_is_refused():
    with pytest.raises(InvalidRequestError, match="Unknown RAG configuration"):
        rag_service.scoped_chat(registry(Answering()), "missing", retriever(FakeChunks()), "Kdo?", [])


@pytest.mark.parametrize("allowed, routes", [(True, ("web_search", "web_search")), (False, ("generate", "finish"))])
def test_the_adaptive_pipeline_searches_the_web_only_when_the_request_allows_it(allowed, routes):
    pipeline = IncrementalAdaptiveRagGenerator.__new__(IncrementalAdaptiveRagGenerator)
    pipeline.web_search_enabled, pipeline.max_retries = True, 0
    state = {"documents": [], "retrieval_iteration_counter": 0, "web_search_performed": False,
             "feedback": "not supported", "web_search_allowed": allowed}

    assert (pipeline.after_context_grade(state), pipeline.decide_after_generation(state)) == routes


async def test_an_unavailable_search_fails_the_adaptive_answer_with_its_message():
    """The scope's "search not available" reaches the chat (#986), not an empty retrieval round."""
    class Unavailable:
        async def search(self, *args, **kwargs):
            raise ServiceUnavailableError("The search in the collection is not available right now.")

    pipeline = IncrementalAdaptiveRagGenerator.__new__(IncrementalAdaptiveRagGenerator)
    pipeline.chunk_limit, pipeline.alpha, pipeline.search_type = 5, 0.5, "hybrid"

    with pytest.raises(ServiceUnavailableError, match="not available"):
        await pipeline.node_retrieve({"question": "Kdo?", "retrieval_iteration_counter": 0},
                                     {"configurable": {"retrieve": Unavailable()}})


@pytest.mark.parametrize("class_name, listed", [("RagGenerator", False), ("IncrementalAdaptiveRagGenerator", True)])
def test_only_a_pipeline_that_can_search_the_web_is_listed_as_searching_it(tmp_path, class_name, listed):
    import yaml
    from semant_demo.adapters.llm.gateway import LlmGateway, ProviderSettings
    from semant_demo.adapters.llm.models import ModelCatalog
    from semant_demo.config import Config
    from tests.app_support import write_offline_llm_catalog
    from semant_demo.features.rag.registry import rag_load_single_config

    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"id": "x", "name": "X", "description": "d", "class_name": class_name,
                                    "params": {"tier": "small", "web_search_enabled": True}}))

    llm = LlmGateway(ModelCatalog.load(write_offline_llm_catalog(tmp_path / "llm_models.yaml")), ProviderSettings())
    _, config, _ = rag_load_single_config(Config(environ={}), str(path), llm)

    assert config.web_search is listed
