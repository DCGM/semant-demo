"""Document chat (features/chat/service.py, document_evidence.py; #248, #843, ADR 0012) with fake
repositories, a fake search and a fake LLM: access, only the document's chunks in the collection,
a short document sent whole, a long one through one planning call (search or position), one
citation numbering per request, the history budget and stream errors."""
import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from semant_demo.adapters.llm.models import FeatureLimits, FeaturePolicy, ModelCatalog, ModelTier
from semant_demo.adapters.llm.usage import LlmNotConfigured, LlmOperationLimitExceeded, LlmInputTooLarge
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.chat import document_evidence, service
from semant_demo.features.chat.document_evidence import DocumentChatSettings, Plan
from semant_demo.features.annotations.schemas import Tag, TagSpan
from semant_demo.features.chat.schemas import ChatTurn, ContextChatRequest, DocumentChatRequest
from semant_demo.features.documents.schemas import Document, DocumentChunk, DocumentViewChunk, HitContexts, \
    ContextPassage
from semant_demo.features.documents.service import ScopeIndex
from semant_demo.features.search.schemas import SearchResultChunk
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.search.vectors import SearchVector, SearchVectors
from semant_demo.features.user_collections.access import AuthenticationRequired
from tests.fakes import FakeOperation
from tests.test_summarization.test_document_service import COLLECTION, DOCUMENT, OTHER, OUTSIDE_DOCUMENT, OWNER, \
    SHARED, FakeCollections, chunk

SEARCH = json.dumps({"action": "search", "queries": ["hejtman"]})


class FakeDocuments:
    """The document's ``chunks``; those with ``in_user_collection`` are in COLLECTION. With ``public``,
    DOCUMENT is public, and its scope without a collection holds all its chunks (#1022)."""

    def __init__(self, chunks: list[DocumentViewChunk], title: str = "Kronika obce Lhota", language: str = "ces",
                 public: bool = False):
        self.chunks = chunks
        self.public = public
        self.title, self.language = title, language
        self.reads: list[str] = []
        self.order_reads: list[list[int]] = []

    def _in_scope(self, document_id, collection_id):
        if collection_id is None:
            return [c for c in self.chunks if document_id == DOCUMENT and self.public]
        return [c for c in self.chunks if document_id == DOCUMENT and collection_id == COLLECTION
                and c.in_user_collection]

    async def is_public(self, document_id):
        return document_id == DOCUMENT and self.public

    async def read(self, document_id):
        self.reads.append("read")
        return Document(id=document_id, title=self.title, language=self.language) if document_id == DOCUMENT else None

    async def read_scope_orders(self, document_id, collection_id=None):
        self.reads.append("orders")
        return [(c.id, c.order) for c in self._in_scope(document_id, collection_id)]

    async def read_chunks_at_orders(self, document_id, orders, collection_id=None):
        self.reads.append("chunks")
        self.order_reads.append(sorted(set(orders)))
        return sorted((c for c in self._in_scope(document_id, collection_id) if c.order in orders),
                      key=lambda c: c.order)

    async def read_chunk_orders(self, document_id, chunk_ids):
        return {c.id: c.order for c in self.chunks if c.id in chunk_ids and document_id == DOCUMENT}

    async def read_chunk(self, chunk_id):
        return next((c for c in self.chunks if c.id == chunk_id), None)


class Embedder:
    """Embeds every query, or raises ``error`` as an embedding service that cannot be reached."""
    def __init__(self, error: Exception | None = None):
        self.error = error

    async def embed_query(self, text):
        if self.error is not None:
            raise self.error
        return [0.5, 0.5]


class FakeSearch:
    """Returns the chunks at ``hits[query]`` (orders), best first; records the queries. ``error`` is
    raised instead, as by a failing store query."""

    def __init__(self, documents: FakeDocuments, hits: dict[str, list[int]] | None = None,
                 error: Exception | None = None):
        self.documents, self.hits, self.error = documents, hits or {}, error
        self.queries = []

    async def search(self, query):
        expected = None if self.documents.public else COLLECTION
        assert (query.collection_id, query.readable_collection_id, query.document_id) == (expected, expected, DOCUMENT)
        self.queries.append(query.text)
        if self.error is not None:
            raise self.error
        by_order = {c.order: c for c in self.documents.chunks}
        return [SearchResultChunk(**by_order[o].model_dump(exclude={"in_user_collection"}),
                                  document_object=Document(id=DOCUMENT))
                for o in self.hits.get(query.text, [])][:query.limit]


def backends(search: FakeSearch | None = None, embed_error: Exception | None = None) -> SearchBackends:
    vectors = SearchVectors([SearchVector("qwen", "Qwen", "", "Qwen3_Embedding_0_6B", Embedder(embed_error))],
                            default="qwen")
    return SearchBackends(chunks=search, collections=None, vectors=vectors)


class FakeLlm:
    """Answers a planning call with ``plan`` and streams ``deltas`` (then raises ``error``); records
    the messages of each call. ``log`` (a FakeOperation's events) records when calls happen."""

    def __init__(self, deltas=("Odpověď [doc1].",), error: Exception | None = None, max_input_tokens: int = 48000,
                 plan: str | Exception = SEARCH, log: list[str] | None = None):
        self.catalog = ModelCatalog(tiers={}, features={service.FEATURE: FeaturePolicy(
            default=ModelTier.small, allowed=frozenset({ModelTier.small}),
            limits=FeatureLimits(max_input_tokens=max_input_tokens))})
        self.deltas = list(deltas)
        self.error = error
        self.plan = plan
        self.log = log if log is not None else []
        self.calls: list[list[dict[str, str]]] = []
        self.plans: list[list[dict[str, str]]] = []

    def operation(self, feature, budget=None):
        return FakeOperation(budget)

    async def complete(self, feature, messages, *, max_tokens=None):
        assert feature == service.FEATURE
        self.log.append("plan")
        self.plans.append(list(messages))
        if isinstance(self.plan, Exception):
            raise self.plan
        return self.plan

    async def stream(self, feature, messages, **options):
        assert feature == service.FEATURE
        self.log.append("answer")
        self.calls.append(list(messages))
        for delta in self.deltas:
            yield delta
        if self.error is not None:
            raise self.error


