"""One log line per chat answer (#846): which chat and strategy answered, how it ended, how long
it took and what its model calls cost, so strategies can be compared on real use.

The line never holds the question, the answer, passages or ids of documents; only counts,
times and the server's own labels.
"""
import logging
from collections.abc import AsyncGenerator
from contextlib import aclosing
from time import perf_counter
from typing import Literal, Protocol

from semant_demo.adapters.llm.gateway import OperationScope
from semant_demo.adapters.llm.usage import LlmOperation
from semant_demo.core.request_context import current_request_id
from semant_demo.features.chat.schemas import ChatDeltaEvent, ChatEndEvent, ChatErrorEvent, ChatEvent, \
    ChatSourcesEvent
from semant_demo.features.chat.service import CITATION

logger = logging.getLogger(__name__)

ChatKind = Literal["search", "document", "collection", "assistant"]
"""The chat that answered: a side panel's (Search, Document, Collection) or the Chat assistant page."""

STANDARD = "standard"
"""The strategy label of a side-panel chat's own strategy (whole scope or plan once)."""

SUMMARY = "summary"
"""The strategy label of a side-panel summary."""


class ChatMetrics(Protocol):
    """Where an answer's figures go besides the log (``opentelemetry.OpenTelemetry``)."""

    def record_chat_answer(self, *, attributes: dict[str, str], duration_seconds: float,
                           first_text_seconds: float | None, cost_usd: float | None) -> None: ...


async def logged_events(events: AsyncGenerator[ChatEvent, None], *, chat: ChatKind, strategy: str,
                        operation: OperationScope, started: float,
                        metrics: ChatMetrics | None = None) -> AsyncGenerator[ChatEvent, None]:
    """``events`` unchanged; when they end, are closed (the client left) or fail, one "Chat answer
    finished" line is logged with the ended ``operation``'s calls, tokens and cost. ``started``: the
    ``perf_counter()`` when the route began, so passages a strategy reads before the stream count in
    the times as those read in it do. ``metrics``: also record the answer there (counts, times, cost by
    chat kind, strategy and outcome)."""
    first_delta: float | None = None
    answer: list[str] = []
    citations: set[int] = set()
    end: ChatEndEvent | None = None
    outcome = "left"
    try:
        async with aclosing(events):
            async for event in events:
                if isinstance(event, ChatDeltaEvent):
                    if first_delta is None:
                        first_delta = perf_counter() - started
                    answer.append(event.text)
                elif isinstance(event, ChatSourcesEvent):
                    citations = {source.citation for source in event.sources}
                elif isinstance(event, ChatEndEvent):
                    end, outcome = event, "answered"
                elif isinstance(event, ChatErrorEvent):
                    outcome = event.code
                yield event
    except Exception:
        # Not an error event: the client's stream breaks off without one.
        outcome = "crashed"
        raise
    finally:
        duration = perf_counter() - started
        _log(chat, strategy, outcome, duration, first_delta, "".join(answer), citations, end, operation)
        if metrics is not None:
            _record(metrics, chat, strategy, outcome, duration, first_delta, operation)


def _log(chat: ChatKind, strategy: str, outcome: str, duration: float, first_delta: float | None, answer: str,
         citations: set[int], end: ChatEndEvent | None, operation: OperationScope) -> None:
    try:
        cited = {int(number) for number in CITATION.findall(answer)} & citations
        extra: dict[str, object] = {
            "chat.kind": chat, "chat.strategy": strategy, "chat.outcome": outcome,
            "chat.duration_ms": round(duration * 1000, 2), "chat.cited_passages": len(cited)}
        if first_delta is not None:
            extra["chat.first_text_ms"] = round(first_delta * 1000, 2)
        if end is not None:
            extra.update({"chat.coverage": end.coverage, "chat.used_chunks": end.used_chunks,
                          "chat.total_chunks": end.total_chunks})
            if end.retrieval is not None:
                extra["chat.retrieval"] = end.retrieval
        ended = operation.ended
        if ended is not None:
            # Own names: summing the LLM call or operation records' fields must not count a chat twice.
            # Tokens and cost are of the finished calls (an estimate where the provider reported none).
            extra.update({"chat.calls": ended.started_calls, "chat.finished_calls": ended.finished_calls,
                          "chat.input_tokens": sum(c.input_tokens or 0 for c in ended.calls),
                          "chat.output_tokens": sum(c.output_tokens or 0 for c in ended.calls),
                          "chat.unknown_cost_calls": ended.unknown_cost_calls})
            cost = _known_cost(ended)
            if cost is not None:
                extra["chat.cost_usd"] = round(cost, 8)
        request_id = current_request_id.get()
        if request_id is not None:
            extra["request.id"] = request_id
        logger.info("Chat answer finished", extra=extra)
    except Exception:
        logger.exception("Failed to log the chat answer")


def _record(metrics: ChatMetrics, chat: ChatKind, strategy: str, outcome: str, duration: float,
            first_delta: float | None, operation: OperationScope) -> None:
    try:
        ended = operation.ended
        metrics.record_chat_answer(
            attributes={"kind": chat, "strategy": strategy, "outcome": outcome}, duration_seconds=duration,
            first_text_seconds=first_delta, cost_usd=_known_cost(ended) if ended is not None else None)
    except Exception:
        logger.exception("Failed to record chat answer metrics")


def _known_cost(operation: LlmOperation) -> float | None:
    """The summed known cost of the finished calls; None when calls finished and none had a known
    cost (an unpriced tier), so an unknown cost is never reported as zero."""
    if operation.finished_calls and operation.unknown_cost_calls == operation.finished_calls:
        return None
    return operation.cost_usd
