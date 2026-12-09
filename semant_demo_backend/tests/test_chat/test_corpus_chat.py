"""The Chat assistant's Standard strategy (#991; features/chat/corpus_evidence.py, service.CorpusChat):
one planning call chooses searches of the public documents; the passages found are numbered, each
with its neighbours as context; the cited ones are sent with their text, which the page lists."""
import json
from uuid import UUID

from semant_demo.features.chat import corpus_evidence, service
from semant_demo.features.chat.plan_once import PlanOnceSettings
from semant_demo.features.chat.schemas import ChatEndEvent, ChatSourcesEvent, ChatTurn, ContextChatRequest
from semant_demo.features.documents.schemas import Document
from semant_demo.features.search.schemas import SearchResultChunk
from tests.fakes import FakeOperation
from tests.test_chat.test_document_chat import FakeLlm
from tests.test_chat.test_search_chat_retrieval import ResultsCorpus, search


class PublicCorpus(ResultsCorpus):
    """``ResultsCorpus`` (the retriever and the document repository) that also reads chunks by id as
    search hits (``read_public_chunks``); ``restricted`` ids are not read, as chunks no longer public."""

    def __init__(self):
        super().__init__()
        self.restricted: set[UUID] = set()
        self.source_reads: list[list[UUID]] = []
        self.read_error: Exception | None = None

    async def read_sources(self, chunk_ids):
        self.source_reads.append(list(chunk_ids))
        if self.read_error is not None:
            raise self.read_error
        hits = []
        for chunk_id in chunk_ids:
            if chunk_id in self.results and chunk_id not in self.restricted:
                found = self.results[chunk_id][0]
                hits.append(SearchResultChunk(**found.model_dump(),
                                              document_object=Document(id=found.document, library="mzk")))
        return hits


def ask(question="Kdo byl hejtman?", history=()) -> ContextChatRequest:
    return ContextChatRequest(question=question, history=list(history))


async def answer(llm, corpus: PublicCorpus, request: ContextChatRequest | None = None, settings=PlanOnceSettings()):
    chat = service.CorpusChat(request=request or ask(), retriever=corpus, read_sources=corpus.read_sources,
                              documents=corpus, settings=settings, max_input_tokens=48000)
    return [event async for event in chat.events(llm, FakeOperation())]


def prompt(llm) -> str:
    return llm.calls[-1][-1]["content"]


def of(events, kind):
    return next(event for event in events if isinstance(event, kind))


async def test_the_passages_found_are_numbered_with_their_context_and_the_cited_ones_sent_with_text():
    corpus = PublicCorpus()
    novak = corpus.add("Hejtman Novák", before=["Roku 1848"], after=["odešel do Vídně"], title="Kronika Lhoty",
                       year=1850)
    other = corpus.add("Hejtman Dvořák")
    corpus.ranked["hejtman"] = [novak, other]
    llm = FakeLlm(plan=search("hejtman"), deltas=["Novák [doc1]."])

    events = await answer(llm, corpus)

    assert corpus.searches == [("hejtman", 10)]
    assert corpus.context_calls[0][:3] == ([novak, other], 1, 1)
    assert llm.calls[-1][0]["content"] == service.CORPUS_PROMPT
    assert corpus_evidence.SCOPE_LINE in prompt(llm)
    assert ("[doc1] (Kronika Lhoty, 1850)\nBefore: Roku 1848\nPassage: Hejtman Novák\nAfter: odešel do Vídně"
            in prompt(llm))
    assert "[doc2] (Kronika, 1900)\nHejtman Dvořák" in prompt(llm)
    # Only the cited passage is sent, with the text the page lists.
    sources = of(events, ChatSourcesEvent).sources
    assert [(source.citation, source.chunk_id) for source in sources] == [(1, novak)]
    assert sources[0].passage is not None and sources[0].passage.text == "Hejtman Novák"
    # The library's size is not known: the coverage counts the passages given.
    assert of(events, ChatEndEvent) == ChatEndEvent(coverage="retrieved", used_chunks=2, total_chunks=2,
                                                    retrieval="search")


