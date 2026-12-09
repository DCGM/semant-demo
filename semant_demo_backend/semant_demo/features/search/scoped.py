"""Retrieval limited to a scope the server has checked (#846, #930).

A chat (or another retrieval strategy) gets a :class:`PassageRetriever` bound to one scope and
reads only through it, so it cannot widen the scope: no access to the corpus, other filters or
other ids. The scope is checked before the retriever is built:

* a document: ``documents.service.DocumentScope`` (document chat, #843; its retriever adds reads
  by order, ``features/chat/document_evidence.DocumentRetriever``);
* a search's results: ``search.service.ResultsScope``, the passages one passage search returned
  (its ranked ids, as the client names them) or a selection of them, under the search's access and
  filters, never other passages of the corpus (:class:`ResultsRetriever`);
* a user collection: ``search.service.CollectionScope``, the collection's chunks after a read
  check, never other passages of the corpus (:class:`CollectionRetriever`, collection chat, #247);
* the public documents (``search.service.PublicScope``) for the Chat assistant's Standard strategy
  (#991): :class:`PublicRetriever`;
* the public corpus with one search vector (the Chat assistant's pipelines, #932):
  :class:`PublicCorpusRetriever`, a :class:`ChunkRetriever`. It returns the chunks' text, which
  those pipelines number and show the model themselves, and it can only be narrowed
  (:class:`Narrowing`), never widened to a collection, another vector or a user's rights;
* any of the checked scopes above for those pipelines, when a user chooses one for a side-panel
  chat (#986): :class:`ScopedChunkRetriever`, a :class:`ChunkRetriever` within the scope's
  authorized query, which it can likewise only narrow.

A chat strategy (``features/chat/strategy.py``, #931) is built with such a retriever.
"""
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.core.errors import ServiceUnavailableError
from semant_demo.features.documents.schemas import HitContexts
from semant_demo.features.search import service as search_service
from semant_demo.features.documents.service import DocumentScope
from semant_demo.features.search.schemas import ChunkQuery, FieldCondition, Op, SearchRequest, SearchResultChunk, \
    SearchType
from semant_demo.features.search.vectors import SearchVector

logger = logging.getLogger(__name__)

DOCUMENT_SEARCH_UNAVAILABLE = "The search within the document is not available right now. Please try again later."
RESULTS_SEARCH_UNAVAILABLE = "The search within the results is not available right now. Please try again later."
COLLECTION_SEARCH_UNAVAILABLE = "The search in the collection is not available right now. Please try again later."
CORPUS_SEARCH_UNAVAILABLE = "The search in the documents is not available right now. Please try again later."


@contextmanager
def search_unavailable(message: str, label: str) -> Iterator[None]:
    """A search whose query cannot be embedded (``search_service.QueryEmbeddingUnavailable``: the
    embedding service cannot be reached, fails or answers unusably) fails as
    ``ServiceUnavailableError(message)``, which a chat shows; any other error passes unchanged. Logged
    with ``label`` and the cause's type only, never the query."""
    try:
        yield
    except search_service.QueryEmbeddingUnavailable as e:
        logger.warning("%s search failed: %s", label, type(e.__cause__).__name__)
        raise ServiceUnavailableError(message) from e


class PassageRetriever(Protocol):
    """Read-only access to one checked scope."""

    async def search(self, query: str, limit: int) -> list[UUID]:
        """The ids of the scope's chunks that best match ``query``, best first."""
        ...

    async def contexts(self, chunk_ids: Sequence[UUID], before: int, after: int, max_chars: int) -> HitContexts:
        """The scope's chunks among ``chunk_ids`` with their neighbours, within ``max_chars``."""
        ...


@dataclass(frozen=True)
class ResultsRetriever:
    """:class:`PassageRetriever` over a search's results (``search.service.ResultsScope``).

    A search ranks only the results (hybrid, embedded with the search's vector). The neighbours of
    a hit are read from its document although they need not be results themselves: they are
    context of that hit's passage (``read_result_contexts``)."""
    documents: DocumentRepository
    backends: search_service.SearchBackends
    scope: search_service.ResultsScope

    async def search(self, query: str, limit: int) -> list[UUID]:
        """Hybrid search; an embedding failure is ``ServiceUnavailableError`` (``search_unavailable``)."""
        with search_unavailable(RESULTS_SEARCH_UNAVAILABLE, "Results"):
            return await search_service.search_result_passages(self.backends, self.scope, query,
                                                               mode=SearchType.hybrid, limit=limit)

    async def contexts(self, chunk_ids: Sequence[UUID], before: int, after: int, max_chars: int) -> HitContexts:
        return await search_service.read_result_contexts(self.documents, self.backends, self.scope, chunk_ids,
                                                         before, after, max_chars)


