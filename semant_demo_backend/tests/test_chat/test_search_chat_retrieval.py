"""Search chat about more results than are sent whole (#931; features/chat/results_evidence.py,
service.SearchChat): one planning call, then a search within the results or their best-ranked ones,
read only through the scope's retriever; neighbours are context of their result and never numbered;
citations name results; a summary stays with the first results."""
import json
from uuid import UUID, uuid4

import pytest

from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.chat import results_evidence, service
from semant_demo.features.chat.plan_once import Plan
from semant_demo.features.chat.results_evidence import SearchChatSettings
from semant_demo.features.chat.schemas import MAX_SEARCH_CHAT_RESULTS, ChatTurn, SearchChatRequest
from semant_demo.features.documents.criteria import SearchCriteria
from semant_demo.features.documents.schemas import ContextPassage, Document, DocumentChunk, HitContexts
from semant_demo.features.summarization.schemas import SummaryLength
from tests.fakes import FakeLlm as StubLlm, FakeOperation
from tests.test_chat.test_document_chat import FakeLlm
from tests.test_chat.test_search_chat import results, run_summary
from tests.test_search_service import COLLECTION, DEFINITIONS, OTHER, FakeChunks, backends

TOP = json.dumps({"action": "top"})


def search(*queries: str) -> str:
    return json.dumps({"action": "search", "queries": list(queries)})


def chunk(text: str, document: UUID, order: int) -> DocumentChunk:
    return DocumentChunk(id=uuid4(), text=text, document=document, order=order)


class ResultsCorpus:
    """Results with optional neighbours: ``add`` a result's chunk with the texts before and after it
    in its document. Stands in for ``ResultsRetriever`` (only ids added are in the scope) and for the
    document repository (titles and years)."""

    def __init__(self):
        self.results: dict[UUID, tuple[DocumentChunk, list[DocumentChunk], list[DocumentChunk]]] = {}
        self.documents: dict[UUID, Document] = {}
        self.ranked: dict[str, list[UUID]] = {}
        self.searches: list[tuple[str, int]] = []
        self.context_calls: list[tuple[list[UUID], int, int, int]] = []

    def add(self, text: str, before=(), after=(), title="Kronika", year=1900) -> UUID:
        document = uuid4()
        self.documents[document] = Document(id=document, library="mzk", title=title, yearIssued=year)
        hit = chunk(text, document, len(before))
        self.results[hit.id] = (hit, [chunk(t, document, i) for i, t in enumerate(before)],
                                [chunk(t, document, len(before) + 1 + i) for i, t in enumerate(after)])
        return hit.id

    async def search(self, query, limit):
        self.searches.append((query, limit))
        return self.ranked.get(query, [])[:limit]

    async def contexts(self, chunk_ids, before, after, max_chars):
        self.context_calls.append((list(chunk_ids), before, after, max_chars))
        passages = []
        for chunk_id in chunk_ids:
            if chunk_id not in self.results:
                continue
            hit, earlier, later = self.results[chunk_id]
            chunks = [*(earlier[len(earlier) - before:] if before else []), hit, *later[:after]]
            passages.append(ContextPassage(chunks=chunks, anchor_chunk_ids=[chunk_id]))
        return HitContexts(passages=passages, omitted_chunk_ids=[], truncated=False)

    async def read_many(self, document_ids):
        return {d: self.documents[d] for d in document_ids if d in self.documents}


def ask(ids, question="Kdo psal kroniku?", history=()) -> SearchChatRequest:
    return SearchChatRequest(question=question, history=list(history), chunk_ids=list(ids),
                             criteria=SearchCriteria(text_query="kronika"))


async def answer(llm, corpus: ResultsCorpus, request: SearchChatRequest, settings=SearchChatSettings(whole_results=2)):
    chat = service.SearchChat(request=request, ranked=list(dict.fromkeys(request.chunk_ids)), retriever=corpus,
                              documents=corpus, settings=settings, max_input_tokens=48000)
    return [event async for event in chat.events(llm, FakeOperation())]


def prompt(llm) -> str:
    return llm.calls[-1][-1]["content"]


