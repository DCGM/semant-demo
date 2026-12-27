"""Search use cases: authorized chunk retrieval and optional summaries.

``retrieve`` checks access, normalizes the request into a neutral ``ChunkQuery``, embeds
the query for vector/hybrid search with the embedder of the selected (or default) search
vector (``vectors.py``) and runs it through the search adapter against that vector. RAG
uses it directly, without summaries, through ``scoped.PublicCorpusRetriever``. ``search`` adds the optional summaries; when some or
all of them fail, the retrieved hits are still returned, with a warning. The summaries are
one AI operation admitted against the caller's daily allowance; when it has no room, they
are skipped and the hits are returned with a quota warning, never a 429.

Access (ADR 0007, #279): a ``user_collection_id`` needs read access to that collection; then
the chunks of its documents are eligible whatever their rights, and any other chunk only when
its document is public. Without one, search covers only public documents, also for a
signed-in user (``ChunkQuery.readable_collection_id``). There is no tag filter (ADR 0013).
Restrictions are applied inside the retrieval query, never by dropping hits afterwards.

Filters: the shared search criteria (``document_filters``, ``chunk_filters``;
``features/documents/criteria.py``) or, for existing clients, the older ``filters`` and
``min_year``/``max_year``/``language`` fields; a request mixing them is refused. Chunk filters
must all hold on the returned chunk (same-chunk), and document filters on its document.

Documents (``search_documents``, #606, #607): the filters decide which documents are eligible
(chunk filters per dimension, on the documents' chunk-value summaries); a text query ranks them,
metadata matches first, then by their best chunk, which need not satisfy the chunk filters.
"""
import asyncio
import logging
import unicodedata
from dataclasses import dataclass, replace
from time import time
from collections.abc import Collection, Sequence
from typing import Any, Protocol
from uuid import UUID

import httpx

from semant_demo.adapters.llm.usage import OperationBudget
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import EntityRecord, EntityRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.adapters.weaviate.search import ChunkSearchRepository
from semant_demo.core.errors import InvalidRequestError, ServiceUnavailableError
from semant_demo.features.quota.schemas import QuotaExhaustedResponse
from semant_demo.features.quota.service import QuotaExhausted
from semant_demo.features.user_collections import access
from semant_demo.features.user_collections.access import Principal
from semant_demo.features.documents import service as document_service
from semant_demo.features.documents.schemas import HitContexts
from semant_demo.features.documents.service import DocumentScope
from semant_demo.features.documents.criteria import (
    MAX_TEXT_QUERY_LENGTH, ChunkFilters, ChunkVocabulary, Condition, DocumentFilters, SearchCriteria, chunk_conditions, document_conditions,
    validate_chunk_filters)
from semant_demo.features.entities.schemas import EntityRef
from semant_demo.features.search.filters import (
    InvalidSearchFilterError, chunk_vocabulary, parse_and_validate_search_filters)
from semant_demo.features.search.schemas import (
    ChunkQuery, DocumentHit, DocumentPassageSearch, DocumentReadRequest, DocumentReadResponse, DocumentRetrieval, DocumentSearchRequest,
    DocumentSearchResponse, FieldCondition, RankedDocument, Op, PassageReadRequest, PassageReadResponse, PassageSearchRequest, PassageSearchResponse,
    SearchFiltersResponse, SearchRequest,
    SearchResponse, SearchResultChunk, SearchType,
)
from semant_demo.features.search.vectors import SearchVector, SearchVectors

logger = logging.getLogger(__name__)

SUMMARY_FAILED_WARNING = "Some titles or summaries could not be generated."
SUMMARY_LIMITED_WARNING = "Titles and result summaries were generated only for the first results."
SUMMARY_QUOTA_WARNING = "Titles and summaries were not generated. "
"""Followed by the ``QuotaExhausted`` message (the reset time)."""

class Summarizer(Protocol):
    """Adds the titles and summaries ``request`` asks for to ``response`` in place
    (``features/summarization``) as one operation admitted by ``budget``; returns the kinds
    of the parts that failed."""

    async def __call__(self, request: SearchRequest, response: SearchResponse,
                       budget: OperationBudget | None = None) -> list[str]: ...


@dataclass(frozen=True)
class SearchBackends:
    """What retrieval needs; built per request from the application's resources."""
    chunks: ChunkSearchRepository
    collections: UserCollectionRepository
    vectors: SearchVectors
    entities: EntityRepository | None = None
    """Names the identities in the answers of passage and document search; None: none are named."""


async def entity_filter_available(backends: SearchBackends) -> bool:
    """Whether searches can be filtered by identity (``ChunkFilters.entities``). True when the store
    cannot be asked now: the filter is then offered, and a search that uses it reports the failure."""
    try:
        return await backends.chunks.lists_entities()
    except Exception as e:
        logger.warning("Could not read whether the store lists identities: %s", type(e).__name__)
        return True


def _refs(ids: Collection[UUID], known: dict[UUID, EntityRecord], selected: Collection[UUID]) -> list[EntityRef]:
    """The identities ``ids`` that exist: the ``selected`` ones first, then by name, ignoring case and
    diacritics."""
    def order(entity: EntityRecord) -> tuple:
        name = "".join(c for c in unicodedata.normalize("NFD", entity.name or "") if unicodedata.category(c) != "Mn")
        return entity.id not in selected, not name, name.casefold(), entity.name or "", str(entity.id)
    return [EntityRef(id=e.id, name=e.name, type=e.type) for e in sorted((known[i] for i in ids if i in known), key=order)]


async def _name_entities(backends: SearchBackends, chunks: Sequence[SearchResultChunk], selected: Collection[UUID],
                         documents: Sequence[DocumentHit] = ()) -> None:
    """Fill in the identities that ``chunks`` and ``documents`` of an answer mention (#996), all of
    them named by one read, so that a result needs no request of its own. The results stand without
    them: a failure is logged and leaves the answer without identities."""
    if backends.entities is None:
        return
    try:
        await _read_and_name(backends, backends.entities, chunks, selected, documents)
    except Exception as e:
        logger.warning("Could not name the identities of search results: %s", type(e).__name__)


