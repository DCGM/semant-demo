"""Contextual chat routes (ADR 0012); the workflow lives in ``service.py``.

``POST /api/user_collections/{collection_id}/documents/{document_id}/chat`` streams an
answer about a document of the collection, ``POST /api/documents/{document_id}/chat`` one about a
public document (the public document view, #1022), ``POST /api/search/chat`` one about search
results, ``POST /api/user_collections/{collection_id}/chat`` one about a collection (#247), as
NDJSON (``schemas.ChatEvent``); with ``summarize`` instead of a question, the page's
summary of the same scope (#651), as one operation of the summary's own feature. Access is
checked before the stream starts, then the answer is admitted as one AI operation against the
caller's daily allowance: a denial is 401/404 and a refusal 429, before the stream. Search chat
results sent whole (up to ``SEARCH_CHAT_WHOLE_MAX_RESULTS``) are also fitted before the stream,
so an input that cannot fit is 413. Otherwise the passages are chosen inside the
operation, while streaming (a long document, #843; more Search chat results, #931; a collection,
#247), and an input
that cannot fit arrives as an ``error`` event. The operation is settled when the stream ends, also
when the client disconnects during it or before it starts (#563).

A question with a ``strategy`` (#986) is answered by that Chat assistant configuration within the same
checked scope (``ScopedChunkRetriever``), as one operation of the ``rag`` feature; the scope is checked
first, so an outsider gets 401/404 whatever the strategy, and an unknown one is then 400. A summary,
and a document question with a focus, use the chat's own strategy.
"""
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from semant_demo.adapters.llm.gateway import LlmGateway, OperationScope
from semant_demo.adapters.llm.usage import LlmInputTooLarge
from semant_demo.adapters.weaviate.criteria import UnavailableFilter
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.tags import TagRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.config import Config
from semant_demo.core.errors import InvalidRequestError
from semant_demo.features.chat import service
from semant_demo.features.chat.collection_evidence import CollectionChatSettings
from semant_demo.features.chat.document_evidence import DocumentChatSettings
from semant_demo.features.chat.results_evidence import SearchChatSettings
from semant_demo.features.annotations import service as annotations_service
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.chat.document_focus import SpanReader
from semant_demo.features.chat.schemas import AnnotationFocus, ChatEvent, CollectionChatRequest, \
    ContextChatRequest, DocumentChatRequest, SearchChatRequest
from semant_demo.features.chat.strategy import ChatStrategy
from semant_demo.features.chat.telemetry import STANDARD, SUMMARY, ChatKind, ChatMetrics, logged_events
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.rag import service as rag_service
from semant_demo.features.rag.registry import RagRegistry
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.features.search.schemas import SearchFiltersResponse
from semant_demo.features.search.scoped import ScopedChunkRetriever
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.summarization.document import TemplatedDocumentSummarizer
from semant_demo.features.summarization.templated import TemplatedSearchResultsSummarizer
from semant_demo.routes.dependencies import get_annotation_store, get_config, get_document_summarizer_loader, \
    get_documents, get_llm, get_rag_registry, get_search_backends, get_search_filters, get_summarizer_loader, get_tags, \
    get_user_collections, get_chat_metrics
from semant_demo.routes.streaming import OperationStreamingResponse
from semant_demo.users.auth import current_active_optional_user, current_active_user
from semant_demo.users.models import User

exp_router = APIRouter()


def document_chat_settings(config: Config) -> DocumentChatSettings:
    return DocumentChatSettings(whole_document_chunks=config.DOCUMENT_CHAT_WHOLE_MAX_CHUNKS,
                                evidence_tokens=config.DOCUMENT_CHAT_EVIDENCE_TOKENS,
                                history_tokens=config.DOCUMENT_CHAT_HISTORY_TOKENS)


def search_chat_settings(config: Config) -> SearchChatSettings:
    return SearchChatSettings(whole_results=config.SEARCH_CHAT_WHOLE_MAX_RESULTS,
                              evidence_tokens=config.SEARCH_CHAT_EVIDENCE_TOKENS,
                              history_tokens=config.SEARCH_CHAT_HISTORY_TOKENS)


