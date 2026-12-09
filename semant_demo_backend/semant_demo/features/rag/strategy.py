"""The Chat assistant's pipelines as chat strategies (#846, #932).

A configured pipeline (``registry.BaseRag``: Basic, Adaptive, Agentic) answers through a
:class:`RagStrategy`, which fits it to the chat contract (``features/chat/strategy.ChatStrategy``):
built with the request and a retriever bound to the request's checked scope
(``features/search/scoped.ChunkRetriever``; today ``PublicCorpusRetriever``), it emits the common
chat events. The pipelines do not stream: the whole answer is one ``delta``, followed by all the
passages it was answered from (web results included; cited or not) and the ``end`` event with the configuration's id as ``strategy``.
In a side-panel chat (#986, ``cited_only``) only the passages the answer cites are sent, as the
other side-panel strategies send them.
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


def rag_sources(sources: Sequence[SearchResultChunk]) -> list[ChatSource]:
    """All the passages the pipeline answered from, ``[docN]`` citing the N-th, each with its
    passage (web results with their address). Unlike the contextual chats, which send only the
    cited chunks, the Chat assistant lists them all, and a follow-up starts from them all."""
    listed = []
    for number, chunk in enumerate(sources, start=1):
        web = chunk.origin == "web"
        listed.append(ChatSource(citation=number, chunk_id=chunk.id, document_id=chunk.document, order=chunk.order,
                                 from_page=chunk.from_page, to_page=chunk.to_page, passage=chunk,
                                 origin="web" if web else "corpus", url=chunk.document_object.url if web else None,
                                 title=chunk.document_object.title if web else None))
    return listed


@dataclass(frozen=True)
class RagStrategy:
    """A ``ChatStrategy``: ``pipeline`` (the configuration ``rag_id``) answers the request
    ``prepare`` builds, reading only through ``retriever``. ``prepare`` (e.g. reading the previous
    answer's sources) and the model calls run inside the operation the caller admitted under the
    ``rag`` feature, so a refused operation reads nothing. ``cited_only``: send only the cited
    passages (a side-panel chat, #986), not all the pipeline read; ``scope_total``: that chat's
    scope size, given with ``retrieval: search`` in the ``end`` event."""
    rag_id: str
    pipeline: BaseRag
    prepare: Callable[[], Awaitable[RagRequest]]
    retriever: ChunkRetriever
    cited_only: bool = False
    scope_total: int | None = None
    """In a side-panel chat (#986): how many passages the chat's scope holds, for the ``end`` event."""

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
        yield ChatSourcesEvent(sources=cited_sources(response.rag_answer, response.sources) if self.cited_only
                               else rag_sources(response.sources))
        used = len(response.sources)
        if self.scope_total is None:
            yield ChatEndEvent(coverage="retrieved", used_chunks=used, total_chunks=used, strategy=self.rag_id)
        else:
            # A side-panel chat's rules for the event: passages found by search, of the scope's.
            yield ChatEndEvent(coverage="retrieved", used_chunks=used, total_chunks=max(used, self.scope_total),
                               retrieval="search", strategy=self.rag_id)
