import math
import os
from pathlib import Path
from typing import Mapping
from semant_demo.adapters.weaviate.names import CollectionNames


TRUE_VALUES = {"true", "1"}
SCRIPT_PATH = Path(__file__).parent
MAX_QUERY_RESULTS = 10_000
"""Weaviate's default QUERY_MAXIMUM_RESULTS: no query reaches results past offset + limit beyond it."""
MAX_PASSAGES_LIMIT = MAX_QUERY_RESULTS - 1
"""Largest SEARCH_PASSAGES_LIMIT: a passage search ranks one more than the limit, to tell whether
the limit cut the ranking (``search_passages``), so that query stays within MAX_QUERY_RESULTS."""


DEFAULT_SEARCH_HYBRID_ALPHA = 0.75
"""Default of SEARCH_HYBRID_ALPHA (#892): the vector weight of hybrid passage and document search
when a request gives none. 0.75 from the search relevance benchmark preview (#883, Qwen3 with its
query prefix): better across languages than 0.5 and no worse within one; to be confirmed by #730."""


def _list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _unit_float(value: str, name: str, default: float) -> float:
    """The finite number from 0 to 1 in ``value`` (of the setting ``name``); blank: ``default``.
    Anything else stops the configuration, so a mistyped value cannot silently change rankings."""
    raw = value.strip()
    if not raw:
        return default
    try:
        number = float(raw)
    except ValueError:
        number = math.nan
    if not 0 <= number <= 1:  # also false for nan
        raise ValueError(f"{name} must be a number from 0 to 1, not {raw!r}.")
    return number

