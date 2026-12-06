"""Search chat about more results than are sent whole (#931) on the real test store: the planned
search runs only within the results, a result's neighbour is shown as its context and never
numbered, and ``top`` reads the best-ranked results. The threshold is lowered so the small fixture
(tests/fixtures/corpus.json, see test_results_scope.py) takes the retrieval path.
"""
import json
from uuid import UUID

import pytest

from semant_demo.features.chat import service
from semant_demo.features.chat.results_evidence import SearchChatSettings
from semant_demo.features.chat.schemas import SearchChatRequest
from semant_demo.features.documents.criteria import SearchCriteria
from tests.fakes import FakeOperation
from tests.integration.test_results_scope import FILTERS, LIMIT, backends  # noqa: F401 (fixture)
from tests.test_chat.test_document_chat import FakeLlm

pytestmark = pytest.mark.integration

SETTINGS = SearchChatSettings(whole_results=2)


async def ask(backends, documents, ids, keys, plan, question="Kdo přijel do Lhoty?"):
    request = SearchChatRequest(question=question, chunk_ids=[UUID(ids.chunk[key]) for key in keys],
                                criteria=SearchCriteria(text_query="Lhota"))
    llm = FakeLlm(plan=plan, deltas=["Hejtman [doc1]."])
    chat = await service.prepare_search_chat(backends, llm, None, request, FILTERS, documents=documents,
                                             settings=SETTINGS, max_results=LIMIT)
    assert isinstance(chat, service.SearchChat)
    events = [event async for event in chat.events(llm, FakeOperation())]
    return llm.calls[-1][-1]["content"], events


async def test_a_search_within_the_results_cites_a_result_with_its_neighbour_as_context(backends, documents, ids):
    # chronicle_2 is no result: it is read only as the context of chronicle_1, its neighbour.
    prompt, events = await ask(backends, documents, ids, ["letters_1", "gazette_1", "chronicle_1", "chronicle_3"],
                               json.dumps({"action": "search", "queries": ["hejtman Jan Novák"]}))

    first = prompt.index("[doc1] (Kronika obce Lhota, 1851)\nResult: Roku 1848 přijel do Lhoty hejtman Jan Novák")
    neighbour = prompt.index("After: Kronikář zaznamenal")
    # The neighbour belongs to [doc1]: no other label comes between them, and it has none of its own.
    assert prompt.rfind("[doc", 0, neighbour) == first and prompt.count("Kronikář zaznamenal") == 1
    assert [s.chunk_id for s in events[-2].sources] == [UUID(ids.chunk["chronicle_1"])]
    assert (events[-1].coverage, events[-1].retrieval, events[-1].total_chunks) == ("retrieved", "search", 4)


async def test_top_reads_the_results_in_their_order(backends, documents, ids):
    prompt, events = await ask(backends, documents, ids, ["chronicle_3", "letters_1", "chronicle_1"],
                               json.dumps({"action": "top"}), question="O čem jsou výsledky?")

    assert prompt.index("[doc1]") < prompt.index("Požár v roce 1850") < prompt.index("[doc2]")
    assert "Before:" not in prompt and "After:" not in prompt
    assert (events[-1].retrieval, events[-1].used_chunks, events[-1].total_chunks) == ("top", 3, 3)