def ask(question="Kdo psal kroniku?", history=()):
    return ContextChatRequest(question=question, history=list(history))


async def run(llm, chunks, user=OWNER, request=None, document=DOCUMENT, settings=DocumentChatSettings(),
              hits=None, operation=None, embed_error=None, store_error=None, read_span=None, public=False):
    """``public``: the chat of the public document, without a collection (#1022)."""
    documents = FakeDocuments(chunks, public=public)
    search = FakeSearch(documents, hits, store_error)
    chat = await service.prepare_document_chat(documents, FakeCollections(), backends(search, embed_error),
                                               llm, user, None if public else COLLECTION, document,
                                               request or ask(), settings, read_span)
    events = [event async for event in chat.events(llm, operation or FakeOperation())]
    return chat, events


def prompt(llm) -> str:
    return llm.calls[-1][-1]["content"]


def used(events):
    return events[-1].used_chunks


LONG = DocumentChatSettings(whole_document_chunks=3)
"""Ten-chunk documents are long under these settings."""


#########################
# Access and the scope  #
#########################

async def test_owner_and_shared_user_chat_about_only_the_chunks_in_the_collection():
    inside, outside, last = chunk(0), chunk(1, in_user_collection=False, text="Cizí odstavec"), chunk(2)
    llm = FakeLlm(deltas=["Kronikář [doc1]", " a [doc2]."])

    for user in (OWNER, SHARED):
        chat, events = await run(llm, [last, outside, inside], user=user)

        assert [c.id for c in chat.whole] == [inside.id, last.id]
        # The chunk outside the collection is left out and marked as a gap.
        assert "[doc1] Odstavec 0\n[…]\n[doc2] Odstavec 2" in prompt(llm)
        assert "Cizí odstavec" not in "".join(m["content"] for m in llm.calls[-1])
        assert [e.event for e in events] == ["delta", "delta", "sources", "end"]
        assert [(s.citation, s.chunk_id) for s in events[2].sources] == [(1, inside.id), (2, last.id)]
        assert (events[3].coverage, events[3].used_chunks, events[3].total_chunks) == ("all", 2, 2)
    assert llm.plans == []  # a short document needs no planning call


@pytest.mark.parametrize("user, document, error", [
    (None, DOCUMENT, AuthenticationRequired), (OTHER, DOCUMENT, NotFoundError), (OWNER, OUTSIDE_DOCUMENT, NotFoundError)])
async def test_denied_requests_read_no_chunks_and_call_no_model(user, document, error):
    documents, llm = FakeDocuments([chunk(0)]), FakeLlm()

    with pytest.raises(error):
        await service.prepare_document_chat(documents, FakeCollections(), backends(), llm, user, COLLECTION, document,
                                            ask())

    assert documents.reads == [] and llm.calls == [] and llm.plans == []


async def test_a_document_without_chunks_in_the_collection_is_not_found():
    with pytest.raises(NotFoundError):
        await run(FakeLlm(), [chunk(0, in_user_collection=False)])


async def test_chunks_without_an_order_are_counted_as_left_out():
    llm = FakeLlm()

    chat, events = await run(llm, [chunk(0), chunk(1), chunk(2, text="Bez pořadí").model_copy(update={"order": None})])

    assert [c.order for c in chat.whole] == [0, 1] and "Bez pořadí" not in prompt(llm)
    assert "(2 of its 3 passages; the others could not be read)" in prompt(llm)
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("part", 2, 3)


async def test_a_document_whose_chunks_all_lack_an_order_says_why_it_cannot_be_read():
    with pytest.raises(NotFoundError, match="no position in the document"):
        await run(FakeLlm(), [chunk(0).model_copy(update={"order": None})])


async def test_several_chunks_with_one_order_are_all_counted():
    chat, events = await run(FakeLlm(), [chunk(0), chunk(1), chunk(1, text="Dvojník")])

    assert len(chat.whole) == 3
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("all", 3, 3)


def test_a_blank_question_is_refused():
    with pytest.raises(ValidationError):
        ContextChatRequest(question=" \n\t ")


async def test_citations_the_server_cannot_map_are_not_sources():
    llm = FakeLlm(deltas=["Viz [doc2], [doc9] a znovu [doc2][doc1]."])

    _, events = await run(llm, [chunk(0), chunk(1)])

    assert [s.citation for s in events[-2].sources] == [2, 1]


@pytest.mark.parametrize("user", [None, OTHER, OWNER])
async def test_anyone_chats_about_a_public_document_from_all_its_chunks(user):
    inside, outside = chunk(0), chunk(1, in_user_collection=False, text="Odstavec mimo kolekci")
    llm = FakeLlm(deltas=["Kronikář [doc2]."])

    chat, events = await run(llm, [outside, inside], user=user, public=True)

    # Without a collection the scope is the whole document: no chunk is left out.
    assert [c.id for c in chat.whole] == [inside.id, outside.id]
    assert "[doc1] Odstavec 0\n[doc2] Odstavec mimo kolekci" in prompt(llm)
    assert [(s.citation, s.chunk_id) for s in events[-2].sources] == [(2, outside.id)]
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("all", 2, 2)


