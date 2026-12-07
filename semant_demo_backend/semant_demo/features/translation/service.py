"""Text translation (#349): a text the user sees, translated by the LLM gateway.

The caller sends the text itself (``schemas.TranslationRequest``); where it comes from, and showing
that source again, is the calling page's business. This feature reads no document, so it cannot
reveal one. One operation of the ``translation`` feature (the ``small`` tier), admitted against the
caller's daily allowance (signed in or anonymous) before the call; nothing is stored. Logs never
carry the text or the translation.
"""
import logging

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.adapters.llm.usage import OperationBudget
from semant_demo.features.summarization.service import SafeLlmFailure
from semant_demo.features.translation.prompts import translation_messages
from semant_demo.features.translation.schemas import TranslationRequest, TranslationResponse

logger = logging.getLogger(__name__)

FEATURE = "translation"
TRANSLATION_FAILED_MESSAGE = "The language model could not translate the text."


async def translate(llm: LlmGateway, request: TranslationRequest,
                    budget: OperationBudget | None = None) -> TranslationResponse:
    """``request.text`` in ``request.target_language``. Raises ``QuotaExhausted`` (429) before the model
    call, ``SafeLlmFailure`` when the call fails."""
    messages = translation_messages(request.text, request.target_language, request.source_language_hint)
    async with llm.operation(FEATURE, budget):
        try:
            translation = await llm.complete(FEATURE, messages, temperature=0.0)
        except Exception as e:
            logger.error("Translation failed: %s", type(e).__name__)
            raise SafeLlmFailure.of(e, TRANSLATION_FAILED_MESSAGE) from e
    return TranslationResponse(target_language=request.target_language, translation=translation.strip())
