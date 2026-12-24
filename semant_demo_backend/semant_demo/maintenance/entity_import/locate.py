"""Exact locations of source mentions in a document's canonical text (#945).

The canonical text is the document's chunks in ``order`` (``features/documents/positions.py``);
positions are UTF-16 code units from its start. A source fragment names a page, a line and code
points in that line's text. It is placed only through chunks whose ``layoutStart`` is ``exact``:
the walk the frontend does from an anchor (``page_layout.anchors.replay``) is repeated for every
such chunk, and where each line's text lands in the document is recorded. A chunk whose walk does
not give its own text exactly places nothing. Then the fragment's own text must equal the
canonical text at the place found. There is no approximate or fuzzy fallback: a fragment that
cannot be placed exactly makes its whole mention skipped, with a reason:

``page_not_in_manifest``   the PAGE file's page is not in the document's page manifest
``line_not_in_layout``     the line is not in semANT's page file (or the page has none), e.g. a
                           line dropped for low OCR confidence
``duplicate_line_id``      the line's id occurs more than once on the page (PAGE file or semANT's)
``no_exact_anchor``        the line, or the fragment's part of it, is in no chunk placed exactly
``ambiguous_anchor``       the fragment's part of the line is in the walk of a chunk whose walk
                           overlaps another chunk's on some line (e.g. chunks ``Jan Jan`` and ``Jan
                           Jan X`` anchored at 0 and 4 of the line ``Jan Jan Jan X``). Chunks never
                           overlap in the text, so one of the two anchors is wrong, and which one is
                           unknown: nothing either of them walks is placed
``fragment_text_mismatch`` the line's text in the PAGE file differs from semANT's, or the text at
                           the place found is not the fragment's
``unsupported_span``       the fragments of a multipart mention are not consecutive in the text,
                           separated only by line or region separators or a hyphenation join (at a
                           chunk boundary, where chunks are joined without the separator, only by
                           spaces or a hyphenation mark)
``incomplete_fragments`` / ``invalid_fragments``  from the source (``source.py``)
``duplicate_span``         another mention of the document has the same span (the first is kept)
"""
import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from semant_demo.features.annotations.offsets import code_point_offset, utf16_offset
from semant_demo.features.documents.positions import text_length
from semant_demo.maintenance.entity_import.source import SourceMention, SourcePage

PAGE_NOT_IN_MANIFEST = "page_not_in_manifest"
LINE_NOT_IN_LAYOUT = "line_not_in_layout"
DUPLICATE_LINE_ID = "duplicate_line_id"
NO_EXACT_ANCHOR = "no_exact_anchor"
AMBIGUOUS_ANCHOR = "ambiguous_anchor"
FRAGMENT_TEXT_MISMATCH = "fragment_text_mismatch"
UNSUPPORTED_SPAN = "unsupported_span"
DUPLICATE_SPAN = "duplicate_span"

_JOIN = re.compile(r"[ \t]*(?:[-­‐‑¬⸗=][ \t]*)?\n{1,2}[ \t]*")
"""What may separate the fragments of one mention: a line or region separator, with spaces and
one hyphenation mark (hyphen, soft hyphen, ¬, ⸗, =) before it."""
_BOUNDARY_JOIN = re.compile(r"[ \t]*(?:[-\u00ad\u2010\u2011\u00ac\u2e17=][ \t]*)?")
"""The same at a chunk boundary, where the line separator is not in the text."""


@dataclass(frozen=True)
class Segment:
    """A piece of a line placed in the document: line units ``[start, end)`` are document units
    from ``document``."""
    start: int
    end: int
    document: int


@dataclass
class LineMap:
    """Where the lines of a document's page files are in its canonical text."""
    segments: dict[tuple[str, str], list[Segment]] = field(default_factory=lambda: defaultdict(list))
    layout_lines: dict[tuple[str, str], str] = field(default_factory=dict)
    """The text of every line in semANT's page files."""
    pages: frozenset[str] = frozenset()
    """The pages of the page manifest."""
    duplicate_lines: set[tuple[str, str]] = field(default_factory=set)
    """Lines whose id occurs more than once on their page."""
    ambiguous: dict[tuple[str, str], list[tuple[int, int]]] = field(default_factory=lambda: defaultdict(list))
    """Per line, the line units ``[start, end)`` walked by an ambiguous chunk: placed nowhere."""
    unplaced_chunks: int = 0
    """Chunks with an ``exact`` anchor that is malformed or whose walk did not give their text."""
    ambiguous_chunks: int = 0
    """Chunks whose walk overlaps another chunk's on a line (one of the two anchors is wrong); they
    place nothing, so ``segments`` never overlap."""