def collection_chat_settings(config: Config) -> CollectionChatSettings:
    return CollectionChatSettings(evidence_tokens=config.COLLECTION_CHAT_EVIDENCE_TOKENS,
                                  history_tokens=config.COLLECTION_CHAT_HISTORY_TOKENS)


NDJSON_MEDIA_TYPE = "application/x-ndjson"


def _chosen(registry: RagRegistry, strategy: str, retriever: ScopedChunkRetriever, total: int,
            body: ContextChatRequest, config: Config) -> ChatStrategy:
    """The question ``body`` answered by the configuration ``strategy`` the user chose (#986), within the
    scope ``retriever`` is bound to (``total`` passages); an unknown configuration is
    ``InvalidRequestError`` (400)."""
    assert body.question is not None
    return rag_service.scoped_chat(registry, strategy, retriever, body.question, body.history,
                                   config.RAG_HISTORY_LIMIT, total)


async def ndjson(events: AsyncGenerator[ChatEvent, None]) -> AsyncGenerator[bytes, None]:
    async with aclosing(events):
        async for event in events:
            yield (event.model_dump_json() + "\n").encode("utf-8")


def chat_response(chat: ChatStrategy, llm: LlmGateway, operation: OperationScope, kind: ChatKind,
                  strategy: str, started: float, metrics: ChatMetrics | None) -> OperationStreamingResponse:
    """The streamed answer of ``chat`` in the admitted ``operation``, logged as the ``kind`` chat's
    answer by ``strategy`` (``telemetry``, #846); ``started``: the route's ``perf_counter()`` at its start."""
    events = logged_events(chat.events(llm, operation), chat=kind, strategy=strategy, operation=operation,
                           started=started, metrics=metrics)
    return OperationStreamingResponse(ndjson(events), operation, NDJSON_MEDIA_TYPE)


@exp_router.post(
    "/api/user_collections/{collection_id}/documents/{document_id}/chat",
    response_class=StreamingResponse,
    responses={**QUOTA_EXHAUSTED_RESPONSES,
               400: {"description": "Offsets outside the selection's passage, a document too long to index, or an "
                                    "unknown answering configuration (strategy)."}},
)
async def chat_about_document(collection_id: str, document_id: str, body: DocumentChatRequest,
                              documents: DocumentRepository = Depends(get_documents),
                              collections: UserCollectionRepository = Depends(get_user_collections),
                              annotations: AnnotationStore = Depends(get_annotation_store),
                              backends: SearchBackends = Depends(get_search_backends),
                              config: Config = Depends(get_config),
                              llm: LlmGateway = Depends(get_llm),
                              load_summarizer: Callable[[], TemplatedDocumentSummarizer] = Depends(
                                  get_document_summarizer_loader),
                              rag_registry: RagRegistry = Depends(get_rag_registry),
                              current_user: User = Depends(current_active_user),
                              budget: AllowanceBudget = Depends(get_allowance_budget),
                              metrics: ChatMetrics | None = Depends(get_chat_metrics)):
    """
    Streams an answer to ``question`` about the document, from its chunks in the collection
    only (#248). A short document is sent whole; from a longer one, the passages a planning
    call chooses for the question (#843). The client sends the earlier turns (``history``)
    and never source text. ``focus``: the user's selection or open annotation in the reader,
    which the answer is given with its surroundings; one that is no longer there is 404, and
    offsets outside its passage's text 400. ``summarize``: the document summary instead (#249,
    #651), of the first ``chunk_limit`` chunks in the collection.
    """

    started = perf_counter()

    async def read_span(span_id):
        return await annotations_service.read_span_with_tag(annotations, current_user, collection_id, span_id)

    return await _document_chat(collection_id, document_id, body, documents, collections, backends, config, llm,
                                load_summarizer, rag_registry, current_user, budget, metrics, started, read_span)


