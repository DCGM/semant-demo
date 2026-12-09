"""One log line per chat answer (#846, ``features/chat/telemetry``)."""
import logging
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

import pytest
from httpx import ASGITransport

from semant_demo.adapters.llm.gateway import LlmGateway, ProviderSettings
from semant_demo.adapters.llm.models import ModelCatalog
from semant_demo.adapters.llm.usage import LlmOperation
from semant_demo.features.chat.schemas import ChatDeltaEvent, ChatEndEvent, ChatErrorEvent, ChatSource, \
    ChatSourcesEvent
from semant_demo.features.chat.service import FEATURE, PreparedChat
from semant_demo.features.chat.telemetry import logged_events
from tests.app_support import write_offline_llm_catalog
from tests.corpus import load_corpus
from tests.fake_providers import create_fake_provider_app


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
                                       operation=ended_operation(), started=perf_counter()))

    assert len(events) == 4
    line = finished_line(caplog).__dict__
    assert {key: line[key] for key in ("chat.kind", "chat.strategy", "chat.outcome", "chat.cited_passages",
                                       "chat.coverage", "chat.used_chunks", "chat.total_chunks", "chat.retrieval",
                                       "chat.calls", "chat.finished_calls", "chat.input_tokens",
                                       "chat.output_tokens", "chat.cost_usd")} == {
        "chat.kind": "document", "chat.strategy": "standard", "chat.outcome": "answered",
        "chat.cited_passages": 2, "chat.coverage": "retrieved", "chat.used_chunks": 12, "chat.total_chunks": 340,
        "chat.retrieval": "search", "chat.calls": 2, "chat.finished_calls": 2, "chat.input_tokens": 4900,
        "chat.output_tokens": 240, "chat.cost_usd": 0.0031}
    assert line["chat.first_text_ms"] <= line["chat.duration_ms"]
    assert "Hejtman" not in caplog.text