Walked = list[tuple[tuple[str, str], Segment, tuple[str, int, int]]]
"""Per line a walk passes: its key (page, line id), its part, and the physical line (page, region
index, line index), which tells apart two lines with the same id."""


def _walk(pages: Mapping[str, Mapping[str, Any]], page_order: Sequence[str], anchor: Mapping[str, Any],
          length: int, position: int) -> tuple[str, Walked] | None:
    """The text of ``length`` units from ``anchor`` as ``replay`` gives it, and where each line's
    part of it is; None when the anchor's page or line is not there."""
    if anchor.get("pageId") not in page_order:
        return None
    parts: list[str] = []
    placed: Walked = []
    remaining, started = length, False
    for page_id in page_order[page_order.index(anchor["pageId"]):]:
        for r, region in enumerate((pages.get(page_id) or {}).get("regions", [])):
            for i, line in enumerate(region["lines"]):
                text = line["text"] or ""
                if not started:
                    if page_id != anchor["pageId"] or line["id"] != anchor["lineId"]:
                        continue
                    started, offset = True, anchor["offset"]
                else:
                    separator = ("\n" if i else "\n\n")[:remaining]
                    parts.append(separator)
                    remaining -= len(separator)
                    position += len(separator)
                    offset = 0
                if remaining <= 0:
                    return "".join(parts), placed
                taken = min(text_length(text) - offset, remaining)
                if taken > 0:
                    placed.append(((page_id, line["id"]), Segment(offset, offset + taken, position), (page_id, r, i)))
                    parts.append(text[code_point_offset(text, offset):code_point_offset(text, offset + taken)])
                    remaining -= taken
                    position += taken
                if remaining <= 0:
                    return "".join(parts), placed
    return ("".join(parts), placed) if started else None


def line_map(pages: Mapping[str, Mapping[str, Any]], page_order: Sequence[str], chunks: Sequence) -> LineMap:
    """The places of the lines of ``pages`` (page id -> page file) in the text of ``chunks`` (in
    order, each with ``text``, ``start_char`` and ``layout_start``)."""
    result = LineMap(pages=frozenset(page_order))
    walks: list[Walked] = []
    for page_id in page_order:
        for region in (pages.get(page_id) or {}).get("regions", []):
            for line in region["lines"]:
                if (page_id, line["id"]) in result.layout_lines:
                    result.duplicate_lines.add((page_id, line["id"]))
                result.layout_lines[(page_id, line["id"])] = line["text"] or ""
    for chunk in chunks:
        anchor = chunk.layout_start
        if not anchor or anchor.get("match") != "exact" or not chunk.text:
            continue
        if not (isinstance(anchor.get("pageId"), str) and isinstance(anchor.get("lineId"), str)
                and type(anchor.get("offset")) is int and anchor["offset"] >= 0):
            result.unplaced_chunks += 1  # a malformed anchor places nothing
            continue
        walked = _walk(pages, page_order, anchor, text_length(chunk.text), chunk.start_char)
        if walked is None or walked[0] != chunk.text:
            result.unplaced_chunks += 1
            continue
        walks.append(walked[1])
    # Chunks are disjoint in the text, so two walks over the same units of a line contradict each
    # other: one anchor is wrong, and nothing tells which. Physical lines, not ids, are compared:
    # two lines with the same id are two lines.
    by_line: dict[tuple[str, int, int], list[tuple[Segment, int]]] = defaultdict(list)
    for index, walk in enumerate(walks):
        for _, segment, physical in walk:
            by_line[physical].append((segment, index))
    ambiguous: set[int] = set()
    for placed in by_line.values():
        placed.sort(key=lambda item: item[0].start)
        for i, (first, first_walk) in enumerate(placed):
            for second, second_walk in placed[i + 1:]:
                if second.start >= first.end:
                    break  # sorted by start: no later segment overlaps ``first`` either
                if second_walk != first_walk:
                    ambiguous |= {first_walk, second_walk}
    result.ambiguous_chunks = len(ambiguous)
    for index, walk in enumerate(walks):
        for key, segment, _ in walk:
            if index in ambiguous:
                result.ambiguous[key].append((segment.start, segment.end))
            else:
                result.segments[key].append(segment)
    for segments in result.segments.values():
        segments.sort(key=lambda s: s.start)
    return result


@dataclass(frozen=True)
class Located:
    """A mention placed in the document: ``[start, end)`` in UTF-16 units from its start."""
    mention: SourceMention
    start: int
    end: int


@dataclass(frozen=True)
class Skipped:
    mention: SourceMention
    reason: str
    detail: str = ""


