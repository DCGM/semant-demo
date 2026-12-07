"""The Chat assistant's pipelines as chat strategies (#932): common answer, citations and events."""
from uuid import uuid4

import pytest
from fastapi import HTTPException

from semant_demo.adapters.llm.usage import LlmInputTooLarge, LlmOperationLimitExceeded, LlmRequestRefused
from semant_demo.core.errors import ServiceUnavailableError
from semant_demo.features.chat.service import FAILED_MESSAGE
from semant_demo.features.documents.schemas import Document
from semant_demo.features.rag.citations import normalize_citations
from semant_demo.features.rag.pipelines.incremental_rag import web_source
from semant_demo.features.rag.registry import BaseRag
from semant_demo.features.rag.schemas import RagRequest, RagResponse, RagSearch
from semant_demo.features.rag.strategy import RagStrategy, finished
from semant_demo.features.search.schemas import SearchResultChunk


def chunk(text: str) -> SearchResultChunk:
    doc = uuid4()
    return SearchResultChunk(id=uuid4(), title="Kronika", text=text, start_page_id=uuid4(), from_page=2, to_page=3,
                             order=4, language="ces", document=doc, document_object=Document(id=doc, library="mzk"))


class Operation:
    """An admitted operation: records that the answer ran inside it."""

    def __init__(self):
        self.entered = self.exited = False

    async def __aenter__(self):
        self.entered = True

    async def __aexit__(self, *exc):
        self.exited = True


class Answering(BaseRag):
    """Answers with ``answer`` and ``sources``, or raises ``error``; records the retriever it got."""

    def __init__(self, answer: str = "", sources=(), error: Exception | None = None):
        super().__init__(None, {})
        self.answer, self.sources, self.error = answer, list(sources), error
        self.retrievers = []

    async def rag_request(self, request, retrieve) -> RagResponse:
        self.retrievers.append(retrieve)
        if self.error is not None:
            raise self.error
        return RagResponse(rag_answer=self.answer, time_spent=0.0, response_id="r", sources=self.sources)


async def events(pipeline: BaseRag, operation=None) -> list[dict]:
    async def prepare() -> RagRequest:
        return RagRequest(question="Q", rag_search=RagSearch())

    strategy = RagStrategy("basic", pipeline, prepare, retriever="scoped")
    return [event.model_dump(mode="json") async for event in strategy.events(None, operation or Operation())]


@pytest.mark.parametrize("answer, normalized", [
    ("A [doc 1, doc 2] b", "A [doc1], [doc2] b"),
    ("x [dokument 3].", "x [doc3]."),
    ("[Doc 02][doc1]", "[doc2][doc1]"),
    ("[see doc 2]", "see [doc2]"),
    ("[docs] [note] [1]", "[docs] [note] [1]"),
])
def test_citations_are_normalized_to_the_contextual_chat_form(answer, normalized):
    assert normalize_citations(answer) == normalized


def test_a_finished_answer_names_its_configuration():
    response = finished(RagResponse(rag_answer="Ano [doc 1].", time_spent=0, response_id="r", sources=[]), "basic")

    assert (response.rag_answer, response.strategy_id) == ("Ano [doc1].", "basic")


async def test_the_strategy_emits_the_answer_all_its_passages_and_its_identity():
    first, second, uncited = chunk("A"), chunk("B"), chunk("C")
    web = web_source({"body": "Web", "title": "Stránka", "href": "https://example.org/a"})
    operation = Operation()
    pipeline = Answering("Ano [doc 2, doc 4]; [doc1]. [doc 9]", [first, second, uncited, web])

    sent = await events(pipeline, operation)

    assert [e["event"] for e in sent] == ["delta", "sources", "end"]
    assert sent[0]["text"] == "Ano [doc2], [doc4]; [doc1]. [doc9]"
    # Every passage the answer was written from, cited or not, numbered as the model saw them.
    assert [(s["citation"], s["chunk_id"], s["origin"], s["url"]) for s in sent[1]["sources"]] == [
        (1, str(first.id), "corpus", None), (2, str(second.id), "corpus", None),
        (3, str(uncited.id), "corpus", None), (4, str(web.id), "web", "https://example.org/a")]
    assert sent[1]["sources"][1] | {"chunk_id": None, "document_id": None, "passage": None} == {
        "citation": 2, "chunk_id": None, "document_id": None, "order": 4, "from_page": 2, "to_page": 3,
        "origin": "corpus", "url": None, "title": None, "passage": None}
    # The passage as the server read it, for the page's source list.
    assert [s["passage"]["text"] for s in sent[1]["sources"]] == ["A", "B", "C", "Web"]
    assert sent[1]["sources"][3]["title"] == "Stránka"
    assert sent[2] == {"event": "end", "coverage": "retrieved", "used_chunks": 4, "total_chunks": 4,
                       "retrieval": None, "focus": None, "facts": [], "strategy": "basic"}
    assert operation.entered and operation.exited and pipeline.retrievers == ["scoped"]


async def test_an_empty_answer_sends_no_text():
    assert [e["event"] for e in await events(Answering(""))] == ["sources", "end"]


@pytest.mark.parametrize("error, code, message", [
    (LlmInputTooLarge("Too long."), "too_large", "Too long."),
    (LlmOperationLimitExceeded("Too many calls."), "refused", "Too many calls."),
    (LlmRequestRefused("No provider."), "failed", "No provider."),
    (ServiceUnavailableError("Search is down."), "failed", "Search is down."),
    (HTTPException(status_code=401, detail="Invalid API key."), "failed", "Invalid API key."),
    (HTTPException(status_code=503, detail="RAG error: secret detail"), "failed", FAILED_MESSAGE),
    (HTTPException(status_code=400, detail={"msg": "structured"}), "failed", FAILED_MESSAGE),
    (RuntimeError("provider quoted the question"), "failed", FAILED_MESSAGE),
])
async def test_a_failed_answer_is_one_error_event_with_a_safe_message(error, code, message):
    operation = Operation()

    sent = await events(Answering(error=error), operation)

    assert sent == [{"event": "error", "code": code, "message": message}]
    assert operation.exited


def test_each_pipeline_names_what_it_supports():
    from semant_demo.features.rag import pipelines  # noqa: F401  (registers the classes)
    from semant_demo.features.rag.registry import RAG_IMPLEMENTATIONS

    assert {name: (cls.supports_history, cls.supports_explain) for name, cls in RAG_IMPLEMENTATIONS.items()} == {
        "RagGenerator": (True, False), "IncrementalAdaptiveRagGenerator": (True, True),
        "xmartiAgentRag": (False, False), "TestRag": (False, False)}
