"""Text normalizers of the benchmark's extra searchable fields (#1068,
docs/SEARCH_BENCHMARK.md#extra-fields-and-cost).

An extra field (``RunnerConfig.fields``) holds a chunk property normalized at ingestion, e.g. a
folded, stemmed or lemmatized copy of ``text``; a configuration whose BM25 properties name such a
field normalizes its keyword query with the same normalizer. The runner records the time both
take (ingestion per field, query per search), apart from embedding and search latency.

A normalizer takes a batch of texts (a lemmatizer may want whole batches) and returns one
normalized text per input. ``version`` is part of a field's identity in the store: change it
when the normalizer's output changes. Only trivial normalizers live here; language-specific ones
(#880) are added with ``register``.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Normalizer:
    name: str
    version: str
    normalize: Callable[[Sequence[str]], list[str]]
    description: str = ""

    def one(self, text: str) -> str:
        [found] = self.normalize([text])
        return found


NORMALIZERS: dict[str, Normalizer] = {}


def register(normalizer: Normalizer) -> Normalizer:
    """Make ``normalizer`` available to configurations by its name; a name is registered once."""
    known = NORMALIZERS.get(normalizer.name)
    if known is not None and known != normalizer:
        raise ValueError(f"a normalizer named {normalizer.name} is registered already")
    NORMALIZERS[normalizer.name] = normalizer
    return normalizer


def get_normalizer(name: str) -> Normalizer:
    if name not in NORMALIZERS:
        raise KeyError(f"unknown normalizer {name} (known: {', '.join(sorted(NORMALIZERS)) or 'none'})")
    return NORMALIZERS[name]


register(Normalizer("lowercase", "1", lambda texts: [t.lower() for t in texts],
                    "Python's str.lower; a trivial normalizer for tests and as a reference"))
