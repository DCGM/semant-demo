"""Contextual translation route (#349); the workflow lives in ``service.py``."""
from fastapi import APIRouter, Depends, HTTPException

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.summarization.service import SafeLlmFailure
from semant_demo.features.translation import service
from semant_demo.features.translation.schemas import TranslationRequest, TranslationResponse
from semant_demo.routes.dependencies import get_documents, get_llm, get_user_collections
from semant_demo.users.auth import current_active_optional_user
from semant_demo.users.models import User

exp_router = APIRouter()


@exp_router.post("/api/translation", response_model=TranslationResponse, responses=QUOTA_EXHAUSTED_RESPONSES)
async def translate(body: TranslationRequest,
                    documents: DocumentRepository = Depends(get_documents),
                    collections: UserCollectionRepository = Depends(get_user_collections),
                    current_user: User | None = Depends(current_active_optional_user),
                    llm: LlmGateway = Depends(get_llm),
                    budget: AllowanceBudget = Depends(get_allowance_budget)) -> TranslationResponse:
    """
    Translates a text of a document (#349), named by its chunk and UTF-16 offsets; the server reads
    the text from the document (through ``collection_id``: only the collection's chunks) and never
    takes source text from the client. A document the caller cannot read is 404 (a collection
    without sign-in 401); a range outside its passage's text, running on beyond the collection's
    chunks or without text 400; a chunk no longer there 404; a selection longer than the limit 413.
    One AI operation against the caller's daily allowance (429 when refused); a failed model call
    502. Nothing is stored.
    """
    try:
        return await service.translate(documents, collections, llm, current_user, body, budget)
    except service.TranslationTooLong as e:
        raise HTTPException(status_code=413, detail=str(e))
    except SafeLlmFailure as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