async def _read_and_name(backends: SearchBackends, entities: EntityRepository, chunks: Sequence[SearchResultChunk],
                         selected: Collection[UUID], documents: Sequence[DocumentHit]) -> None:
    listed = await backends.chunks.document_entities([d.document.id for d in documents]) if documents else None
    mentioned = {}
    if listed is not None:
        for hit in documents:
            ids = listed.get(hit.document.id, ())
            hit.entity_count = len(ids)
            mentioned[hit.document.id] = [i for i in ids if i in selected]
    wanted = {i for chunk in chunks for i in chunk._entity_ids} | {i for ids in mentioned.values() for i in ids}
    if not wanted or not await entities.available():
        return
    known = await entities.read_entities(sorted(wanted))
    for chunk in chunks:
        chunk.entities = _refs(chunk._entity_ids, known, selected)
    for hit in documents:
        hit.entities = _refs(mentioned.get(hit.document.id, ()), known, selected)


async def retrieve(backends: SearchBackends, user: Principal | None, request: SearchRequest,
                   filter_definitions: SearchFiltersResponse | None = None) -> SearchResponse:
    """Authorized retrieval without summaries.

    ``filter_definitions`` (the configured search filters) validate ``request.chunk_filters``
    and ``request.filters``; without definitions or requested ``filters``, the legacy
    ``min_year``/``max_year``/``language`` fields apply instead. The response echoes the
    request with its criteria filters normalized.
    """
    start = time()
    request, query, vector = await _authorized_query(backends, user, request, filter_definitions)
    hits = await backends.chunks.search(query)
    for hit in hits:
        _show(hit)

    elapsed = time() - start
    log_entry = f"Top {len(hits)} results for “{request.query}”. Retrieved in {elapsed:.2f} seconds:"
    # Content-free: RAG retrieves with the user's (rephrased) question.
    logger.info("Search returned %d results in %.2f s", len(hits), elapsed)
    return SearchResponse(results=hits, search_request=request, time_spent=elapsed, search_log=[log_entry],
                          vector=None if request.type == SearchType.text else vector.id)


async def _authorized_query(backends: SearchBackends, user: Principal | None, request: SearchRequest,
                            filter_definitions: SearchFiltersResponse | None,
                            ) -> tuple[SearchRequest, ChunkQuery, SearchVector]:
    """The request with normalized criteria filters, its neutral query (embedded) and the
    search vector used; access and filters are checked first, before any embedding."""
    request, criteria = criteria_conditions(request, filter_definitions)
    # An unknown vector is refused before any other work, also for text search.
    vector = backends.vectors.resolve(request.vector)
    collection_id = None
    if request.user_collection_id is not None:
        collection_id = (await access.require_collection_read(
            backends.collections, user, request.user_collection_id)).collection_id
    query = ChunkQuery(
        text=request.query,
        mode=request.type,
        limit=request.limit,
        alpha=request.hybrid_search_alpha,
        collection_id=collection_id,
        conditions=() if criteria is not None else tuple(filter_conditions(request, filter_definitions)),
        document_conditions=tuple(criteria[0]) if criteria is not None else (),
        chunk_conditions=tuple(criteria[1]) if criteria is not None else (),
        readable_collection_id=collection_id,
        vector=await _embed(vector, request),
        target_vector=None if request.type == SearchType.text else vector.target_vector,
    )
    return request, query, vector


async def search(backends: SearchBackends, summarizer: Summarizer, user: Principal | None,
                 request: SearchRequest, filter_definitions: SearchFiltersResponse | None = None,
                 budget: OperationBudget | None = None) -> SearchResponse:
    """Retrieval plus the summaries the request asks for.

    When a title or summary cannot be generated (the summarizer reports it and keeps its
    fallback text) or the summarizer fails altogether, the hits and the summaries made so
    far are kept and ``SUMMARY_FAILED_WARNING`` is added. When only the first results got
    titles and summaries (the summarizer's ``results_limit``), ``SUMMARY_LIMITED_WARNING``
    is added. When ``budget`` refuses the summaries (``QuotaExhausted``), none are generated:
    ``quota_exhausted`` is set and ``SUMMARY_QUOTA_WARNING`` added. Retrieval errors propagate.
    """
    start = time()
    response = await retrieve(backends, user, request, filter_definitions)
    try:
        failed = await summarizer(request, response, budget)
    except QuotaExhausted as e:
        failed = []
        response.quota_exhausted = QuotaExhaustedResponse.model_validate(e.body())
        response.warnings.append(SUMMARY_QUOTA_WARNING + str(e))
    except Exception as e:
        logger.error("Search summary generation failed: %s", type(e).__name__)
        failed = ["summarizer"]
    if "results_limit" in failed:
        response.warnings.append(SUMMARY_LIMITED_WARNING)
        failed = [kind for kind in failed if kind != "results_limit"]
    if failed:
        logger.warning("Search summaries failed: %s", ", ".join(sorted(set(failed))))
        response.warnings.append(SUMMARY_FAILED_WARNING)
    response.time_spent = time() - start
    return response


def hybrid_alpha(requested: float | None, default: float) -> float:
    """The hybrid weighting of a passage or document search (#892): ``requested`` when the request
    gives one (0 and 1 included), otherwise ``default``, the configured ``SEARCH_HYBRID_ALPHA``."""
    return default if requested is None else requested


async def search_passages(backends: SearchBackends, user: Principal | None, request: PassageSearchRequest,
                          filter_definitions: SearchFiltersResponse | None, retrieval_limit: int, *,
                          default_alpha: float) -> PassageSearchResponse:
    """A passage search (#605, #611): its ranking, once, and its first page; access, vector
    selection and filter validation as in ``retrieve``. A request without ``hybrid_search_alpha``
    ranks with ``default_alpha`` (``hybrid_alpha``).

    The ranking is the ids of the best ``retrieval_limit`` passages (one more, to tell whether
    the limit cut it), read without properties; only the first ``request.limit`` of them are
    read in full. Later pages are slices of these ids (``read_passages``), never rankings of
    their own: Weaviate's hybrid ranking depends on the limit and hybrid ``offset`` does not
    reach past its first results (measured on 1.40.1), which would skip or repeat passages, and
    ranking again for every page repeats the costliest step. Passages whose chunk is gone or
    has no document by the time they are read are left out of the page.
    """
    start = time()
    criteria = request.criteria
    normalized, query, vector = await _passage_query(
        backends, user, criteria, request.user_collection_id, filter_definitions, limit=retrieval_limit + 1,
        type=request.type, hybrid_search_alpha=hybrid_alpha(request.hybrid_search_alpha, default_alpha),
        vector=request.vector)
    ranked = list(dict.fromkeys(await backends.chunks.ranked_ids(query)))  # each once, in rank order
    bounded = len(ranked) > retrieval_limit
    ranked = ranked[:retrieval_limit]
    read_count = min(request.limit, len(ranked))
    items = await backends.chunks.read_hits(ranked[:read_count], query)
    for item in items:
        _show(item)
    await _name_entities(backends, items, criteria.chunk_filters.entities)
    return PassageSearchResponse(
        ranked_ids=ranked,
        items=items,
        read_count=read_count,
        retrieval_limit=retrieval_limit,
        bounded=bounded,
        total_count=None if bounded else len(ranked),
        criteria=criteria.model_copy(update={"document_filters": normalized.document_filters,
                                             "chunk_filters": normalized.chunk_filters}),
        vector=None if request.type == SearchType.text else vector.id,
        time_spent=time() - start,
    )