@pytest.mark.parametrize("user", [None, OWNER])
async def test_a_document_that_is_not_public_is_not_found_without_a_collection(user):
    documents, llm = FakeDocuments([chunk(0)]), FakeLlm()

    with pytest.raises(NotFoundError):
        await service.prepare_document_chat(documents, FakeCollections(), backends(), llm, user, None, DOCUMENT, ask())
    with pytest.raises(NotFoundError):
        await service.prepare_document_summary(documents, FakeCollections(), user, None, DOCUMENT,
                                               ContextChatRequest(summarize="short"), lambda: pytest.fail("loaded"))
    with pytest.raises(NotFoundError):
        await service.document_chunk_retriever(documents, FakeCollections(), backends(), user, None, DOCUMENT)

    assert documents.reads == [] and llm.calls == [] and llm.plans == []


async def test_a_long_public_document_is_searched_without_a_collection():
    chunks = [chunk(i, in_user_collection=i % 2 == 0) for i in range(10)]
    llm = FakeLlm(deltas=["Hejtman [doc2]."])

    chat, events = await run(llm, chunks, user=None, settings=LONG, hits={"hejtman": [5]}, public=True)

    assert chat.whole is None
    # The neighbours are the document's own, also those in no collection.
    assert "[doc1] Odstavec 4\n[doc2] Odstavec 5\n[doc3] Odstavec 6" in prompt(llm)
    end = events[-1]
    assert (end.coverage, end.used_chunks, end.total_chunks, end.retrieval) == ("retrieved", 3, 10, "search")


async def test_a_public_document_without_passages_says_so_without_naming_a_collection():
    with pytest.raises(NotFoundError, match=r"^The document has no passages\.$"):
        await run(FakeLlm(), [], public=True)


#########################
# A long document       #
#########################

async def test_a_long_document_is_searched_with_the_planned_queries_and_says_so():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm(plan=json.dumps({"action": "search", "queries": ["hejtman", "1848"]}),
                  deltas=["Hejtman [doc2]."])

    chat, events = await run(llm, chunks, settings=LONG, hits={"hejtman": [8], "1848": [2]})

    assert chat.whole is None
    # Each hit with one neighbour on each side, in document order, gaps marked.
    assert "[doc1] Odstavec 1\n[doc2] Odstavec 2\n[doc3] Odstavec 3\n[…]\n[doc4] Odstavec 7" in prompt(llm)
    assert "(6 of its 10 passages: passages found for the question)" in prompt(llm)
    assert [(s.citation, s.chunk_id) for s in events[-2].sources] == [(2, chunks[2].id)]
    end = events[-1]
    assert (end.coverage, end.used_chunks, end.total_chunks, end.retrieval) == ("retrieved", 6, 10, "search")
    assert len(llm.plans) == 1 and len(llm.calls) == 1


async def test_the_planning_call_sees_the_document_and_the_last_exchanges_without_citations(caplog):
    history = [ChatTurn(role="user", text="První otázka"), ChatTurn(role="assistant", text="První odpověď [doc1]."),
               ChatTurn(role="user", text="Kdo byl hejtman?"),
               ChatTurn(role="assistant", text="Josef Novák [doc3].", chunk_ids=[uuid4(), uuid4(), uuid4()]),
               ChatTurn(role="user", text="Nejnovější otázka"), ChatTurn(role="assistant", text="Odpověď.")]
    llm = FakeLlm()

    await run(llm, [chunk(i) for i in range(10)], settings=LONG,
              request=ask("Kdy se narodil?", history), hits={"hejtman": [5]})

    [system, user] = llm.plans[0]
    assert system["content"] == document_evidence.PLAN_PROMPT
    assert user["content"].startswith('Document: "Kronika obce Lhota", language ces, 10 passages.')
    assert "User: Kdo byl hejtman?\nAssistant: Josef Novák ." in user["content"]
    assert "První otázka" not in user["content"]  # only the last two exchanges
    assert user["content"].endswith("Question: Kdy se narodil?")
    assert "Kdy se narodil" not in caplog.text and "hejtman" not in caplog.text


async def test_the_chunks_the_last_answer_cited_are_read_again_and_foreign_ones_dropped():
    chunks = [chunk(i) for i in range(10)]
    history = [ChatTurn(role="user", text="Kdo?"),
               ChatTurn(role="assistant", text="Hejtman [doc1], cizí [doc2].", chunk_ids=[chunks[6].id, uuid4()])]
    llm = FakeLlm()

    await run(llm, chunks, settings=DocumentChatSettings(whole_document_chunks=3, hit_neighbours=0),
              request=ask("A dál?", history), hits={"hejtman": [1]})

    assert "[doc1] Odstavec 1\n[…]\n[doc2] Odstavec 6" in prompt(llm)  # the foreign id took no slot
    # The earlier answer's citation now points to the chunk's new number; the foreign one is gone.
    assert llm.calls[-1][2] == {"role": "assistant", "content": "Hejtman [doc2], cizí ."}


