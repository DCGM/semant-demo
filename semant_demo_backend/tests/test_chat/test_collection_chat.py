"""Collection chat (#247; features/chat/collection_evidence.py, service.CollectionChat): one planning
call chooses a search within the collection (or none) and the collection facts to read; facts are
an uncited block, only passages are numbered; access is checked before anything is read."""
import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from semant_demo.core.errors import NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations.schemas import Tag
from semant_demo.features.chat import collection_evidence, service
from semant_demo.features.chat.collection_evidence import CollectionChatSettings, CollectionInfo
from semant_demo.features.chat.plan_once import DocumentFilter, Plan, parse_plan
from semant_demo.features.chat.schemas import ChatTurn, CollectionChatRequest
from semant_demo.features.documents.schemas import Document, DocumentBrowse
from semant_demo.features.user_collections.access import AuthenticationRequired
from semant_demo.features.user_collections.schemas import Collection, CollectionStats
from tests.fakes import FakeOperation
from tests.test_chat.test_document_chat import FakeLlm
from tests.test_chat.test_search_chat_retrieval import ResultsCorpus
from tests.test_search_service import COLLECTION, OTHER, OWNER, FakeChunks, FakeCollections, backends

STATS = CollectionStats(collection_id=COLLECTION, documents_count=12, chunks_count=340, annotations_count=7,
                        tags_count=3, suggestions_count=2)


def plan(action="search", queries=("hejtman",), **extra) -> str:
    data = {"action": action, **({"queries": list(queries)} if action == "search" else {}), **extra}
    return json.dumps(data)


def tag(name: str, definition: str = "", shorthand: str = "") -> Tag:
    return Tag(id=uuid4(), name=name, shorthand=shorthand, color="#000", pictogram="", definition=definition,
               examples=[])


class FakeFacts:
    """The collection's tags and documents; records the document listings asked for."""

    def __init__(self, tags=(), documents=(), total=None):
        self.tag_list = list(tags)
        self.document_list = list(documents)
        self.total = total
        self.listings: list[tuple[DocumentFilter | None, int]] = []
        self.tag_reads = 0

    async def tags(self):
        self.tag_reads += 1
        return self.tag_list

    async def documents(self, document_filter, limit):
        self.listings.append((document_filter, limit))
        items = self.document_list[:limit]
        total = self.total if self.total is not None else len(self.document_list)
        return DocumentBrowse(items=items, has_more=total > len(items), total_count=total)


def ask(question="Kdo byl hejtman?", history=()) -> CollectionChatRequest:
    return CollectionChatRequest(question=question, history=list(history))


async def answer(llm, corpus: ResultsCorpus, facts: FakeFacts, request: CollectionChatRequest | None = None,
                 settings=CollectionChatSettings(), description: str | None = "Kroniky obcí"):
    async def read_info():
        return CollectionInfo("Kroniky", description, STATS)

    chat = service.CollectionChat(request=request or ask(), read_info=read_info, retriever=corpus, facts=facts,
                                  documents=corpus, settings=settings, max_input_tokens=48000)
    return [event async for event in chat.events(llm, FakeOperation())]


def prompt(llm) -> str:
    return llm.calls[-1][-1]["content"]


def test_the_plan_takes_only_allowed_facts_and_a_usable_document_filter():
    reply = plan(facts=["documents", "members", "stats", "stats"],
                 documents={"title": " Kron*ika? obce a", "year_min": 1800, "year_max": 3000, "author": 5,
                            "language": "ces"})

    parsed = parse_plan(reply, "q", 3, ("search", "none"), ("stats", "tags", "documents"))

    assert parsed.facts == ("stats", "documents")
    # Title words as the title filter splits them (wildcards split words, one-letter words dropped).
    assert parsed.document_filter == DocumentFilter(title="Kron ika obce", year_min=1800, languages=("ces",),
                                                    unusable=('author "5"', 'year_max "3000"'))


def test_a_reversed_year_range_is_put_in_order_and_an_author_keeps_every_word():
    reply = plan(facts=["documents"], documents={"year_min": 1900, "year_max": 1850, "author": "Josef Lada"})

    parsed = parse_plan(reply, "q", 3, ("search",), ("documents",))

    assert parsed.document_filter == DocumentFilter(author="Josef Lada", year_min=1850, year_max=1900)


