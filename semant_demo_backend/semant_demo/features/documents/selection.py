"""A text range of one checked document scope, read on the server (#843, #349).

A client names a range only by where it is: a chunk id and half-open UTF-16 offsets from that
chunk's start, the end possibly running on into the following chunks, as a span's does (ADR 0006,
``annotations/offsets.py``). The text is read here from the scope (``service.document_scope``), so a
client cannot widen what a feature reads: a range is read only as far as its chunks follow each
other in the scope, never into chunks the scope leaves out (a collection's gaps), and a chunk that
is no longer the scope's is refused. Used by the document chat's focus and by translation; read
aloud (#350) reads its ranges the same way.

Logs never carry the text read.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol, Self
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.annotations.offsets import code_point_offset
from semant_demo.features.documents import service as documents_service
from semant_demo.features.documents.positions import text_length
from semant_demo.features.documents.schemas import DocumentChunk

GONE_TEXT = "The selected text is no longer in this collection's part of the document."
OUTSIDE_TEXT = "The selection lies outside the text of its passage."
_FOLLOWING_BATCH = 8
"""Following chunks read at once while a range runs on."""


class ChunkReader(Protocol):
    """Reads of one checked document scope by order and by id."""

    async def chunks(self, orders: Sequence[int]) -> list[DocumentChunk]:
        """The scope's chunks at ``orders``, in document order."""
        ...

    async def chunk(self, chunk_id: UUID) -> DocumentChunk | None:
        """The scope's chunk ``chunk_id``, or None when it is not one. A chunk without an order is
        read as the document's: the caller checks it against ``ScopeIndex.chunk_ids``."""
        ...


@dataclass(frozen=True)
class ScopeReader:
    """:class:`ChunkReader` of a scope through the document service's scoped reads."""
    documents: DocumentRepository
    scope: documents_service.DocumentScope

    async def chunks(self, orders: Sequence[int]) -> list[DocumentChunk]:
        return await documents_service.read_scope_chunks(self.documents, self.scope, orders)

    async def chunk(self, chunk_id: UUID) -> DocumentChunk | None:
        return await documents_service.read_scope_chunk(self.documents, self.scope, chunk_id)


@dataclass(frozen=True)
class TextRange:
    """The text from ``start`` in ``chunks[0]`` to ``end`` in ``chunks[-1]`` (Python string indices
    of those chunks' texts), the chunks consecutive in the scope. ``cut``: the range runs on beyond
    the last chunk read."""
    chunks: list[DocumentChunk]
    start: int
    end: int
    cut: bool = False

    @property
    def chunk_ids(self) -> list[UUID]:
        return [chunk.id for chunk in self.chunks]

    def marks(self) -> dict[UUID, tuple[int | None, int | None]]:
        """Where the range's start and end lie in each chunk it covers (None: not there)."""
        marks: dict[UUID, tuple[int | None, int | None]] = {chunk.id: (None, None) for chunk in self.chunks}
        first, last = self.chunks[0].id, self.chunks[-1].id
        marks[first] = (self.start, marks[first][1])
        marks[last] = (marks[last][0], None if self.cut else self.end)
        return marks

    def within(self, max_chars: int, max_chunks: int) -> Self:
        """The range cut to its first chunks that fit ``max_chars`` (the anchor is always kept) and
        ``max_chunks``."""
        kept, size = self.chunks[:1], len(self.chunks[0].text)
        for chunk in self.chunks[1:]:
            if len(kept) >= max_chunks or size + len(chunk.text) > max_chars:
                break
            kept.append(chunk)
            size += len(chunk.text)
        if len(kept) == len(self.chunks):
            return self
        return replace(self, chunks=kept, end=len(kept[-1].text), cut=True)

    def text(self) -> str:
        """The range's text (the chunks' texts joined as the reader joins them)."""
        if len(self.chunks) == 1:
            return self.chunks[0].text[self.start:self.end]
        middle = "".join(chunk.text for chunk in self.chunks[1:-1])
        last = self.chunks[-1].text if self.cut else self.chunks[-1].text[:self.end]
        return self.chunks[0].text[self.start:] + middle + last


async def read_range(chunk_id: UUID, start: int, end: int, reader: ChunkReader, index: documents_service.ScopeIndex,
                     max_chars: int | None = None, max_chunks: int = documents_service.MAX_CONTEXT_HITS,
                     gone: str = GONE_TEXT, outside: str = OUTSIDE_TEXT) -> TextRange:
    """The range from ``start`` in ``chunk_id`` to ``end`` (UTF-16, from that chunk's start) read in
    the reader's scope, at most ``max_chunks`` chunks and (after the anchor) ``max_chars`` (None: no
    bound); a range running on beyond them, or into a gap of the scope, is ``cut``. Raises
    ``NotFoundError`` (``gone``) for a chunk that is not the scope's, ``InvalidRequestError``
    (``outside``, 400) for a start outside the chunk's text."""
    anchor = await reader.chunk(chunk_id) if chunk_id in index.chunk_ids else None
    if anchor is None:
        raise NotFoundError(gone)
    if start >= text_length(anchor.text):
        raise InvalidRequestError(outside)
    chunks, cut = await _covering(anchor, end, reader, index, max_chars, max_chunks)
    covered = sum(text_length(chunk.text) for chunk in chunks[:-1])
    last = chunks[-1].text
    local_end = len(last) if cut else code_point_offset(last, end - covered)
    return TextRange(chunks=chunks, start=code_point_offset(anchor.text, start), end=local_end, cut=cut)


async def _covering(anchor: DocumentChunk, end: int, reader: ChunkReader, index: documents_service.ScopeIndex,
                    max_chars: int | None, max_chunks: int) -> tuple[list[DocumentChunk], bool]:
    """The anchor and the scope's chunks after it that the range covers up to ``end`` (UTF-16, from
    the anchor's start): consecutive orders only, at most ``max_chunks`` chunks and ``max_chars`` in
    all (the anchor always kept). Whether the range runs on beyond them."""
    chunks = [anchor]
    length, size = text_length(anchor.text), len(anchor.text)
    in_scope = set(index.orders)
    order = anchor.order
    while length < end:
        if order is None or len(chunks) >= max_chunks:
            return chunks, True
        batch = []
        while len(batch) < _FOLLOWING_BATCH and order + len(batch) + 1 in in_scope:
            batch.append(order + len(batch) + 1)
        if not batch:
            return chunks, True  # a gap of the scope: the rest is not readable here
        by_order: dict[int, DocumentChunk] = {}
        for chunk in await reader.chunks(batch):
            by_order.setdefault(chunk.order, chunk)
        for next_order in batch:
            chunk = by_order.get(next_order)
            if (chunk is None or (max_chars is not None and size + len(chunk.text) > max_chars)
                    or len(chunks) >= max_chunks):
                return chunks, True
            chunks.append(chunk)
            length, size, order = length + text_length(chunk.text), size + len(chunk.text), next_order
            if length >= end:
                break
    return chunks, False