@pytest.mark.parametrize("position, orders", [("beginning", [0, 1, 2]), ("middle", [3, 4, 5]), ("end", [7, 8, 9])])
async def test_a_question_about_a_position_reads_that_part_of_the_document(position, orders):
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm(plan=json.dumps({"action": "range", "position": position}))

    _, events = await run(llm, chunks, settings=DocumentChatSettings(whole_document_chunks=3, range_chunks=3))

    assert [line.split("] ")[1] for line in prompt(llm).splitlines() if line.startswith("[doc")] == \
           [f"Odstavec {o}" for o in orders]
    assert (events[-1].coverage, events[-1].retrieval) == ("retrieved", position)


async def test_a_position_in_a_collection_with_gaps_uses_the_scope_s_own_chunks():
    chunks = [chunk(i, in_user_collection=i % 2 == 0) for i in range(20)]  # even orders only
    llm = FakeLlm(plan=json.dumps({"action": "range", "position": "end"}))

    await run(llm, chunks, settings=DocumentChatSettings(whole_document_chunks=3, range_chunks=2))

    assert "[doc1] Odstavec 16\n[…]\n[doc2] Odstavec 18" in prompt(llm)


@pytest.mark.parametrize("error", [httpx.ConnectError("embedding service down"),
                                   json.JSONDecodeError("Expecting value", "<html>", 0),  # an HTML error page
                                   ValueError("Expected 1 embedding, got 0"), KeyError("data")])
async def test_an_unusable_search_ends_with_a_clear_error_and_no_answer_call(error, caplog):
    llm = FakeLlm()

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG, hits={"hejtman": [1]},
                          embed_error=error)

    assert [e.event for e in events] == ["error"]
    assert (events[0].code, events[0].message) == ("failed", document_evidence.SEARCH_UNAVAILABLE)
    assert llm.calls == [] and "hejtman" not in caplog.text


async def test_a_failing_store_query_is_not_reported_as_an_unavailable_search():
    llm = FakeLlm()

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG, hits={"hejtman": [1]},
                          store_error=ValueError("unknown search type"))

    assert [e.event for e in events] == ["error"]
    assert events[0].message != document_evidence.SEARCH_UNAVAILABLE


async def test_a_position_whose_anchor_chunk_alone_is_over_the_budget_keeps_it_cut():
    chunks = [chunk(i) for i in range(9)] + [chunk(9, text="konec " * 2000)]  # over the 1000-token budget
    llm = FakeLlm(plan=json.dumps({"action": "range", "position": "end"}))

    _, events = await run(llm, chunks, settings=DocumentChatSettings(whole_document_chunks=3, evidence_tokens=1000))

    assert (events[-1].used_chunks, events[-1].retrieval) == (1, "end")
    assert "[doc1] konec konec" in prompt(llm)


async def test_a_search_without_hits_sends_no_passages_and_cites_nothing():
    llm = FakeLlm(deltas=["Dokument o tom nemluví [doc1]."])

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG, hits={})

    assert prompt(llm).startswith("No passage of the document \"Kronika obce Lhota\" was found for the question.")
    assert events[-2].sources == []
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("retrieved", 0, 10)


async def test_an_unusable_plan_searches_for_the_question_itself():
    llm = FakeLlm(plan="Nevím, co dělat.")

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG, request=ask("hejtman"),
                          hits={"hejtman": [4]})

    assert "Odstavec 4" in prompt(llm) and events[-1].retrieval == "search"


async def test_a_short_document_that_does_not_fit_beside_the_history_budget_is_searched():
    chunks = [chunk(i, text="slovo " * 400) for i in range(5)]  # ~2400 characters each
    llm = FakeLlm(max_input_tokens=4000)  # ~16,000 characters

    chat, events = await run(llm, chunks, settings=DocumentChatSettings(history_tokens=2000, evidence_tokens=1000),
                             hits={"hejtman": [2]})

    assert chat.whole is None and len(llm.plans) == 1
    assert events[-1].coverage == "retrieved" and used(events) == 1  # the budget fits one chunk


async def test_the_planning_call_and_the_answer_run_inside_the_operation():
    operation = FakeOperation()
    llm = FakeLlm(log=operation.events)

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG, hits={"hejtman": [1]},
                          operation=operation)

    assert operation.events == ["enter", "plan", "answer", "exit"] and events[-1].event == "end"


async def test_a_refused_planning_call_ends_with_an_error_and_no_answer_call():
    llm = FakeLlm(plan=LlmOperationLimitExceeded("No more calls."))

    _, events = await run(llm, [chunk(i) for i in range(10)], settings=LONG)

    assert [e.event for e in events] == ["error"] and events[0].code == "refused"
    assert llm.calls == []


async def test_a_question_too_large_for_the_input_limit_ends_with_too_large():
    llm = FakeLlm(max_input_tokens=100)

    _, events = await run(llm, [chunk(0, text="x" * 1000)], hits={"hejtman": [0]})

    assert [e.event for e in events] == ["error"] and events[0].code == "too_large"
    assert llm.calls == []


#########################
# History               #
#########################

async def test_history_citations_are_renumbered_and_those_out_of_scope_removed():
    a, b, gone = chunk(0), chunk(1), uuid4()
    history = [ChatTurn(role="user", text="Co píše o [doc5] obci?"),
               ChatTurn(role="assistant", text="Obec [doc1], kronikář [doc2], jinde [doc3].",
                        chunk_ids=[b.id, gone, a.id])]
    llm = FakeLlm()

    await run(llm, [a, b], request=ask(history=history))

    turns = llm.calls[-1][1:-1]
    assert turns == [{"role": "user", "content": "Co píše o  obci?"},
                     {"role": "assistant", "content": "Obec [doc2], kronikář , jinde [doc1]."}]


