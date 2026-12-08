"""The files of the evidence spike (#926): pairs, labels and predictions, one JSON record per line.

A **pair** is a query and a passage graded relevant to its intent, the passage as Search shows it
(``display_text``). A **label** says where the passage's evidence is, as verbatim quotes of that
text, or that its relevance is not localizable (the whole document is relevant, not a part of the
passage). A **prediction** is one method's marks for a pair. Spans are ``(start, end)`` offsets
of the pair's ``text``: ``start`` inclusive, ``end`` exclusive.
"""
from __future__ import annotations

import unicodedata
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from semant_demo.benchmarks.search_relevance.contracts import LANGUAGE_PATTERN, Scalar

Span = tuple[int, int]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Pair(_Record):
    pair_id: str = Field(min_length=1)
    query_id: str
    query: str = Field(min_length=1)
    query_language: str = Field(pattern=LANGUAGE_PATTERN)
    chunk_id: UUID
    chunk_language: str = Field(pattern=LANGUAGE_PATTERN)
    text: str = Field(min_length=1)
    """The passage as Search shows it: hyphenated line breaks joined, other breaks as spaces."""
    joins: tuple[int, ...] = ()
    """Offsets of ``text`` where a hyphenated line break was joined: two stored words for BM25."""
    grade: int
    attributes: dict[str, Scalar] = Field(default_factory=dict)
    """The chunk's sampling properties (``ocr_quality``, ``stratum``, …), for slicing the measures."""


LabelStatus = Literal["todo", "evidence", "document_level"]


class Label(_Record):
    pair_id: str = Field(min_length=1)
    status: LabelStatus = "todo"
    """``evidence``: ``quotes`` hold it; ``document_level``: no part of the passage is the evidence
    (it is relevant as part of its document), so any mark misleads; ``todo``: not labelled yet."""
    quotes: tuple[str, ...] = ()
    """The evidence, each copied verbatim from the pair's ``text`` (found exactly, ``locate``)."""
    labeller: str | None = None
    note: str | None = None


class Prediction(_Record):
    pair_id: str
    method: str
    spans: tuple[Span, ...] = ()
    """What the method marks; empty: it marks nothing."""
    details: dict[str, Any] = Field(default_factory=dict)
    """What the measures can be recomputed from (sentence scores, returned and rejected quotes)."""
    seconds: float = 0.0
    error: str | None = None
    """Why the method gave no answer (a failed call); the pair then counts as marking nothing."""


def occurrences(text: str, quote: str) -> list[Span]:
    """Where ``quote`` occurs verbatim in ``text``, stripped: as given, else composed (NFC), since
    a model or a labeller may compose a passage stored decomposed, or copy it as stored. The text
    never changes, so the spans are offsets of exactly it."""
    for wanted in dict.fromkeys((quote.strip(), unicodedata.normalize("NFC", quote).strip())):
        if not wanted:
            continue
        found, start = [], text.find(wanted)
        while start >= 0:
            found.append((start, start + len(wanted)))
            start = text.find(wanted, start + len(wanted))
        if found:
            return found
    return []


def locate(text: str, quote: str) -> Span | None:
    """The first occurrence of ``quote`` (``occurrences``), or None."""
    found = occurrences(text, quote)
    return found[0] if found else None


def overlaps(a: Span, b: Span) -> bool:
    return a[0] < b[1] and b[0] < a[1]