async def read_passages(backends: SearchBackends, user: Principal | None, request: PassageReadRequest,
                        filter_definitions: SearchFiltersResponse | None) -> PassageReadResponse:
    """Passages of an earlier passage search by id (#611): a later page of its ``ranked_ids``.

    The ids come from the client, so nothing about them is trusted: access to the collection
    is checked again, the criteria are validated again, and the passages are read under the
    same restrictions (collection, document and same-chunk filters) as the search's ranking.
    An id the search could not have returned, also one of a deleted chunk or one that no
    longer matches, is left out. Nothing is ranked or embedded.
    """
    start = time()
    items = await read_search_hits(backends, user, request.ids, request.criteria, request.user_collection_id,
                                   filter_definitions)
    await _name_entities(backends, items, request.criteria.chunk_filters.entities)
    return PassageReadResponse(items=items, time_spent=time() - start)


async def read_search_hits(backends: SearchBackends, user: Principal | None, ids: Sequence[UUID],
                           criteria: SearchCriteria, user_collection_id: str | None,
                           filter_definitions: SearchFiltersResponse | None) -> list[SearchResultChunk]:
    """The passages among ``ids`` (from a client) that a passage search of ``criteria`` in
    ``user_collection_id`` could return, in the order of ``ids``, each once, with display
    text: access to the collection and the criteria are checked again and the chunks are
    read under the search's own restrictions; the others are left out. Nothing is ranked or
    embedded. Used for a later page of a search (#611) and the Search chat's scope (#245)."""
    unique = list(dict.fromkeys(ids))
    _, query, _ = await _passage_query(backends, user, criteria, user_collection_id, filter_definitions,
                                       limit=max(len(unique), 1), type=SearchType.text)
    items = await backends.chunks.read_hits(unique, query)
    for item in items:
        _show(item)
    return items


async def passage_document_values(backends: SearchBackends, user: Principal | None, ids: list[UUID],
                                  criteria: SearchCriteria, user_collection_id: str | None,
                                  filter_definitions: SearchFiltersResponse | None, properties: list[str],
                                  ) -> tuple[SearchCriteria, list[tuple[UUID, UUID, dict[str, Any]]]]:
    """The passages among ``ids`` that a passage search of ``criteria`` could return, each with
    its document's id and stored ``properties`` (Analytics of the ranked passages, #619), and the
    normalized criteria. As ``read_passages``: the ids come from the client, so access to the
    collection and the criteria are checked again and the chunks are read under the search's own
    restrictions (collection, document and same-chunk filters); the others are left out, in the
    order of ``ids``. No text, vector or ranking."""
    normalized, query, _ = await _passage_query(backends, user, criteria, user_collection_id, filter_definitions,
                                                limit=max(len(ids), 1), type=SearchType.text)
    values = await backends.chunks.document_values(ids, query, properties)
    return criteria.model_copy(update={"document_filters": normalized.document_filters,
                                       "chunk_filters": normalized.chunk_filters}), values


MAX_DOCUMENT_SEARCH_RESULTS = 50
"""Most passages one ``search_document_passages`` returns."""
MAX_DOCUMENT_ORDER_RANGE = 1000
"""Most orders an order range of ``search_document_passages`` spans: the orders are listed in the
query (``>=``/``<=`` on ``order`` would be evaluated over the whole corpus, #376)."""


async def search_document_passages(backends: SearchBackends, scope: DocumentScope, query: str, *,
                                   mode: SearchType = SearchType.hybrid, limit: int = 10, alpha: float = 0.5,
                                   vector: str | None = None, order_range: tuple[int, int] | None = None,
                                   ) -> DocumentPassageSearch:
    """The ``limit`` passages of one document scope (``document_service.document_scope``: a public
    document, or the document's chunks in a readable collection) that best match ``query``, best
    first, with display text (#842). ``order_range`` (first, last; inclusive) keeps only those
    chunk orders. The scope and its access rule are applied inside the retrieval query, before
    ranking. No LLM call; vector and hybrid search embed the query."""
    if not query.strip() or len(query) > MAX_TEXT_QUERY_LENGTH:
        raise InvalidRequestError(f"query must be 1 to {MAX_TEXT_QUERY_LENGTH} characters")
    if not 1 <= limit <= MAX_DOCUMENT_SEARCH_RESULTS:
        raise InvalidRequestError(f"limit must be between 1 and {MAX_DOCUMENT_SEARCH_RESULTS}")
    if not 0 <= alpha <= 1:
        raise InvalidRequestError("alpha must be between 0 and 1")
    conditions: tuple[FieldCondition, ...] = ()
    if order_range is not None:
        first, last = order_range
        if not 0 <= first <= last <= document_service.MAX_ORDER or last - first + 1 > MAX_DOCUMENT_ORDER_RANGE:
            raise InvalidRequestError(
                f"The order range must start at 0 or later, end at or after its start, at most at "
                f"{document_service.MAX_ORDER}, and span at most {MAX_DOCUMENT_ORDER_RANGE} orders")
        conditions = (FieldCondition("order", Op.contains_any, list(range(first, last + 1))),)
    resolved = backends.vectors.resolve(vector)  # an unknown vector is refused, also for text search
    chunk_query = ChunkQuery(
        text=query, mode=mode, limit=limit + 1, alpha=alpha, collection_id=scope.collection_id,
        document_id=scope.document_id, conditions=conditions, readable_collection_id=scope.collection_id,
        vector=await _embed_scoped_query(resolved, mode, query),
        target_vector=None if mode == SearchType.text else resolved.target_vector)
    ranked = await backends.chunks.search(chunk_query)
    hits: dict[UUID, SearchResultChunk] = {}
    for hit in ranked:  # each once, best rank kept
        hits.setdefault(hit.id, hit)
    for hit in hits.values():
        _show(hit)
    # Duplicates count towards ``limit + 1``, so a cut is never missed (as ``candidates``).
    return DocumentPassageSearch(hits=list(hits.values())[:limit], bounded=len(ranked) > limit,
                                 vector=None if mode == SearchType.text else resolved.id)