@pytest.mark.parametrize("given, expected", [
    ("cze", ("ces",)), ("cs", ("ces",)), ("ces, deu", ("ces", "deu")), (["CZE", "ger"], ("ces", "deu")),
    ("Czech", ("ces",)), ("German or czech", ("deu", "ces")), ("ces deu", ("ces", "deu"))])
def test_languages_are_read_as_their_canonical_codes_or_english_names(given, expected):
    parsed = parse_plan(plan(facts=["documents"], documents={"language": given, "order": "newest"}), "q", 3,
                        ("search",), ("documents",))

    assert parsed.document_filter == DocumentFilter(languages=expected, newest=True)


def test_what_cannot_be_used_is_kept_as_unusable_and_years_may_be_digits():
    reply = plan(facts=["documents"], documents={"language": ["Germanic", "deu"], "year_min": "1900", "title": "a",
                                                 "year_max": "soon"})

    parsed = parse_plan(reply, "q", 3, ("search",), ("documents",))

    assert parsed.document_filter == DocumentFilter(year_min=1900, languages=("deu",), unusable=(
        'title "a"', 'year_max "soon"', 'language "Germanic"'))
    many = parse_plan(plan(facts=["documents"], documents={"language": ", ".join(["ces", "deu", "eng", "fra", "ita",
                      "spa", "pol", "slk", "hun", "rus", "ukr", "lat"])}), "q", 3, ("search",), ("documents",))
    assert len(many.document_filter.languages) == 10
    assert many.document_filter.unusable == ("languages after the first 10",)


def test_empty_filter_fields_are_not_filters_and_an_odd_digit_year_is_unusable():
    reply = plan(facts=["documents"], documents={"title": " ", "author": "", "year_min": "", "language": [""],
                                                 "year_max": "²", "order": "newest"})

    parsed = parse_plan(reply, "q", 3, ("search",), ("documents",))

    # Not an error: "²" is a digit to isdigit, but not a number.
    assert parsed.document_filter == DocumentFilter(newest=True, unusable=('year_max "²"',))
    assert parse_plan(plan(facts=["documents"], documents={"language": [], "title": None}), "q", 3, ("search",),
                      ("documents",)).document_filter is None


async def test_facts_and_passages_as_the_model_sees_them_stay_within_the_budget():
    corpus = ResultsCorpus()
    ids = [corpus.add(f"Hejtman {i}", before=["před"], after=["po"], title="T" * 200, year=1850) for i in range(5)]
    corpus.ranked["hejtman"] = ids
    facts = FakeFacts(tags=[tag(f"Štítek {i}", "d" * 280) for i in range(100)])
    llm = FakeLlm(plan=plan(facts=["tags"]))

    await answer(llm, corpus, facts, settings=CollectionChatSettings(evidence_tokens=2000))

    text = prompt(llm)
    facts_block = text.split("Facts about the collection:\n")[1].split("\n\nPassages")[0]
    passages = text.split("found for the question):\n\n")[1].split("\n\nQuestion:")[0]
    assert len(facts_block) + len(passages) <= 2000 * 4


async def test_an_unusable_filter_is_said_in_the_list_so_it_is_not_taken_for_filtered():
    facts = FakeFacts(documents=[Document(id=uuid4(), library="mzk", title="Kronika")], total=120)
    llm = FakeLlm(plan=plan("none", facts=["documents"], documents={"language": "Germanic"}))

    await answer(llm, ResultsCorpus(), facts)

    assert facts.listings == [(DocumentFilter(unusable=('language "Germanic"',)), 50)]
    assert ('Documents (the 1 oldest of 120; undated ones last):\n(Not filtered by language "Germanic": not a usable '
            "filter; the list may include other documents.)") in prompt(llm)


def test_facts_are_ignored_where_a_chat_allows_none_and_an_unusable_reply_reads_no_facts():
    assert parse_plan(plan(facts=["stats"]), "q", 3, ("search",)).facts == ()
    assert parse_plan(plan(facts=["tags"], documents={"title": "x"}), "q", 3, ("search",),
                      ("tags",)).document_filter is None
    # An unusable action searches the question, but the facts the reply asked for are still read.
    fallback = parse_plan('{"action": "search", "queries": [], "facts": ["stats"]}', "Otázka", 3, ("search", "none"),
                          ("stats",))
    assert fallback == Plan("search", ("Otázka",), fallback=True, facts=("stats",))
    assert parse_plan("no plan", "Otázka", 3, ("search",), ("stats",)) == Plan("search", ("Otázka",), fallback=True)


