"""The contract of a chat strategy (#846, #931): how a chat answers inside a scope the server has
already checked.

A strategy is built after the scope's access check, with the scope-bound retriever
(``features/search/scoped.PassageRetriever`` or a scope's extension of it), so it can read nothing
else; the route then admits one AI operation and streams ``events``. A strategy chooses its
passages, writes the answer itself and emits the common chat events (``schemas.ChatEvent``:
``delta``, ``sources``, then ``end`` or ``error``), usually through ``service.answer_events``, which
also enters and settles the operation. Strategies so far:

* a fixed set (``service.PreparedChat``): the passages chosen before the stream, e.g. a short
  document whole, the Search chat's results, or a summary;
* plan once (``plan_once``; ``service.DocumentChat`` for a long document): one planning call, the
  passages it points to, the answer;
* a Chat assistant pipeline (``features/rag/strategy.RagStrategy``, #932): Basic, Adaptive or
  Agentic RAG, reading through a ``scoped.ChunkRetriever``.
"""
from collections.abc import AsyncGenerator, Sequence
from typing import Protocol

from semant_demo.adapters.llm.gateway import OperationScope
from semant_demo.adapters.llm.models import ModelCatalog
from semant_demo.features.chat.schemas import ChatEvent


class StreamingLlm(Protocol):
    """The parts of ``adapters.llm.gateway.LlmGateway`` the chat uses."""
    catalog: ModelCatalog

    def operation(self, feature: str, budget=None) -> OperationScope: ...

    def stream(self, feature: str, messages: Sequence[dict[str, str]], *, temperature: float | None = None,
               max_tokens: int | None = None, context_size: int | None = None) -> AsyncGenerator[str, None]: ...

    async def complete(self, feature: str, messages: Sequence[dict[str, str]], *, max_tokens: int | None = None
                       ) -> str: ...


class ChatStrategy(Protocol):
    """An authorized chat request, ready to answer. ``feature``: the model feature its operation is
    admitted and charged under."""

    @property
    def feature(self) -> str: ...

    def events(self, llm: StreamingLlm, operation: OperationScope) -> AsyncGenerator[ChatEvent, None]:
        """The answer's events; ``operation`` is admitted by the caller and settled when the stream
        ends or is closed. Model calls (a plan, the answer) are made inside it."""
        ...
