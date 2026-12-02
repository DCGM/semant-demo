"""Document chat (#843) on the real test store with the fake LLM provider: a long document's
passages are found by a search inside its collection scope, not read from its beginning; a short
one is sent whole; the scope index reads only the collection's chunks.

Fixture (tests/fixtures/corpus.json): chronicle has chronicle_1 and chronicle_2 (orders 0, 1) in
"chronicles" and chronicle_3 (order 2) in "newspapers". A document of ``LONG`` chunks, all in
"chronicles", is added where a test needs one; only its chunk at ``LATE`` holds ``hejtmanství``.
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
from semant_demo.features.chat import service
from semant_demo.features.chat.document_evidence import DocumentChatSettings
from semant_demo.core.errors import NotFoundError
from semant_demo.features.annotations import service as annotations_service
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.chat.schemas import ContextChatRequest, DocumentChatRequest
from semant_demo.features.documents import service as documents_service
from semant_demo.features.search.service import SearchBackends
from tests.fake_providers import create_fake_provider_app
from tests.fakes import fake_embedding

pytestmark = pytest.mark.integration

LONG, LATE = 3000, 2950
LONG_DOC = UUID("5e3a0000-0000-4000-8000-0000000d0843")
LATE_TEXT = "V tomto roce bylo zřízeno okresní hejtmanství v Lhotě."


def owner(corpus):
    return SimpleNamespace(id=UUID(corpus.users["owner"]["id"]), is_superuser=False)


@pytest.fixture
def backends(seeded_store, collection_names, collections, tmp_path, corpus) -> SearchBackends:
    path = tmp_path / "search_vectors.yaml"
    path.write_text(yaml.safe_dump({"default": "gemma", "vectors": [
        {"id": "gemma", "name": "Gemma", "target_vector": "default",
         "embedding": {"provider": "embedding_service", "base_url": "http://fake"}}]}))
    vectors = load_search_vectors(Config(environ={"SEARCH_VECTORS_CONFIG": str(path)}),
                                  httpx.ASGITransport(app=create_fake_provider_app(corpus)))
    return SearchBackends(chunks=ChunkSearchRepository(seeded_store, collection_names), collections=collections,
                          vectors=vectors)


@pytest.fixture
async def long_document(seeded_store, collection_names, ids) -> dict[int, UUID]:
    """A restricted document of ``LONG`` chunks, all in "chronicles"; chunk ids by order."""
    chronicles = ids.col["chronicles"]
    await seeded_store.collections.get(collection_names.document_collection_name).data.insert(
        uuid=LONG_DOC, properties={"title": "Dlouhá kronika", "public": False}, references={"collection": chronicles})
    chunk_ids = {order: uuid4() for order in range(LONG)}
    chunks = seeded_store.collections.get(collection_names.chunks_collection_name)
    for start in range(0, LONG, 1000):
        objects = []
        for order in range(start, min(start + 1000, LONG)):
            text = LATE_TEXT if order == LATE else f"Zápis číslo {order} o počasí a úrodě."
            objects.append(DataObject(uuid=chunk_ids[order], properties={
                "text": text, "order": order, "language": "ces", "end_paragraph": True, "documentPublic": False},
                references={"document": str(LONG_DOC), collection_names.user_collection_link_name: chronicles},
                vector={"default": fake_embedding(text)}))
        result = await chunks.data.insert_many(objects)
        assert not result.has_errors, result.errors
    return chunk_ids


async def test_a_long_document_s_late_evidence_is_found_without_reading_its_beginning(
        documents, collections, backends, fake_llm, corpus, ids, long_document):
    chat = await service.prepare_document_chat(documents, collections, backends, fake_llm, owner(corpus),
                                               ids.col["chronicles"], LONG_DOC,
                                               ContextChatRequest(question="hejtmanství"))

    # The fake provider's planning reply is not a plan, so the question itself is searched.
    prepared = await chat.prepare(fake_llm)

    assert chat.whole is None and chat.index.total == LONG
    orders = [c.order for c in prepared.chunks]
    # The hits (10 by default, hybrid ranks every chunk) with one neighbour each, not a prefix.
    assert LATE in orders and len(orders) <= 30 and orders != list(range(len(orders)))
    assert (prepared.method, prepared.total_chunks) == ("search", LONG)
    assert LATE_TEXT in prepared.messages[-1]["content"]


async def test_the_answer_cites_the_found_passages_and_says_how_they_were_chosen(
        documents, collections, backends, fake_llm, corpus, ids, long_document):
    chat = await service.prepare_document_chat(documents, collections, backends, fake_llm, owner(corpus),
                                               ids.col["chronicles"], LONG_DOC,
                                               ContextChatRequest(question="hejtmanství"),
                                               DocumentChatSettings(hit_neighbours=0))

    events = [event async for event in chat.events(fake_llm, fake_llm.operation(service.FEATURE))]

    sources, end = events[-2], events[-1]
    # The fake answer cites the last passage it was given: one of the hits, in the long document.
    assert len(sources.sources) == 1 and sources.sources[0].document_id == LONG_DOC
    assert (end.coverage, end.retrieval, end.total_chunks) == ("retrieved", "search", LONG)
    # One planning call and the answer.
    assert [c["attributes"]["feature"] for c in fake_llm.recorder.metrics.calls] == ["context_chat", "context_chat"]


async def test_a_short_document_is_sent_whole_with_only_the_collections_chunks(
        documents, collections, backends, fake_llm, corpus, ids):
    chat = await service.prepare_document_chat(documents, collections, backends, fake_llm, owner(corpus),
                                               ids.col["chronicles"], ids.doc["chronicle"],
                                               ContextChatRequest(question="Kdo psal kroniku?"))

    prepared = await chat.prepare(fake_llm)

    assert [str(c.id) for c in prepared.chunks] == [ids.chunk["chronicle_1"], ids.chunk["chronicle_2"]]
    assert prepared.end_event().coverage == "all"
    assert fake_llm.recorder.metrics.calls == []  # no planning call


async def test_the_scope_index_holds_only_the_collections_chunk_orders(documents, collections, corpus, ids):
    for collection, expected in (("chronicles", [0, 1]), ("newspapers", [2])):
        scope = await documents_service.document_scope(documents, collections, owner(corpus), ids.doc["chronicle"],
                                                       ids.col[collection])

        assert (await documents_service.read_scope_index(documents, scope)).orders == expected


async def test_an_open_annotation_is_read_with_its_tag_from_the_collection(
        documents, collections, tags, spans, backends, fake_llm, corpus, ids):
    store = AnnotationStore(collections=collections, tags=tags, spans=spans, documents=documents)

    async def read_span(span_id):
        return await annotations_service.read_span_with_tag(store, owner(corpus), ids.col["chronicles"], span_id)

    def ask(span_id):
        return service.prepare_document_chat(
            documents, collections, backends, fake_llm, owner(corpus), ids.col["chronicles"], ids.doc["chronicle"],
            DocumentChatRequest(question="Kdo to je?", focus={"kind": "annotation", "span_id": span_id}),
            read_span=read_span)

    chat = await ask(ids.span["novak_manual"])
    prepared = await chat.prepare(fake_llm)

    question = prepared.messages[-1]["content"]
    assert "<<<SELECTED>>>Jan Novák<<<END_SELECTED>>>" in question
    assert 'an annotation with the tag "' + corpus.tags["person"]["name"] + '"' in question
    assert prepared.end_event().focus == "annotation"
    # A span of another collection is not this collection's: refused, never read.
    other = next(s["id"] for s in corpus.spans.values() if corpus.tags[s["tag"]]["collection"] != "chronicles")
    with pytest.raises(NotFoundError, match="annotation no longer exists"):
        await ask(other)