async def test_a_search_with_facts_numbers_only_passages_and_gives_the_facts_uncited():
    corpus = ResultsCorpus()
    hejtman = corpus.add("Hejtman Novák", before=["Roku 1848"], title="Kronika Lhoty", year=1850)
    corpus.ranked["hejtman"] = [hejtman]
    llm = FakeLlm(plan=plan(facts=["stats", "tags"]), deltas=["Novák [doc1], 3 štítky."])
    facts = FakeFacts(tags=[tag("Osoba", "Jméno člověka", "OS")])

    events = await answer(llm, corpus, facts)

    text = prompt(llm)
    assert text.startswith('The collection "Kroniky" has 12 documents. Description: Kroniky obcí')
    assert "Statistics: 12 documents, 340 passages, 3 tags, 7 approved annotations, 2 unresolved AI" in text
    assert "Tags (1):\n- Osoba (OS): Jméno člověka" in text
    assert "[doc1] (Kronika Lhoty, 1850)\nBefore: Roku 1848\nPassage: Hejtman Novák" in text
    assert "(1 of its 340 passages, found for the question)" in text
    assert text.index("Facts about the collection") < text.index("[doc1]") < text.index("Question: Kdo byl hejtman?")
    assert llm.calls[-1][0]["content"] == service.COLLECTION_PROMPT
    assert [(s.citation, s.chunk_id) for s in events[-2].sources] == [(1, hejtman)]
    end = events[-1]
    assert (end.coverage, end.retrieval, end.used_chunks, end.total_chunks, end.facts) == (
        "retrieved", "search", 1, 340, ["stats", "tags"])


async def test_none_reads_no_passages_only_the_facts():
    corpus = ResultsCorpus()
    llm = FakeLlm(plan=plan("none", facts=["stats"]), deltas=["12 dokumentů."])

    events = await answer(llm, corpus, FakeFacts())

    assert corpus.searches == [] and corpus.context_calls == []
    assert "No passages were read for this question." in prompt(llm)
    end = events[-1]
    assert (end.coverage, end.retrieval, end.used_chunks, end.total_chunks, end.facts) == (
        "retrieved", None, 0, 340, ["stats"])


async def test_the_plan_sees_the_collection_and_may_ask_for_facts():
    llm = FakeLlm(plan=plan("none"))

    await answer(llm, ResultsCorpus(), FakeFacts(), description=None)

    system, user = llm.plans[0]
    assert system["content"] == collection_evidence.PLAN_PROMPT
    assert '"stats"' in system["content"] and '"documents"' in system["content"]
    assert user["content"].startswith('The collection "Kroniky" has 12 documents.\n')


async def test_tags_are_bounded_and_their_definitions_cut():
    corpus = ResultsCorpus()
    llm = FakeLlm(plan=plan("none", facts=["tags"]))
    facts = FakeFacts(tags=[tag("A", "x" * 50), tag("B"), tag("C")])

    await answer(llm, corpus, facts, settings=CollectionChatSettings(max_tags=2, tag_definition_chars=10))

    assert "Tags (the first 2 of 3, by name):\n- A: xxxxxxxxx…\n- B\n" in prompt(llm)
    assert "- C" not in prompt(llm)


async def test_documents_are_listed_with_metadata_under_the_planned_filter():
    documents = [Document(id=uuid4(), library="mzk", title=f"Kronika {i}", author=["Jan Novák"], yearIssued=1900 + i,
                          language="ces") for i in range(3)]
    facts = FakeFacts(documents=documents, total=30)
    llm = FakeLlm(plan=plan("none", facts=["documents"], documents={"author": "Jan Novák", "year_min": 1900,
                                                                     "language": "cze"}))

    await answer(llm, ResultsCorpus(), facts, settings=CollectionChatSettings(max_documents=2))

    assert facts.listings == [(DocumentFilter(author="Jan Novák", year_min=1900, languages=("ces",)), 2)]
    assert ('Documents matching authors containing the words "Jan Novák", year 1900–…, language ces (the 2 oldest of '
            "30; undated ones last):\n- Kronika 0; Jan Novák; 1900; ces\n- Kronika 1; Jan Novák; 1901; ces"
            ) in prompt(llm)


