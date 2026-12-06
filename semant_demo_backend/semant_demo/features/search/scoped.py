"""Retrieval limited to a scope the server has checked (#846, #930).

A chat (or another retrieval strategy) gets a :class:`PassageRetriever` bound to one scope and
reads only through it, so it cannot widen the scope: no access to the corpus, other filters or
other ids. The scope is checked before the retriever is built:

* a document: ``documents.service.DocumentScope`` (document chat, #843; its retriever adds reads
  by order, ``features/chat/document_evidence.DocumentRetriever``);
* a search's results: ``search.service.ResultsScope``, the passages one passage search returned
  (its ranked ids, as the client names them) or a selection of them, under the search's access and
  filters, never other passages of the corpus (:class:`ResultsRetriever`).

A chat strategy (``features/chat/strategy.py``, #931) is built with such a retriever.
"""
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.core.errors import ServiceUnavailableError
from semant_demo.features.documents.schemas import HitContexts
from semant_demo.features.search import service as search_service
from semant_demo.features.search.schemas import SearchType

logger = logging.getLogger(__name__)

RESULTS_SEARCH_UNAVAILABLE = "The search within the results is not available right now. Please try again later."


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