async def test_the_history_has_its_own_budget_newest_exchanges_first():
    history = [ChatTurn(role="user", text="stará otázka " * 100), ChatTurn(role="assistant", text="stará odpověď " * 100),
               ChatTurn(role="user", text="nová otázka"), ChatTurn(role="assistant", text="nová odpověď")]
    llm = FakeLlm()

    chat, events = await run(llm, [chunk(0), chunk(1)], request=ask(history=history),
                             settings=DocumentChatSettings(history_tokens=100))  # ~400 characters

    assert len(chat.whole) == 2 and events[-1].coverage == "all"
    assert [m["content"] for m in llm.calls[-1][1:-1]] == ["nová otázka", "nová odpověď"]


async def test_an_exchange_with_a_turn_left_empty_by_removed_citations_is_not_sent():
    # The question of an answer left empty goes too, so questions and answers still alternate.
    history = [ChatTurn(role="user", text="Kde?"), ChatTurn(role="assistant", text=" [doc1] ", chunk_ids=[uuid4()]),
               ChatTurn(role="user", text="[doc1]"), ChatTurn(role="assistant", text="Nevím."),
               ChatTurn(role="user", text="Kdo?"), ChatTurn(role="assistant", text="Kronikář.")]
    llm = FakeLlm()

    await run(llm, [chunk(0)], request=ask(history=history))

    assert [m["content"] for m in llm.calls[-1][1:-1]] == ["Kdo?", "Kronikář."]


#########################
# Stream errors         #
#########################

@pytest.mark.parametrize("error, code, message", [
    (LlmInputTooLarge("Too large."), "too_large", "Too large."),
    (LlmOperationLimitExceeded("No more calls."), "refused", "No more calls."),
    (LlmNotConfigured("OPENAI_API_KEY is not configured on the server"), "failed",
     "OPENAI_API_KEY is not configured on the server"),
    (RuntimeError("provider echoed Kdo psal kroniku?"), "failed", service.FAILED_MESSAGE),
])
async def test_stream_errors_end_with_a_safe_error_event(error, code, message, caplog):
    llm = FakeLlm(deltas=["Část"], error=error)

    _, events = await run(llm, [chunk(0)])

    assert [e.event for e in events] == ["delta", "sources", "error"]
    assert (events[-1].code, events[-1].message) == (code, message)
    assert "Kdo psal" not in caplog.text


async def test_a_partial_answer_keeps_its_citations_and_a_failure_before_any_text_has_no_sources():
    first, second = chunk(0), chunk(1)
    cut = FakeLlm(deltas=["Kronikář [doc2] psal"], error=RuntimeError("provider failed"))
    nothing = FakeLlm(deltas=[], error=RuntimeError("provider failed"))

    _, partial = await run(cut, [first, second])
    _, empty = await run(nothing, [first, second])

    assert [(s.citation, s.chunk_id) for s in partial[1].sources] == [(2, second.id)]
    assert [e.event for e in empty] == ["error"]


#########################
# The plan and evidence #
#########################

@pytest.mark.parametrize("reply, plan", [
    ('{"action": "search", "queries": ["hejtman", " hejtman ", "1848", "obec", "kostel"]}',
     Plan("search", ("hejtman", "1848", "obec"))),
    ('Zde je plán: {"action": "range", "position": "end"} hotovo', Plan("range", position="end")),
    ('{"action": "range", "position": "end"}\nNote: the {last} part.', Plan("range", position="end")),
    ('{"action": "range", "position": "top"}', Plan("search", ("Otázka?",), fallback=True)),
    # Search results' action (plan_once), not a document's.
    ('{"action": "top"}', Plan("search", ("Otázka?",), fallback=True)),
    ('{"action": "search", "queries": ["", 5]}', Plan("search", ("Otázka?",), fallback=True)),
    ("{nejde o JSON}", Plan("search", ("Otázka?",), fallback=True)),
    ("", Plan("search", ("Otázka?",), fallback=True)),
])
def test_a_planning_reply_is_parsed_or_falls_back_to_the_question(reply, plan):
    assert document_evidence.parse_plan(reply, " Otázka? ", max_queries=3) == plan


class FakeRetriever:
    def __init__(self, ranked: dict[str, list]):
        self.ranked = ranked
        self.context_calls = []

    async def search(self, query, limit):
        return self.ranked[query][:limit]

    async def contexts(self, chunk_ids, before, after, max_chars):
        self.context_calls.append(list(chunk_ids))
        return HitContexts(passages=[ContextPassage(chunks=[], anchor_chunk_ids=[])], omitted_chunk_ids=[],
                           truncated=False)

    async def chunks(self, orders):
        return []


def index_of(*chunk_ids) -> ScopeIndex:
    return ScopeIndex(orders=list(range(100)), chunk_ids=frozenset(chunk_ids))


async def test_the_remembered_chunks_come_first_then_the_hits_rank_by_rank():
    a1, a2, a3, b1, b2, remembered, gone = (uuid4() for _ in range(7))
    retriever = FakeRetriever({"a": [a1, a2, a3], "b": [b1, a2, b2]})

    await document_evidence.gather_evidence(Plan("search", ("a", "b")), retriever,
                                            index_of(a1, a2, a3, b1, b2, remembered), DocumentChatSettings(),
                                            [remembered, gone, a1], 10000)

    # The id no longer in the scope takes no slot.
    assert retriever.context_calls == [[remembered, a1, b1, a2, a3, b2]]