@dataclass(frozen=True)
class CollectionRetriever:
    """:class:`PassageRetriever` over a user collection's chunks (``search.service.CollectionScope``,
    #247). A hit's neighbours are the collection's chunks of its document."""
    documents: DocumentRepository
    backends: search_service.SearchBackends
    scope: search_service.CollectionScope

    async def search(self, query: str, limit: int) -> list[UUID]:
        """Hybrid search; an embedding failure is ``ServiceUnavailableError`` (``search_unavailable``)."""
        with search_unavailable(COLLECTION_SEARCH_UNAVAILABLE, "Collection"):
            return await search_service.search_collection_passages(self.backends, self.scope, query,
                                                                   mode=SearchType.hybrid, limit=limit)

    async def contexts(self, chunk_ids: Sequence[UUID], before: int, after: int, max_chars: int) -> HitContexts:
        return await search_service.read_collection_contexts(self.documents, self.backends, self.scope, chunk_ids,
                                                             before, after, max_chars)


@dataclass(frozen=True)
class PublicRetriever:
    """:class:`PassageRetriever` over the public documents (``search.service.PublicScope``, #991):
    the Chat assistant's Standard strategy. A hit's neighbours are the public document's chunks."""
    documents: DocumentRepository
    backends: search_service.SearchBackends
    scope: search_service.PublicScope

    async def search(self, query: str, limit: int) -> list[UUID]:
        """Hybrid search; an embedding failure is ``ServiceUnavailableError`` (``search_unavailable``)."""
        with search_unavailable(CORPUS_SEARCH_UNAVAILABLE, "Corpus"):
            return await search_service.search_public_passages(self.backends, self.scope, query,
                                                               mode=SearchType.hybrid, limit=limit)

    async def contexts(self, chunk_ids: Sequence[UUID], before: int, after: int, max_chars: int) -> HitContexts:
        return await search_service.read_public_contexts(self.documents, self.backends, self.scope, chunk_ids,
                                                         before, after, max_chars)


@dataclass(frozen=True)
class Narrowing:
    """Filters a :class:`ChunkRetriever` search may add inside its scope: each one only removes
    chunks. ``language``: a library code (``ces``, ``eng``)."""
    min_year: int | None = None
    max_year: int | None = None
    min_date: datetime | None = None
    max_date: datetime | None = None
    language: str | None = None


class ChunkRetriever(Protocol):
    """Read-only access to one checked scope, returning chunks with their (display) text."""

    async def search(self, query: str, *, limit: int, mode: SearchType = SearchType.hybrid, alpha: float = 0.5,
                     narrowing: Narrowing | None = None, hyde: bool = False) -> list[SearchResultChunk]:
        """The scope's chunks that best match ``query``, best first. ``hyde``: ``query`` is a
        hypothetical passage, embedded as a document."""
        ...

    async def chunks(self, chunk_ids: Sequence[UUID | str]) -> list[SearchResultChunk]:
        """The scope's chunks among ``chunk_ids``, each once, in that order; others are left out."""
        ...


@dataclass(frozen=True)
class PublicCorpusRetriever:
    """:class:`ChunkRetriever` over the public documents, every search with ``vector``. Built with
    :meth:`of`, which refuses an unknown vector before any work. No user, no collection: a
    signed-in caller reads the same chunks as a guest."""
    backends: search_service.SearchBackends
    vector: str

    @classmethod
    def of(cls, backends: search_service.SearchBackends, vector: str | None) -> "PublicCorpusRetriever":
        """The retriever with the vector ``vector`` (None: the default); an unknown one raises
        ``InvalidRequestError``."""
        return cls(backends, backends.vectors.resolve(vector).id)

    async def search(self, query: str, *, limit: int, mode: SearchType = SearchType.hybrid, alpha: float = 0.5,
                     narrowing: Narrowing | None = None, hyde: bool = False) -> list[SearchResultChunk]:
        narrowing = narrowing or Narrowing()
        request = SearchRequest(query=query, type=mode, hybrid_search_alpha=alpha, limit=limit, vector=self.vector,
                                is_hyde=hyde, min_year=narrowing.min_year, max_year=narrowing.max_year,
                                min_date=narrowing.min_date, max_date=narrowing.max_date,
                                language=narrowing.language)
        return (await search_service.retrieve(self.backends, None, request)).results

    async def chunks(self, chunk_ids: Sequence[UUID | str]) -> list[SearchResultChunk]:
        return await search_service.read_public_chunks(self.backends, chunk_ids)