@dataclass(frozen=True)
class ResultsScope:
    """The passages of one passage search that a caller may read (#846, #930): the ids the client
    names as the search's results (its ranked ids, or a selection of them), kept only where they
    pass the search's own restrictions (access, collection, document and same-chunk filters). The
    ids are not checked against the search's text query (as for Analytics of a ranked result, #619):
    a client that sends other ids reaches only passages it may read under the same filters anyway.
    Build it only with ``results_scope``; every search and result read through it stays among
    ``chunk_ids`` and within the restrictions."""
    chunk_ids: frozenset[UUID]
    restrictions: ChunkQuery
    """The search's authorized query limited to ``chunk_ids``; its text, mode and limit do not apply."""
    vector: SearchVector
    """The search vector a query in the scope is embedded with: the search's own."""
    user: Principal | None = None
    """The caller whose access ``results_scope`` checked; neighbours are read with the same access."""


async def results_scope(backends: SearchBackends, user: Principal | None, chunk_ids: Sequence[UUID | str],
                        criteria: SearchCriteria, user_collection_id: str | None,
                        filter_definitions: SearchFiltersResponse | None, vector: str | None,
                        max_results: int) -> ResultsScope:
    """The scope of a passage search's results ``chunk_ids`` (from the client, at most
    ``max_results``: ``SEARCH_PASSAGES_LIMIT``; ids as text are read as UUIDs, others ignored). As for a later page of the search
    (``read_search_hits``), nothing about them is trusted: access to the collection and the criteria
    are checked again, and every search within the scope and every result read is limited to the ids
    *and* the search's restrictions: an id outside the collection, of a passage the caller may not
    read or one that fails the filters is never searched or read as a result. Whether an id matches
    the search's text query is not checked (``ResultsScope``). The neighbours of a result are the exception (user decision, #930): they are read
    from the result's document scope as its context, whether or not they are results or match the
    chunk filters (``read_result_contexts``). Nothing is ranked or embedded here. Raises
    ``InvalidRequestError`` without ids or with too many, and the search's own errors (collection
    access, invalid filters, an unknown vector)."""
    if len(chunk_ids) > max_results:
        raise InvalidRequestError(f"A search's results are 1 to {max_results} passages")
    ids = frozenset(i for i in map(document_service.uuid_or_none, chunk_ids) if i is not None)
    if not 1 <= len(ids) <= max_results:
        raise InvalidRequestError(f"A search's results are 1 to {max_results} passages")
    _, query, resolved = await _passage_query(backends, user, criteria, user_collection_id, filter_definitions,
                                              limit=len(ids), type=SearchType.text, vector=vector)
    return ResultsScope(chunk_ids=ids, restrictions=replace(query, text="", vector=None, target_vector=None,
                                                             chunk_ids=ids), vector=resolved, user=user)


async def search_result_passages(backends: SearchBackends, scope: ResultsScope, query: str, *,
                                 mode: SearchType = SearchType.hybrid, limit: int = 10, alpha: float = 0.5,
                                 ) -> list[UUID]:
    """The ids of the ``limit`` passages of ``scope`` that best match ``query``, best first (#930):
    the ranking runs only over the scope's ids, within the search's restrictions, so it never reaches
    another passage of the corpus. No LLM call; vector and hybrid search embed the query with the
    search's vector. There is no keyword fallback when the embedding fails (user decision for the
    document chat, #843): the caller reports the search as unavailable."""
    return await _rank_within(backends, scope.restrictions, scope.vector, query, mode, limit, alpha)


async def _rank_within(backends: SearchBackends, restrictions: ChunkQuery, vector: SearchVector, query: str,
                       mode: SearchType, limit: int, alpha: float, hyde: bool = False) -> list[UUID]:
    """The ids of the ``limit`` chunks within ``restrictions`` that best match ``query``, best first,
    embedded with ``vector`` (``search_result_passages``, ``search_scope_passages``,
    ``search_within``); ``hyde``: ``query`` is a hypothetical passage, embedded as a document."""
    if not query.strip() or len(query) > MAX_TEXT_QUERY_LENGTH:
        raise InvalidRequestError(f"query must be 1 to {MAX_TEXT_QUERY_LENGTH} characters")
    if not 1 <= limit <= MAX_DOCUMENT_SEARCH_RESULTS:
        raise InvalidRequestError(f"limit must be between 1 and {MAX_DOCUMENT_SEARCH_RESULTS}")
    if not 0 <= alpha <= 1:
        raise InvalidRequestError("alpha must be between 0 and 1")
    chunk_query = replace(restrictions, text=query, mode=mode, limit=limit, alpha=alpha,
                          vector=await _embed_scoped_query(vector, mode, query, hyde=hyde),
                          target_vector=None if mode == SearchType.text else vector.target_vector)
    return list(dict.fromkeys(await backends.chunks.ranked_ids(chunk_query)))[:limit]