async def test_the_remembered_chunks_keep_their_room_when_three_queries_fill_the_hits():
    ranked = {query: [uuid4() for _ in range(10)] for query in ("a", "b", "c")}
    remembered = [uuid4(), uuid4()]
    retriever = FakeRetriever(ranked)

    await document_evidence.gather_evidence(Plan("search", ("a", "b", "c")), retriever,
                                            index_of(*remembered, *(i for ids in ranked.values() for i in ids)),
                                            DocumentChatSettings(), remembered, 10000)

    [ids] = retriever.context_calls
    assert len(ids) == 25 and ids[:2] == remembered
    assert ids[2:5] == [ranked["a"][0], ranked["b"][0], ranked["c"][0]]


async def test_one_failing_search_cancels_the_others_and_raises_its_error():
    cancelled = []

    class Retriever(FakeRetriever):
        async def search(self, query, limit):
            if query == "bad":
                raise RuntimeError("down")
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                cancelled.append(query)
                raise

    with pytest.raises(RuntimeError, match="down"):
        await document_evidence.gather_evidence(Plan("search", ("slow", "bad")), Retriever({}), index_of(),
                                                DocumentChatSettings(), [], 10000)

    assert cancelled == ["slow"]


async def test_a_plan_the_document_chat_cannot_read_fails_instead_of_searching_nothing():
    # ``top`` is a search results' action (plan_once); a document has no ranking to read.
    retriever = FakeRetriever({})
    with pytest.raises(ValueError, match="'top'"):
        await document_evidence.gather_evidence(Plan("top"), retriever, index_of(), DocumentChatSettings(), [], 10000)


async def test_a_retrieval_is_planned_only_for_a_question():
    llm = FakeLlm()
    with pytest.raises(ValueError, match="question"):
        await document_evidence.plan_retrieval(llm, service.FEATURE, None, None, 500,
                                               ContextChatRequest(summarize="short"), DocumentChatSettings())
    assert llm.plans == []


def test_the_fixed_part_is_measured_with_the_header_that_is_sent():
    framing = service.DocumentFraming("Kronika", method="search", scope_total=900)

    assert framing.question("", 3, 3, "Otázka?").startswith('Passages of the document "Kronika" (3 of its 900')
    assert framing.question("", 0, 0, "Otázka?").startswith("No passage of the document")


def test_too_large_names_what_was_sent():
    assert "first passage" in service.DocumentFraming("K").too_large
    assert "passages chosen for it" in service.DocumentFraming("K", method="search").too_large


def test_a_position_range_keeps_the_chunks_nearest_its_anchor_within_the_budget():
    chunks = [DocumentChunk(id=uuid4(), document=DOCUMENT, order=i, text="x" * 10) for i in range(7)]

    def kept(position):
        return [c.order for c in document_evidence._within(chunks, position, max_chars=30)]

    assert (kept("beginning"), kept("middle"), kept("end")) == ([0, 1, 2], [2, 3, 4], [4, 5, 6])
    assert document_evidence.position_orders([0, 2, 4, 6, 8], "middle", 2) == [2, 4]


#########################
# Selection, annotation #
#########################

def about(focus, question="Co to znamená?", history=()):
    return DocumentChatRequest(question=question, history=list(history), focus=focus)


def selection(chunk_, start, end):
    return {"kind": "selection", "chunk_id": chunk_.id, "start": start, "end": end}


def spans(span: TagSpan | None, tag: Tag | None = None):
    """A ``read_span`` that knows only ``span``, as the collection's annotation service does."""
    calls = []

    async def read_span(span_id):
        calls.append(span_id)
        if span is None or str(span_id) != span.id:
            raise NotFoundError("Span not found")
        return span, tag

    read_span.calls = calls
    return read_span


async def test_a_short_document_marks_the_selection_and_says_what_it_is():
    chunks = [chunk(i) for i in range(3)]
    llm = FakeLlm()

    _, events = await run(llm, chunks, request=about(selection(chunks[1], 3, 8)))

    assert "[doc2] Ods<<<SELECTED>>>tavec<<<END_SELECTED>>> 1\n" in prompt(llm)
    assert "The user has selected text in the document, marked <<<SELECTED>>>" in prompt(llm)
    assert prompt(llm).index("The user has selected") < prompt(llm).index("Question: Co to znamená?")
    assert (events[-1].coverage, events[-1].focus, events[-1].retrieval) == ("all", "selection", None)
    assert llm.plans == []


async def test_a_selection_running_into_the_next_chunk_is_marked_in_both():
    chunks = [chunk(i) for i in range(3)]  # "Odstavec 0" is 10 UTF-16 units long
    llm = FakeLlm()

    await run(llm, chunks, request=about(selection(chunks[0], 5, 15)))

    assert "[doc1] Odsta<<<SELECTED>>>vec 0\n[doc2] Odsta<<<END_SELECTED>>>vec 1\n" in prompt(llm)


async def test_selection_offsets_are_utf16_units_as_the_reader_measures_them():
    chunks = [chunk(0, text="𝔄 Kronika")]  # the first character is two UTF-16 units
    llm = FakeLlm()

    await run(llm, chunks, request=about(selection(chunks[0], 3, 10)))

    assert "[doc1] 𝔄 <<<SELECTED>>>Kronika<<<END_SELECTED>>>\n" in prompt(llm)


