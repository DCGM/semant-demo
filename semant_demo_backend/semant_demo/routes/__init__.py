from fastapi import APIRouter
from semant_demo.features.annotations.routes import span_router, tag_router
from semant_demo.features.user_collections.routes import exp_router as usr_collection_router
from semant_demo.features.rag.routes import exp_router as rag_router
from semant_demo.features.feedback.routes import exp_router as feedback_router
from semant_demo.features.summarization.routes import exp_router as summarizer_router
from semant_demo.features.documents.routes import exp_router as documents_router
from semant_demo.users.routes import exp_router as user_router
from semant_demo.features.annotations.suggestion_routes import exp_router as ai_assistance_router
from semant_demo.features.annotations.span_chat_routes import exp_router as span_chat_router
from semant_demo.features.search.routes import exp_router as search_router
from semant_demo.features.analytics.routes import exp_router as analytics_router
from semant_demo.features.quota.routes import exp_router as quota_router
from semant_demo.features.attributes.routes import exp_router as attributes_router
from semant_demo.features.chat.routes import exp_router as chat_router
from semant_demo.features.exports.routes import exp_router as exports_router
from semant_demo.features.saved_selections.routes import exp_router as saved_selections_router
from semant_demo.features.translation.routes import exp_router as translation_router
from semant_demo.features.tts.routes import exp_router as tts_router
from semant_demo.features.entities.routes import exp_router as entities_router

export_router = APIRouter()
export_router.include_router(user_router)
export_router.include_router(tag_router)
export_router.include_router(usr_collection_router)
export_router.include_router(rag_router)
export_router.include_router(feedback_router)
export_router.include_router(summarizer_router)
export_router.include_router(documents_router)
export_router.include_router(span_router)
export_router.include_router(ai_assistance_router)
export_router.include_router(span_chat_router)
export_router.include_router(search_router)
export_router.include_router(analytics_router)
export_router.include_router(quota_router)
export_router.include_router(attributes_router)
export_router.include_router(chat_router)
export_router.include_router(exports_router)
export_router.include_router(saved_selections_router)
export_router.include_router(translation_router)
export_router.include_router(tts_router)
export_router.include_router(entities_router)

__all__ = ["export_router"]