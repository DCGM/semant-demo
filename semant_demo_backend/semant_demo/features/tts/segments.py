"""Cutting text into speech segments and preparing it for synthesis (#350); no I/O.

A segment is made of whole units where it can: it ends at the last paragraph end, else the last
sentence end, that leaves it at least ``MIN_UNIT_SHARE`` of the allowed length; a sentence longer
than that may run on to ``SENTENCE_OVERRUN`` times the length to end where it ends. Otherwise it
ends at a space, otherwise at the length itself (never inside a surrogate pair: Python indices
are code points). Offsets here are Python string indices; callers convert to and from
the UTF-16 offsets of the API (``annotations.offsets``).

``speech_text`` is what is sent to the provider: line-end hyphenation joined and whitespace
collapsed. It is a copy for speech only; the canonical text and its offsets are never changed.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"[.!?…;:][\"'»«“”’)\]]*(?=\s)")
_PARAGRAPH_END = re.compile(r"\n\s*\n|(?<=[.!?…:;\"'»“”’)\]])[ \t]*\n")
_HYPHENATED_BREAK = re.compile(r"(?<=\w)[-¬]\s*\n\s*(?=\w)")
_SPACE = re.compile(r"\s+")
MIN_UNIT_SHARE = 0.3
"""A paragraph or sentence end before this share of the allowed length is not used: the segment
(and the part highlighted in the reader) would be very short."""
PARAGRAPH_SEPARATOR = "\n\n"
"""Between joined texts at a paragraph end: a paragraph end of ``cut``."""
SENTENCE_OVERRUN = 1.3
"""A segment may run on to this many times its allowed length to end at a sentence end."""


def speech_text(text: str) -> str:
    """``text`` as spoken: words split across lines joined, whitespace collapsed, ends trimmed."""
    return _SPACE.sub(" ", _HYPHENATED_BREAK.sub("", text)).strip()


def skip_space(text: str, start: int) -> int:
    """The first index from ``start`` that is not whitespace (``len(text)`` if none)."""
    while start < len(text) and text[start].isspace():
        start += 1
    return start


def cut(text: str, start: int, limit: int) -> int:
    """Where the segment of ``text`` from ``start`` (about ``limit`` characters) ends."""
    end = start + limit
    if end >= len(text):
        return len(text)
    shortest = limit * MIN_UNIT_SHARE
    window = text[start:end + 1]  # one more: a sentence end right at the limit, followed by a space
    paragraphs = [m.start() for m in _PARAGRAPH_END.finditer(window) if shortest <= m.start() <= limit]
    if paragraphs:
        return start + paragraphs[-1]
    sentences = [m.end() for m in _SENTENCE_END.finditer(window) if shortest <= m.end() <= limit]
    if sentences:
        return start + sentences[-1]
    longer = text[start:start + int(limit * SENTENCE_OVERRUN) + 1]
    overrun = next((m.end() for m in _SENTENCE_END.finditer(longer, limit) if m.end() < len(longer)), None)
    if overrun is not None:
        return start + overrun
    space = window.rfind(" ", 0, limit + 1)
    if space <= 0:
        space = max(window.rfind("\n", 0, limit + 1), window.rfind("\t", 0, limit + 1))
    return start + space if space > 0 else end


@dataclass(frozen=True)
class Piece:
    """The part ``[start, end)`` (indices of its text) of one source text that a joined text holds
    from ``offset``."""
    key: object
    text: str
    start: int
    end: int
    offset: int


class Joined:
    """Consecutive texts (e.g. a document's chunks) joined for segmenting, with a blank line after
    each one that ``breaks`` (a paragraph end); every joined index maps back to a piece."""

    def __init__(self, parts: Sequence[tuple[object, str, int, int, bool]]):
        """``parts``: ``(key, text, start, end, breaks)``, of which ``text[start:end]`` is used."""
        self.pieces: list[Piece] = []
        pieces: list[str] = []
        offset = 0
        for index, (key, text, start, end, breaks) in enumerate(parts):
            self.pieces.append(Piece(key, text, start, end, offset))
            pieces.append(text[start:end])
            offset += end - start
            if breaks and index + 1 < len(parts):
                pieces.append(PARAGRAPH_SEPARATOR)
                offset += len(PARAGRAPH_SEPARATOR)
        self.text = "".join(pieces)

    def locate(self, index: int, *, closing: bool) -> tuple[Piece, int]:
        """The piece and the index in its text of joined index ``index``. ``closing``: an index at
        a boundary (or in a separator) is the end of the earlier piece, else the start of the later."""
        for position, piece in enumerate(self.pieces):
            length = piece.end - piece.start
            last = position + 1 == len(self.pieces)
            if index < piece.offset + length or (closing and index <= piece.offset + length) or last:
                return piece, piece.start + min(max(index - piece.offset, 0), length)
            following = self.pieces[position + 1]
            if index < following.offset:  # in the separator
                return (piece, piece.end) if closing else (following, following.start)
        raise ValueError("A joined text has at least one piece")
