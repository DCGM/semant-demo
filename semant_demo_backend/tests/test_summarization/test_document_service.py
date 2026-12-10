"""The document summary (#249), streamed by the document chat route (#651:
``features/chat/service.py::prepare_document_summary``), with fake Weaviate repositories and a
fake LLM gateway: the access rules of the document chat (owner/shared/other,
document-in-collection), only the document's chunks in the collection, the first
``chunk_limit`` of them, and a failure as an error event.
"""
import logging
from types import SimpleNamespace
from uuid import uuid4

import pytest

from semant_demo.adapters.llm.usage import LlmNotConfigured
from semant_demo.config import SCRIPT_PATH
from semant_demo.core.errors import NotFoundError
from semant_demo.features.chat import service
from semant_demo.features.chat.schemas import ChatTurn, DocumentChatRequest
from semant_demo.features.documents.schemas import Document, DocumentDetail, DocumentViewChunk
from semant_demo.features.summarization.document import load_document_summarizer
from semant_demo.features.summarization.schemas import SummaryLength
from semant_demo.features.user_collections.access import AuthenticationRequired
from tests.fakes import FakeLlm, FakeOperation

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
    """``read``, ``read_scope_orders`` and ``read_chunks_at_orders`` for the document chat route
    (#843, #651), which reads by scope; ``read_chunks`` for the document view. With ``public``,
    DOCUMENT is public and its scope without a collection holds all its chunks (#1022)."""

    def __init__(self, chunks: list[DocumentViewChunk], title: str = "Kronika obce Lhota", public: bool = False):
        self._chunks = chunks
        self._title = title
        self._public = public
        self.reads: list[tuple] = []

    async def read_chunks(self, document_id, collection_id):
        self.reads.append((document_id, collection_id))
        if document_id != DOCUMENT:
            return None
        return DocumentDetail(document=Document(id=document_id, title=self._title), chunks=self._chunks)

    def _in_scope(self, document_id, collection_id):
        if collection_id is None:
            return [c for c in self._chunks if document_id == DOCUMENT and self._public]
        return [c for c in self._chunks if document_id == DOCUMENT and collection_id == COLLECTION
                and c.in_user_collection]

    async def is_public(self, document_id):
        return document_id == DOCUMENT and self._public

    async def read(self, document_id):
        return Document(id=document_id, title=self._title) if document_id == DOCUMENT else None

    async def read_scope_orders(self, document_id, collection_id=None):
        self.reads.append((document_id, collection_id))
        return [(c.id, c.order) for c in self._in_scope(document_id, collection_id)]

    async def read_chunks_at_orders(self, document_id, orders, collection_id=None):
        return sorted((c for c in self._in_scope(document_id, collection_id) if c.order in orders),
                      key=lambda c: c.order)


def summarizer(**overrides):
    s = load_document_summarizer(str(SCRIPT_PATH / "configs" / "document_summarizer.yaml"))
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def summarize(length=SummaryLength.short, **fields) -> DocumentChatRequest:
    return DocumentChatRequest(summarize=length, **fields)


async def run(llm, documents, user=OWNER, document=DOCUMENT, request=None, **overrides):
    """The prepared summary and its events."""
    prepared = await service.prepare_document_summary(documents, FakeCollections(), user, COLLECTION, document,
                                                      request or summarize(), lambda: summarizer(**overrides))
    return prepared, [event async for event in prepared.events(llm, FakeOperation())]


def prompt(llm) -> str:
    [(_, messages, _)] = llm.calls
    return messages[1]["content"]


async def test_owner_and_shared_user_get_a_summary_citing_only_this_document():
    chunks = [chunk(0), chunk(1)]
    documents = FakeDocuments(chunks)

    for user in (OWNER, SHARED):
        llm = FakeLlm("Shrnutí [doc1][doc2].")
        prepared, events = await run(llm, documents, user=user)

        assert prepared.feature == "document_summary"
        assert "".join(e.text for e in events if e.event == "delta") == "Shrnutí [doc1][doc2]."
        assert [(s.citation, s.chunk_id, s.document_id, s.order, s.from_page, s.to_page) for s in events[-2].sources] \
            == [(n, c.id, DOCUMENT, c.order, c.from_page, c.to_page) for n, c in enumerate(chunks, start=1)]
        assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("all", 2, 2)
        # The prompt labels chunks [docN] in document order, the summarizer's configured prompt.
        [(feature, messages, _)] = llm.calls
        assert feature == "document_summary"
        assert "Kronika obce Lhota" in messages[1]["content"]
        assert "[doc1] Odstavec 0" in messages[1]["content"] and "[doc2] Odstavec 1" in messages[1]["content"]


@pytest.mark.parametrize("user, error", [(None, AuthenticationRequired), (OTHER, NotFoundError)])
async def test_denied_requests_never_read_chunks_or_call_the_provider(user, error):
    documents = FakeDocuments([chunk(0)])

    with pytest.raises(error):
        await run(FakeLlm(), documents, user=user)

    assert documents.reads == []


@pytest.mark.parametrize("user, error", [(None, AuthenticationRequired), (OTHER, NotFoundError)])
async def test_a_denied_request_is_denied_before_the_summarizer_is_loaded(user, error):
    # ADR 0007: a broken summarizer configuration must not turn a denial into a server error.
    def broken():
        raise RuntimeError("document_summarizer.yaml is broken")

    with pytest.raises(error):
        await service.prepare_document_summary(FakeDocuments([chunk(0)]), FakeCollections(), user, COLLECTION,
                                               DOCUMENT, summarize(), broken)