async def _document_chat(collection_id: str | None, document_id: str, body: DocumentChatRequest,
                         documents: DocumentRepository, collections: UserCollectionRepository, backends: SearchBackends,
                         config: Config, llm: LlmGateway,
                         load_summarizer: Callable[[], TemplatedDocumentSummarizer], rag_registry: RagRegistry,
                         current_user: User | None, budget: AllowanceBudget, metrics: ChatMetrics | None,
                         started: float, read_span: SpanReader | None) -> OperationStreamingResponse:
    """The document chat's answer, summary or chosen strategy about ``document_id`` in ``collection_id``
    (None: a public document, #1022), admitted before the stream."""
    chat: ChatStrategy
    strategy = STANDARD
    if body.summarize is not None:
        strategy = SUMMARY
        chat = await service.prepare_document_summary(documents, collections, current_user, collection_id,
                                                      document_id, body, load_summarizer)
    elif body.strategy is not None and body.focus is None:
        strategy = body.strategy
        retriever, total = await service.document_chunk_retriever(documents, collections, backends, current_user,
                                                                  collection_id, document_id)
        chat = _chosen(rag_registry, body.strategy, retriever, total, body, config)
    else:
        chat = await service.prepare_document_chat(documents, collections, backends, llm, current_user,
                                                   collection_id, document_id, body, document_chat_settings(config),
                                                   read_span)
    operation = llm.operation(chat.feature, budget)
    await operation.admit()
    return chat_response(chat, llm, operation, "document", strategy, started, metrics)


@exp_router.post(
    "/api/documents/{document_id}/chat",
    response_class=StreamingResponse,
    responses={**QUOTA_EXHAUSTED_RESPONSES,
               400: {"description": "An annotation as the focus, offsets outside the selection's passage, a document "
                                    "too long to index, or an unknown answering configuration (strategy)."},
               404: {"description": "The document is not public, or has no passages that can be read."}},
)
async def chat_about_public_document(document_id: str, body: DocumentChatRequest,
                                     documents: DocumentRepository = Depends(get_documents),
                                     collections: UserCollectionRepository = Depends(get_user_collections),
                                     backends: SearchBackends = Depends(get_search_backends),
                                     config: Config = Depends(get_config),
                                     llm: LlmGateway = Depends(get_llm),
                                     load_summarizer: Callable[[], TemplatedDocumentSummarizer] = Depends(
                                         get_document_summarizer_loader),
                                     rag_registry: RagRegistry = Depends(get_rag_registry),
                                     current_user: User | None = Depends(current_active_optional_user),
                                     budget: AllowanceBudget = Depends(get_allowance_budget),
                                     metrics: ChatMetrics | None = Depends(get_chat_metrics)):
    """
    Streams an answer to ``question`` about a public document (#1022), from all its chunks: the
    public document view's chat, as the collection document chat does in a collection (same
    request, events and strategies). A document that is not public is 404, with nothing read and
    no model called (a restricted one is read only through a collection). Signed-out users may ask
    under the daily AI allowance. ``focus`` is only a text selection: annotations belong to
    collections (400). ``summarize``: the document summary of its first ``chunk_limit`` chunks.
    """
    started = perf_counter()
    if isinstance(body.focus, AnnotationFocus):
        raise InvalidRequestError("A public document has no annotations; ask about a text selection instead.")
    return await _document_chat(None, document_id, body, documents, collections, backends, config, llm,
                                load_summarizer, rag_registry, current_user, budget, metrics, started, None)


