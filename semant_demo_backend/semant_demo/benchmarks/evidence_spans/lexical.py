"""740a's word marks in Python, the spike's baseline (#926): how often do the query's words already
point at the evidence?

The same rule as the browser's ``features/search/queryMatches.ts`` (#925): whole words of
Weaviate's ``word`` tokenization (runs of letters and digits), lowercased letter by letter as
Weaviate does, without the ``en`` stopwords of the ``Chunks`` collection, no diacritics folding or
morphology, and words split where the display text joined a hyphenated line break.
``tests/test_evidence_spans.py`` checks that the stopwords are the browser's.
"""
import re
import unicodedata
from collections.abc import Sequence

from semant_demo.benchmarks.evidence_spans.records import Span

WORD = re.compile(r"[^\W_]+")
"""A run of letters and digits: Python's ``\\w`` is letters, digits and the underscore."""

BM25_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "if", "in", "into", "is", "it", "no", "not",
    "of", "on", "or", "such", "that", "the", "their", "then", "there", "these", "they", "this", "to", "was",
    "will", "with"})


def bm25_lower(word: str) -> str:
    """Lowercased letter by letter (Go's simple case mapping): ``İ`` is ``i``, a final ``Σ`` is ``σ``."""
    return "".join("i" if letter == "İ" else letter.lower() for letter in word)


def search_terms(query: str) -> list[str]:
    """The distinct lowercase terms of a query that BM25 searches (composed, without stopwords)."""
    terms: dict[str, None] = {}
    for match in WORD.finditer(unicodedata.normalize("NFC", query)):
        lower = bm25_lower(match.group())
        if lower not in BM25_STOPWORDS:
            terms[lower] = None
    return list(terms)


def term_spans(text: str, terms: Sequence[str], joins: Sequence[int] = ()) -> list[Span]:
    """The words of ``text`` that are one of ``terms``, split at ``joins``; touching parts of one
    word are one span."""
    wanted = set(terms)
    spans: list[Span] = []

    def mark(start: int, end: int) -> None:
        if spans and spans[-1][1] == start:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))

    following = 0  # the first join not before the current word
    for match in WORD.finditer(text):
        start, end = match.span()
        while following < len(joins) and joins[following] <= start:
            following += 1
        while following < len(joins) and joins[following] < end:
            if bm25_lower(text[start:joins[following]]) in wanted:
                mark(start, joins[following])
            start = joins[following]
            following += 1
        if bm25_lower(text[start:end]) in wanted:
            mark(start, end)
    return spans
