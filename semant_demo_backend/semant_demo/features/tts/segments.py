"""Cutting text into speech segments and preparing it for synthesis (#350); no I/O.

A segment ends at a sentence end where one lies in the second half of the allowed length,
otherwise at a space, otherwise at the length itself (never inside a surrogate pair: Python
indices are code points). Offsets here are Python string indices; callers convert to and from
the UTF-16 offsets of the API (``annotations.offsets``).

``speech_text`` is what is sent to the provider: line-end hyphenation joined and whitespace
collapsed. It is a copy for speech only; the canonical text and its offsets are never changed.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"[.!?…;:][\"'»«“”’)\]]*(?=\s)")
_HYPHENATED_BREAK = re.compile(r"(?<=\w)[-¬]\s*\n\s*(?=\w)")
_SPACE = re.compile(r"\s+")
MIN_SENTENCE_SHARE = 0.5
"""A sentence end before this share of the allowed length is not used: the segment would be short."""


def speech_text(text: str) -> str:
    """``text`` as spoken: words split across lines joined, whitespace collapsed, ends trimmed."""
    return _SPACE.sub(" ", _HYPHENATED_BREAK.sub("", text)).strip()


def skip_space(text: str, start: int) -> int:
    """The first index from ``start`` that is not whitespace (``len(text)`` if none)."""
    while start < len(text) and text[start].isspace():
        start += 1
    return start


def cut(text: str, start: int, limit: int) -> int:
    """Where the segment of ``text`` from ``start`` (at most ``limit`` characters) ends."""
    end = start + limit
    if end >= len(text):
        return len(text)
    window = text[start:end + 1]  # one more: a sentence end right at the limit, followed by a space
    ends = [m.end() for m in _SENTENCE_END.finditer(window) if m.end() <= limit]
    if ends and ends[-1] >= limit * MIN_SENTENCE_SHARE:
        return start + ends[-1]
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
    """Consecutive texts (e.g. a document's chunks) joined for segmenting, with a separator after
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
                pieces.append("\n")
                offset += 1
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