async def test_the_newest_documents_are_listed_when_the_plan_asks():
    documents = [Document(id=uuid4(), library="mzk", title="Noviny", yearIssued=1990)]
    facts = FakeFacts(documents=documents, total=200)
    llm = FakeLlm(plan=plan("none", facts=["documents"], documents={"order": "newest"}))

    await answer(llm, ResultsCorpus(), facts)

    assert facts.listings == [(DocumentFilter(newest=True), 50)]
    assert "Documents (the 1 newest of 200; undated ones last):\n- Noviny; 1990" in prompt(llm)


async def test_short_facts_come_before_the_tags_and_only_the_facts_given_are_reported():
    corpus = ResultsCorpus()
    hit = corpus.add("Hejtman")
    corpus.ranked["hejtman"] = [hit]
    documents = [Document(id=uuid4(), library="mzk", title="Kronika")]
    facts = FakeFacts(tags=[tag(f"Štítek {i}", "d" * 280) for i in range(100)], documents=documents)
    llm = FakeLlm(plan=plan(facts=["tags", "documents", "stats"]))

    events = await answer(llm, corpus, facts, settings=CollectionChatSettings(evidence_tokens=2000))

    block = prompt(llm).split("Facts about the collection:\n")[1]
    assert block.index("Statistics:") < block.index("Documents (1, oldest first):") < block.index("Tags (")
    assert events[-1].facts == ["stats", "documents", "tags"]

    # A first section too long to cut a line of: neither it nor the later ones are given or reported.
    llm = FakeLlm(plan=plan(facts=["tags", "documents"]))
    events = await answer(llm, corpus, FakeFacts(tags=[tag("x" * 9000)], documents=documents),
                          settings=CollectionChatSettings(evidence_tokens=1000, tag_definition_chars=10))
    assert "Tags" not in prompt(llm) and events[-1].facts == ["documents"]


async def test_when_no_candidate_passage_can_be_read_the_facts_get_the_whole_budget():
    corpus = ResultsCorpus()
    gone = uuid4()
    corpus.ranked["hejtman"] = [gone]  # found by the search, then no longer readable
    facts = FakeFacts(tags=[tag(f"Štítek {i}", "d" * 280) for i in range(100)])
    llm = FakeLlm(plan=plan(facts=["tags"]))

    events = await answer(llm, corpus, facts, settings=CollectionChatSettings(evidence_tokens=2000))

    block = prompt(llm).split("Facts about the collection:\n")[1].split("\n\nNone of the")[0]
    assert 2000 * 4 // 2 < len(block) <= 2000 * 4
    assert (events[-1].retrieval, events[-1].used_chunks) == ("search", 0)


async def test_without_passages_found_the_facts_get_the_whole_budget():
    facts = FakeFacts(tags=[tag(f"Štítek {i}", "d" * 280) for i in range(100)])
    llm = FakeLlm(plan=plan(facts=["tags"]))

    await answer(llm, ResultsCorpus(), facts, settings=CollectionChatSettings(evidence_tokens=2000))

    block = prompt(llm).split("Facts about the collection:\n")[1].split("\n\nNone of the")[0]
    assert 2000 * 4 // 2 < len(block) <= 2000 * 4


class FailingFacts(FakeFacts):
    def __init__(self, started: list[str]):
        super().__init__()
        self.started = started

    async def tags(self):
        self.started.append("tags")
        await asyncio.sleep(0)
        raise ServiceUnavailableError("store down")


async def test_a_failing_fact_cancels_the_search_and_ends_the_answer():
    started: list[str] = []

    class SlowCorpus(ResultsCorpus):
        async def search(self, query, limit):
            started.append("search")
            await asyncio.sleep(10)
            return []

    events = await answer(FakeLlm(plan=plan(facts=["tags"])), SlowCorpus(), FailingFacts(started))

    assert sorted(started) == ["search", "tags"]
    # The fact's own message, not the generic failure: the error is not wrapped in a group.
    assert (events[-1].event, events[-1].code, events[-1].message) == ("error", "failed", "store down")