async def read_result_contexts(documents: DocumentRepository, backends: SearchBackends, scope: ResultsScope, chunk_ids: Sequence[UUID | str], before: int, after: int,
                               max_chars: int | None = None) -> HitContexts:
    """The passages of ``scope`` among ``chunk_ids`` (priority order) with up to ``before``/``after``
    neighbouring chunks each, within ``max_chars`` (``read_scoped_hit_contexts``; #930). A
    neighbour is read from the passage's document as context although it need not be one of the
    results nor match the chunk filters (user decision, #930): it belongs to its passage, whose
    results are the ``anchor_chunk_ids``. Neighbours come from the document's scope for the search's
    collection (``document_scopes``: only the collection's chunks of the document, or a public
    document's chunks). Ids outside the scope, gone or no longer matching are ``omitted_chunk_ids``;
    ids that are not UUIDs (e.g. a garbled citation) are ignored.

    A result is read only when its *document* is in the search's collection, while the search
    selects chunks by their own link to the collection. The two agree unless adding a chunk to the
    collection linked the chunk but not its document (a partial write, ``add_chunk``): such a result
    is omitted rather than read without the document's check (fail closed)."""
    document_service.check_context_request(len(chunk_ids), before, after, max_chars)
    requested = list(dict.fromkeys(i for i in map(document_service.uuid_or_none, chunk_ids) if i is not None))
    wanted = [chunk_id for chunk_id in requested if chunk_id in scope.chunk_ids]
    return await _contexts_within(documents, backends, scope.user, scope.restrictions, requested, wanted,
                                  before, after, max_chars)


async def _contexts_within(documents: DocumentRepository, backends: SearchBackends, user: Principal | None,
                           restrictions: ChunkQuery, requested: Sequence[UUID], wanted: Sequence[UUID],
                           before: int, after: int, max_chars: int | None) -> HitContexts:
    """The chunks ``wanted`` (of ``requested``, priority order) that pass ``restrictions``, each with
    its neighbours from its document's scope for the restrictions' collection, within ``max_chars``;
    the rest of ``requested`` are ``omitted_chunk_ids`` (``read_result_contexts``,
    ``read_scope_contexts``)."""
    located = await backends.chunks.document_values(wanted, restrictions, []) if wanted else []
    document_ids = list(dict.fromkeys(document_id for _, document_id, _ in located))
    scopes = await document_service.document_scopes(documents, backends.collections, user, document_ids,
                                                     restrictions.collection_id) if document_ids else {}
    hits = [(found_scope, chunk_id) for chunk_id, document_id, _ in located
            if (found_scope := scopes[document_id]) is not None]
    found = await document_service.read_scoped_hit_contexts(documents, hits, before, after, max_chars)
    kept = {chunk_id for passage in found.passages for chunk_id in passage.anchor_chunk_ids}
    return found.model_copy(update={"omitted_chunk_ids": [chunk_id for chunk_id in requested
                                                          if chunk_id not in kept]})


@dataclass(frozen=True)
class CollectionScope:
    """The passages of one user collection that a caller may read (#247): its chunks linked to the
    collection, after a read check of the collection. Build it only with ``collection_scope``; every
    search and passage read through it stays among the collection's chunks, never the rest of the
    corpus (no public fallback)."""
    restrictions: ChunkQuery
    """The collection's authorized query (``collection_id``, ``readable_collection_id``); its text,
    mode and limit do not apply."""
    vector: SearchVector
    """The search vector a query in the scope is embedded with."""
    user: Principal | None = None
    """The caller whose access ``collection_scope`` checked; neighbours are read with the same access."""


async def collection_scope(backends: SearchBackends, user: Principal | None, collection_id: str,
                           vector: str | None = None) -> CollectionScope:
    """The scope of the collection ``collection_id`` for ``user``: read access is checked
    (``AuthenticationRequired`` without a user, ``NotFoundError`` for an outsider) and an unknown
    ``vector`` is refused (``InvalidRequestError``) before anything is read or embedded."""
    _, query, resolved = await _passage_query(backends, user, SearchCriteria(), collection_id, None, limit=1,
                                              type=SearchType.text, vector=vector)
    if query.collection_id is None:
        raise InvalidRequestError("A collection scope needs a collection.")
    return CollectionScope(restrictions=replace(query, text="", vector=None, target_vector=None), vector=resolved,
                           user=user)


@dataclass(frozen=True)
class PublicScope:
    """The passages of the public documents (#991): what a guest may read, also for a signed-in
    caller (no collection, no user). Build it only with ``public_scope``; every search and passage
    read through it stays among public documents' chunks."""
    restrictions: ChunkQuery
    """The public authorized query (no collection); its text, mode and limit do not apply."""
    vector: SearchVector
    """The search vector a query in the scope is embedded with."""
    user: None = None
    """Nobody: neighbours are read without the caller's rights."""


async def public_scope(backends: SearchBackends, vector: str | None = None) -> PublicScope:
    """The scope of the public documents; an unknown ``vector`` is refused (``InvalidRequestError``)
    before anything is read or embedded."""
    _, query, resolved = await _passage_query(backends, None, SearchCriteria(), None, None, limit=1,
                                              type=SearchType.text, vector=vector)
    return PublicScope(restrictions=replace(query, text="", vector=None, target_vector=None), vector=resolved)


PassageScope = CollectionScope | PublicScope
"""A scope searched and read whole: a user collection (#247) or the public documents (#991)."""


async def search_scope_passages(backends: SearchBackends, scope: PassageScope, query: str, *,
                                mode: SearchType = SearchType.hybrid, limit: int = 10, alpha: float = 0.5,
                                ) -> list[UUID]:
    """The ids of the ``limit`` passages of ``scope`` that best match ``query``, best first; as
    ``search_result_passages`` but over all the scope's chunks. No keyword fallback when the query
    cannot be embedded (``QueryEmbeddingUnavailable``)."""
    return await _rank_within(backends, scope.restrictions, scope.vector, query, mode, limit, alpha)


async def read_scope_contexts(documents: DocumentRepository, backends: SearchBackends, scope: PassageScope,
                              chunk_ids: Sequence[UUID | str], before: int, after: int,
                              max_chars: int | None = None) -> HitContexts:
    """The scope's passages among ``chunk_ids`` (priority order) with up to ``before``/``after``
    neighbouring chunks each, within ``max_chars``. Ids of chunks outside the scope or gone are
    ``omitted_chunk_ids`` (fail closed, as ``read_result_contexts``); a collection's chunk is read only
    when its document is in the collection, and its neighbours are only the collection's chunks of
    the document; a public chunk's neighbours are its public document's, read without the caller's
    rights (``PublicScope.user``)."""
    document_service.check_context_request(len(chunk_ids), before, after, max_chars)
    requested = list(dict.fromkeys(i for i in map(document_service.uuid_or_none, chunk_ids) if i is not None))
    return await _contexts_within(documents, backends, scope.user, scope.restrictions, requested, requested,
                                  before, after, max_chars)