async def test_document_outside_the_collection_is_not_summarized():
    documents = FakeDocuments([chunk(0)])

    with pytest.raises(NotFoundError):
        await run(FakeLlm(), documents, document=OUTSIDE_DOCUMENT)

    assert documents.reads == []


async def test_only_the_chunks_in_the_collection_are_summarized_and_counted():
    # ADR 0006, the same scope as document chat: a collection may hold only a part of a document.
    inside, outside, last = chunk(0), chunk(1, in_user_collection=False, text="Cizí odstavec"), chunk(2)
    llm = FakeLlm()

    prepared, events = await run(llm, FakeDocuments([inside, outside, last]))

    assert [c.id for c in prepared.chunks] == [inside.id, last.id]
    assert "Cizí odstavec" not in prompt(llm) and "[doc2] Odstavec 2" in prompt(llm)
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("all", 2, 2)


async def test_a_document_without_chunks_in_the_collection_is_not_found():
    with pytest.raises(NotFoundError):
        await run(FakeLlm(), FakeDocuments([chunk(0, in_user_collection=False)]))


async def test_long_documents_are_summarized_from_their_first_chunks_and_say_so():
    chunks = [chunk(i) for i in range(5)]
    llm = FakeLlm()

    prepared, events = await run(llm, FakeDocuments(chunks), chunk_limit=3)

    assert [c.id for c in prepared.chunks] == [c.id for c in chunks[:3]]
    assert "[doc3] Odstavec 2" in prompt(llm)
    assert "Odstavec 3" not in prompt(llm) and "Odstavec 4" not in prompt(llm)
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("part", 3, 5)


async def test_the_chunk_limit_counts_chunks_also_when_several_share_an_order():
    # A damaged import may store several chunks at one order.
    chunks = [chunk(0), chunk(0, text="Druhý na pozici 0"), chunk(1), chunk(2)]

    prepared, events = await run(FakeLlm(), FakeDocuments(chunks), chunk_limit=2)

    assert len(prepared.chunks) == 2
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("part", 2, 4)


async def test_chunks_are_summarized_in_document_order_even_when_stored_unordered():
    llm = FakeLlm()

    prepared, _ = await run(llm, FakeDocuments([chunk(2), chunk(0), chunk(1)]))

    assert [c.order for c in prepared.chunks] == [0, 1, 2]
    assert prompt(llm).index("Odstavec 0") < prompt(llm).index("Odstavec 1") < prompt(llm).index("Odstavec 2")


async def test_the_conversation_is_not_given_to_the_summary():
    llm = FakeLlm()
    history = [ChatTurn(role="user", text="Kdo psal kroniku?"),
               ChatTurn(role="assistant", text="Jan Novák [doc1].", chunk_ids=[uuid4()])]

    await run(llm, FakeDocuments([chunk(0)]), request=summarize(history=history))

    [(_, messages, _)] = llm.calls
    assert [m["role"] for m in messages] == ["system", "user"]
    assert "Novák" not in messages[1]["content"]


async def test_the_configured_model_options_are_used():
    llm = FakeLlm()
    s = summarizer()
    options = s.gen_summary_model_options
    options.temperature, options.max_completion_tokens, options.context_size = 0.2, 700, 16384

    prepared = await service.prepare_document_summary(FakeDocuments([chunk(0)]), FakeCollections(), OWNER,
                                                      COLLECTION, DOCUMENT, summarize(), lambda: s)
    _ = [event async for event in prepared.events(llm, FakeOperation())]

    [(_, _, options)] = llm.calls
    assert options == {"temperature": 0.2, "max_tokens": 700, "context_size": 16384}


async def test_a_provider_failure_is_an_error_event_without_the_provider_message(caplog):
    # A document summary has nothing to fall back on: a failure is an error, never the
    # configured fallback text ("N/A") shown as a summary (#358 review).
    secret_text = "TOP SECRET CHRONICLE TEXT sk-SECRET-MARKER"

    def failing(messages):
        raise RuntimeError(f"provider refused prompt={messages[-1]['content']}")

    with caplog.at_level(logging.INFO):
        _, events = await run(FakeLlm(failing), FakeDocuments([chunk(0, text=secret_text)]))

    assert [e.event for e in events] == ["error"]
    assert (events[0].code, events[0].message) == ("failed", service.SUMMARY_FAILED_MESSAGE)
    assert "Context chat stream failed: RuntimeError" in caplog.text
    assert secret_text not in caplog.text and "provider refused" not in caplog.text


async def test_an_unconfigured_provider_names_the_missing_setting():
    def failing(messages):
        raise LlmNotConfigured("OPENAI_API_KEY is not configured on the server")

    _, events = await run(FakeLlm(failing), FakeDocuments([chunk(0)]))

    assert events[-1].message == "OPENAI_API_KEY is not configured on the server"


def test_a_summary_takes_no_question_and_no_focus():
    with pytest.raises(ValueError):
        DocumentChatRequest(question="Kdo?", summarize=SummaryLength.short)
    with pytest.raises(ValueError):
        DocumentChatRequest()
    with pytest.raises(ValueError):
        summarize(focus={"kind": "annotation", "span_id": str(uuid4())})
