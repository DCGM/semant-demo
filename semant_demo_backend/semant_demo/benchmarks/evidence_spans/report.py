"""The evidence spike's report (#926): Markdown with the measures of every method, sliced by
language pair and OCR quality, the margin sweep of ``sentence-similarity`` and, only on request,
examples. Examples quote corpus text: leave them out of anything published until #926's decision
on corpus text allows it."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from semant_demo.benchmarks.evidence_spans.methods import standout_sentence
from semant_demo.benchmarks.evidence_spans.metrics import Labelled, measure, outcome, page_summary
from semant_demo.benchmarks.evidence_spans.records import Pair, Prediction

MARGINS = (0.0, 0.02, 0.05, 0.08, 0.12)
COLUMNS = ("hit_rate", "miss_rate", "evidence_unmarked_rate", "document_level_marked_rate", "misleading_mark_share",
           "mean_marked_chars", "rejected_quote_share", "failed_pairs")


def _cell(value: Any) -> str:
    return "–" if value is None else str(value)


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value:.0%}"


def _is_rate(column: str) -> bool:
    return column.endswith(("_rate", "_share"))


def _table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return lines


def with_margin(prediction: Prediction, margin: float) -> Prediction:
    """A ``sentence-similarity`` prediction recomputed for another margin from its stored scores."""
    spans = standout_sentence(prediction.details.get("sentences", []), prediction.details.get("scores", []), margin)
    return prediction.model_copy(update={"spans": spans})


def _marked(text: str, marks: Sequence[tuple[int, int]], evidence: Sequence[tuple[int, int]]) -> str:
    """``text`` with marks as ``[[…]]`` and the labelled evidence as ``{{…}}``."""
    edges: list[tuple[int, int, str]] = []
    for start, end in marks:
        edges += [(start, 1, "[["), (end, 0, "]]")]
    for start, end in evidence:
        edges += [(start, 2, "{{"), (end, 0, "}}")]
    out, last = [], 0
    for at, _, mark in sorted(edges):
        out += [text[last:at], mark]
        last = at
    return "".join(out + [text[last:]])


def render(pairs: dict[str, Pair], labelled: Labelled, runs: dict[str, tuple[dict[str, Any], dict[str, Prediction]]],
           inputs: dict[str, Any], examples: int = 0) -> str:
    """``runs``: method -> (its provenance file, its predictions by pair id)."""
    counts = {status: sum(label.status == status for label, _ in labelled.values())
              for status in ("evidence", "document_level")}
    lines = ["# Evidence spans spike (#926)", "",
             f"Pairs: {len(pairs)}; labelled: {len(labelled)} ({counts['evidence']} with evidence, "
             f"{counts['document_level']} document-level).", ""]
    lines += [f"- {key}: `{value}`" for key, value in inputs.items()] + [""]

    lines += ["## Methods", "", "Rates of evidence pairs, except *document-level marked* (of document-level pairs) "
              "and *misleading marks* (of all marks).", ""]
    rows = []
    for method, (_, predictions) in runs.items():
        summary = measure(method, labelled, predictions).summary()
        rows.append([method, summary["pairs"]] + [_pct(summary[c]) if _is_rate(c) else summary[c] for c in COLUMNS])
    lines += _table(["method", "pairs", *COLUMNS], rows) + [""]

    lines += ["## Latency and cost per page", ""]
    rows = []
    for method, (provenance, _) in runs.items():
        page = page_summary(provenance.get("pages", []))
        rows.append([method, page["pages"], page["page_size"], page["page_seconds_p50"], page["page_seconds_p95"],
                     page["page_cost_usd_mean"]])
    lines += _table(["method", "pages", "page size", "seconds p50", "seconds p95", "cost USD"], rows) + [""]

    if "sentence-similarity" in runs:
        _, predictions = runs["sentence-similarity"]
        lines += ["## sentence-similarity by margin", ""]
        rows = []
        for margin in MARGINS:
            summary = measure("sentence-similarity", labelled,
                              {k: with_margin(p, margin) for k, p in predictions.items()}).summary()
            rows.append([margin] + [_pct(summary[c]) for c in ("hit_rate", "evidence_unmarked_rate",
                                                                 "document_level_marked_rate", "misleading_mark_share")])
        lines += _table(["margin", "hit_rate", "evidence_unmarked_rate", "document_level_marked_rate",
                         "misleading_mark_share"], rows) + [""]

    lines += ["## Hit rate by slice", ""]
    slices = {
        "same language": lambda p: p.query_language == p.chunk_language,
        "cross-language": lambda p: p.query_language != p.chunk_language,
        **{f"OCR {quality}": (lambda p, q=quality: str(p.attributes.get("ocr_quality")) == q)
           for quality in sorted({str(p.attributes["ocr_quality"]) for p in pairs.values()
                                  if p.attributes.get("ocr_quality") is not None})},
    }
    rows = []
    for method, (_, predictions) in runs.items():
        row: list[Any] = [method]
        for keep in slices.values():
            s = measure(method, labelled, predictions, pairs, keep).summary()
            row.append(f"{_pct(s['hit_rate'])} of {s['evidence_pairs']}")
        rows.append(row)
    lines += _table(["method", *slices], rows) + [""]

    if examples:
        lines += ["## Examples", "", "Marks `[[…]]`, labelled evidence `{{…}}`. Corpus text: not for publication "
                  "without #926's decision on corpus text.", ""]
        for method, (_, predictions) in runs.items():
            lines += [f"### {method}", ""]
            shown: dict[str, int] = {}
            for pair_id, (label, evidence) in labelled.items():
                prediction = predictions.get(pair_id)
                if prediction is None:
                    continue
                kind = outcome(prediction, label, evidence)
                if shown.get(kind, 0) >= examples:
                    continue
                shown[kind] = shown.get(kind, 0) + 1
                pair = pairs[pair_id]
                lines += [f"- **{kind}** `{pair_id}` ({pair.query_language}→{pair.chunk_language}): "
                          f"query “{pair.query}”", "", f"  > {_marked(pair.text, prediction.spans, evidence)}", ""]
    return "\n".join(lines)
