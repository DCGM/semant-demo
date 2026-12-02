"""The user's selection or open annotation in a document chat request (#843).

The client sends only where the focus is (a chunk id and UTF-16 offsets, or a span id); the
text is read here from the checked document scope, as are the annotation's span and tag
(``annotations.service.read_span_with_tag``, which checks that the span is the collection's). A
focus that is no longer there (the annotation deleted, its chunk taken out of the collection) is
refused, so an answer is never about something else than the user selected. A selection running
on into later chunks is read as far as they follow each other in the scope, within the bounds
given (none for a document that may be sent whole); beyond that it is ``cut``.

Logs never carry the selected text.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.annotations.offsets import code_point_offset
from semant_demo.features.annotations.schemas import Tag, TagSpan
from semant_demo.features.chat.document_evidence import DocumentRetriever
from semant_demo.features.chat.schemas import AnnotationFocus, DocumentFocus
from semant_demo.features.documents import service as documents_service
from semant_demo.features.documents.positions import text_length
from semant_demo.features.documents.schemas import DocumentChunk

SpanReader = Callable[[UUID], Awaitable[tuple[TagSpan, Tag | None]]]
"""Reads an annotation's span and tag in the chat's collection, "not found" unless it is one."""

GONE_ANNOTATION = "The selected annotation no longer exists in this collection."
GONE_TEXT = "The selected text is no longer in this collection's part of the document."
OUTSIDE_TEXT = "The selection lies outside the text of its passage."
STALE_ANNOTATION = "The selected annotation no longer matches the text of its passage."
TAG_DEFINITION_CHARS = 1000
"""Longest tag definition given to the model with an annotation."""
_FOLLOWING_BATCH = 8
"""Following chunks read at once while a selection runs on."""


@dataclass(frozen=True)
class FocusTag:
    name: str
    definition: str


@dataclass(frozen=True)
class Focus:
    """The selected text: from ``start`` in ``chunks[0]`` to ``end`` in ``chunks[-1]`` (Python
    string indices of those chunks' texts), the chunks consecutive in the scope. ``cut``: the
    selection runs on beyond the last chunk read. ``tag``: an annotation's tag."""
    kind: Literal["selection", "annotation"]
    chunks: list[DocumentChunk]
    start: int
    end: int
    cut: bool = False
    tag: FocusTag | None = None

    @property
    def chunk_ids(self) -> list[UUID]:
        return [chunk.id for chunk in self.chunks]

    def marks(self) -> dict[UUID, tuple[int | None, int | None]]:
        """Where the selection's start and end lie in each chunk it covers (None: not there)."""
        marks: dict[UUID, tuple[int | None, int | None]] = {chunk.id: (None, None) for chunk in self.chunks}
        first, last = self.chunks[0].id, self.chunks[-1].id
        marks[first] = (self.start, marks[first][1])
        marks[last] = (marks[last][0], None if self.cut else self.end)
        return marks

    def within(self, max_chars: int, max_chunks: int) -> Focus:
        """The focus cut to its first chunks that fit ``max_chars`` (the anchor is always kept) and
        ``max_chunks``: for a document whose passages are chosen per question, not sent whole."""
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
        """The selected text (the chunks' texts joined as the reader joins them)."""
        if len(self.chunks) == 1:
            return self.chunks[0].text[self.start:self.end]
        middle = "".join(chunk.text for chunk in self.chunks[1:-1])
        last = self.chunks[-1].text if self.cut else self.chunks[-1].text[:self.end]
        return self.chunks[0].text[self.start:] + middle + last


async def resolve_focus(focus: DocumentFocus, retriever: DocumentRetriever, index: documents_service.ScopeIndex,
                        read_span: SpanReader | None, max_chars: int | None = None,
                        max_chunks: int = documents_service.MAX_CONTEXT_HITS) -> Focus:
    """``focus`` read in the retriever's scope, at most ``max_chunks`` chunks and (after the anchor)
    ``max_chars`` (None: no bound). Raises ``NotFoundError`` for an annotation or a chunk that is not
    there any more, ``InvalidRequestError`` (400) for offsets outside the chunk's text."""
    tag = None
    if isinstance(focus, AnnotationFocus):
        if read_span is None:
            raise NotFoundError(GONE_ANNOTATION)
        try:
            span, found_tag = await read_span(focus.span_id)
        except NotFoundError:
            raise NotFoundError(GONE_ANNOTATION) from None
        chunk_id, start, end = UUID(span.chunkId), span.start, span.end
        if found_tag is not None:
            tag = FocusTag(found_tag.name, found_tag.definition[:TAG_DEFINITION_CHARS])
    else:
        chunk_id, start, end = focus.chunk_id, focus.start, focus.end
    anchor = await retriever.chunk(chunk_id) if chunk_id in index.chunk_ids else None
    if anchor is None:
        raise NotFoundError(GONE_TEXT if focus.kind == "selection" else GONE_ANNOTATION)
    if start >= text_length(anchor.text):
        raise InvalidRequestError(OUTSIDE_TEXT if focus.kind == "selection" else STALE_ANNOTATION)

    chunks, cut = await _covering(anchor, end, retriever, index, max_chars, max_chunks)
    covered = sum(text_length(chunk.text) for chunk in chunks[:-1])
    last = chunks[-1].text
    local_end = len(last) if cut else code_point_offset(last, end - covered)
    return Focus(kind=focus.kind, chunks=chunks, start=code_point_offset(anchor.text, start), end=local_end, cut=cut,
                 tag=tag)


async def _covering(anchor: DocumentChunk, end: int, retriever: DocumentRetriever,
                    index: documents_service.ScopeIndex, max_chars: int | None, max_chunks: int
                    ) -> tuple[list[DocumentChunk], bool]:
    """The anchor and the scope's chunks after it that the selection covers up to ``end`` (UTF-16,
    from the anchor's start): consecutive orders only, at most ``max_chunks`` chunks and ``max_chars``
    in all (the anchor always kept). Whether the selection runs on beyond them."""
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
        for chunk in await retriever.chunks(batch):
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