async def test_a_search_within_the_results_numbers_only_results_and_shows_neighbours_as_their_context():
    corpus = ResultsCorpus()
    hejtman = corpus.add("Hejtman Novák", before=["Roku 1848"], after=["odešel do Vídně"], title="Kronika Lhoty",
                         year=1850)
    others = [corpus.add(f"Odstavec {i}") for i in range(3)]
    corpus.ranked["hejtman"] = [hejtman]
    llm = FakeLlm(plan=search("hejtman"), deltas=["Novák [doc1]."])

    events = await answer(llm, corpus, ask([*others, hejtman]))

    assert corpus.searches == [("hejtman", 10)]
    assert corpus.context_calls[0][:3] == ([hejtman], 1, 1)
    assert ("[doc1] (Kronika Lhoty, 1850)\nBefore: Roku 1848\nResult: Hejtman Novák\nAfter: odešel do Vídně"
            in prompt(llm))
    assert "[doc2]" not in prompt(llm) and "Odstavec" not in prompt(llm)
    assert 'Results of the search for "kronika" (1 of its 4 results: results found for the question)' in prompt(llm)
    assert llm.calls[-1][0]["content"] == service.RESULTS_PROMPT
    assert [(s.citation, s.chunk_id) for s in events[-2].sources] == [(1, hejtman)]
    assert (events[-1].coverage, events[-1].retrieval, events[-1].used_chunks, events[-1].total_chunks) == (
        "retrieved", "search", 1, 4)


async def test_top_reads_the_best_ranked_results_in_order_without_neighbours():
    corpus = ResultsCorpus()
    ids = [corpus.add(f"Odstavec {i}", before=["před"]) for i in range(5)]
    llm = FakeLlm(plan=TOP)

    events = await answer(llm, corpus, ask(ids), SearchChatSettings(whole_results=2, top_results=3))

    assert corpus.searches == []
    assert corpus.context_calls[0][:3] == (ids[:3], 0, 0)
    assert prompt(llm).index("[doc1] (Kronika, 1900)\nOdstavec 0") < prompt(llm).index("[doc3] (Kronika, 1900)\nOdstavec 2")
    assert "Odstavec 3" not in prompt(llm) and "před" not in prompt(llm)
    assert "(3 of its 5 results: the best-ranked results)" in prompt(llm)
    assert (events[-1].coverage, events[-1].retrieval, events[-1].used_chunks, events[-1].total_chunks) == (
        "retrieved", "top", 3, 5)


async def test_the_plan_sees_the_search_and_the_last_exchanges_and_may_choose_only_search_or_top():
    corpus = ResultsCorpus()
    ids = [corpus.add(f"Odstavec {i}") for i in range(3)]
    history = [ChatTurn(role="user", text="Kdo byl hejtman?"),
               ChatTurn(role="assistant", text="Jan Novák [doc1].", chunk_ids=[ids[0]])]
    llm = FakeLlm(plan=json.dumps({"action": "range", "position": "end"}))

    await answer(llm, corpus, ask(ids, question="A kdy zemřel?", history=history))

    [(system, user)] = llm.plans
    assert system["content"] == results_evidence.PLAN_PROMPT
    assert 'A search for "kronika" returned 3 results.' in user["content"]
    assert "Assistant: Jan Novák ." in user["content"] and "Question: A kdy zemřel?" in user["content"]
    # A document's action is not one of the results': the question itself is searched.
    assert corpus.searches == [("A kdy zemřel?", 10)]


async def test_the_last_answer_s_results_come_first_when_still_in_the_scope():
    corpus = ResultsCorpus()
    cited, found = corpus.add("Citovaný"), corpus.add("Nalezený")
    others = [corpus.add(f"Odstavec {i}") for i in range(2)]
    corpus.ranked["úmrtí"] = [found, cited]
    gone = uuid4()
    history = [ChatTurn(role="user", text="Kdo?"),
               ChatTurn(role="assistant", text="X [doc1] Y [doc2].", chunk_ids=[gone, cited])]

    await answer(FakeLlm(plan=search("úmrtí")), corpus, ask([*others, cited, found], history=history))

    assert corpus.context_calls[0][0] == [cited, found]


async def test_a_search_that_finds_no_result_sends_the_question_alone():
    corpus = ResultsCorpus()
    ids = [corpus.add(f"Odstavec {i}") for i in range(3)]
    llm = FakeLlm(plan=search("nic"))

    events = await answer(llm, corpus, ask(ids))

    assert corpus.context_calls == []
    assert prompt(llm).startswith('None of the 3 results of the search for "kronika" was found for the question.')
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == ("retrieved", 0, 3)


async def test_between_two_results_a_neighbour_is_the_context_of_the_nearer_one():
    document = uuid4()
    a, n1, n2, n3, b = (chunk(t, document, i) for i, t in enumerate(["A", "n1", "n2", "n3", "B"]))
    found = HitContexts(passages=[ContextPassage(chunks=[a, n1, n2, n3, b], anchor_chunk_ids=[b.id, a.id])],
                        omitted_chunk_ids=[], truncated=False)
    corpus = ResultsCorpus()

    hits = await results_evidence.result_hits(found, [b.id, a.id], corpus)

    assert [(h.text, h.before, h.after) for h in hits] == [("B", "n3", ""), ("A", "", "n1 n2")]


