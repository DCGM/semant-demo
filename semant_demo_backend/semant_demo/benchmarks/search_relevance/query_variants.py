"""Query variants derived from a dataset's queries when a run starts (#1069).

A variant copies a query with its text changed by a deterministic rule (no model, no cost). The
copy keeps the original's intent and language, so it is judged by the intent's qrels, and its
id is the original's with the variant appended (``fire-lhota.ces:no-diacritics``,
``contracts.variant_query_id``). The dataset never changes: the runner derives the copies of the
queries it selected and marks their results (``RunResult.variant``, ``RunResult.derived_from``).

``no-diacritics`` is how people often type Czech and German (``zena`` for ``žena``, ``Muller``
for ``Müller``). It matches Weaviate's ``asciiFold`` (which follows Lucene's ASCIIFoldingFilter) on the
letters of Latin scripts that were checked against Weaviate 1.40, so it gives the input diacritics
folding (#880) is for:

1. Every letter loses its combining marks (Unicode NFD, then the nonspacing marks ``Mn`` are
   dropped): ``ž`` → ``z``, ``ů`` → ``u``, ``ä`` → ``a``, ``Ř`` → ``R``. Case is kept.
2. A letter that is not a base letter with a mark is replaced by the ASCII spelling
   ``asciiFold`` gives it (``FOLDED``): ``ß`` → ``ss``, ``ẞ`` → ``SS``, ``ł`` → ``l``,
   ``ø`` → ``o``, ``đ`` → ``d``, ``æ`` → ``ae``, ``œ`` → ``oe``, ``þ`` → ``th``, ``ı`` → ``i``.
   Any other character stays as it is.

A query whose text this does not change gets no copy (most English queries).
"""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from typing import Literal

from .contracts import Query, variant_query_id

NO_DIACRITICS = "no-diacritics"
Variant = Literal["no-diacritics"]
VARIANTS: tuple[Variant, ...] = (NO_DIACRITICS,)

FOLDED = {
    "ß": "ss", "ẞ": "SS", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D",
    "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "þ": "th", "Þ": "TH", "ı": "i", "ħ": "h", "Ħ": "H",
    "ŧ": "t", "Ŧ": "T", "ĳ": "ij", "Ĳ": "IJ",
}
"""Latin letters without a decomposition into base letter and mark, spelled as Weaviate's
``asciiFold`` spells them (each checked against Weaviate 1.40: the indexed letter is found by its
spelling here)."""


def remove_diacritics(text: str) -> str:
    """The text without diacritics, by the module's two rules."""
    plain = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", "".join(FOLDED.get(c, c) for c in plain))


RULES = {NO_DIACRITICS: remove_diacritics}


def derive(query: Query, variant: Variant) -> Query | None:
    """The query's copy in the variant, or None when the rule leaves its text unchanged."""
    text = RULES[variant](query.text)
    if text == query.text:
        return None
    return query.model_copy(update={"query_id": variant_query_id(query.query_id, variant), "text": text})


def derive_queries(queries: Iterable[Query], variants: Iterable[Variant]) -> dict[str, tuple[Query, str, Variant]]:
    """Derived query id -> (the copy, its original's id, the variant), for every query a variant changes."""
    found: dict[str, tuple[Query, str, Variant]] = {}
    for query in queries:
        for variant in variants:
            copy = derive(query, variant)
            if copy is not None:
                found[copy.query_id] = (copy, query.query_id, variant)
    return found
