"""Document summary service (features/summarization/service.py::summarize_document, #249)
with fake Weaviate repositories and a fake LLM gateway.

Authorization and data access are delegated entirely to
``features.documents.service.read_chunks_in_collection``: the fakes here mirror
``tests/test_document_service.py``'s ``FakeCollections``/``FakeDocuments`` so the same
access rules (owner/shared/other, document-in-collection) are exercised for the summary.
"""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from semant_demo.adapters.llm.usage import LlmNotConfigured
from semant_demo.config import SCRIPT_PATH
from semant_demo.core.errors import NotFoundError
from semant_demo.features.documents.schemas import Document, DocumentDetail, DocumentViewChunk
from semant_demo.features.summarization import service
from semant_demo.features.summarization.document import load_document_summarizer
from semant_demo.features.user_collections.access import AuthenticationRequired
from tests.fakes import FakeLlm

OWNER, SHARED, OTHER = (SimpleNamespace(id=uuid4(), is_superuser=False) for _ in range(3))
COLLECTION, DOCUMENT, OUTSIDE_DOCUMENT = uuid4(), uuid4(), uuid4()


def chunk(order: int, **overrides) -> DocumentViewChunk:
    fields = dict(id=uuid4(), text=f"Odstavec {order}", start_page_id=uuid4(), from_page=order + 1,
                 to_page=order + 1, document=DOCUMENT, order=order, in_user_collection=True)
    fields.update(overrides)
    return DocumentViewChunk(**fields)


class FakeCollections:
    async def read_access_record(self, cid):
        return (OWNER.id, {SHARED.id}) if cid == COLLECTION else None

    async def document_in_collection(self, document_id, cid):
        return (document_id, cid) == (DOCUMENT, COLLECTION)


class FakeDocuments:
    """``read_chunks`` for the summary (``read_chunks_in_collection``); ``read``, ``read_scope_orders``
    and ``read_chunks_at_orders`` for the document chat route (#843), which reads by scope."""

    def __init__(self, chunks: list[DocumentViewChunk], title: str = "Kronika obce Lhota"):
        self._chunks = chunks
        self._title = title
        self.reads: list[tuple] = []

    async def read_chunks(self, document_id, collection_id):
        self.reads.append((document_id, collection_id))
        if document_id != DOCUMENT:
            return None
        return DocumentDetail(document=Document(id=document_id, title=self._title), chunks=self._chunks)

    def _in_scope(self, document_id, collection_id):
        return [c for c in self._chunks if document_id == DOCUMENT and collection_id == COLLECTION
                and c.in_user_collection]

    async def read(self, document_id):
        return Document(id=document_id, title=self._title) if document_id == DOCUMENT else None

    async def read_scope_orders(self, document_id, collection_id=None):
        self.reads.append((document_id, collection_id))
        return [(c.id, c.order) for c in self._in_scope(document_id, collection_id)]

    async def read_chunks_at_orders(self, document_id, orders, collection_id=None):
        return sorted((c for c in self._in_scope(document_id, collection_id) if c.order in orders),
                      key=lambda c: c.order)


def summarizer(llm, **overrides):
    s = load_document_summarizer(str(SCRIPT_PATH / "configs" / "document_summarizer.yaml"), llm)
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


async def test_owner_and_shared_user_get_a_summary_citing_only_this_document():
    chunks = [chunk(0), chunk(1)]
    documents = FakeDocuments(chunks)
    llm = FakeLlm(" Shrnutí [doc1][doc2]. ")

    for user in (OWNER, SHARED):
        response = await service.summarize_document(documents, FakeCollections(), summarizer(llm), user, DOCUMENT,
                                                     COLLECTION)

        assert response.document_id == DOCUMENT
        assert response.summary == "Shrnutí [doc1][doc2]."
        assert [c.chunk_id for c in response.citations] == [c.id for c in chunks]
        assert [(c.order, c.from_page, c.to_page) for c in response.citations] == \
               [(c.order, c.from_page, c.to_page) for c in chunks]
        assert (response.total_chunks, response.summarized_chunks, response.truncated) == (2, 2, False)
    # The prompt labelled chunks [docN] in document order, same convention the search summarizer uses.
    [(feature, messages, _), *_] = llm.calls
    assert feature == "document_summary"
    assert "[doc1] Odstavec 0" in messages[1]["content"] and "[doc2] Odstavec 1" in messages[1]["content"]


@pytest.mark.parametrize("user, error", [(None, AuthenticationRequired), (OTHER, NotFoundError)])
async def test_denied_requests_never_read_chunks_or_call_the_provider(user, error):
    documents = FakeDocuments([chunk(0)])
    llm = FakeLlm()

    with pytest.raises(error):
        await service.summarize_document(documents, FakeCollections(), summarizer(llm), user, DOCUMENT, COLLECTION)

    assert documents.reads == []
    assert llm.calls == []


