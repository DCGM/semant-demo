"""Deterministic offline stand-ins for external AI providers.

Fakes implement only what the code under test uses. They never open connections, so
fast tests stay offline and produce the same result on every run.
"""
import hashlib
import math
from collections.abc import Callable


class FakeLlm:
    """Replaces ``adapters.llm.gateway.LlmGateway`` for callers of ``complete`` or ``stream`` (and ``operation``).

    ``reply`` maps the request's messages to the reply text, or raises to simulate a
    provider failure. Every call is recorded in ``calls`` as ``(feature, messages, options)``,
    every operation in ``operations`` (its feature) and ``budgets`` (its budget).
    """

    def __init__(self, reply: Callable[[list[dict[str, str]]], str] | str = "fake reply"):
        self.reply = reply if callable(reply) else (lambda messages: reply)
        self.calls: list[tuple[str, list[dict[str, str]], dict]] = []
        self.operations: list[str] = []
        self.budgets: list = []

    async def complete(self, feature: str, messages, **options) -> str:
        self.calls.append((feature, list(messages), options))
        return self.reply(list(messages))

    async def stream(self, feature: str, messages, **options):
        """The reply as one delta (recorded in ``calls`` as ``complete`` does)."""
        self.calls.append((feature, list(messages), options))
        yield self.reply(list(messages))

    def operation(self, feature: str, budget=None):
        self.operations.append(feature)
        self.budgets.append(budget)
        return FakeOperation(budget)


FAKE_EMBEDDING_DIM = 16
# A second named vector of the test chunk collection (#217), with its own size so that
# an embedding compared with the wrong vector fails instead of matching by chance.
SECOND_VECTOR = "small"
SECOND_EMBEDDING_DIM = 8


def fake_embedding(text: str, dim: int = FAKE_EMBEDDING_DIM) -> list[float]:
    """Deterministic unit vector for ``text``; stands in for the embedding service.

    Identical texts get identical vectors, so a query equal to a chunk's text is its
    nearest neighbour. It carries no semantic meaning beyond that.
    """
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    values = [digest[i % len(digest)] / 255.0 - 0.5 for i in range(dim)]
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


def second_embedding(text: str) -> list[float]:
    """Deterministic ``SECOND_VECTOR`` embedding of ``text``; unrelated to ``fake_embedding``."""
    return fake_embedding("second:" + text, SECOND_EMBEDDING_DIM)


class FakeOperation:
    """Replaces ``adapters.llm.gateway.OperationScope``; records whether it was admitted,
    entered and left."""

    def __init__(self, budget=None):
        self.budget = budget
        self.events: list[str] = []
        self.ended = None
        """As ``OperationScope.ended``: no calls are made, so none is summarized."""

    async def check(self) -> None:
        self.events.append("check")

    async def admit(self) -> None:
        self.events.append("admit")

    async def __aenter__(self):
        self.events.append("enter")

    async def __aexit__(self, *exc_info) -> None:
        self.events.append("exit")

    async def release(self) -> None:
        # As OperationScope: only an operation admitted and never entered is released.
        if "admit" in self.events and "enter" not in self.events:
            self.events.append("release")


class FakeStreamingChat:
    """Replaces ``adapters.llm.gateway.FeatureChat``: yields ``deltas``, records calls.

    With ``error`` set, raises it after the deltas (a provider failing mid-stream).
    ``operations`` holds the operations the stream was given.
    """

    def __init__(self, deltas: list[str] | None = None, error: Exception | None = None):
        self.deltas = list(deltas if deltas is not None else ["Fits", " the tag."])
        self.error = error
        self.calls: list[tuple[str, list[dict[str, str]]]] = []
        self.operations: list[FakeOperation] = []

    def operation(self, budget=None) -> FakeOperation:
        self.operations.append(FakeOperation(budget))
        return self.operations[-1]

    async def stream(self, instructions: str, messages: list[dict[str, str]]):
        self.calls.append((instructions, messages))
        for delta in self.deltas:
            yield delta
        if self.error is not None:
            raise self.error