class Config:
    """Application settings.

    Values are read once, at construction, from ``environ`` (``os.environ`` when
    omitted). Pass an explicit mapping to build isolated settings, e.g. in tests;
    such a ``Config`` does not see the process environment at all.
    """

    def __init__(self, environ: Mapping[str, str] | None = None):
        env = os.environ if environ is None else environ
        self.OPENAI_API_KEY = env.get("OPENAI_API_KEY", "")
        self.OPENAI_API_URL = env.get("OPENAI_API_URL", "https://openrouter.ai/api/v1")

        self.WEAVIATE_HOST = env.get("WEAVIATE_HOST", "localhost")
        self.WEAVIATE_REST_PORT = int(env.get("WEAVIATE_REST_PORT", 8080))
        self.WEAVIATE_GRPC_PORT = int(env.get("WEAVIATE_GRPC_PORT", 50051))

        embedding_service_host = env.get("EMBEDDING_SERVICE_HOST","embedding-service")
        embedding_service_port = env.get("EMBEDDING_SERVICE_PORT",8001)
        self.GEMMA_URL = f"http://{embedding_service_host}:{embedding_service_port}"
        #self.GEMMA_URL = "http://localhost:8001"
        # Search vectors: Weaviate named vectors and their query embedding (features/search/vectors.py).
        # The defaults are the deployed Qwen embedder (#385), as in deploy/.env*.example.
        self.SEARCH_VECTORS_CONFIG = env.get("SEARCH_VECTORS_CONFIG",
                                             str(SCRIPT_PATH / "configs" / "search_vectors_qwen.yaml"))
        # Contextual vector of span annotations (#328, features/annotations/enrichment.py); empty: none.
        self.ANNOTATION_VECTOR_CONFIG = env.get("ANNOTATION_VECTOR_CONFIG",
                                                str(SCRIPT_PATH / "configs" / "annotation_vector_qwen.yaml"))
        # Bearer key of the OpenAI-compatible embedding endpoints of search vectors; empty sends none.
        self.EMBEDDING_API_KEY = env.get("EMBEDDING_API_KEY", "")

        self.PRODUCTION = env.get("PRODUCTION", str(False)).lower() in TRUE_VALUES
        self.PORT = int(env.get("PORT", 8000))
        self.STATIC_PATH = env.get("STATIC_PATH", "./static")
        # Page scans, layout files and thumbnails (#541); empty: no document has pages.
        self.PAGE_ASSETS_DIR = env.get("PAGE_ASSETS_DIR", "")
        self.ALLOWED_ORIGIN = env.get("ALLOWED_ORIGIN", "http://localhost:9000")
        self.LOG_LEVEL = env.get("LOG_LEVEL", "INFO").upper()

        # Only the first URL is used: the default endpoint of Ollama model tiers.
        self.OLLAMA_URLS = env.get("OLLAMA_URLS", "http://localhost:11434").split(",")
        self.SEARCH_SUMMARIZER_CONFIG = env.get("SEARCH_SUMMARIZER_CONFIG", str(SCRIPT_PATH / "configs" / "search_summarizer.yaml"))
        self.DOCUMENT_SUMMARIZER_CONFIG = env.get("DOCUMENT_SUMMARIZER_CONFIG", str(SCRIPT_PATH / "configs" / "document_summarizer.yaml"))
        self.SEARCH_FILTERS_CONFIG = env.get("SEARCH_FILTERS_CONFIG", str(SCRIPT_PATH / "configs" / "search_filters.yaml"))
        # Passage search (POST /api/search/passages, #605): the most ranked passages one search
        # retrieves, page by page; a technical bound, reported in every answer. Weaviate's
        # QUERY_MAXIMUM_RESULTS (default 10000) bounds offset + page size, and so this limit.
        self.SEARCH_PASSAGES_LIMIT = int(env.get("SEARCH_PASSAGES_LIMIT", 1000))
        if not 1 <= self.SEARCH_PASSAGES_LIMIT <= MAX_PASSAGES_LIMIT:
            raise ValueError(f"SEARCH_PASSAGES_LIMIT must be from 1 to {MAX_PASSAGES_LIMIT}.")
        # Documents for a text query (POST /api/search/documents, #607): the most documents
        # matching by metadata, and the most chunks ranked to find the documents matching by text,
        # one search retrieves; technical bounds, reported in every answer. Each query reads one
        # more, within Weaviate's QUERY_MAXIMUM_RESULTS.
        self.SEARCH_DOCUMENTS_METADATA_LIMIT = int(env.get("SEARCH_DOCUMENTS_METADATA_LIMIT", 1000))
        self.SEARCH_DOCUMENTS_CHUNK_LIMIT = int(env.get("SEARCH_DOCUMENTS_CHUNK_LIMIT", 2000))
        for name in ("SEARCH_DOCUMENTS_METADATA_LIMIT", "SEARCH_DOCUMENTS_CHUNK_LIMIT"):
            if not 1 <= getattr(self, name) <= MAX_PASSAGES_LIMIT:
                raise ValueError(f"{name} must be from 1 to {MAX_PASSAGES_LIMIT}.")
        # Hybrid weighting (#892; 1: vector only, 0: BM25 only) of passage search, the chunk ranking
        # of document search and the MCP search tools when a request gives none. Not used by
        # legacy POST /api/search, RAG, the chats or annotation search, which keep their own.
        self.SEARCH_HYBRID_ALPHA = _unit_float(env.get("SEARCH_HYBRID_ALPHA", ""), "SEARCH_HYBRID_ALPHA",
                                               DEFAULT_SEARCH_HYBRID_ALPHA)

        # Document chat (#843, features/chat/document_evidence.py): a document with at most this
        # many chunks in the collection is sent whole (when it fits); otherwise passages chosen
        # for the question, up to the evidence budget. The history has its own budget.
        self.DOCUMENT_CHAT_WHOLE_MAX_CHUNKS = int(env.get("DOCUMENT_CHAT_WHOLE_MAX_CHUNKS", 100))
        self.DOCUMENT_CHAT_EVIDENCE_TOKENS = int(env.get("DOCUMENT_CHAT_EVIDENCE_TOKENS", 10000))
        self.DOCUMENT_CHAT_HISTORY_TOKENS = int(env.get("DOCUMENT_CHAT_HISTORY_TOKENS", 8000))
        for name, low, high in (("DOCUMENT_CHAT_WHOLE_MAX_CHUNKS", 0, 200),
                                ("DOCUMENT_CHAT_EVIDENCE_TOKENS", 1000, 40000),
                                ("DOCUMENT_CHAT_HISTORY_TOKENS", 0, 40000)):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name} must be from {low} to {high}.")

        # Search chat (#245, #931, features/chat/results_evidence.py): at most this many results (or
        # selected results) are sent whole; a question about more searches within them, up to the
        # evidence budget. The history has its own budget then.
        self.SEARCH_CHAT_WHOLE_MAX_RESULTS = int(env.get("SEARCH_CHAT_WHOLE_MAX_RESULTS", 20))
        self.SEARCH_CHAT_EVIDENCE_TOKENS = int(env.get("SEARCH_CHAT_EVIDENCE_TOKENS", 10000))
        self.SEARCH_CHAT_HISTORY_TOKENS = int(env.get("SEARCH_CHAT_HISTORY_TOKENS", 8000))
        for name, low, high in (("SEARCH_CHAT_WHOLE_MAX_RESULTS", 1, 100),
                                ("SEARCH_CHAT_EVIDENCE_TOKENS", 1000, 40000),
                                ("SEARCH_CHAT_HISTORY_TOKENS", 0, 40000)):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name} must be from {low} to {high}.")

        # Collection chat (#247, features/chat/collection_evidence.py): passages found within the
        # collection and the collection facts the plan asks for, up to the evidence budget (the facts
        # at most half of it beside a search). The history has its own budget.
        self.COLLECTION_CHAT_EVIDENCE_TOKENS = int(env.get("COLLECTION_CHAT_EVIDENCE_TOKENS", 10000))
        self.COLLECTION_CHAT_HISTORY_TOKENS = int(env.get("COLLECTION_CHAT_HISTORY_TOKENS", 8000))
        for name, low, high in (("COLLECTION_CHAT_EVIDENCE_TOKENS", 1000, 40000),
                                ("COLLECTION_CHAT_HISTORY_TOKENS", 0, 40000)):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name} must be from {low} to {high}.")

        # The Chat assistant's Standard strategy (#991, features/chat/corpus_evidence.py): passages
        # found in the public documents, up to the evidence budget. The history has its own budget.
        self.ASSISTANT_CHAT_EVIDENCE_TOKENS = int(env.get("ASSISTANT_CHAT_EVIDENCE_TOKENS", 10000))
        self.ASSISTANT_CHAT_HISTORY_TOKENS = int(env.get("ASSISTANT_CHAT_HISTORY_TOKENS", 8000))
        for name, low, high in (("ASSISTANT_CHAT_EVIDENCE_TOKENS", 1000, 40000),
                                ("ASSISTANT_CHAT_HISTORY_TOKENS", 0, 40000)):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name} must be from {low} to {high}.")

        # Public read-only MCP endpoint at /mcp (#635, docs/MCP.md); off unless enabled.
        self.MCP_ENABLED = env.get("MCP_ENABLED", str(False)).lower() in TRUE_VALUES
        # Host and Origin header values the endpoint accepts besides the loopback ones and
        # ALLOWED_ORIGIN (and its host): comma-separated, ``host:*`` / ``scheme://host:*`` for any port.
        self.MCP_ALLOWED_HOSTS = _list(env.get("MCP_ALLOWED_HOSTS", ""))
        self.MCP_ALLOWED_ORIGINS = _list(env.get("MCP_ALLOWED_ORIGINS", ""))
        # Seconds one tool call may take, and the most search tool calls running at once.
        self.MCP_TOOL_TIMEOUT_SECONDS = float(env.get("MCP_TOOL_TIMEOUT_SECONDS", 30.0))
        self.MCP_MAX_CONCURRENT_SEARCHES = int(env.get("MCP_MAX_CONCURRENT_SEARCHES", 4))
        if self.MCP_TOOL_TIMEOUT_SECONDS <= 0 or self.MCP_MAX_CONCURRENT_SEARCHES < 1:
            raise ValueError("MCP_TOOL_TIMEOUT_SECONDS must be positive and MCP_MAX_CONCURRENT_SEARCHES at least 1.")

        self.GOOGLE_API_KEY = env.get("GOOGLE_API_KEY", "")

        # Server-side model tiers and the tiers each feature may use (adapters/llm/models.py).
        self.LLM_MODELS_CONFIG = env.get("LLM_MODELS_CONFIG", str(SCRIPT_PATH / "configs" / "llm_models.yaml"))
        # Timeout (seconds) and SDK retries of one provider request of the LLM gateway.
        self.LLM_TIMEOUT_SECONDS = float(env.get("LLM_TIMEOUT_SECONDS", 120.0))
        self.LLM_MAX_RETRIES = int(env.get("LLM_MAX_RETRIES", 1))
        # Most recent RAG history messages sent to the model; older ones are left out.
        self.RAG_HISTORY_LIMIT = int(env.get("RAG_HISTORY_LIMIT", 20))

        # Read aloud (#350): the allowed speech models and voices (features/tts/catalog.py), the
        # timeout of one synthesis request, the longest segment synthesized at once (the first
        # of a playback is shorter, for a quick start) and the key of the text fingerprints in
        # speech telemetry (derived from JWT_SECRET when unset).
        self.TTS_MODELS_CONFIG = env.get("TTS_MODELS_CONFIG", str(SCRIPT_PATH / "configs" / "tts_models.yaml"))
        self.TTS_TIMEOUT_SECONDS = float(env.get("TTS_TIMEOUT_SECONDS", 60.0))
        self.TTS_SEGMENT_CHARS = int(env.get("TTS_SEGMENT_CHARS", 600))
        self.TTS_FIRST_SEGMENT_CHARS = int(env.get("TTS_FIRST_SEGMENT_CHARS", 250))
        self.TTS_FINGERPRINT_KEY = env.get("TTS_FINGERPRINT_KEY", "")
        if self.TTS_TIMEOUT_SECONDS <= 0 or not 50 <= self.TTS_FIRST_SEGMENT_CHARS <= self.TTS_SEGMENT_CHARS <= 4000:
            raise ValueError("TTS_TIMEOUT_SECONDS must be positive and "
                             "50 <= TTS_FIRST_SEGMENT_CHARS <= TTS_SEGMENT_CHARS <= 4000.")

        # Daily LLM allowances (features/quota): USD-equivalent estimates per UTC calendar day,
        # separately for guests (anonymous cookie) and signed-in accounts. Not a bill.
        self.LLM_QUOTA_GUEST_DAILY_USD = float(env.get("LLM_QUOTA_GUEST_DAILY_USD", 0.25))
        self.LLM_QUOTA_ACCOUNT_DAILY_USD = float(env.get("LLM_QUOTA_ACCOUNT_DAILY_USD", 1.00))
        # Share of the allowance used from which the quota status reports near_limit.
        self.LLM_QUOTA_NEAR_LIMIT_RATIO = float(env.get("LLM_QUOTA_NEAR_LIMIT_RATIO", 0.8))
        # Lifetime of the guest identity cookie; clearing the cookie starts a new guest allowance.
        self.LLM_QUOTA_GUEST_COOKIE_DAYS = int(env.get("LLM_QUOTA_GUEST_COOKIE_DAYS", 30))
        # Send the guest cookie only over HTTPS; default: whether ALLOWED_ORIGIN is https.
        secure = env.get("LLM_QUOTA_GUEST_COOKIE_SECURE")
        self.LLM_QUOTA_GUEST_COOKIE_SECURE = (self.ALLOWED_ORIGIN.lower().startswith("https://") if secure is None
                                              else secure.lower() in TRUE_VALUES)

        # SQL db
        # Default is relative to the backend working directory.
        self.SQL_DB_URL = env.get("SQL_DB_URL", "sqlite+aiosqlite:///tasks.db")

        # app feedback delivery
        self.FEEDBACK_WEBHOOK_URL = env.get("FEEDBACK_WEBHOOK_URL", "")
        # An empty value (as in the deploy .env templates) means the default path.
        self.FEEDBACK_LOG_PATH = env.get("FEEDBACK_LOG_PATH") or str(SCRIPT_PATH / "feedback.log.jsonl")

        # Auth – override JWT_SECRET in production with a strong random value
        self.JWT_SECRET = env.get("JWT_SECRET", "CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_SECRET")
        
        # Topicer (AI assistance / tag proposal service)
        self.TOPICER_URL = env.get("TOPICER_URL", "http://topicer:8089")
        self.TOPICER_CONFIG_NAME = env.get("TOPICER_CONFIG_NAME", "llm-openrouter")
        self.TOPICER_TIMEOUT = float(env.get("TOPICER_TIMEOUT", 600.0))
        # Most candidate chunks optimized suggestions send to Topicer per tag (semANT's policy, #792).
        self.TOPICER_MAX_CHUNKS_PER_TAG = int(env.get("TOPICER_MAX_CHUNKS_PER_TAG", 40))
        # Daily-allowance reservation (USD-equivalent) for one Topicer chunk evaluation: a
        # thorough chunk, an optimized candidate chunk or a selection chunk.
        self.TOPICER_RESERVE_USD_PER_CHUNK = float(env.get("TOPICER_RESERVE_USD_PER_CHUNK", 0.005))

        # Annotation tenants (#327): the backend records when each collection's annotation
        # tenant was last used (at most once per this many seconds per process; long
        # operations repeat it), so that ``maintenance.annotation_tenants`` deactivates
        # only idle tenants. Deactivation stays off until it is enabled explicitly
        # (after the active/inactive backup and restore rehearsal, docs/DATA_MAINTENANCE.md).
        self.ANNOTATION_TENANT_TOUCH_SECONDS = float(env.get("ANNOTATION_TENANT_TOUCH_SECONDS", 60.0))
        self.ANNOTATION_TENANT_IDLE_SECONDS = float(env.get("ANNOTATION_TENANT_IDLE_SECONDS", 3600.0))
        self.ANNOTATION_TENANT_DEACTIVATION_ENABLED = (
            env.get("ANNOTATION_TENANT_DEACTIVATION_ENABLED", str(False)).lower() in TRUE_VALUES)

        # Span discussion chat; its model is the span_chat feature's tier (LLM_MODELS_CONFIG).
        self.SPAN_CHAT_TEMPERATURE = float(env.get("SPAN_CHAT_TEMPERATURE", 0.4))
        self.SPAN_CHAT_MAX_TOKENS = int(env.get("SPAN_CHAT_MAX_TOKENS", 1024))
        # Number of characters of surrounding chunk text to include before/after
        # the span when building the assistant context.
        self.SPAN_CHAT_CONTEXT_CHARS = int(env.get("SPAN_CHAT_CONTEXT_CHARS", 1500))
        # Cap on the number of user/assistant messages kept from history
        # (system + context + last N exchanges).
        self.SPAN_CHAT_HISTORY_LIMIT = int(env.get("SPAN_CHAT_HISTORY_LIMIT", 20))

        # Annotation-set discussion (#978); its model is the annotation_chat feature's tier.
        self.ANNOTATION_CHAT_TEMPERATURE = float(env.get("ANNOTATION_CHAT_TEMPERATURE", 0.3))
        self.ANNOTATION_CHAT_MAX_TOKENS = int(env.get("ANNOTATION_CHAT_MAX_TOKENS", 1536))
        # Evidence of one turn: characters of the annotation block, annotations at most, and stored
        # context characters on each side of an annotation. A larger set is sampled (and disclosed).
        self.ANNOTATION_CHAT_INPUT_CHARS = int(env.get("ANNOTATION_CHAT_INPUT_CHARS", 40000))
        self.ANNOTATION_CHAT_MAX_ANNOTATIONS = int(env.get("ANNOTATION_CHAT_MAX_ANNOTATIONS", 150))
        self.ANNOTATION_CHAT_CONTEXT_CHARS = int(env.get("ANNOTATION_CHAT_CONTEXT_CHARS", 160))
        # Characters of one annotation's text at most; longer texts are shortened visibly.
        self.ANNOTATION_CHAT_TEXT_CHARS = int(env.get("ANNOTATION_CHAT_TEXT_CHARS", 4000))
        self.ANNOTATION_CHAT_HISTORY_LIMIT = int(env.get("ANNOTATION_CHAT_HISTORY_LIMIT", 12))
        # Characters of that history at most (newest first), so a turn fits the feature's input limit.
        self.ANNOTATION_CHAT_HISTORY_CHARS = int(env.get("ANNOTATION_CHAT_HISTORY_CHARS", 24000))

        # Session-only quality check of an annotation set (#980); its model is the annotation_check
        # feature's tier. One run checks at most MAX_ANNOTATIONS (more need a bound or a sample), in
        # batches of BATCH_SIZE, each one model call admitted against the daily allowance.
        self.ANNOTATION_CHECK_TEMPERATURE = float(env.get("ANNOTATION_CHECK_TEMPERATURE", 0.0))
        self.ANNOTATION_CHECK_MAX_TOKENS = int(env.get("ANNOTATION_CHECK_MAX_TOKENS", 2048))
        self.ANNOTATION_CHECK_MAX_ANNOTATIONS = int(env.get("ANNOTATION_CHECK_MAX_ANNOTATIONS", 200))
        self.ANNOTATION_CHECK_BATCH_SIZE = int(env.get("ANNOTATION_CHECK_BATCH_SIZE", 20))
        self.ANNOTATION_CHECK_CONTEXT_CHARS = int(env.get("ANNOTATION_CHECK_CONTEXT_CHARS", 160))
        self.ANNOTATION_CHECK_TEXT_CHARS = int(env.get("ANNOTATION_CHECK_TEXT_CHARS", 1500))

        # Corpus overview (#254): seconds a computed overview is served before it is computed again.
        self.CORPUS_OVERVIEW_MAX_AGE = float(env.get("CORPUS_OVERVIEW_MAX_AGE", 600.0))

        # path to rag configs
        default_config_path = SCRIPT_PATH / "configs" / "rag" / "demo_configs"
        self.RAG_CONFIGS_PATH = env.get("RAG_CONFIGS_PATH", str(default_config_path))

        # OpenTelemetry - disabled by default so local/test runs never try to reach a collector
        self.OTEL_ENABLED = env.get("OTEL_ENABLED", str(False)).lower() in TRUE_VALUES
        self.OTEL_EXPORTER_OTLP_ENDPOINT = env.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://lgtm:4318")
        self.OTEL_EXPORTER_OTLP_LOGS_PATH = env.get("OTEL_EXPORTER_OTLP_LOGS_PATH", "/v1/logs")
        self.OTEL_EXPORTER_OTLP_TRACES_PATH = env.get("OTEL_EXPORTER_OTLP_TRACES_PATH", "/v1/traces")
        self.OTEL_EXPORTER_OTLP_METRICS_PATH = env.get("OTEL_EXPORTER_OTLP_METRICS_PATH", "/v1/metrics")
        self.OTEL_METRIC_EXPORT_INTERVAL_MS = int(env.get("OTEL_METRIC_EXPORT_INTERVAL_MS", 10000))
        self.OTEL_SERVICE_NAME = env.get("OTEL_SERVICE_NAME", "semant-demo-backend")
        self.DEPLOYMENT_ENVIRONMENT = env.get("DEPLOYMENT_ENVIRONMENT", "unknown")

        self.collectionNames = CollectionNames(
            chunks_collection_name = "Chunks",
            tag_collection_name = "Tag",
            user_collection_name = "UserCollection",
            document_collection_name= "Documents",
            span_collection_name = "Span",
            annotation_collection_name = "Annotation",
            entity_collection_name = "Entity",
            mention_collection_name = "Mention",
            entity_import_collection_name = "EntityImport",
            user_collection_link_name = "userCollection",
            tag_to_user_collection_link_name= "tagToUserCollection",
        )

config = Config()
