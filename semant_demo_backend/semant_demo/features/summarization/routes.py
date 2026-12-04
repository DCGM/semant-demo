"""Summarization HTTP routes; the workflows live in ``service.py``. The search results and
document summaries are requested through the contextual chat routes (#651, ``features/chat``)."""
from fastapi import APIRouter, Depends, HTTPException

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.summarization import service
from semant_demo.features.summarization.schemas import QuestionRequest, SummaryResponse
from semant_demo.routes.dependencies import get_llm
from semant_demo.users.auth import current_active_optional_user
from semant_demo.users.models import User

exp_router = APIRouter()

@exp_router.post("/api/question", response_model=SummaryResponse, responses=QUOTA_EXHAUSTED_RESPONSES)
async def question(request: QuestionRequest,
                   current_user: User | None = Depends(current_active_optional_user),
                   llm: LlmGateway = Depends(get_llm),
                   budget: AllowanceBudget = Depends(get_allowance_budget)) -> SummaryResponse:
    try:
        return await service.answer_question(llm, request.question_text, request.search_response, budget)
    except service.QuestionFailed as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
