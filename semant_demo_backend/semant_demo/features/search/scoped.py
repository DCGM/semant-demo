"""Retrieval limited to a scope the server has checked (#846, #930).

A chat (or another retrieval strategy) gets a :class:`PassageRetriever` bound to one scope and
reads only through it, so it cannot widen the scope: no access to the corpus, other filters or
other ids. The scope is checked before the retriever is built:

* a document: ``documents.service.DocumentScope`` (document chat, #843; its retriever adds reads
  by order, ``features/chat/document_evidence.DocumentRetriever``);
* a search's results: ``search.service.ResultsScope``, the passages one passage search returned
  (its ranked ids) or a selection of them, never other passages of the corpus (:class:`ResultsRetriever`).
"""
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.features.documents.schemas import HitContexts
from semant_demo.features.search import service as search_service
from semant_demo.features.search.schemas import SearchType
from semant_demo.features.user_collections.access import Principal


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
    user: Principal | None
    scope: search_service.ResultsScope

    async def search(self, query: str, limit: int) -> list[UUID]:
        return await search_service.search_result_passages(self.backends, self.scope, query,
                                                           mode=SearchType.hybrid, limit=limit)

    async def contexts(self, chunk_ids: Sequence[UUID], before: int, after: int, max_chars: int) -> HitContexts:
        return await search_service.read_result_contexts(self.documents, self.backends, self.user, self.scope,
                                                         chunk_ids, before, after, max_chars)