class Document:
    """A document's canonical text, for placing fragments."""

    def __init__(self, chunks: Sequence):
        self.units = b"".join(c.text.encode("utf-16-le") for c in chunks)
        self.chunk_starts = frozenset(c.start_char for c in chunks)

    def text(self, start: int, end: int) -> str:
        return self.units[2 * start:2 * end].decode("utf-16-le", errors="replace")

    def __len__(self) -> int:
        return len(self.units) // 2


def _segment(segments: list[Segment], unit: int, *, end: bool) -> Segment | None:
    """The segment holding line unit ``unit`` (with ``end``: the one a span ending there ends in)."""
    i = bisect_right([s.start for s in segments], unit - 1 if end else unit) - 1
    if i < 0:
        return None
    segment = segments[i]
    return segment if (segment.start < unit <= segment.end if end else segment.start <= unit < segment.end) else None


def _line_start(lines: LineMap, key: tuple[str, str]) -> int | None:
    """Where the line's text begins in the document, None when its start is placed nowhere."""
    return next((s.document for s in lines.segments.get(key, []) if s.start == 0), None)


def _place(page: SourcePage, fragment, lines: LineMap, document: Document) -> tuple[int, int] | tuple[str, str]:
    key = (page.page_id, fragment.line_id)
    if key not in lines.layout_lines:
        return LINE_NOT_IN_LAYOUT, f"line {fragment.line_id}"
    if fragment.line_id in page.duplicate_lines or key in lines.duplicate_lines:
        return DUPLICATE_LINE_ID, f"line {fragment.line_id}"
    source = page.lines.get(fragment.line_id, "")
    if source != lines.layout_lines[key]:  # offsets of one text are no positions in another
        return FRAGMENT_TEXT_MISMATCH, f"line {fragment.line_id} differs from semANT's"
    start, end = utf16_offset(source, fragment.start), utf16_offset(source, fragment.end)
    if any(a < end and start < b for a, b in lines.ambiguous.get(key, ())):
        return AMBIGUOUS_ANCHOR, f"line {fragment.line_id} {fragment.start}-{fragment.end}: conflicting chunk anchors"
    segments = lines.segments.get(key, [])
    first, last = _segment(segments, start, end=False), _segment(segments, end, end=True)
    if first is None or last is None:
        return NO_EXACT_ANCHOR, f"line {fragment.line_id} {fragment.start}-{fragment.end}"
    placed = first.document + start - first.start, last.document + end - last.start
    if placed[1] - placed[0] != end - start or document.text(*placed) != source[fragment.start:fragment.end]:
        return FRAGMENT_TEXT_MISMATCH, f"line {fragment.line_id} {fragment.start}-{fragment.end}"
    return placed


def locate(page: SourcePage, mention: SourceMention, lines: LineMap, document: Document) -> Located | Skipped:
    """The mention's span in the document, or why it has none."""
    if mention.problem:
        return Skipped(mention, mention.problem)
    if page.page_id not in lines.pages:
        return Skipped(mention, PAGE_NOT_IN_MANIFEST, f"page {page.page_id}")
    spans = []
    for fragment in mention.fragments:
        placed = _place(page, fragment, lines, document)
        if isinstance(placed[0], str):
            return Skipped(mention, *placed)
        spans.append(placed)
    for i, ((_, end), (start, _)) in enumerate(zip(spans, spans[1:])):
        gap = document.text(end, start) if start >= end else None
        line = mention.fragments[i + 1].line_id
        # At a chunk boundary the separator before a line is not in the text: a join there needs
        # another line that begins exactly where a chunk does, within the gap.
        at_boundary = line != mention.fragments[i].line_id and (
            (begins := _line_start(lines, (page.page_id, line))) is not None
            and begins in document.chunk_starts and end <= begins <= start)
        if gap is None or not (_JOIN.fullmatch(gap) or (at_boundary and _BOUNDARY_JOIN.fullmatch(gap))):
            return Skipped(mention, UNSUPPORTED_SPAN, f"{len(spans)} fragments")
    return Located(mention, spans[0][0], spans[-1][1])


def locate_all(pages: Sequence[SourcePage], lines: LineMap, document: Document
               ) -> tuple[list[Located], list[Skipped]]:
    """Every mention of the pages (in page order, then ``mention_id``): the located ones, each span
    once, and the skipped ones."""
    located: list[Located] = []
    skipped: list[Skipped] = []
    seen: dict[tuple[int, int], Located] = {}
    for page in pages:
        for mention in page.mentions:
            result = locate(page, mention, lines, document)
            if isinstance(result, Located):
                if (result.start, result.end) in seen:
                    first = seen[(result.start, result.end)].mention
                    result = Skipped(mention, DUPLICATE_SPAN, f"same span as {first.page_id} {first.mention_id}")
                else:
                    seen[(result.start, result.end)] = result
                    located.append(result)
                    continue
            skipped.append(result)
    return located, skipped
