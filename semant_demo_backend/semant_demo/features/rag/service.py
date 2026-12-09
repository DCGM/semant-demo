"""RAG use cases: the configured pipelines answer and explain over the public corpus, and
users rate the answers.

Every retrieval goes through a ``scoped.PublicCorpusRetriever`` built here (#932): the pipelines
can narrow it (years, language) but not widen it. A question becomes a
``strategy.RagStrategy`` (:func:`prepare_chat`), streamed as the common chat events; answers
leave with ``[docN]`` citations and their configuration's id.

Sources are read on the server (#554): the client names an earlier answer's sources by chunk id,
and only public chunks that still exist are read again; text it sends is never a source. Web
results have no stored chunk, so they are not carried into a follow-up or an explanation.

Pipelines are loaded at startup into a :class:`RagRegistry` (``registry.py``); their model
calls go through the LLM gateway. One answer or explanation is one LLM operation, admitted
against the caller's daily allowance (``budget``) before the pipeline runs, whose model
calls the ``rag`` feature's ``max_calls`` caps. Logs carry the configuration id,
never questions, answers or retrieved text.
"""
import logging
from collections.abc import Sequence
from contextlib import nullcontext
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from semant_demo.adapters.llm.usage import OperationBudget
from semant_demo.adapters.sql import feedback as feedback_store
from semant_demo.core.errors import InvalidRequestError, ServiceUnavailableError
from semant_demo.features.chat.schemas import ChatTurn
from semant_demo.features.chat.service import rewrite_citations
from semant_demo.features.rag.citations import normalize_citations
from semant_demo.features.rag.registry import BaseRag, RagRegistry
from semant_demo.features.rag.strategy import RagStrategy
from semant_demo.features.rag.schemas import (
    ExplainRequest, ExplainSelectionRequest, Explanation, FeedbackRequest, RagChatMessage, RagChatRequest,
    RagRequest, RagRouteConfig, RagSearch,
)
from semant_demo.features.search.schemas import SearchResultChunk
from semant_demo.features.search.scoped import ChunkRetriever, PublicCorpusRetriever
from semant_demo.features.search.service import SearchBackends

logger = logging.getLogger(__name__)

UNSUPPORTED_EXPLANATION = "This configuration does not explain its answers; try another."


def configurations(registry: RagRegistry) -> list[RagRouteConfig]:
    return registry.get_all_configurations()


def _pipeline(registry: RagRegistry, rag_id: str, purpose: str = "") -> BaseRag:
    if rag_id not in registry.instances:
        raise InvalidRequestError(f"Unknown RAG configuration: {rag_id}{purpose}.")
    return registry.instances[rag_id]


def _operation(pipeline: BaseRag, budget: OperationBudget | None):
    return pipeline.llm.operation("rag", budget) if pipeline.llm is not None else nullcontext()


def _numbering(sources: Sequence[SearchResultChunk]) -> dict[UUID, int]:
    return {source.id: number for number, source in enumerate(sources, start=1)}


def _messages(turns: Sequence[ChatTurn], cited: ChatTurn | None = None,
              numbering: dict[UUID, int] | None = None) -> list[RagChatMessage]:
    """``turns`` as the pipelines' history. The citations of ``cited`` are renumbered to
    ``numbering`` (the sources read again for it); every other citation is removed, as its
    source is not given to the model."""
    return [RagChatMessage(role=turn.role, content=turn.text if turn.role == "user" else rewrite_citations(
        turn.text, turn.chunk_ids, numbering if turn is cited and numbering else {})) for turn in turns]


async def prepare_chat(registry: RagRegistry, backends: SearchBackends, body: RagChatRequest,
                       history_limit: int = 20) -> RagStrategy:
    """The answer of the configuration ``body.rag_id`` to ``body.question``, ready to stream.

    An unknown configuration or search vector is refused (400) before anything else. Only the
    last ``history_limit`` turns are kept, and none for a configuration without history. For a
    pipeline that starts a follow-up from the previous answer's sources (``uses_previous_sources``),
    the last answer with sources among them has them read again by id (public chunks that still
    exist, in its citation order, #554), inside the admitted operation, and keeps its citations,
    renumbered to them; every other citation in the history is removed, as its source is not
    given to the model.
    """
    pipeline = _pipeline(registry, body.rag_id)
    retriever = PublicCorpusRetriever.of(backends, body.vector)
    return _strategy(body.rag_id, pipeline, retriever, body.question, body.history, history_limit,
                     {"rag.vector": retriever.vector})


def scoped_chat(registry: RagRegistry, rag_id: str, retriever: ChunkRetriever, question: str,
                history: Sequence[ChatTurn], history_limit: int = 20, scope_total: int = 0) -> RagStrategy:
    """The answer of the configuration ``rag_id`` to ``question`` in a side-panel chat (#986), reading
    only through ``retriever``, bound to the chat's checked scope (``ScopedChunkRetriever``). As
    :func:`prepare_chat` (history, the previous answer's sources read again through ``retriever``, so
    only those still in the scope), but the pipeline does not search the web and only the cited
    passages are sent; the ``end`` event says they were found by search among the scope's
    ``scope_total``. An unknown configuration is ``InvalidRequestError`` (400): the caller checks
    the scope first, so an outsider learns nothing from it."""
    pipeline = _pipeline(registry, rag_id, " for a chat")
    return _strategy(rag_id, pipeline, retriever, question, history, history_limit, {"rag.scope": "chat"},
                     scope_total=scope_total)