@exp_router.post(
    "/api/search/chat",
    response_class=StreamingResponse,
    responses={**QUOTA_EXHAUSTED_RESPONSES,
               401: {"description": "The search is in a user collection and the caller is not signed in."},
               400: {"description": "More results than a search returns, an unknown search vector, or an unknown "
                                    "answering configuration (strategy)."},
               404: {"description": "None of the search results can be read any more, or the collection is not "
                                    "readable."},
               422: {"description": "A filter of the criteria is not available in this corpus database."},
               413: {"description": "The question and the first search result do not fit the input limit."}},
)
async def chat_about_search_results(body: SearchChatRequest,
                                    backends: SearchBackends = Depends(get_search_backends),
                                    documents: DocumentRepository = Depends(get_documents),
                                    config: Config = Depends(get_config),
                                    available_filters: SearchFiltersResponse = Depends(get_search_filters),
                                    llm: LlmGateway = Depends(get_llm),
                                    load_summarizer: Callable[[], TemplatedSearchResultsSummarizer] = Depends(
                                        get_summarizer_loader),
                                    rag_registry: RagRegistry = Depends(get_rag_registry),
                                    current_user: User | None = Depends(current_active_optional_user),
                                    budget: AllowanceBudget = Depends(get_allowance_budget),
                                    metrics: ChatMetrics | None = Depends(get_chat_metrics)):
    """
    Streams an answer to ``question`` about the search results ``chunk_ids`` only (#245): the
    search's ranking or the user's selection of it. They are read again under the search's
    ``criteria`` and collection, and those the search could not have returned are left out. A few
    results (``SEARCH_CHAT_WHOLE_MAX_RESULTS``) are sent whole; for more, one planning call chooses
    a search within them or their best-ranked ones, while streaming (#931). Signed-out users may ask
    about public results under the daily AI allowance. The client sends the earlier turns and
    never source text. ``summarize``: the results summary of the first ``MAX_SEARCH_CHAT_RESULTS``
    instead (#651).
    """
    started = perf_counter()
    chat: ChatStrategy
    strategy = STANDARD
    try:
        if body.summarize is not None:
            strategy = SUMMARY
            chat = await service.prepare_search_summary(backends, current_user, body, available_filters,
                                                        load_summarizer)
        elif body.strategy is not None:
            strategy = body.strategy
            retriever, total = await service.search_chunk_retriever(backends, current_user, body, available_filters,
                                                                    config.SEARCH_PASSAGES_LIMIT)
            chat = _chosen(rag_registry, body.strategy, retriever, total, body, config)
        else:
            chat = await service.prepare_search_chat(backends, llm, current_user, body, available_filters,
                                                     documents=documents, settings=search_chat_settings(config),
                                                     max_results=config.SEARCH_PASSAGES_LIMIT)
    except UnavailableFilter as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except LlmInputTooLarge as e:
        raise HTTPException(status_code=413, detail=str(e))
    operation = llm.operation(chat.feature, budget)
    await operation.admit()
    return chat_response(chat, llm, operation, "search", strategy, started, metrics)


@exp_router.post(
    "/api/user_collections/{collection_id}/chat",
    response_class=StreamingResponse,
    responses={**QUOTA_EXHAUSTED_RESPONSES,
               400: {"description": "An unknown search vector or answering configuration (strategy)."},
               404: {"description": "The collection is not readable."}},
)
async def chat_about_collection(collection_id: str, body: CollectionChatRequest,
                                documents: DocumentRepository = Depends(get_documents),
                                collections: UserCollectionRepository = Depends(get_user_collections),
                                tags: TagRepository = Depends(get_tags),
                                backends: SearchBackends = Depends(get_search_backends),
                                config: Config = Depends(get_config),
                                llm: LlmGateway = Depends(get_llm),
                                rag_registry: RagRegistry = Depends(get_rag_registry),
                                current_user: User = Depends(current_active_user),
                                budget: AllowanceBudget = Depends(get_allowance_budget),
                                metrics: ChatMetrics | None = Depends(get_chat_metrics)):
    """
    Streams an answer to ``question`` about the collection (#247), from its passages and facts only:
    one planning call chooses a search within the collection's passages (never other passages of the
    corpus) and the facts to read: its statistics, its tags with their definitions, a list of its
    documents with their metadata. The collection's members are not given to the model. The client
    sends the earlier turns and never source text; there is no summary of a collection.
    """
    started = perf_counter()
    chat: ChatStrategy
    if body.strategy is not None:
        retriever, total = await service.collection_chunk_retriever(collections, backends, current_user,
                                                                    collection_id, body)
        chat = _chosen(rag_registry, body.strategy, retriever, total, body, config)
    else:
        chat = await service.prepare_collection_chat(documents, collections, tags, backends, llm, current_user,
                                                     collection_id, body, collection_chat_settings(config))
    operation = llm.operation(chat.feature, budget)
    await operation.admit()
    return chat_response(chat, llm, operation, "collection", body.strategy or STANDARD, started, metrics)