@dataclass(frozen=True)
class DocumentLimits:
    """The technical bounds of document search (``config.py``)."""
    browse: int
    """Most documents a search without a text query can page through (``QUERY_MAXIMUM_RESULTS``)."""
    metadata: int
    """``SEARCH_DOCUMENTS_METADATA_LIMIT``."""
    chunks: int
    """``SEARCH_DOCUMENTS_CHUNK_LIMIT``."""


async def search_documents(documents: DocumentRepository, backends: SearchBackends, user: Principal | None,
                           request: DocumentSearchRequest, vocabulary: ChunkVocabulary,
                           limits: DocumentLimits, *, default_alpha: float) -> DocumentSearchResponse:
    """Documents matching search criteria (#606, #607), with what the result covers.

    The filters decide which documents are eligible, as for document browsing and Analytics
    (``documents.service.browse_scope``): document filters on the document, chunk filters per
    dimension on its chunk-value summaries. Without a text query those are the results, paged in
    a stable order (``_browse_documents``); with one, they are ranked (``_rank_documents``), the
    chunks with ``default_alpha`` when the request gives no ``hybrid_search_alpha`` (``hybrid_alpha``).
    """
    start = time()
    criteria = request.criteria
    chunk_filters = criteria.chunk_filters
    if not chunk_filters.is_empty():
        chunk_filters = validate_chunk_filters(chunk_filters, vocabulary)
    criteria = criteria.model_copy(update={"chunk_filters": chunk_filters})
    if criteria.text_query is None:
        response = await _browse_documents(documents, backends.collections, user, request, criteria, vocabulary,
                                           limits.browse)
    else:
        response = await _rank_documents(documents, backends, user, request, criteria, vocabulary, limits,
                                         hybrid_alpha(request.hybrid_search_alpha, default_alpha))
    await _name_entities(backends, [d.chunk for d in response.items if d.chunk], chunk_filters.entities, response.items)
    response.time_spent = time() - start
    return response


async def _browse_documents(documents: DocumentRepository, collections: UserCollectionRepository,
                            user: Principal | None, request: DocumentSearchRequest, criteria: SearchCriteria,
                            vocabulary: ChunkVocabulary, retrieval_limit: int) -> DocumentSearchResponse:
    """Without a text query (#606): one page in a stable order (``documents.service.browse_by_year``),
    with the exact number of matching documents. Only the first ``retrieval_limit`` documents in
    that order can be read (Weaviate's ``QUERY_MAXIMUM_RESULTS``): a page past it is refused, and
    ``bounded`` says when more match."""
    if request.offset + request.limit > retrieval_limit:
        raise InvalidRequestError(
            f"Only the first {retrieval_limit} matching documents can be listed; narrow the filters to reach others.")
    page = await document_service.browse_by_year(
        documents, collections, user, request.user_collection_id, filters=criteria.document_filters,
        chunk_filters=criteria.chunk_filters, vocabulary=vocabulary, limit=request.limit, offset=request.offset)
    end = request.offset + request.limit
    return DocumentSearchResponse(
        items=[DocumentHit(document=document) for document in page.items],
        offset=request.offset,
        next_offset=end if end < min(page.total_count, retrieval_limit) else None,
        total_count=page.total_count,
        eligible_count=page.total_count,
        retrieval_limit=retrieval_limit,
        bounded=page.total_count > retrieval_limit,
        order="year_asc",
        criteria=criteria,
        time_spent=0,
    )


async def _rank_documents(documents: DocumentRepository, backends: SearchBackends, user: Principal | None,
                          request: DocumentSearchRequest, criteria: SearchCriteria, vocabulary: ChunkVocabulary,
                          limits: DocumentLimits, alpha: float) -> DocumentSearchResponse:
    """A text query (#607): one ranking of distinct eligible documents, and its first page.

    Eligibility restricts both retrievals inside the query, before any limit applies; the text
    query only ranks. First the documents whose metadata holds every word of the query, by BM25
    relevance (``DocumentRepository.metadata_ranked_ids``, at most ``limits.metadata``). Then the
    other eligible documents in the order of their best chunk in the chunk ranking (BM25, vector or
    hybrid, as for passages): the best ``limits.chunks`` chunks of eligible documents, whatever
    the chunk filters say of the chunk itself (``ChunkSearchRepository.ranked_documents``), each
    document where it first appears. No score fusion. Both read one more than their limit, to tell
    whether it cut them; then ``total_count`` is unknown. A ranking of chunks rather than
    Weaviate's ``group_by``, which does not group BM25 or hybrid results by a reference (1.40.1).
    Later pages are slices of the ranking (``read_documents``), never rankings of their own, as
    for passages (#611).
    """
    vector = backends.vectors.resolve(request.vector)
    scope, conditions = await document_service.browse_scope(
        backends.collections, user, request.user_collection_id, criteria.document_filters, criteria.chunk_filters,
        vocabulary)
    text = criteria.text_query or ""
    chunk_query = ChunkQuery(
        text=text, mode=request.type, limit=limits.chunks + 1, alpha=alpha,
        document_collection_id=scope, readable_collection_id=scope, document_conditions=tuple(conditions),
        vector=await _embed_text(vector, request.type, text),
        target_vector=None if request.type == SearchType.text else vector.target_vector)
    eligible, metadata_ids, chunk_hits = await asyncio.gather(
        documents.count(scope, conditions),
        documents.metadata_ranked_ids(text, limits.metadata + 1, scope, conditions),
        backends.chunks.ranked_documents(chunk_query))
    metadata_bounded = len(metadata_ids) > limits.metadata
    # Cut by the raw hits: a chunk without a document reference still counts towards the limit.
    chunk_bounded = len(chunk_hits) > limits.chunks
    chunk_hits = chunk_hits[:limits.chunks]
    best_chunk: dict[UUID, UUID] = {}
    for chunk_id, document_id in chunk_hits:
        if document_id is not None:
            best_chunk.setdefault(document_id, chunk_id)
    metadata = list(dict.fromkeys(metadata_ids[:limits.metadata]))
    matched = set(metadata)
    ranked = [RankedDocument(id=d, match="metadata", chunk_id=best_chunk.get(d)) for d in metadata]
    ranked += [RankedDocument(id=d, match="text", chunk_id=c) for d, c in best_chunk.items() if d not in matched]
    bounded = metadata_bounded or chunk_bounded
    read_count = min(request.limit, len(ranked))
    items = await _read_ranked(documents, backends.chunks, ranked[:read_count], scope, conditions)
    return DocumentSearchResponse(
        items=items,
        offset=0,
        next_offset=None,
        total_count=None if bounded else len(ranked),
        eligible_count=eligible,
        retrieval_limit=limits.metadata + limits.chunks,
        bounded=bounded,
        order="metadata_then_text",
        ranked=ranked,
        read_count=read_count,
        retrieval=DocumentRetrieval(
            metadata_limit=limits.metadata, metadata_bounded=metadata_bounded, chunk_limit=limits.chunks,
            chunk_bounded=chunk_bounded, ranked_chunks=len(chunk_hits), type=request.type,
            vector=None if request.type == SearchType.text else vector.id),
        criteria=criteria,
        time_spent=0,
    )


