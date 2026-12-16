from fastapi import HTTPException
from starlette.requests import HTTPConnection

from semant_demo.adapters.filesystem.page_assets import PageAssetStore
from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.adapters.sql.ai_runs import AiRunRepository
from semant_demo.adapters.sql.saved_selections import SavedSelectionRepository
from semant_demo.adapters.sql.quota import QuotaLedger
from semant_demo.adapters.sql.users import UserLookup
from semant_demo.adapters.llm.gateway import FeatureChat, LlmGateway
from semant_demo.adapters.topicer.client import TopicerClient
from semant_demo.adapters.weaviate.analytics import CorpusAnalyticsRepository
from semant_demo.adapters.weaviate.entities import EntityRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.tags import TagRepository
from semant_demo.adapters.weaviate.text_upload import TextUploadRepository
from semant_demo.bootstrap import AppResources, WeaviateRepositories
from semant_demo.config import Config
from semant_demo.features.analytics.service import OverviewCache
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.documents.asset_access import AssetSigner
from semant_demo.features.attributes.service import AttributeStore
from semant_demo.features.saved_selections.service import SavedSelectionStore
from semant_demo.features.quota.service import QuotaPolicy
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.search.vectors import SearchVectors
from semant_demo.features.tts.service import SpeechService
from semant_demo.features.rag.registry import RagRegistry

from sqlalchemy.ext.asyncio import AsyncSession
from typing import AsyncGenerator, Callable

#summarizer
from semant_demo.features.summarization.document import TemplatedDocumentSummarizer
from semant_demo.features.summarization.templated import TemplatedSearchResultsSummarizer


def get_resources(connection: HTTPConnection) -> AppResources:
    # Resources exist only while the application lifespan is running.
    resources = getattr(connection.app.state, "resources", None)
    if resources is None:
        raise HTTPException(status_code=503, detail="Application is not started.")
    return resources

def get_config(connection: HTTPConnection) -> Config:
    return connection.app.state.config

async def get_async_session(connection: HTTPConnection) -> AsyncGenerator[AsyncSession, None]:
    async with get_resources(connection).session_maker() as session:
        yield session

async def get_user_lookup(connection: HTTPConnection) -> AsyncGenerator[UserLookup, None]:
    async with get_resources(connection).session_maker() as session:
        yield UserLookup(session)

def _weaviate(connection: HTTPConnection) -> WeaviateRepositories:
    # Connected at startup (bootstrap); never opened from a request.
    weaviate = get_resources(connection).weaviate
    if weaviate is None:
        raise HTTPException(status_code=503, detail="Application is not started.")
    return weaviate

def get_page_assets(connection: HTTPConnection) -> PageAssetStore:
    """The page asset store (``PAGE_ASSETS_DIR``; none configured: no document has pages)."""
    return PageAssetStore(get_config(connection).PAGE_ASSETS_DIR or None)

def get_asset_signer(connection: HTTPConnection) -> AssetSigner:
    """Signs the page-asset URLs of documents read through a collection (#279)."""
    return AssetSigner(get_config(connection).JWT_SECRET)

async def get_documents(connection: HTTPConnection) -> DocumentRepository:
    return _weaviate(connection).documents

async def get_tags(connection: HTTPConnection) -> TagRepository:
    return _weaviate(connection).tags

async def get_user_collections(connection: HTTPConnection) -> UserCollectionRepository:
    return _weaviate(connection).user_collections

async def get_text_upload_store(connection: HTTPConnection) -> TextUploadRepository:
    """The writes of the text document upload (#785)."""
    return TextUploadRepository(_weaviate(connection).client, get_config(connection).collectionNames)

async def get_entities(connection: HTTPConnection) -> EntityRepository:
    """Entities and their located mentions (#944)."""
    return _weaviate(connection).entities

async def get_corpus_analytics(connection: HTTPConnection) -> CorpusAnalyticsRepository:
    return _weaviate(connection).analytics

def get_corpus_overview_cache(connection: HTTPConnection) -> OverviewCache:
    return get_resources(connection).corpus_overview