def _strategy(rag_id: str, pipeline: BaseRag, retriever: ChunkRetriever, question: str,
              history: Sequence[ChatTurn], history_limit: int, log: dict[str, object], *,
              scope_total: int | None = None) -> RagStrategy:
    scoped = scope_total is not None
    turns = list(history)[-max(1, history_limit):] if pipeline.supports_history else []
    cited = next((turn for turn in reversed(turns) if turn.role == "assistant" and turn.chunk_ids), None)
    if not pipeline.uses_previous_sources:
        cited = None

    async def prepare() -> RagRequest:
        previous = await _read_sources(retriever, cited.chunk_ids) if cited is not None else []
        logger.info("RAG request", extra={"rag.id": rag_id, **log, "rag.history_messages": len(turns),
                                          "rag.previous_sources": len(previous)})
        return RagRequest(question=question, history=_messages(turns, cited, _numbering(previous)),
                          rag_search=RagSearch(search_query=question), previous_documents=previous,
                          web_search_allowed=not scoped)

    return RagStrategy(rag_id, pipeline, prepare, retriever, cited_only=scoped, scope_total=scope_total)


SOURCES_UNAVAILABLE = "The answer's sources could not be read right now. Please try again later."


async def _read_sources(retriever: ChunkRetriever, chunk_ids: Sequence[UUID]) -> list[SearchResultChunk]:
    """The chunks ``chunk_ids`` read again; a store failure is ``ServiceUnavailableError`` (a
    content-free log line), which a chat shows as its error and Explain answers with 503."""
    try:
        return await retriever.chunks(chunk_ids)
    except InvalidRequestError:
        raise
    except Exception as e:
        logger.error("RAG sources could not be read: %s", type(e).__name__)
        raise ServiceUnavailableError(SOURCES_UNAVAILABLE) from e


async def explain(registry: RagRegistry, backends: SearchBackends, body: ExplainSelectionRequest,
                  history_limit: int = 20, budget: OperationBudget | None = None) -> Explanation:
    """An explanation of a selected part of an answer, by the configuration that gave it.

    A configuration without explanations, and a request without a selection, an answer or
    sources, gets the pipeline's reason without an operation. Otherwise the operation is admitted
    (``budget``) first; inside it the answer's sources are read again by id (#554), its citations
    renumbered to those that could be read (none left: the reason, without a model call), and the
    explanation's ``[docK]`` cite ``chunk_ids[K - 1]`` of the result. Only the last
    ``history_limit`` turns reach the pipeline.
    """
    pipeline = _pipeline(registry, body.rag_id, " used for explaining")
    logger.info("RAG explain request", extra={"rag.id": body.rag_id})
    if not pipeline.supports_explain:
        return Explanation(explanation=UNSUPPORTED_EXPLANATION)

    def explain_request(sources: Sequence[SearchResultChunk]) -> ExplainRequest:
        return ExplainRequest(rag_id=body.rag_id, selected_text=body.selected_text,
                              full_answer=rewrite_citations(body.answer, body.chunk_ids, _numbering(sources)),
                              history=_messages(body.history[-max(1, history_limit):]), sources=list(sources))

    if not body.selected_text.strip() or not body.answer.strip() or not body.chunk_ids:
        reason = pipeline.explanation_unavailable(explain_request([]))
        if reason is not None:
            return Explanation(explanation=reason)

    async with _operation(pipeline, budget):
        sources = await _read_sources(PublicCorpusRetriever.of(backends, None), body.chunk_ids)
        request = explain_request(sources)
        chunk_ids = [source.id for source in sources]
        reason = pipeline.explanation_unavailable(request)
        if reason is not None:
            return Explanation(explanation=reason, chunk_ids=chunk_ids)
        result = await pipeline.explain_selection(request=request)
    text = result.get("explanation") if isinstance(result, dict) else None
    if not isinstance(text, str):
        logger.error("RAG explanation has no text", extra={"rag.id": body.rag_id})
        raise ServiceUnavailableError("The explanation could not be made.")
    return Explanation(explanation=normalize_citations(text), chunk_ids=chunk_ids)


async def save_feedback(session: AsyncSession, request: FeedbackRequest) -> None:
    """Store a like/dislike of an answer; rating the same response again replaces it."""
    await feedback_store.save_rag_feedback(
        session, response_id=request.response_id, rag_id=request.rag_id, question=request.question,
        answer=request.answer, rating=request.rating,
        error_types=",".join(request.error_types) if request.rating == -1 else None,
        comment=request.comment,
        sources=[source.model_dump(mode="json") for source in request.sources])