async def test_document_outside_the_collection_is_not_summarized():
    documents = FakeDocuments([chunk(0)])
    llm = FakeLlm()

    with pytest.raises(NotFoundError):
        await service.summarize_document(documents, FakeCollections(), summarizer(llm), OWNER, OUTSIDE_DOCUMENT,
                                         COLLECTION)

    assert documents.reads == []
    assert llm.calls == []


async def test_only_the_chunks_in_the_collection_are_summarized_and_counted():
    # ADR 0006, the same scope as document chat: a collection may hold only a part of a document.
    inside, outside, last = chunk(0), chunk(1, in_user_collection=False, text="Cizí odstavec"), chunk(2)
    llm = FakeLlm(lambda messages: messages[1]["content"])

    response = await service.summarize_document(FakeDocuments([inside, outside, last]), FakeCollections(),
                                                 summarizer(llm), OWNER, DOCUMENT, COLLECTION)

    assert [c.chunk_id for c in response.citations] == [inside.id, last.id]
    assert "Cizí odstavec" not in response.summary and "[doc2] Odstavec 2" in response.summary
    assert (response.total_chunks, response.summarized_chunks, response.truncated) == (2, 2, False)


async def test_a_document_without_chunks_in_the_collection_is_not_found():
    llm = FakeLlm()

    with pytest.raises(NotFoundError):
        await service.summarize_document(FakeDocuments([chunk(0, in_user_collection=False)]), FakeCollections(),
                                         summarizer(llm), OWNER, DOCUMENT, COLLECTION)
    assert llm.calls == []


async def test_long_documents_are_truncated_to_the_configured_chunk_limit():
    chunks = [chunk(i) for i in range(5)]
    documents = FakeDocuments(chunks)
    llm = FakeLlm(lambda messages: messages[1]["content"])  # echo the prompt back to inspect it

    response = await service.summarize_document(documents, FakeCollections(), summarizer(llm, chunk_limit=3), OWNER,
                                                 DOCUMENT, COLLECTION)

    assert [c.chunk_id for c in response.citations] == [c.id for c in chunks[:3]]
    assert "[doc3] Odstavec 2" in response.summary
    assert "Odstavec 3" not in response.summary and "Odstavec 4" not in response.summary
    assert (response.total_chunks, response.summarized_chunks, response.truncated) == (5, 3, True)


async def test_chunks_are_summarized_in_document_order_even_when_returned_unordered():
    shuffled = [chunk(2), chunk(0), chunk(1)]
    documents = FakeDocuments(shuffled)
    llm = FakeLlm(lambda messages: messages[1]["content"])

    response = await service.summarize_document(documents, FakeCollections(), summarizer(llm), OWNER, DOCUMENT,
                                                 COLLECTION)

    assert [c.order for c in response.citations] == [0, 1, 2]
    assert response.summary.index("Odstavec 0") < response.summary.index("Odstavec 1") < \
        response.summary.index("Odstavec 2")


async def test_provider_failure_is_reported_as_failed_not_as_a_fallback_summary(caplog):
    # #358 review: a document summary has nothing else to fall back on, unlike the
    # search-results summarizer, so a failed generation must not look like a successful
    # response whose summary happens to be the configured fallback text ("N/A").
    secret_text = "TOP SECRET CHRONICLE TEXT sk-SECRET-MARKER"
    documents = FakeDocuments([chunk(0, text=secret_text)])

    def failing(messages):
        raise RuntimeError(f"provider refused prompt={messages[-1]['content']}")

    with pytest.raises(service.DocumentSummaryFailed) as failure:
        await service.summarize_document(documents, FakeCollections(), summarizer(FakeLlm(failing)), OWNER,
                                         DOCUMENT, COLLECTION)

    assert str(failure.value) == service.DOCUMENT_SUMMARY_FAILED_MESSAGE
    assert "Document summary generation failed: RuntimeError" in caplog.text
    assert secret_text not in caplog.text and "provider refused" not in caplog.text


async def test_unconfigured_provider_names_the_missing_setting():
    def failing(messages):
        raise LlmNotConfigured("OPENAI_API_KEY is not configured on the server")

    documents = FakeDocuments([chunk(0)])

    with pytest.raises(service.DocumentSummaryFailed, match="^OPENAI_API_KEY is not configured on the server$"):
        await service.summarize_document(documents, FakeCollections(), summarizer(FakeLlm(failing)), OWNER,
                                         DOCUMENT, COLLECTION)