async def get_annotation_store(connection: HTTPConnection) -> AnnotationStore:
    weaviate = _weaviate(connection)
    resources = get_resources(connection)
    return AnnotationStore(collections=weaviate.user_collections, tags=weaviate.tags, spans=weaviate.spans,
                           documents=weaviate.documents,
                           activity=resources.tenant_activity, enrichment=resources.annotation_enrichment)

def get_ai_run_history(connection: HTTPConnection) -> AiRunRepository:
    return get_resources(connection).ai_runs


def get_attribute_definitions(connection: HTTPConnection) -> AttributeRepository:
    return get_resources(connection).attributes

async def get_attribute_store(connection: HTTPConnection) -> AttributeStore:
    return AttributeStore(definitions=get_resources(connection).attributes,
                          annotations=await get_annotation_store(connection))

def get_saved_selections(connection: HTTPConnection) -> SavedSelectionRepository:
    return get_resources(connection).saved_selections

async def get_saved_selection_store(connection: HTTPConnection) -> SavedSelectionStore:
    return SavedSelectionStore(collections=_weaviate(connection).user_collections,
                               selections=get_resources(connection).saved_selections)

async def get_search_backends(connection: HTTPConnection) -> SearchBackends:
    weaviate = _weaviate(connection)
    return SearchBackends(chunks=weaviate.search, collections=weaviate.user_collections,
                          vectors=get_resources(connection).search_vectors)

def get_search_vectors(connection: HTTPConnection) -> SearchVectors:
    return get_resources(connection).search_vectors

def get_quota_ledger(connection: HTTPConnection) -> QuotaLedger:
    return get_resources(connection).quota_ledger

def get_quota_policy(connection: HTTPConnection) -> QuotaPolicy:
    return get_resources(connection).quota_policy

def get_topicer(connection: HTTPConnection) -> TopicerClient:
    return get_resources(connection).topicer

def get_span_chat(connection: HTTPConnection) -> FeatureChat:
    return get_resources(connection).span_chat

def get_annotation_chat(connection: HTTPConnection) -> FeatureChat:
    return get_resources(connection).annotation_chat

def get_annotation_check(connection: HTTPConnection) -> FeatureChat:
    return get_resources(connection).annotation_check

def get_llm(connection: HTTPConnection) -> LlmGateway:
    return get_resources(connection).llm

def get_speech(connection: HTTPConnection) -> SpeechService:
    speech = get_resources(connection).speech
    if speech is None:
        raise HTTPException(status_code=503, detail="Application is not started.")
    return speech

def get_chat_metrics(connection: HTTPConnection):
    """The app's OpenTelemetry (``features/chat/telemetry.ChatMetrics``), None when telemetry is off."""
    return connection.app.state.telemetry

async def get_summarizer(connection: HTTPConnection) -> TemplatedSearchResultsSummarizer:
    return get_resources(connection).get_summarizer()

def get_summarizer_loader(connection: HTTPConnection) -> Callable[[], TemplatedSearchResultsSummarizer]:
    """Loads the search summarizer when called: in Search chat only a summary request needs it
    (#651), after its access checks, so its configuration cannot fail a question or a denial."""
    return get_resources(connection).get_summarizer

def get_document_summarizer_loader(connection: HTTPConnection) -> Callable[[], TemplatedDocumentSummarizer]:
    """Loads the document summarizer when called: only a summary request needs it (#651), after its
    access checks, so its configuration cannot fail a document chat question or a denial."""
    return get_resources(connection).get_document_summarizer

def get_rag_registry(connection: HTTPConnection) -> RagRegistry:
    return get_resources(connection).rag


def get_search_filters(connection: HTTPConnection):
    from semant_demo.features.search.filters import load_search_filters_config
    return load_search_filters_config(get_config(connection).SEARCH_FILTERS_CONFIG)


def get_chunk_vocabulary(connection: HTTPConnection):
    """The values chunk filters may select (``ChunkVocabulary``), from the configured search
    filters, for the document-level operations (browsing, Analytics)."""
    from semant_demo.features.search.filters import chunk_vocabulary
    return chunk_vocabulary(get_search_filters(connection))
