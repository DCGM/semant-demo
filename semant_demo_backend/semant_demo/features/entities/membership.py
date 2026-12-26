"""Which identities a document and its chunks mention: the ``entityIds`` lists (#995).

``Mention`` is the only source of identity links; the lists on ``Documents`` and ``Chunks`` are
derived from it here and can be rebuilt at any time (``maintenance/entity_ids.py``):

* a document lists every identity mentioned anywhere in it;
* a chunk lists the identities of the mentions whose text overlaps the chunk's own. A mention
  across chunks counts for each of them, although it is anchored at the first;
* a mention without an identity adds nothing, and neither does an empty chunk hold any mention.

Lists hold entity ids as canonical lowercase strings, each once, sorted. An absent list and an
empty one mean the same.

Offsets are UTF-16 code units from the document start (``features/documents/positions.py``). They
are only meaningful for the text they were measured on, so every mention (linked or not) is checked
against the current chunks first: it must lie within the text (``0 <= start < end <=`` its length)
and select its own text there. One that does not fit raises ``StaleMentions`` and nothing is
derived: the document's text changed after the import and its mentions have to be imported again.
"""
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID


class StaleMentions(Exception):
    """The document's mentions cannot be placed in its current text; its message says why."""


@dataclass(frozen=True)
class LocatedMention:
    id: UUID
    entity_id: UUID | None
    chunk_id: UUID | None
    """The anchor chunk, where the mention starts."""
    start_char: int | None
    end_char: int | None
    text: str | None


@dataclass(frozen=True)
class ChunkText:
    id: UUID
    start_char: int | None
    text: str


@dataclass(frozen=True)
class Membership:
    document: tuple[str, ...]
    chunks: dict[UUID, tuple[str, ...]]
    """The list of every chunk, empty ones included."""


def _listed(entity_ids: set[UUID]) -> tuple[str, ...]:
    return tuple(sorted(map(str, entity_ids)))


def derive(mentions: Sequence[LocatedMention], chunks: Sequence[ChunkText]) -> Membership:
    """The lists of one document with these mentions and chunks (all of them, in any order)."""
    if not mentions:  # nothing to place: positions and text do not matter
        return Membership((), {chunk.id: () for chunk in chunks})

    without = [chunk.id for chunk in chunks if chunk.start_char is None]
    if without:
        raise StaleMentions(f"{len(without)} of {len(chunks)} chunks have no position (startChar), e.g. {without[0]}")
    # The chunks with text in order, where each starts and ends, and the document's text (two bytes per unit).
    ordered = sorted((c for c in chunks if c.text), key=lambda c: c.start_char)
    starts = [c.start_char for c in ordered]
    ends: list[int] = []
    pieces = []
    for chunk in ordered:
        before = ends[-1] if ends else 0
        if chunk.start_char != before:
            raise StaleMentions(f"chunk {chunk.id} starts at {chunk.start_char}, the text before it ends at {before}")
        pieces.append(chunk.text.encode("utf-16-le"))
        ends.append(before + len(pieces[-1]) // 2)
    text = b"".join(pieces)
    length = len(text) // 2

    in_document: set[UUID] = set()
    in_chunk: dict[UUID, set[UUID]] = {chunk.id: set() for chunk in chunks}
    for mention in mentions:
        start, end = mention.start_char, mention.end_char
        if start is None or end is None:
            raise StaleMentions(f"mention {mention.id} has no position in the document")
        # Within the text: a slice past its end would be cut off (or empty) and could still compare equal.
        if not 0 <= start < end <= length or text[2 * start:2 * end] != (mention.text or "").encode("utf-16-le"):
            raise StaleMentions(f"the text at {start}-{end} is not that of mention {mention.id}"
                                + (f" (the text ends at {length})" if end > length else ""))
        # From the first chunk ending after the mention's start to the last starting before its end.
        overlapped = ordered[bisect_right(ends, start):bisect_left(starts, end)]
        if overlapped[0].id != mention.chunk_id:
            raise StaleMentions(f"mention {mention.id} starts in chunk {overlapped[0].id}, not in its chunk "
                                f"{mention.chunk_id}")
        if mention.entity_id is not None:
            in_document.add(mention.entity_id)
            for chunk in overlapped:
                in_chunk[chunk.id].add(mention.entity_id)
    return Membership(_listed(in_document), {chunk_id: _listed(ids) for chunk_id, ids in in_chunk.items()})
