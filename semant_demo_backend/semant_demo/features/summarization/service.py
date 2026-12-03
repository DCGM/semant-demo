"""A question answered from search results (``POST /api/question``). Search titles,
per-result summaries and a search's results summary are added by ``search``
(``features/search/service.py``); the results and document summaries of the AI Chat panel are
streamed by the contextual chat (#651, ``features/chat/service.py``).

The call goes through the LLM gateway (the ``question`` tier) as one operation admitted
against the caller's daily allowance (``budget``); a refusal (``QuotaExhausted``) propagates
before the model call. Logs never carry the question, snippets or the generated text.
"""
import logging

from semant_demo.adapters.llm.gateway import LlmGateway
from semant_demo.adapters.llm.usage import LlmRequestRefused, OperationBudget
from semant_demo.features.search.schemas import SearchResponse
from semant_demo.features.summarization.schemas import SummaryResponse

logger = logging.getLogger(__name__)

QUESTION_SYSTEM_PROMPT = "\n".join([
    "You are a summarization assistant.",
    "You will be given text snippets, each labeled with a unique ID like [doc1], [doc2], … [doc15].",
    "When answering, rely only on the information in the snippets. Do not include any information that is not in the snippets.",
    "Any information you provide must be supported by the snippets and the snipet labels must be included as much as possible."
])


QUESTION_FAILED_MESSAGE = "The language model could not answer the question."


class SafeLlmFailure(Exception):
    """A model call did not produce a result; carries only the safe error message shown to
    the client.

    Provider exception messages may echo the request, endpoints or credentials, so only a
    fixed per-feature message, or the server-authored one of an :class:`LlmRequestRefused`
    (a missing provider key, an oversized input), is ever passed on, with ``status_code``
    (502, or the refusal's). A generation failure is reported as a failed request rather than a 200 whose
    content is quietly the configured fallback text: the question endpoint has nothing else
    to answer with.
    """

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code

    @classmethod
    def of(cls, error: Exception, fixed_message: str) -> "SafeLlmFailure":
        if isinstance(error, LlmRequestRefused):
            return cls(str(error), error.status_code)
        return cls(fixed_message)


QuestionFailed = SafeLlmFailure


async def answer_question(llm: LlmGateway, question: str, search_response: SearchResponse,
                          budget: OperationBudget | None = None) -> SummaryResponse:
    """An answer to ``question`` from the result snippets, citing them as ``[docN]``.

    ``time_spent`` is the search's. Raises :class:`QuestionFailed` when the model call fails.
    """
    snippets = [f"[doc{i+1}]" + res.text.replace('\\n', ' ') for i, res in enumerate(search_response.results)]
    messages = [
        {"role": "system", "content": QUESTION_SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(["Here are the text snippets I want to talk about:", *snippets])},
        {"role": "user", "content": question},
    ]
    async with llm.operation("question", budget):
        try:
            summary_text = await llm.complete("question", messages, temperature=0.0, max_tokens=300)
        except Exception as e:
            logger.error("Question answering failed: %s", type(e).__name__)
            raise QuestionFailed.of(e, QUESTION_FAILED_MESSAGE) from e
    return SummaryResponse(summary=summary_text.strip(), time_spent=search_response.time_spent)
