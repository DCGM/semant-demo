"""Sentences of a passage for the evidence spike (#926): spans of its display text.

OCR text of historical Czech, German and English print: a sentence ends at ``.``, ``!``, ``?`` or
``…`` (with closing quotes or brackets) before whitespace and a capital letter or an opening
quote, except after an initial (``T. G. Masaryk``), a number (``12. března``, ``am 3. Mai``) or a
known abbreviation. A sentence longer than ``MAX_CHARS`` is cut at a clause (``;``, ``:``, then
``,``) nearest its middle, so a mark stays short; a piece shorter than ``MIN_CHARS`` (a running
head, a lone page number) joins its neighbour. Uncertain boundaries are left unsplit: a sentence
too long is a weaker mark, a sentence cut in two a wrong one.
"""
import re

from semant_demo.benchmarks.evidence_spans.records import Span

MAX_CHARS = 300
MIN_CHARS = 20

ABBREVIATIONS = frozenset({
    # Czech
    "sv", "čís", "str", "roč", "tzv", "tj", "atd", "apod", "resp", "srv", "viz", "pí", "sl", "odd", "obr",
    "tab", "kap", "pozn", "př", "např", "mj", "ing", "mudr", "judr", "phdr", "dr", "prof", "doc", "kr", "zl",
    "kč", "hl", "ul", "nám", "okr", "ev",
    # German
    "nr", "hr", "fr", "frl", "geb", "gest", "vgl", "bzw", "usw", "ca", "evtl", "ggf", "bez", "abs", "art", "bd",
    "jhdt", "jh", "st", "sog", "fl",
    # English
    "mr", "mrs", "ms", "messrs", "rev", "gen", "col", "capt", "lt", "sgt", "jr", "sr", "co", "inc", "ltd",
    "vol", "no", "pp", "fig", "etc", "vs", "ibid", "cf", "esq",
    # months (all three languages)
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "okt", "nov", "dec", "dez",
})
"""Lowercase, without the full stop; a single letter is an initial anyway."""

_END = re.compile(r"[.!?…]+[\"'»«“”„)\]]*(?=\s)")
_OPENING = "\"'»«“”„(["
_CLAUSES = (re.compile(r"[;:](?=\s)"), re.compile(r",(?=\s)"))


def sentences(text: str) -> list[Span]:
    """The sentences of ``text`` in order, each without surrounding whitespace; together they
    hold every non-space character of ``text``."""
    pieces: list[Span] = []
    start = 0
    for match in _END.finditer(text):
        end = match.end()
        if _is_boundary(text, match.start(), end):
            pieces.append((start, end))
            start = end
    pieces.append((start, len(text)))
    trimmed = [span for span in (_trim(text, s, e) for s, e in pieces) if span[0] < span[1]]
    short = [piece for span in trimmed for piece in _cut(text, span)]
    return _merge_fragments(short)


def _is_boundary(text: str, stop: int, end: int) -> bool:
    """Whether the punctuation at ``stop`` ends a sentence; ``end`` follows its closing marks."""
    following = text[end:].lstrip().lstrip(_OPENING)
    if not following[:1].isupper():
        return False  # a sentence starts with a capital letter
    if text[stop] != ".":
        return True  # "!", "?" and "…" always end one
    token = re.search(r"[^\W_]+$", text[:stop])
    if token is None:
        return True
    word = token.group()
    if word.isdigit() or len(word) == 1:
        return False  # a date or ordinal ("12. března"), an initial ("T. G.")
    return word.lower() not in ABBREVIATIONS


def _trim(text: str, start: int, end: int) -> Span:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _cut(text: str, span: Span) -> list[Span]:
    """``span`` in pieces of at most ``MAX_CHARS`` where it has clause marks to cut at."""
    start, end = span
    if end - start <= MAX_CHARS:
        return [span]
    middle = (start + end) // 2
    for clause in _CLAUSES:
        cuts = [m.end() for m in clause.finditer(text, start, end) if start + MIN_CHARS <= m.end() <= end - MIN_CHARS]
        if cuts:
            at = min(cuts, key=lambda cut: abs(cut - middle))
            return _cut(text, _trim(text, start, at)) + _cut(text, _trim(text, at, end))
    return [span]  # no clause to cut at: one long sentence


def _merge_fragments(spans: list[Span]) -> list[Span]:
    merged: list[Span] = []
    for span in spans:
        if merged and (span[1] - span[0] < MIN_CHARS or merged[-1][1] - merged[-1][0] < MIN_CHARS):
            merged[-1] = (merged[-1][0], span[1])
        else:
            merged.append(span)
    return merged
