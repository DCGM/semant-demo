"""The Chat assistant's pipelines as chat strategies (#846, #932).

A configured pipeline (``registry.BaseRag``: Basic, Adaptive, Agentic) answers through a
:class:`RagStrategy`, which fits it to the chat contract (``features/chat/strategy.ChatStrategy``):
built with the request and a retriever bound to the request's checked scope
(``features/search/scoped.ChunkRetriever``; today ``PublicCorpusRetriever``), it emits the common
chat events. The pipelines do not stream: the whole answer is one ``delta``, followed by its cited
sources (web results included) and the ``end`` event with the configuration's id as ``strategy``.
"""
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from dataclasses import dataclass

from fastapi import HTTPException

from semant_demo.adapters.llm.gateway import OperationScope
from semant_demo.adapters.llm.usage import LlmInputTooLarge, LlmOperationLimitExceeded, LlmRequestRefused
from semant_demo.core.errors import ServiceUnavailableError
from semant_demo.features.chat.schemas import ChatDeltaEvent, ChatEndEvent, ChatErrorEvent, ChatEvent, ChatSource, \
    ChatSourcesEvent
from semant_demo.features.chat.service import FAILED_MESSAGE, cited_sources
from semant_demo.features.chat.strategy import StreamingLlm
from semant_demo.features.rag.citations import normalize_citations
from semant_demo.features.rag.registry import BaseRag
from semant_demo.features.rag.schemas import RagRequest, RagResponse
from semant_demo.features.search.schemas import SearchResultChunk
from semant_demo.features.search.scoped import ChunkRetriever

logger = logging.getLogger(__name__)

FEATURE = "rag"


def finished(response: RagResponse, rag_id: str) -> RagResponse:
    """A pipeline's answer in the common form: citations as ``[docN]``, with the configuration
    that gave it."""
    return response.model_copy(update={"rag_answer": normalize_citations(response.rag_answer),
                                       "strategy_id": rag_id})


def rag_sources(answer: str, sources: Sequence[SearchResultChunk]) -> list[ChatSource]:
    """The sources ``answer`` cites (``[docN]``: ``sources[N - 1]``), in the order of their first
    citation, each with its passage, web results with their address."""
    cited = []
    for source in cited_sources(answer, sources):
        chunk = sources[source.citation - 1]
        source = source.model_copy(update={"passage": chunk})
        if chunk.origin == "web":
            source = source.model_copy(update={"origin": "web", "url": chunk.document_object.url,
                                               "title": chunk.document_object.title})
        cited.append(source)
    return cited


@dataclass(frozen=True)
class RagStrategy:
    """A ``ChatStrategy``: ``pipeline`` (the configuration ``rag_id``) answers the request
    ``prepare`` builds, reading only through ``retriever``. ``prepare`` (e.g. reading the previous
    answer's sources) and the model calls run inside the operation the caller admitted under the
    ``rag`` feature, so a refused operation reads nothing."""
    rag_id: str
    pipeline: BaseRag
    prepare: Callable[[], Awaitable[RagRequest]]
    retriever: ChunkRetriever

    @property
    def feature(self) -> str:
        return FEATURE

    async def events(self, llm: StreamingLlm, operation: OperationScope) -> AsyncGenerator[ChatEvent, None]:
        """The answer's events; errors map as in ``chat.service.answer_events``. A pipeline's own
        HTTP error (a provider rejected the key, the service failed) becomes ``failed`` with a
        safe message."""
        error: ChatErrorEvent | None = None
        response: RagResponse | None = None
        try:
            async with operation:
                request = await self.prepare()
                response = finished(await self.pipeline.rag_request(request, self.retriever), self.rag_id)
        except LlmInputTooLarge as e:
            logger.warning("RAG input too large", extra={"rag.id": self.rag_id})
            error = ChatErrorEvent(code="too_large", message=str(e))
        except LlmOperationLimitExceeded as e:
            logger.warning("RAG call refused", extra={"rag.id": self.rag_id})
            error = ChatErrorEvent(code="refused", message=str(e))
        except (ServiceUnavailableError, LlmRequestRefused) as e:
            error = ChatErrorEvent(code="failed", message=str(e))
        except Exception as e:
            # Content-free: a provider error may quote the request.
            logger.error("RAG answer failed: %s", type(e).__name__, extra={"rag.id": self.rag_id})
            error = ChatErrorEvent(code="failed", message=e.detail if isinstance(e, HTTPException) and e.status_code < 500
                                   and isinstance(e.detail, str) else FAILED_MESSAGE)
        if error is not None:
            yield error
            return
        assert response is not None
        if response.rag_answer:
            yield ChatDeltaEvent(text=response.rag_answer)
        yield ChatSourcesEvent(sources=rag_sources(response.rag_answer, response.sources))
        yield ChatEndEvent(coverage="retrieved", used_chunks=len(response.sources),
                           total_chunks=len(response.sources), strategy=self.rag_id)
