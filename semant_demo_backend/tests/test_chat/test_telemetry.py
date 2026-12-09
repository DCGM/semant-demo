"""One log line per chat answer (#846, ``features/chat/telemetry``)."""
import logging
from types import SimpleNamespace
from uuid import uuid4

import pytest

from semant_demo.adapters.llm.usage import LlmOperation
from semant_demo.features.chat.schemas import ChatDeltaEvent, ChatEndEvent, ChatErrorEvent, ChatSource, \
    ChatSourcesEvent
from semant_demo.features.chat.telemetry import logged_events


def source(citation: int) -> ChatSource:
    return ChatSource(citation=citation, chunk_id=uuid4(), document_id=uuid4(), order=citation, from_page=None,
                      to_page=None)


def ended_operation() -> SimpleNamespace:
    operation = LlmOperation("document_chat", max_calls=2, started_calls=2, finished_calls=2, cost_usd=0.0031)
    operation.calls = [SimpleNamespace(input_tokens=900, output_tokens=40),
                       SimpleNamespace(input_tokens=4000, output_tokens=200)]
    return SimpleNamespace(ended=operation)


async def answered():
    yield ChatDeltaEvent(text="Hejtman byl zvolen [doc2]")
    yield ChatDeltaEvent(text=" a odvolán [doc2][doc3].")
    yield ChatSourcesEvent(sources=[source(2), source(3)])
    yield ChatEndEvent(coverage="retrieved", used_chunks=12, total_chunks=340, retrieval="search")


def finished_line(caplog) -> logging.LogRecord:
    [record] = [r for r in caplog.records if r.getMessage() == "Chat answer finished"]
    return record


async def drain(events) -> list:
    return [event async for event in events]


async def test_an_answer_is_logged_with_its_strategy_counts_and_cost_but_no_text(caplog):
    caplog.set_level(logging.INFO)

    events = await drain(logged_events(answered(), chat="document", strategy="standard",
                                       operation=ended_operation()))

    assert len(events) == 4
    line = finished_line(caplog).__dict__
    assert {key: line[key] for key in ("chat.kind", "chat.strategy", "chat.outcome", "chat.cited_passages",
                                       "chat.coverage", "chat.used_chunks", "chat.total_chunks", "chat.retrieval",
                                       "llm.operation.calls", "llm.input_tokens", "llm.output_tokens",
                                       "llm.operation.cost_usd")} == {
        "chat.kind": "document", "chat.strategy": "standard", "chat.outcome": "answered",
        "chat.cited_passages": 2, "chat.coverage": "retrieved", "chat.used_chunks": 12, "chat.total_chunks": 340,
        "chat.retrieval": "search", "llm.operation.calls": 2, "llm.input_tokens": 4900, "llm.output_tokens": 240,
        "llm.operation.cost_usd": 0.0031}
    assert line["chat.first_text_ms"] <= line["chat.duration_ms"]
    assert "Hejtman" not in caplog.text


async def test_a_citation_without_a_listed_source_is_not_counted(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatDeltaEvent(text="Viz [doc1] a [doc7].")
        yield ChatSourcesEvent(sources=[source(1)])
        yield ChatEndEvent(coverage="all", used_chunks=3, total_chunks=3)

    await drain(logged_events(events(), chat="search", strategy="standard", operation=ended_operation()))

    assert finished_line(caplog).__dict__["chat.cited_passages"] == 1


async def test_an_error_event_is_the_outcome(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatErrorEvent(code="refused", message="No calls left.")

    await drain(logged_events(events(), chat="collection", strategy="xmarti96_agentic_rag",
                              operation=SimpleNamespace(ended=None)))

    line = finished_line(caplog).__dict__
    assert (line["chat.outcome"], line["chat.strategy"]) == ("refused", "xmarti96_agentic_rag")
    assert "chat.first_text_ms" not in line and "chat.coverage" not in line and "llm.operation.calls" not in line


async def test_a_stream_closed_before_its_end_is_logged_as_left_and_closes_the_answer(caplog):
    caplog.set_level(logging.INFO)
    closed = []

    async def events():
        try:
            yield ChatDeltaEvent(text="Začátek")
            yield ChatDeltaEvent(text=" odpovědi")
        finally:
            closed.append(True)

    stream = logged_events(events(), chat="assistant", strategy="xandry12_RagGenerator_gemma_default",
                           operation=ended_operation())
    await anext(stream)
    await stream.aclose()

    assert closed == [True]
    line = finished_line(caplog).__dict__
    assert line["chat.outcome"] == "left" and "chat.first_text_ms" in line


async def test_a_failing_stream_is_logged_as_failed_and_raises(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatDeltaEvent(text="x")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await drain(logged_events(events(), chat="search", strategy="summary", operation=ended_operation()))

    assert finished_line(caplog).__dict__["chat.outcome"] == "failed"