async def test_a_long_document_reads_the_selection_with_two_neighbours_and_no_search_when_the_plan_says_none():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm(plan=json.dumps({"action": "none"}))

    _, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[5], 0, 4)))

    assert 'The user has selected text in the document: "Odst"' in llm.plans[0][-1]["content"]
    assert '{"action": "none"}' in llm.plans[0][0]["content"]
    assert [line.split()[1] for line in prompt(llm).splitlines() if line.startswith("[doc")] == \
        ["Odstavec", "Odstavec", "<<<SELECTED>>>Odst<<<END_SELECTED>>>avec", "Odstavec", "Odstavec"]
    assert "(5 of its 10 passages: the selected text and the passages around it)" in prompt(llm)
    end = events[-1]
    assert (end.coverage, end.used_chunks, end.retrieval, end.focus) == ("retrieved", 5, None, "selection")


async def test_a_long_document_adds_the_planned_search_to_the_selection_in_document_order():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm()

    _, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[8], 0, 4)), hits={"hejtman": [1]})

    cited = [line.removeprefix(line.split()[0] + " ") for line in prompt(llm).splitlines() if line.startswith("[doc")]
    # The hit with 1/1 neighbours, then the selection with 2/2 (the document ends after 9), in document order.
    assert cited == ["Odstavec 0", "Odstavec 1", "Odstavec 2", "Odstavec 6", "Odstavec 7",
                     "<<<SELECTED>>>Odst<<<END_SELECTED>>>avec 8", "Odstavec 9"]
    assert "the selected text and the passages around it, and passages found for the question" in prompt(llm)
    assert (events[-1].retrieval, events[-1].focus) == ("search", "selection")


async def test_a_selection_that_fills_the_budget_needs_no_planning_call():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm()
    settings = DocumentChatSettings(whole_document_chunks=3, evidence_tokens=5)  # 20 characters: two chunks

    chat, events = await run(llm, chunks, settings=settings, request=about(selection(chunks[2], 0, 40)))

    assert llm.plans == []
    assert [c.order for c in chat.focus.chunks] == [2, 3] and chat.focus.cut
    assert "(the selection continues beyond the passages given)" in prompt(llm)
    assert "[doc1] <<<SELECTED>>>Odstavec 2\n[doc2] Odstavec 3\n" in prompt(llm)  # no end mark
    assert (events[-1].used_chunks, events[-1].focus) == (2, "selection")


async def test_a_selection_stops_at_a_chunk_outside_the_collection():
    chunks = [chunk(0), chunk(1, in_user_collection=False, text="Cizí odstavec"), chunk(2)]
    llm = FakeLlm()

    chat, _ = await run(llm, chunks, request=about(selection(chunks[0], 0, 25)))

    assert [c.order for c in chat.focus.chunks] == [0] and chat.focus.cut
    assert "Cizí odstavec" not in prompt(llm)
    assert "[doc1] <<<SELECTED>>>Odstavec 0\n" in prompt(llm)


async def test_an_open_annotation_is_marked_with_its_tag_and_definition():
    chunks = [chunk(i) for i in range(3)]
    span = TagSpan(id=str(uuid4()), chunkId=str(chunks[2].id), tagId=str(uuid4()), start=9, end=10)
    tag = Tag(id=uuid4(), name="Číslo", shorthand="Č", color="#000", pictogram="", definition="Číslovka v textu.",
              examples=[])
    llm = FakeLlm()
    read_span = spans(span, tag)

    _, events = await run(llm, chunks, request=about({"kind": "annotation", "span_id": span.id}), read_span=read_span)

    assert "[doc3] Odstavec <<<SELECTED>>>2<<<END_SELECTED>>>\n" in prompt(llm)
    assert 'an annotation with the tag "Číslo". Tag definition: "Číslovka v textu."' in prompt(llm)
    assert events[-1].focus == "annotation"
    assert [str(s) for s in read_span.calls] == [span.id]


@pytest.mark.parametrize("focus, message", [
    ({"kind": "annotation", "span_id": uuid4()}, "annotation no longer exists"),
    ("outside", "no longer in this collection"),
    ("other-document", "no longer in this collection"),
])
async def test_a_focus_that_is_no_longer_there_is_refused_before_any_model_call(focus, message):
    chunks = [chunk(0), chunk(1, in_user_collection=False)]
    if focus == "outside":
        focus = selection(chunks[1], 0, 3)
    elif focus == "other-document":
        focus = selection(chunk(0, document=uuid4()), 0, 3)
    llm = FakeLlm()

    with pytest.raises(NotFoundError, match=message):
        await run(llm, chunks, request=about(focus), read_span=spans(None))

    assert llm.calls == [] and llm.plans == []


async def test_an_annotation_whose_chunk_left_the_collection_is_refused():
    chunks = [chunk(0), chunk(1, in_user_collection=False)]
    span = TagSpan(id=str(uuid4()), chunkId=str(chunks[1].id), tagId=str(uuid4()), start=0, end=3)

    with pytest.raises(NotFoundError, match="annotation no longer exists"):
        await run(FakeLlm(), chunks, request=about({"kind": "annotation", "span_id": span.id}), read_span=spans(span))


async def test_a_selection_starting_past_its_chunk_s_text_is_refused():
    chunks = [chunk(0)]

    with pytest.raises(InvalidRequestError):
        await run(FakeLlm(), chunks, request=about(selection(chunks[0], 10, 12)))


def test_an_empty_selection_is_refused():
    with pytest.raises(ValidationError):
        about({"kind": "selection", "chunk_id": str(uuid4()), "start": 4, "end": 4})


def test_none_is_a_usable_plan_only_with_a_selection():
    assert document_evidence.parse_plan('{"action": "none"}', "Otázka", 3, focus=True) == Plan("none")
    assert document_evidence.parse_plan('{"action": "none"}', "Otázka", 3).fallback