async def test_with_a_search_the_facts_get_what_the_passages_leave():
    corpus = ResultsCorpus()
    hit = corpus.add("Hejtman")
    corpus.ranked["hejtman"] = [hit]
    facts = FakeFacts(tags=[tag(f"Štítek {i}", "d" * 280) for i in range(100)])
    llm = FakeLlm(plan=plan(facts=["tags"]))

    await answer(llm, corpus, facts, settings=CollectionChatSettings(evidence_tokens=2000))

    budget = 2000 * 4
    facts_block = prompt(llm).split("Facts about the collection:\n")[1].split("\n\nPassages")[0]
    # The passages are read within what half the budget for the facts leaves; then the facts get the
    # room the short passage did not take.
    assert corpus.context_calls[0][3] >= budget // 2
    assert budget // 2 < len(facts_block) <= budget - len("Hejtman")
    assert facts_block.endswith("(The rest of these facts did not fit.)")


async def test_a_follow_up_reads_the_last_answers_citations_first_checked_by_the_collection():
    corpus = ResultsCorpus()
    cited, found = corpus.add("Starý"), corpus.add("Nový")
    corpus.ranked["hejtman"] = [found]
    history = [ChatTurn(role="user", text="Kdo?"), ChatTurn(role="assistant", text="Starý [doc1].", chunk_ids=[cited])]

    await answer(FakeLlm(plan=plan()), corpus, FakeFacts(), ask("A dál?", history))

    assert corpus.context_calls[0][0] == [cited, found]


def test_a_collection_is_not_summarized_and_takes_no_other_fields():
    with pytest.raises(ValidationError):
        CollectionChatRequest(summarize="short")
    with pytest.raises(ValidationError):
        CollectionChatRequest(question="Q", chunk_ids=[])


async def test_the_collection_is_read_inside_the_answers_operation():
    log: list[str] = []

    async def read_info():
        log.append("info")
        return CollectionInfo("Kroniky", None, STATS)

    chat = service.CollectionChat(request=ask(), read_info=read_info, retriever=ResultsCorpus(), facts=FakeFacts(),
                                  documents=ResultsCorpus(), settings=CollectionChatSettings(), max_input_tokens=48000)
    operation = FakeOperation()
    operation.events = log
    events = [event async for event in chat.events(FakeLlm(plan=plan("none"), log=log), operation)]

    assert events[-1].event == "end"
    assert log.index("enter") < log.index("info") < log.index("plan")


class ReadableCollections(FakeCollections):
    """Also reads a collection and its statistics; records reads."""

    def __init__(self):
        super().__init__()
        self.reads: list[str] = []

    async def read(self, cid):
        self.reads.append("collection")
        now = datetime.now(UTC)
        return Collection(id=cid, name="Kroniky", owner="Owner", created_at=now, updated_at=now, color="#000")

    async def read_collection_stats(self, cid):
        self.reads.append("stats")
        return STATS


def collection_backends():
    chunks = FakeChunks([])
    built = backends(chunks)
    return SimpleNamespace(**{**built.__dict__, "collections": ReadableCollections()}), chunks


async def test_a_readable_collection_is_checked_and_scoped_before_streaming_and_read_after():
    found, chunks = collection_backends()
    llm = FakeLlm()

    chat = await service.prepare_collection_chat(ResultsCorpus(), found.collections, object(), found, llm, OWNER,
                                                 str(COLLECTION), ask())

    assert isinstance(chat, service.CollectionChat)
    restrictions = chat.retriever.scope.restrictions
    assert restrictions.collection_id == restrictions.readable_collection_id == COLLECTION
    assert restrictions.chunk_ids is None and chunks.queries == [] and llm.plans == []
    # Only the access check before the allowance admits the answer; the collection is read in it.
    assert found.collections.reads == []
    info = await chat.read_info()
    assert (info.name, info.stats) == ("Kroniky", STATS) and sorted(found.collections.reads) == ["collection", "stats"]


@pytest.mark.parametrize(("user", "error"), [(None, AuthenticationRequired), (OTHER, NotFoundError)])
async def test_a_collection_the_user_cannot_read_is_refused_before_anything_is_read(user, error):
    found, chunks = collection_backends()
    llm = FakeLlm()

    with pytest.raises(error):
        await service.prepare_collection_chat(ResultsCorpus(), found.collections, object(), found, llm, user,
                                              str(COLLECTION), ask())

    assert found.collections.reads == [] and chunks.queries == [] and llm.plans == [] and llm.calls == []