async def test_a_plan_the_search_chat_cannot_read_fails():
    with pytest.raises(ValueError, match="'range'"):
        await results_evidence.gather_results(Plan("range", position="end"), ResultsCorpus(), ResultsCorpus(), [],
                                              SearchChatSettings(), [], 1000)


# Choosing the path, before the stream

async def test_a_few_results_are_sent_whole_as_before():
    hits = results(3)
    llm = FakeLlm()

    chat = await service.prepare_search_chat(backends(FakeChunks(hits)), llm, None, ask([h.id for h in hits]),
                                             DEFINITIONS)

    assert isinstance(chat, service.PreparedChat) and [c.id for c in chat.chunks] == [h.id for h in hits]


async def test_more_results_are_checked_as_a_scope_and_answered_by_retrieval():
    ids = [uuid4() for _ in range(MAX_SEARCH_CHAT_RESULTS + 1)]
    corpus = ResultsCorpus()

    chat = await service.prepare_search_chat(backends(FakeChunks([])), FakeLlm(), None, ask(ids), DEFINITIONS,
                                             documents=corpus)

    assert isinstance(chat, service.SearchChat)
    assert chat.ranked == ids and chat.retriever.scope.chunk_ids == frozenset(ids)


async def test_a_collection_the_user_cannot_read_is_refused_before_streaming():
    ids = [uuid4() for _ in range(MAX_SEARCH_CHAT_RESULTS + 1)]
    request = ask(ids).model_copy(update={"user_collection_id": str(COLLECTION)})

    with pytest.raises(NotFoundError):
        await service.prepare_search_chat(backends(FakeChunks([])), FakeLlm(), OTHER, request, DEFINITIONS,
                                          documents=ResultsCorpus())


async def test_more_results_than_the_search_returns_are_refused():
    ids = [uuid4() for _ in range(30)]

    with pytest.raises(InvalidRequestError):
        await service.prepare_search_chat(backends(FakeChunks([])), FakeLlm(), None, ask(ids), DEFINITIONS,
                                          documents=ResultsCorpus(), max_results=25)


async def test_a_summary_of_many_results_is_of_the_first_ones():
    hits = results(MAX_SEARCH_CHAT_RESULTS + 5)
    request = SearchChatRequest(summarize=SummaryLength.short, chunk_ids=[h.id for h in hits],
                                criteria=SearchCriteria(text_query="kronika"))

    prepared, events = await run_summary(StubLlm("Souhrn."), FakeChunks(hits), request)

    assert [c.id for c in prepared.chunks] == [h.id for h in hits[:MAX_SEARCH_CHAT_RESULTS]]
    assert (events[-1].coverage, events[-1].used_chunks, events[-1].total_chunks) == (
        "part", MAX_SEARCH_CHAT_RESULTS, MAX_SEARCH_CHAT_RESULTS + 5)


async def test_a_summary_reads_on_past_results_gone_since_the_search():
    hits = results(MAX_SEARCH_CHAT_RESULTS + 5)
    gone = [uuid4() for _ in range(3)]
    request = SearchChatRequest(summarize=SummaryLength.short, chunk_ids=[*gone, *(h.id for h in hits)],
                                criteria=SearchCriteria(text_query="kronika"))

    prepared, events = await run_summary(StubLlm("Souhrn."), FakeChunks(hits), request)

    assert [c.id for c in prepared.chunks] == [h.id for h in hits[:MAX_SEARCH_CHAT_RESULTS]]
    assert (events[-1].coverage, events[-1].used_chunks) == ("part", MAX_SEARCH_CHAT_RESULTS)


async def test_a_summary_of_results_all_gone_is_not_found():
    request = SearchChatRequest(summarize=SummaryLength.short, chunk_ids=[uuid4() for _ in range(25)],
                                criteria=SearchCriteria(text_query="kronika"))

    with pytest.raises(NotFoundError):
        await run_summary(StubLlm("Souhrn."), FakeChunks([]), request)


async def test_results_and_their_neighbours_are_given_as_search_shows_them():
    corpus = ResultsCorpus()
    hejtman = corpus.add("Hejtman No-\nvák", before=["Roku\n1848"], after=["ode-\nšel"])
    others = [corpus.add(f"Odstavec {i}") for i in range(2)]
    corpus.ranked["hejtman"] = [hejtman]
    llm = FakeLlm(plan=search("hejtman"))

    await answer(llm, corpus, ask([*others, hejtman]))

    assert "Before: Roku 1848\nResult: Hejtman Novák\nAfter: odešel" in prompt(llm)