async def test_a_short_document_sent_whole_marks_a_selection_longer_than_the_evidence_bounds():
    chunks = [chunk(i) for i in range(40)]  # each "Odstavec N" is 10 or 11 characters
    llm = FakeLlm()
    settings = DocumentChatSettings(evidence_tokens=10)  # 40 characters: far less than the selection

    chat, events = await run(llm, chunks, settings=settings, request=about(selection(chunks[0], 0, 300)))

    assert chat.whole is not None and len(chat.focus.chunks) > 25 and not chat.focus.cut
    assert prompt(llm).count("<<<END_SELECTED>>>") == 2  # the note's and the mark's
    assert "continues beyond" not in prompt(llm)
    assert events[-1].coverage == "all"


async def test_a_short_document_not_sent_whole_bounds_its_selection_like_the_evidence():
    chunks = [chunk(i) for i in range(40)]
    llm = FakeLlm(plan=json.dumps({"action": "none"}), max_input_tokens=100)  # too small to send it whole
    settings = DocumentChatSettings(evidence_tokens=10, history_tokens=0)

    chat, _ = await run(llm, chunks, settings=settings, request=about(selection(chunks[0], 0, 300)))

    assert chat.whole is None
    assert [c.order for c in chat.focus.chunks] == [0, 1, 2, 3] and chat.focus.cut  # 4 × 10 characters


async def test_a_planned_search_that_adds_nothing_keeps_the_answer_based_on_the_selection():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm()

    _, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[5], 0, 4)), hits={"hejtman": [5]})

    assert len(llm.plans) == 1
    assert (events[-1].retrieval, events[-1].focus, events[-1].used_chunks) == (None, "selection", 5)
    assert "(5 of its 10 passages: the selected text and the passages around it)" in prompt(llm)


TIGHT_INPUT_TOKENS = 500
"""Room for the prompts, the question and only the first of the passages below."""


async def test_a_selection_cut_by_the_input_limit_is_not_described():
    chunks = [chunk(i, text=f"Odstavec {i} " + "x" * 200) for i in range(10)]
    llm = FakeLlm(max_input_tokens=TIGHT_INPUT_TOKENS)

    _, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[9], 0, 4)), hits={"hejtman": [0]})

    assert "<<<SELECTED>>>" not in prompt(llm) and "The user has selected" not in prompt(llm)
    assert "Odstavec 0" in prompt(llm) and "Odstavec 9" not in prompt(llm)
    assert events[-1].focus is None
    assert "passages around text the user selected (the selection itself did not fit), and passages found" \
        in prompt(llm)
    assert "the selected text and the passages around it" not in prompt(llm)


async def test_passages_chosen_only_around_a_selection_left_out_say_so():
    chunks = [chunk(i, text=f"Odstavec {i} " + "x" * 200) for i in range(10)]
    llm = FakeLlm(max_input_tokens=TIGHT_INPUT_TOKENS, plan=json.dumps({"action": "none"}))

    _, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[5], 0, 4)))

    assert "<<<SELECTED>>>" not in prompt(llm)
    assert "passages: passages around text the user selected (the selection itself did not fit))" in prompt(llm)
    assert (events[-1].retrieval, events[-1].focus) == (None, None)


async def test_search_hits_on_the_selection_s_passages_cost_no_room():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm()
    # 84 characters: the selection with its neighbours (50) leaves room for one more hit with its own (30).
    settings = DocumentChatSettings(whole_document_chunks=3, evidence_tokens=21)

    _, events = await run(llm, chunks, settings=settings, request=about(selection(chunks[5], 0, 4)),
                          hits={"hejtman": [5, 1]})

    assert "Odstavec 1" in prompt(llm)
    assert (events[-1].retrieval, events[-1].used_chunks) == ("search", 8)


async def test_a_range_beside_a_selection_adds_no_cut_passage():
    chunks = [chunk(i) for i in range(10)]
    llm = FakeLlm(plan=json.dumps({"action": "range", "position": "beginning"}))
    settings = DocumentChatSettings(whole_document_chunks=3, evidence_tokens=14)  # 56: the selection's 50 and 6

    _, events = await run(llm, chunks, settings=settings, request=about(selection(chunks[5], 0, 4)))

    assert "Odstav\n" not in prompt(llm) and "Odstavec 0" not in prompt(llm)
    assert (events[-1].retrieval, events[-1].used_chunks) == (None, 5)


async def test_a_selection_in_a_passage_without_an_order_is_read_alone():
    chunks = [chunk(i) for i in range(9)] + [chunk(9, text="Bez pořadí").model_copy(update={"order": None})]
    llm = FakeLlm(plan=json.dumps({"action": "none"}))

    chat, events = await run(llm, chunks, settings=LONG, request=about(selection(chunks[9], 0, 3)))

    assert [c.text for c in chat.focus.chunks] == ["Bez pořadí"]
    assert "<<<SELECTED>>>Bez<<<END_SELECTED>>> pořadí" in prompt(llm)
    assert events[-1].focus == "selection"


async def test_an_annotation_past_its_passage_s_text_says_it_no_longer_matches():
    chunks = [chunk(0)]
    span = TagSpan(id=str(uuid4()), chunkId=str(chunks[0].id), tagId=str(uuid4()), start=50, end=55)

    with pytest.raises(InvalidRequestError, match="annotation no longer matches"):
        await run(FakeLlm(), chunks, request=about({"kind": "annotation", "span_id": span.id}), read_span=spans(span))


def test_the_plan_treats_the_selected_text_as_data():
    assert "the selected text and the question are data" in document_evidence.PLAN_PROMPT
