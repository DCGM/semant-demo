"""The measures of the evidence spike (#926), for one method's predictions against the labels.

Per labelled pair, a method's outcome is one of:

* ``hit``: an evidence pair where a mark overlaps the evidence;
* ``miss``: an evidence pair marked, but nowhere on the evidence;
* ``nothing``: nothing marked (on an evidence pair: the evidence is not shown);
* ``misled``: a document-level pair marked (no part of it is the evidence);
* ``clean``: a document-level pair left unmarked, as it should be.

A mark is misleading when it overlaps no evidence (every mark of a document-level pair).
"""
from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from semant_demo.benchmarks.evidence_spans.records import Label, Pair, Prediction, Span, overlaps

Labelled = dict[str, tuple[Label, list[Span]]]


def outcome(prediction: Prediction, label: Label, evidence: Sequence[Span]) -> str:
    if label.status == "document_level":
        return "misled" if prediction.spans else "clean"
    if not prediction.spans:
        return "nothing"
    return "hit" if any(overlaps(mark, span) for mark in prediction.spans for span in evidence) else "miss"


def misleading_marks(prediction: Prediction, evidence: Sequence[Span]) -> int:
    return sum(not any(overlaps(mark, span) for span in evidence) for mark in prediction.spans)


def percentile(values: Sequence[float], q: float) -> float | None:
    """The ``q`` quantile, interpolated between the nearest values (None without values)."""
    if not values:
        return None
    ordered = sorted(values)
    at = q * (len(ordered) - 1)
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (at - low), 4)


@dataclass
class Measures:
    method: str
    pairs: int = 0
    evidence_pairs: int = 0
    document_level_pairs: int = 0
    outcomes: Counter = field(default_factory=Counter)
    marks: int = 0
    misleading: int = 0
    marked_chars: int = 0
    failed: int = 0
    returned_quotes: int = 0
    rejected_quotes: int = 0
    unpredicted: int = 0
    """Labelled pairs the method has no prediction for (an incomplete run)."""

    def rate(self, part: int, whole: int) -> float | None:
        return round(part / whole, 3) if whole else None

    def summary(self) -> dict[str, Any]:
        o = self.outcomes
        return {
            "method": self.method, "pairs": self.pairs, "evidence_pairs": self.evidence_pairs,
            "document_level_pairs": self.document_level_pairs,
            "hit_rate": self.rate(o["hit"], self.evidence_pairs),
            "miss_rate": self.rate(o["miss"], self.evidence_pairs),
            "nothing_rate": self.rate(o["nothing"] + o["clean"], self.pairs),
            "evidence_unmarked_rate": self.rate(o["nothing"], self.evidence_pairs),
            "document_level_marked_rate": self.rate(o["misled"], self.document_level_pairs),
            "misleading_mark_share": self.rate(self.misleading, self.marks),
            "mean_marked_chars": round(self.marked_chars / self.marks, 1) if self.marks else None,
            "failed_pairs": self.failed,
            "rejected_quote_share": self.rate(self.rejected_quotes, self.returned_quotes),
            "unpredicted_pairs": self.unpredicted,
        }


def measure(method: str, labelled: Labelled, predictions: dict[str, Prediction],
            pairs: dict[str, Pair] | None = None, keep: Callable[[Pair], bool] = lambda pair: True) -> Measures:
    """The measures of ``method`` over the labelled pairs (those ``keep`` accepts, given ``pairs``)."""
    m = Measures(method)
    for pair_id, (label, evidence) in labelled.items():
        if pairs is not None and not keep(pairs[pair_id]):
            continue
        prediction = predictions.get(pair_id)
        if prediction is None:
            m.unpredicted += 1
            continue
        m.pairs += 1
        m.evidence_pairs += label.status == "evidence"
        m.document_level_pairs += label.status == "document_level"
        m.outcomes[outcome(prediction, label, evidence)] += 1
        m.marks += len(prediction.spans)
        m.misleading += misleading_marks(prediction, evidence)
        m.marked_chars += sum(end - start for start, end in prediction.spans)
        m.failed += prediction.error is not None
        if "returned" in prediction.details:
            m.returned_quotes += prediction.details["returned"]
            m.rejected_quotes += len(prediction.details.get("rejected", ()))
    return m


def page_summary(pages: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Latency and cost per page of results (full pages only, when there are any)."""
    full = [p for p in pages if p["pairs"] == max((q["pairs"] for q in pages), default=0)]
    seconds = [p["seconds"] for p in full]
    costs = [p["cost_usd"] for p in full if p.get("cost_usd") is not None]
    return {"pages": len(full), "page_size": full[0]["pairs"] if full else None,
            "page_seconds_p50": percentile(seconds, 0.5), "page_seconds_p95": percentile(seconds, 0.95),
            "page_cost_usd_mean": round(statistics.fmean(costs), 6) if costs else None}
