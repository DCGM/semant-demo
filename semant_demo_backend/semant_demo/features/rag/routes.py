"""RAG HTTP routes (the Chat assistant, ``/rag``); the workflows live in ``service.py``."""
import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.adapters.llm.usage import LlmRequestRefused
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.config import Config
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.rag import service
from semant_demo.features.rag.registry import RagRegistry
from semant_demo.features.chat import service as chat_service
from semant_demo.features.chat.plan_once import PlanOnceSettings
from semant_demo.features.chat.routes import chat_response
from semant_demo.features.chat.schemas import ContextChatRequest
from semant_demo.features.chat.strategy import ChatStrategy
from semant_demo.features.chat.telemetry import STANDARD, ChatMetrics
from semant_demo.features.rag.schemas import ExplainSelectionRequest, Explanation, FeedbackRequest, RagChatRequest, \
    RagRouteConfig
from semant_demo.features.search.service import SearchBackends
from semant_demo.routes.dependencies import get_async_session, get_config, get_documents, get_llm, \
    get_rag_registry, get_search_backends, get_chat_metrics
from semant_demo.users.auth import current_active_optional_user
from semant_demo.users.models import User

logger = logging.getLogger(__name__)

exp_router = APIRouter()


@exp_router.get("/api/rag/configurations", response_model=list[RagRouteConfig])
async def get_avalaible_rag_configurations(current_user: User | None = Depends(current_active_optional_user),
                                           rag_registry: RagRegistry = Depends(get_rag_registry)):
    return service.configurations(rag_registry)


def assistant_chat_settings(config: Config) -> PlanOnceSettings:
    return PlanOnceSettings(evidence_tokens=config.ASSISTANT_CHAT_EVIDENCE_TOKENS,
                            history_tokens=config.ASSISTANT_CHAT_HISTORY_TOKENS)


@exp_router.post(
    "/api/rag/chat",
    response_class=StreamingResponse,
    responses={**QUOTA_EXHAUSTED_RESPONSES,
               400: {"description": "An unknown configuration or search vector."}},
)
async def rag_chat(body: RagChatRequest, search_backends: SearchBackends = Depends(get_search_backends),
                   documents: DocumentRepository = Depends(get_documents),
                   current_user: User | None = Depends(current_active_optional_user),
                   rag_registry: RagRegistry = Depends(get_rag_registry),
                   llm: LlmGateway = Depends(get_llm),
                   config: Config = Depends(get_config),
                   budget: AllowanceBudget = Depends(get_allowance_budget),
                   metrics: ChatMetrics | None = Depends(get_chat_metrics)):
    """
    Streams the answer of the Chat assistant's configuration ``rag_id`` to ``question`` (#932) as
    NDJSON chat events (``features/chat/schemas.ChatEvent``), from the public corpus. The client
    sends the earlier turns with the chunk ids their citations refer to, never source text (#554).
    ``rag_id`` ``standard`` (#991): the side chats' own strategy over the public documents (one planning
    call, the passages its searches find; only the cited ones are sent, with their text), admitted as
    one operation of ``context_chat``, as in the side chats. A configuration is admitted as one AI
    operation of the ``rag`` feature. Either before the stream (429).
    """
    started = perf_counter()
    chat: ChatStrategy
    if body.rag_id == STANDARD:
        request = ContextChatRequest(question=body.question, history=body.history)
        chat = await chat_service.prepare_corpus_chat(documents, search_backends, llm, request, body.vector,
                                                      assistant_chat_settings(config))
    else:
        chat = await service.prepare_chat(rag_registry, search_backends, body, config.RAG_HISTORY_LIMIT)
    operation = llm.operation(chat.feature, budget)
    await operation.admit()
    return chat_response(chat, llm, operation, "assistant", body.rag_id, started, metrics)


@exp_router.post("/api/rag/explain", response_model=Explanation, responses=QUOTA_EXHAUSTED_RESPONSES)
async def explain_selection(request: ExplainSelectionRequest,
                            search_backends: SearchBackends = Depends(get_search_backends),
                            current_user: User | None = Depends(current_active_optional_user),
                            rag_registry: RagRegistry = Depends(get_rag_registry),
                            config: Config = Depends(get_config),
                            budget: AllowanceBudget = Depends(get_allowance_budget)) -> Explanation:
    try:
        return await service.explain(rag_registry, search_backends, request, config.RAG_HISTORY_LIMIT, budget)
    except LlmRequestRefused as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


# endpoint of feedback - like/dislike
@exp_router.post("/api/rag/feedback")
async def save_feedback(request: FeedbackRequest, db: AsyncSession = Depends(get_async_session),
                        current_user: User | None = Depends(current_active_optional_user)):
    try:
        await service.save_feedback(db, request)
    except Exception as e:
        # Content-free: database errors quote the statement parameters (question, answer).
        logger.error("RAG feedback was not saved: %s", type(e).__name__)
        raise HTTPException(status_code=500, detail="Database error.")
    return {"status": "success"}