async def read_documents(documents: DocumentRepository, backends: SearchBackends, user: Principal | None,
                         request: DocumentReadRequest, vocabulary: ChunkVocabulary) -> DocumentReadResponse:
    """Documents of an earlier text-query document search by their ranking entries (#607): a later
    page of its ``ranked``. The entries come from the client, so nothing about them is trusted:
    access and the criteria are checked again, and documents and chunks are read under the
    search's eligibility (``_read_ranked``). Nothing is ranked or embedded."""
    start = time()
    criteria = request.criteria
    scope, conditions = await document_service.browse_scope(
        backends.collections, user, request.user_collection_id, criteria.document_filters, criteria.chunk_filters,
        vocabulary)
    items = await _read_ranked(documents, backends.chunks, request.ranked, scope, conditions)
    await _name_entities(backends, [d.chunk for d in items if d.chunk], criteria.chunk_filters.entities, items)
    return DocumentReadResponse(items=items, time_spent=time() - start)


async def _read_ranked(documents: DocumentRepository, chunks: ChunkSearchRepository, entries: list[RankedDocument],
                       scope: UUID | None, conditions: list[Condition]) -> list[DocumentHit]:
    """The ranked documents that are (still) eligible, in the order of ``entries``, each once,
    with their evidence chunk: read only among the chunks of eligible documents and kept only when
    it belongs to the entry's document; a chunk gone meanwhile leaves the document without one."""
    first: dict[UUID, RankedDocument] = {}
    for entry in entries:
        first.setdefault(entry.id, entry)
    entries = list(first.values())
    found = await documents.read_eligible([entry.id for entry in entries], scope, conditions)
    chunk_ids = [entry.chunk_id for entry in entries if entry.chunk_id is not None and entry.id in found]
    hits = await chunks.read_hits(chunk_ids, ChunkQuery(
        text="", mode=SearchType.text, limit=len(chunk_ids), document_collection_id=scope,
        readable_collection_id=scope, document_conditions=tuple(conditions)))
    by_id = {hit.id: hit for hit in hits}
    items = []
    for entry in entries:
        document = found.get(entry.id)
        if document is None:
            continue
        chunk = by_id.get(entry.chunk_id) if entry.chunk_id is not None else None
        if chunk is not None and chunk.document != entry.id:
            chunk = None
        if chunk is not None:
            _show(chunk)
        items.append(DocumentHit(document=document, match=entry.match, chunk=chunk))
    return items


async def _passage_query(backends: SearchBackends, user: Principal | None, criteria: SearchCriteria,
                         user_collection_id: str | None, filter_definitions: SearchFiltersResponse | None,
                         limit: int, **options) -> tuple[SearchRequest, ChunkQuery, SearchVector]:
    """``_authorized_query`` for the criteria of a passage search: no summaries."""
    return await _authorized_query(backends, user, SearchRequest(
        query=criteria.text_query or "",
        limit=limit,
        user_collection_id=user_collection_id,
        document_filters=criteria.document_filters,
        chunk_filters=criteria.chunk_filters,
        search_title_generate=False, search_summary_generate=False, search_results_summary_generate=False,
        **options,
    ), filter_definitions)


MAX_PUBLIC_CHUNK_IDS = 200
"""Most ids one :func:`read_public_chunks` call reads (the sources a Chat assistant request names)."""


async def read_public_chunks(backends: SearchBackends, chunk_ids: Sequence[UUID | str]) -> list[SearchResultChunk]:
    """The chunks of public documents among ``chunk_ids`` (as a client sends them; ids that are not
    UUIDs are dropped) as search hits with display text, each once, in the order of ``chunk_ids``.
    Unknown chunks and chunks of documents that are not public are left out (#554). More than
    ``MAX_PUBLIC_CHUNK_IDS`` ids are refused (``InvalidRequestError``) before the store is asked."""
    if len(chunk_ids) > MAX_PUBLIC_CHUNK_IDS:
        raise InvalidRequestError(f"At most {MAX_PUBLIC_CHUNK_IDS} sources can be read at once.")
    ids = list(dict.fromkeys(i for i in map(document_service.uuid_or_none, chunk_ids) if i is not None))
    if not ids:
        return []
    hits = await backends.chunks.read_hits(ids, ChunkQuery(text="", mode=SearchType.text, limit=len(ids)))
    for hit in hits:
        _show(hit)
    return hits


async def search_within(backends: SearchBackends, restrictions: ChunkQuery, vector: SearchVector, query: str, *,
                        mode: SearchType = SearchType.hybrid, limit: int = 10, alpha: float = 0.5,
                        conditions: Sequence[FieldCondition] = (), hyde: bool = False) -> list[SearchResultChunk]:
    """The ``limit`` chunks within ``restrictions`` (a checked scope's authorized query: a search's
    results, a collection, a document) that best match ``query``, best first, with display text
    (#986): the Chat assistant's pipelines run in a side-panel chat's scope through it.
    ``conditions`` only narrow the scope (years, language); nothing here widens it. No LLM call;
    an embedding failure is ``QueryEmbeddingUnavailable``."""
    narrowed = replace(restrictions, conditions=(*restrictions.conditions, *conditions))
    ids = await _rank_within(backends, narrowed, vector, query, mode, limit, alpha, hyde=hyde)
    return await read_within(backends, narrowed, ids)


