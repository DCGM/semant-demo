"""Read aloud routes (#350); the workflow lives in ``service.py``."""
from fastapi import APIRouter, Depends, HTTPException

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.tts import service
from semant_demo.features.tts.catalog import UnsupportedSpeech
from semant_demo.features.tts.schemas import (
    SpeechCapabilities, SpeechLengthRequest, SpeechLengthResponse, SpeechSegmentRequest, SpeechSegmentResponse,
    SpeechTextRequest, SpeechTextResponse)
from semant_demo.routes.dependencies import get_documents, get_speech, get_user_collections
from semant_demo.users.auth import current_active_optional_user
from semant_demo.users.models import User

exp_router = APIRouter()


@exp_router.get("/api/tts/capabilities", response_model=SpeechCapabilities)
async def tts_capabilities(speech: service.SpeechService = Depends(get_speech)) -> SpeechCapabilities:
    """The speech models, languages and voices the server allows, and whether it can synthesize."""
    return service.capabilities(speech)


@exp_router.post("/api/tts/segment", response_model=SpeechSegmentResponse, responses=QUOTA_EXHAUSTED_RESPONSES)
async def tts_segment(body: SpeechSegmentRequest,
                      speech: service.SpeechService = Depends(get_speech),
                      documents: DocumentRepository = Depends(get_documents),
                      collections: UserCollectionRepository = Depends(get_user_collections),
                      current_user: User | None = Depends(current_active_optional_user),
                      budget: AllowanceBudget = Depends(get_allowance_budget)) -> SpeechSegmentResponse:
    """
    The next segment of a source read aloud (#350); signed in or not. A ``document`` source is read
    under the caller's access to the document (and collection), checked for every segment: 404 when
    it is not readable (any more). A ``text`` source is spoken as given and reads no document.
    An unsupported model, language or voice is 422. One AI operation against the caller's daily
    allowance (429 when refused); a failed synthesis 502, an unconfigured server 503.
    """
    try:
        return await service.synthesize_segment(speech, body, budget, documents, collections, current_user)
    except UnsupportedSpeech as e:
        raise HTTPException(status_code=422, detail=str(e))
    except service.TtsFailure as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@exp_router.post("/api/tts/text", response_model=SpeechTextResponse)
async def tts_text(body: SpeechTextRequest,
                   speech: service.SpeechService = Depends(get_speech),
                   documents: DocumentRepository = Depends(get_documents),
                   collections: UserCollectionRepository = Depends(get_user_collections),
                   current_user: User | None = Depends(current_active_optional_user)) -> SpeechTextResponse:
    """
    The next segment of a source as text, for the browser's own speech (#350): the same segments
    and document access as ``/api/tts/segment`` (404 when the document is not readable any
    more), but nothing is synthesized, charged against the allowance or recorded.
    """
    return await service.text_segment(speech, body, documents, collections, current_user)


@exp_router.post("/api/tts/length", response_model=SpeechLengthResponse)
async def tts_length(body: SpeechLengthRequest,
                     documents: DocumentRepository = Depends(get_documents),
                     collections: UserCollectionRepository = Depends(get_user_collections),
                     current_user: User | None = Depends(current_active_optional_user)) -> SpeechLengthResponse:
    """
    How many characters reading a source aloud from its position would speak (#350), for the
    estimate of its allowance use shown before a long playback. Read under the caller's access
    (404 when it is not readable); nothing is synthesized or charged.
    """
    return await service.source_length(body.source, documents, collections, current_user)