async def test_a_citation_without_a_listed_source_is_not_counted(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatDeltaEvent(text="Viz [doc1] a [doc7].")
        yield ChatSourcesEvent(sources=[source(1)])
        yield ChatEndEvent(coverage="all", used_chunks=3, total_chunks=3)

    await drain(logged_events(events(), chat="search", strategy="standard", operation=ended_operation(),
                              started=perf_counter()))

    assert finished_line(caplog).__dict__["chat.cited_passages"] == 1


async def test_an_error_event_is_the_outcome(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatErrorEvent(code="refused", message="No calls left.")

    await drain(logged_events(events(), chat="collection", strategy="xmarti96_agentic_rag",
                              operation=SimpleNamespace(ended=None), started=perf_counter()))

    line = finished_line(caplog).__dict__
    assert (line["chat.outcome"], line["chat.strategy"]) == ("refused", "xmarti96_agentic_rag")
    assert "chat.first_text_ms" not in line and "chat.coverage" not in line and "chat.calls" not in line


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
                           operation=ended_operation(), started=perf_counter())
    await anext(stream)
    await stream.aclose()

    assert closed == [True]
    line = finished_line(caplog).__dict__
    assert line["chat.outcome"] == "left" and "chat.first_text_ms" in line


async def test_a_stream_that_raises_is_logged_as_crashed(caplog):
    caplog.set_level(logging.INFO)

    async def events():
        yield ChatDeltaEvent(text="x")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await drain(logged_events(events(), chat="search", strategy="summary", operation=ended_operation(),
                                  started=perf_counter()))

    assert finished_line(caplog).__dict__["chat.outcome"] == "crashed"


async def test_time_before_the_stream_counts(caplog):
    caplog.set_level(logging.INFO)

    await drain(logged_events(answered(), chat="search", strategy="summary", operation=ended_operation(),
                              started=perf_counter() - 2.0))

    line = finished_line(caplog).__dict__
    assert line["chat.first_text_ms"] >= 2000 and line["chat.duration_ms"] >= 2000


async def test_a_real_answer_logs_its_operation_once_the_stream_has_left_it(caplog, tmp_path):
    # The answer's own operation scope, ended inside its event stream before the line is written.
    caplog.set_level(logging.INFO)
    llm = LlmGateway(ModelCatalog.load(write_offline_llm_catalog(tmp_path / "llm_models.yaml")),
                     ProviderSettings(openai_api_key="test-key", openai_base_url="http://fake/openai/v1"),
                     http_transport=ASGITransport(app=create_fake_provider_app(load_corpus())))
    chat = PreparedChat(messages=[{"role": "system", "content": "Answer briefly."},
                                  {"role": "user", "content": "Kdo byl hejtman?"}], chunks=[], total_chunks=0)
    operation = llm.operation(FEATURE)

    await drain(logged_events(chat.events(llm, operation), chat="search", strategy="standard",
                              operation=operation, started=perf_counter()))

    line = finished_line(caplog).__dict__
    assert (line["chat.outcome"], line["chat.calls"], line["chat.finished_calls"]) == ("answered", 1, 1)
    assert line["chat.input_tokens"] > 0 and line["chat.output_tokens"] > 0


class RecordingMetrics:
    def __init__(self):
        self.answers = []

    def record_chat_answer(self, **figures):
        self.answers.append(figures)


async def test_an_answer_is_recorded_in_the_metrics_by_kind_strategy_and_outcome():
    metrics = RecordingMetrics()

    await drain(logged_events(answered(), chat="collection", strategy="xmarti96_agentic_rag",
                              operation=ended_operation(), started=perf_counter(), metrics=metrics))

    [answer] = metrics.answers
    assert answer["attributes"] == {"kind": "collection", "strategy": "xmarti96_agentic_rag", "outcome": "answered"}
    assert answer["cost_usd"] == 0.0031 and answer["first_text_seconds"] <= answer["duration_seconds"]


async def test_an_error_answer_without_an_ended_operation_records_no_cost():
    metrics = RecordingMetrics()

    async def events():
        yield ChatErrorEvent(code="too_large", message="Too large.")

    await drain(logged_events(events(), chat="search", strategy="standard", operation=SimpleNamespace(ended=None),
                              started=perf_counter(), metrics=metrics))

    [answer] = metrics.answers
    assert (answer["attributes"]["outcome"], answer["cost_usd"], answer["first_text_seconds"]) == (
        "too_large", None, None)


async def test_a_stream_closed_by_the_client_is_recorded_as_left():
    metrics = RecordingMetrics()
    stream = logged_events(answered(), chat="document", strategy="standard", operation=ended_operation(),
                           started=perf_counter(), metrics=metrics)

    await anext(stream)
    await stream.aclose()

    [answer] = metrics.answers
    assert answer["attributes"]["outcome"] == "left" and answer["first_text_seconds"] is not None


async def test_an_answer_whose_calls_have_no_known_cost_records_no_cost(caplog):
    caplog.set_level(logging.INFO)
    metrics = RecordingMetrics()
    operation = ended_operation()
    operation.ended.cost_usd, operation.ended.unknown_cost_calls = 0.0, 2

    await drain(logged_events(answered(), chat="search", strategy="standard", operation=operation,
                              started=perf_counter(), metrics=metrics))

    assert metrics.answers[0]["cost_usd"] is None
    line = finished_line(caplog).__dict__
    assert "chat.cost_usd" not in line and line["chat.unknown_cost_calls"] == 2


async def test_metrics_never_break_the_stream_off(caplog):
    class Broken:
        def record_chat_answer(self, **figures):
            raise RuntimeError("exporter down")

    events = await drain(logged_events(answered(), chat="search", strategy="standard",
                                       operation=SimpleNamespace(), started=perf_counter(), metrics=Broken()))

    assert len(events) == 4 and "Failed to record chat answer metrics" in caplog.text
