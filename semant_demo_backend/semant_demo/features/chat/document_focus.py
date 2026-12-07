"""The user's selection or open annotation in a document chat request (#843).

The client sends only where the focus is (a chunk id and UTF-16 offsets, or a span id); the
text is read here from the checked document scope, as are the annotation's span and tag
(``annotations.service.read_span_with_tag``, which checks that the span is the collection's). A
focus that is no longer there (the annotation deleted, its chunk taken out of the collection) is
refused, so an answer is never about something else than the user selected. The text is read as
a range of the scope (``documents/selection.py``): a selection running on into later chunks is read
as far as they follow each other in the scope, within the bounds given (none for a document that may
be sent whole); beyond that it is ``cut``.

Logs never carry the selected text.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from semant_demo.core.errors import NotFoundError
from semant_demo.features.annotations.schemas import Tag, TagSpan
from semant_demo.features.chat.schemas import AnnotationFocus, DocumentFocus
from semant_demo.features.documents import service as documents_service
from semant_demo.features.documents.selection import GONE_TEXT, OUTSIDE_TEXT, ChunkReader, TextRange, read_range

SpanReader = Callable[[UUID], Awaitable[tuple[TagSpan, Tag | None]]]
"""Reads an annotation's span and tag in the chat's collection, "not found" unless it is one."""

GONE_ANNOTATION = "The selected annotation no longer exists in this collection."
STALE_ANNOTATION = "The selected annotation no longer matches the text of its passage."
TAG_DEFINITION_CHARS = 1000
"""Longest tag definition given to the model with an annotation."""


@dataclass(frozen=True)
class FocusTag:
    name: str
    definition: str


@dataclass(frozen=True)
class Focus(TextRange):
    """The selected text (a :class:`TextRange` of the scope); ``tag``: an annotation's tag."""
    kind: Literal["selection", "annotation"] = "selection"
    tag: FocusTag | None = None


async def resolve_focus(focus: DocumentFocus, reader: ChunkReader, index: documents_service.ScopeIndex,
                        read_span: SpanReader | None, max_chars: int | None = None,
                        max_chunks: int = documents_service.MAX_CONTEXT_HITS) -> Focus:
    """``focus`` read in the reader's scope, at most ``max_chunks`` chunks and (after the anchor)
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
        gone, outside = GONE_ANNOTATION, STALE_ANNOTATION
    else:
        chunk_id, start, end = focus.chunk_id, focus.start, focus.end
        gone, outside = GONE_TEXT, OUTSIDE_TEXT
    found = await read_range(chunk_id, start, end, reader, index, max_chars, max_chunks, gone=gone, outside=outside)
    return Focus(chunks=found.chunks, start=found.start, end=found.end, cut=found.cut, kind=focus.kind, tag=tag)