async def test_the_plan_may_only_search_and_an_unusable_one_searches_the_question():
    corpus = PublicCorpus()
    llm = FakeLlm(plan=json.dumps({"action": "top"}), deltas=["Nic."])

    events = await answer(llm, corpus, ask("Kdo byl hejtman?"))

    assert corpus.searches == [("Kdo byl hejtman?", 10)]
    assert llm.plans[0][0]["content"] == corpus_evidence.PLAN_PROMPT
    assert "No passages were found for the question." in prompt(llm)
    assert of(events, ChatEndEvent).used_chunks == 0
    # Nothing cited: no passages are read for the sources.
    assert corpus.source_reads == []


async def test_a_follow_up_reads_the_last_answer_s_cited_passages_first():
    corpus = PublicCorpus()
    earlier = corpus.add("Hejtman Novák")
    found = corpus.add("Novák odešel do Vídně")
    corpus.ranked["Novák Vídeň"] = [found]
    history = [ChatTurn(role="user", text="Kdo byl hejtman?"),
               ChatTurn(role="assistant", text="Novák [doc1].", chunk_ids=[earlier])]
    llm = FakeLlm(plan=search("Novák Vídeň"), deltas=["Do Vídně [doc2], hejtman [doc1]."])

    events = await answer(llm, corpus, ask("Kam odešel?", history))

    assert corpus.context_calls[0][0] == [earlier, found]
    # The history's citation is renumbered to the passage given now.
    assert llm.calls[-1][2] == {"role": "assistant", "content": "Novák [doc1]."}
    assert [source.chunk_id for source in of(events, ChatSourcesEvent).sources] == [found, earlier]


async def test_a_source_no_longer_public_or_unreadable_keeps_no_passage_and_the_answer_ends():
    corpus = PublicCorpus()
    first, second = corpus.add("Hejtman Novák"), corpus.add("Hejtman Dvořák")
    corpus.ranked["hejtman"] = [first, second]
    corpus.restricted.add(second)
    llm = FakeLlm(plan=search("hejtman"), deltas=["[doc1][doc2]"])

    sources = of(await answer(llm, corpus), ChatSourcesEvent).sources

    assert [source.passage is not None for source in sources] == [True, False]

    corpus.read_error = RuntimeError("store down")
    events = await answer(FakeLlm(plan=search("hejtman"), deltas=["[doc1]"]), corpus)

    assert [source.passage for source in of(events, ChatSourcesEvent).sources] == [None]
    assert isinstance(events[-1], ChatEndEvent)


async def test_passages_stay_within_the_evidence_budget():
    corpus = PublicCorpus()
    corpus.ranked["hejtman"] = [corpus.add("x" * 3000) for _ in range(5)]
    llm = FakeLlm(plan=search("hejtman"))

    await answer(llm, corpus, settings=PlanOnceSettings(evidence_tokens=1000))

    assert corpus.context_calls[0][3] == 1000 * 4


async def test_an_answer_without_sources_does_not_drop_the_evidence_of_the_one_before():
    corpus = PublicCorpus()
    earlier = corpus.add("Hejtman Novák")
    history = [ChatTurn(role="user", text="Kdo byl hejtman?"),
               ChatTurn(role="assistant", text="Novák [doc1].", chunk_ids=[earlier]),
               ChatTurn(role="user", text="A purkmistr?"),
               # The page keeps an answer that used no passages without sources.
               ChatTurn(role="assistant", text="Sorry we have no information about this topick.")]
    llm = FakeLlm(plan=search("Novák"), deltas=["Novák [doc1]."])

    await answer(llm, corpus, ask("Kam odešel hejtman?", history))

    assert corpus.context_calls[0][0] == [earlier]
