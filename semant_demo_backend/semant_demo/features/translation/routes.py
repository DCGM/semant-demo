"""Text translation route (#349); the workflow lives in ``service.py``."""
from fastapi import APIRouter, Depends, HTTPException

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.summarization.service import SafeLlmFailure
from semant_demo.features.translation import service
from semant_demo.features.translation.schemas import TranslationRequest, TranslationResponse
from semant_demo.routes.dependencies import get_llm

exp_router = APIRouter()


@exp_router.post("/api/translation", response_model=TranslationResponse, responses=QUOTA_EXHAUSTED_RESPONSES)
async def translate(body: TranslationRequest,
                    llm: LlmGateway = Depends(get_llm),
                    budget: AllowanceBudget = Depends(get_allowance_budget)) -> TranslationResponse:
    """
    Translates a text the page shows the user (#349) into ``target_language``; signed in or not.
    An empty, blank or too long text is 422. One AI operation against the caller's daily allowance
    (429 when refused); a failed model call 502. Nothing is stored.
    """
    try:
        return await service.translate(llm, body, budget)
    except SafeLlmFailure as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