ORDERED = FieldCondition("order", Op.greater_or_equal, 0)
"""A chunk with an order (a null order matches no range condition)."""


@dataclass(frozen=True)
class ScopedChunkRetriever:
    """:class:`ChunkRetriever` within one checked scope (#986): a search's results, a user collection or
    a document, as a side-panel chat checked it. Every search and read runs under the scope's
    authorized query (``restrictions``), so a pipeline reaches only the scope's chunks; a
    :class:`Narrowing` adds conditions to it (years, language; dates are not narrowed, as in the
    older search fields), never removes any. Chunks without an order are left out (``ORDERED``). Build it with :meth:`of_results`,
    :meth:`of_collection` or :meth:`of_document`."""
    backends: search_service.SearchBackends
    restrictions: ChunkQuery
    vector: SearchVector
    unavailable: str
    label: str

    def __post_init__(self) -> None:
        # Only chunks with an order (#986), as the chats' own strategies read them, so a cited passage
        # can be shown in the reader; in the query, so a search still returns ``limit`` of them.
        if ORDERED not in self.restrictions.conditions:
            object.__setattr__(self, "restrictions", replace(
                self.restrictions, conditions=(*self.restrictions.conditions, ORDERED)))

    @classmethod
    def of_results(cls, backends: search_service.SearchBackends,
                   scope: search_service.ResultsScope) -> "ScopedChunkRetriever":
        return cls(backends, scope.restrictions, scope.vector, RESULTS_SEARCH_UNAVAILABLE, "Results")

    @classmethod
    def of_collection(cls, backends: search_service.SearchBackends,
                      scope: search_service.CollectionScope) -> "ScopedChunkRetriever":
        return cls(backends, scope.restrictions, scope.vector, COLLECTION_SEARCH_UNAVAILABLE, "Collection")

    @classmethod
    def of_document(cls, backends: search_service.SearchBackends, scope: DocumentScope,
                    vector: str | None = None) -> "ScopedChunkRetriever":
        """The document scope's retriever, searching with ``vector`` (None: the default; an unknown
        one raises ``InvalidRequestError``)."""
        return cls(backends, search_service.document_restrictions(scope), backends.vectors.resolve(vector),
                   DOCUMENT_SEARCH_UNAVAILABLE, "Document")

    async def search(self, query: str, *, limit: int, mode: SearchType = SearchType.hybrid, alpha: float = 0.5,
                     narrowing: Narrowing | None = None, hyde: bool = False) -> list[SearchResultChunk]:
        """An embedding failure is ``ServiceUnavailableError`` (``search_unavailable``). A blank query
        finds nothing, and a query or ``limit`` beyond what a scoped search takes is cut to it
        (``MAX_TEXT_QUERY_LENGTH``, ``MAX_DOCUMENT_SEARCH_RESULTS``): a pipeline searches with the
        question itself or a passage a model wrote, either of which may be longer."""
        query = query.strip()[:search_service.MAX_TEXT_QUERY_LENGTH]
        limit = min(limit, search_service.MAX_DOCUMENT_SEARCH_RESULTS)
        if not query or limit < 1:
            return []
        narrowing = narrowing or Narrowing()
        conditions = search_service.narrowing_conditions(narrowing.min_year, narrowing.max_year, narrowing.language)
        with search_unavailable(self.unavailable, self.label):
            return await search_service.search_within(
                self.backends, self.restrictions, self.vector, query, mode=mode, limit=limit, alpha=alpha,
                conditions=conditions, hyde=hyde)

    async def chunks(self, chunk_ids: Sequence[UUID | str]) -> list[SearchResultChunk]:
        return await search_service.read_within(self.backends, self.restrictions, chunk_ids)