async def read_within(backends: SearchBackends, restrictions: ChunkQuery,
                      chunk_ids: Sequence[UUID | str]) -> list[SearchResultChunk]:
    """The chunks among ``chunk_ids`` (as a client sends them; ids that are not UUIDs are dropped)
    that are within ``restrictions``, as search hits with display text, each once, in the order of
    ``chunk_ids`` (#986); the others are left out. More than ``MAX_PUBLIC_CHUNK_IDS`` ids are refused
    (``InvalidRequestError``) before the store is asked."""
    if len(chunk_ids) > MAX_PUBLIC_CHUNK_IDS:
        raise InvalidRequestError(f"At most {MAX_PUBLIC_CHUNK_IDS} sources can be read at once.")
    ids = list(dict.fromkeys(i for i in map(document_service.uuid_or_none, chunk_ids) if i is not None))
    if not ids:
        return []
    hits = await backends.chunks.read_hits(ids, restrictions)
    for hit in hits:
        hit.text = display_text(hit.text)
    return hits


def document_restrictions(scope: document_service.DocumentScope) -> ChunkQuery:
    """The authorized query of a checked document scope (``document_service.document_scope``): the
    document's chunks in its collection, or a public document's chunks (as
    ``search_document_passages`` searches them); its text, mode and limit do not apply."""
    return ChunkQuery(text="", mode=SearchType.text, limit=1, collection_id=scope.collection_id,
                      document_id=scope.document_id, readable_collection_id=scope.collection_id)


def narrowing_conditions(min_year: int | None = None, max_year: int | None = None,
                         language: str | None = None) -> list[FieldCondition]:
    """Conditions that narrow a scoped search by the document's year and language, as the older
    search fields do (``filter_conditions``)."""
    conditions = []
    if min_year:
        conditions.append(FieldCondition("yearIssued", Op.greater_or_equal, min_year))
    if max_year:
        conditions.append(FieldCondition("yearIssued", Op.less_or_equal, max_year))
    if language:
        conditions.append(FieldCondition("language", Op.equal, language))
    return conditions


def criteria_conditions(request: SearchRequest, filter_definitions: SearchFiltersResponse | None,
                        ) -> tuple[SearchRequest, tuple[list[Condition], list[Condition]] | None]:
    """The request with normalized criteria filters, and their (document, chunk) predicates;
    ``None`` when the request uses the older filter fields. Raises ``InvalidRequestError`` for
    a request with both kinds, and for chunk filters that are not configured (or cannot be
    checked, without ``filter_definitions``)."""
    if request.document_filters is None and request.chunk_filters is None:
        return request, None
    if request.filters or any(value is not None for value in (
            request.min_year, request.max_year, request.min_date, request.max_date, request.language)):
        raise InvalidRequestError("Use either document_filters and chunk_filters or the older filters, min_year, "
                                  "max_year, min_date, max_date and language fields, not both.")
    documents = request.document_filters or DocumentFilters()
    chunks = request.chunk_filters or ChunkFilters()
    chunk_predicates = []
    if not chunks.is_empty():
        if filter_definitions is None:
            raise InvalidRequestError("Chunk filters are not available for this search.")
        vocabulary = chunk_vocabulary(filter_definitions)
        chunks = validate_chunk_filters(chunks, vocabulary)
        chunk_predicates = chunk_conditions(chunks, vocabulary)
    request = request.model_copy(update={"document_filters": documents, "chunk_filters": chunks})
    return request, (document_conditions(documents), chunk_predicates)


def filter_conditions(request: SearchRequest,
                      filter_definitions: SearchFiltersResponse | None) -> list[FieldCondition]:
    conditions = None
    if filter_definitions is not None:
        try:
            conditions = parse_and_validate_search_filters(request.filters, filter_definitions)
        except InvalidSearchFilterError:
            raise
        except ValueError as e:
            raise InvalidRequestError(str(e)) from e
    if conditions is not None:
        return conditions

    # Legacy request fields, used when no filters were requested.
    return narrowing_conditions(request.min_year, request.max_year, request.language)


async def _embed(vector: SearchVector, request: SearchRequest) -> list[float] | None:
    if request.is_hyde and request.type != SearchType.text:
        return await vector.embedder.embed_document(request.query)
    return await _embed_text(vector, request.type, request.query)


class QueryEmbeddingUnavailable(ServiceUnavailableError):
    """The query of a scoped search (``search_document_passages``, ``search_result_passages``) could not
    be embedded: the embedding service cannot be reached, fails or answers unusably (an error status,
    not JSON, a wrong shape or count). Only the embedding step raises it, so a chat can tell a
    temporary outage from any other error."""


async def _embed_scoped_query(vector: SearchVector, mode: SearchType, text: str,
                              hyde: bool = False) -> list[float] | None:
    try:
        if hyde and mode != SearchType.text:
            return await vector.embedder.embed_document(text)
        return await _embed_text(vector, mode, text)
    except (httpx.HTTPError, ValueError, KeyError) as e:
        # The cause's type only (never the query): QueryEmbeddingUnavailable hides it from callers
        # that log the exception's own type (the MCP tools).
        logger.warning("Query embedding failed: %s", type(e).__name__)
        raise QueryEmbeddingUnavailable("The query could not be embedded.") from e


async def _embed_text(vector: SearchVector, mode: SearchType, text: str) -> list[float] | None:
    """The query embedding of vector and hybrid search; None for text search."""
    if mode == SearchType.text:
        return None
    return await vector.embedder.embed_query(text)


def display_text(text: str) -> str:
    """Chunk text as search shows it: hyphenated line breaks joined, other breaks as spaces.

    Display only; stored text and its offsets are unchanged.
    """
    return text.replace("-\n", "").replace("\n", " ")


def display_text_joins(text: str) -> tuple[str, list[int]]:
    """``display_text(text)`` and the UTF-16 offsets in it where a hyphenated line break was
    joined (``SearchResultChunk.text_joins``, #925).

    A line break becomes a space, which keeps the offsets; only the joins shift them.
    """
    pieces = text.split("-\n")
    joins: list[int] = []
    offset = 0
    for piece in pieces[:-1]:
        offset += len(piece.encode("utf-16-le", "surrogatepass")) // 2  # a lone surrogate is one unit, never an error
        joins.append(offset)
    return "".join(pieces).replace("\n", " "), joins


def _show(hit: SearchResultChunk) -> None:
    """Gives a hit read from the store its display text and where that text joins words."""
    hit.text, hit.text_joins = display_text_joins(hit.text)
