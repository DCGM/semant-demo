"""Per-query scores of saved runs and their aggregation into slices (#728).

Reads only a dataset and runs (``contracts``). Every query of the dataset gets one row per
configuration: ``scored`` (its metrics), ``failed`` (``RunResult.error``) or ``missing`` (no result).
Failed and missing searches are counted and left out of the means.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from .contracts import CorpusChunk, Dataset, Intent, Query, Run, RunConfiguration, RunResult
from .metrics import (BOOTSTRAP_SAMPLES, METRICS, RECALL_KS, SEED, clustered_mean, percentile,
                      query_metrics, stable_seed)
from .query_variants import Variant, derive_queries

SCORED, FAILED, MISSING = "scored", "failed", "missing"
MAX_GROUPS = 12
"""A chunk attribute with more distinct values than this (an id, a year) is not used as a slice."""
SAME, CROSS, UNKNOWN = "same language", "cross language", "unknown"


@dataclass(frozen=True)
class Configuration:
    """A configuration of a run, labelled uniquely across the runs of one report."""
    label: str
    run_id: str
    config: RunConfiguration


@dataclass
class Row:
    configuration: str
    query_id: str
    intent_id: str
    query_language: str
    source_language: str | None
    style: str
    status: str
    ranked: list[UUID] = field(default_factory=list)
    metrics: dict[str, float | None] = field(default_factory=dict)
    embed_ms: float | None = None
    search_ms: float | None = None
    error: str | None = None
    slices: dict[str, str] = field(default_factory=dict)
    """Slice name -> this query's group in it (language pair, style, source attributes, …)."""
    derived_from: str | None = None
    """For a derived query (``query_variants``, #1069): the dataset query it copies."""
    variant: str | None = None


def configurations(runs: Sequence[Run]) -> list[Configuration]:
    """The configurations of the runs, labelled by their id, or ``run_id/id`` when an id repeats."""
    ids = Counter(c.configuration_id for run in runs for c in run.manifest.configurations)
    found = []
    for run in runs:
        for c in run.manifest.configurations:
            label = c.configuration_id if ids[c.configuration_id] == 1 else f"{run.manifest.run_id}/{c.configuration_id}"
            found.append(Configuration(label, run.manifest.run_id, c))
    labels = [c.label for c in found]
    if len(set(labels)) != len(labels):
        raise ValueError("a run is given twice")
    return found


def inconsistent_intents(dataset: Dataset) -> set[str]:
    """Intents with at least one qrel whose per-language grades disagree (``consistent: false``)."""
    return {q.intent_id for q in dataset.qrels if not q.consistent}


def _value(values: set[Any]) -> str:
    if not values:
        return "none"
    if len(values) > 1:
        return "mixed"
    value = next(iter(values))
    return "none" if value is None else str(value)


def source_slices(dataset: Dataset) -> dict[str, dict[str, str]]:
    """Intent id -> slice -> group from its source chunks: each chunk attribute with at most
    ``MAX_GROUPS`` values, the document type and whether the chunk has a title ("mixed" when the
    source chunks of one intent differ, "none" without a value)."""
    def sources(intent: Intent) -> list[CorpusChunk]:
        return [dataset.corpus[c] for c in intent.source_chunk_ids]

    keys = sorted({k for chunk in dataset.corpus.values() for k in chunk.attributes})
    found: dict[str, dict[str, str]] = {i: {} for i in dataset.intents}
    candidates: dict[str, dict[str, str]] = {}
    for intent in dataset.intents.values():
        chunks = sources(intent)
        groups = {f"source {k}": _value({c.attributes.get(k) for c in chunks}) for k in keys}
        groups["source document type"] = _value({c.document.document_type for c in chunks})
        groups["source title"] = _value({"with title" if c.title else "without title" for c in chunks})
        candidates[intent.intent_id] = groups
    names = {name for groups in candidates.values() for name in groups}
    for name in sorted(names):
        values = {groups[name] for groups in candidates.values()}
        if 1 < len(values) <= MAX_GROUPS:
            for intent_id, groups in candidates.items():
                found[intent_id][name] = groups[name]
    return found


def query_grades(dataset: Dataset) -> Callable[[str, str], dict[UUID, int]]:
    """``(intent id, query language) -> chunk id -> grade``: the intent's grades, where a qrel was
    judged per query language that language's own grade (a translation can shift what is
    relevant). The one rule for the metrics and the report's examples."""
    grades = dataset.grades()
    by_language: dict[tuple[str, str], dict[UUID, int]] = {}
    for qrel in dataset.qrels:
        for language, grade in (qrel.language_grades or {}).items():
            by_language.setdefault((qrel.intent_id, language), {})[qrel.chunk_id] = grade

    def of(intent_id: str, language: str) -> dict[UUID, int]:
        return {**grades.get(intent_id, {}), **by_language.get((intent_id, language), {})}
    return of


def _results(runs: Sequence[Run], configs: Sequence[Configuration], variant: str | None = None
             ) -> dict[tuple[str, str], RunResult]:
    """(configuration label, query id) -> result of the variant's derived queries (None: of the
    dataset's own queries), in one pass over each run's results. A dataset query may have a
    derived query's id, so the id alone does not say which a result is."""
    results = {}
    labels = {(c.run_id, c.config.configuration_id): c.label for c in configs}
    for run in runs:
        for result in run.results:
            label = labels.get((run.manifest.run_id, result.configuration_id))
            if label is not None and result.variant == variant:
                results[label, result.query_id] = result
    return results


def _scorer(dataset: Dataset, exclude_inconsistent: bool) -> Callable[..., Row | None]:
    """A function that scores one query of a configuration as a row (None for a left-out intent)."""
    grades_of = query_grades(dataset)
    skipped = inconsistent_intents(dataset) if exclude_inconsistent else set()
    attributes = source_slices(dataset)

    def row_of(config: Configuration, query: Query, result: RunResult | None, **fields: Any) -> Row | None:
        intent = dataset.intents[query.intent_id]
        if intent.intent_id in skipped:
            return None
        source = intent.source_language
        slices = {"language pair": f"{query.language}→{source or UNKNOWN}",
                  "query language": query.language, "source language": source or UNKNOWN,
                  "language match": UNKNOWN if source is None else SAME if query.language == source else CROSS,
                  "style": intent.style, **attributes[intent.intent_id]}
        row = Row(config.label, query.query_id, intent.intent_id, query.language, source, intent.style,
                  MISSING, slices=slices, **fields)
        if result is not None:
            row.embed_ms, row.search_ms, row.error = result.embed_ms, result.search_ms, result.error
            if result.error is not None:
                row.status = FAILED
            else:
                row.status = SCORED
                row.ranked = [h.chunk_id for h in result.hits]
                row.metrics = query_metrics(row.ranked, grades_of(intent.intent_id, query.language),
                                            intent.source_chunk_ids)
                for k in RECALL_KS:  # a configuration keeping fewer than k chunks has no Recall@k
                    if config.config.depth < k:
                        row.metrics[f"recall@{k}"] = row.metrics[f"recall@{k}_condensed"] = None
        return row
    return row_of


def score(dataset: Dataset, runs: Sequence[Run], exclude_inconsistent: bool = False
          ) -> tuple[list[Configuration], list[Row]]:
    """One row per (configuration, query) of the dataset, in the order of the configurations and
    query ids; the intents with inconsistent qrels are left out when asked. Results of derived
    queries (``RunResult.variant``) are not dataset queries: they are scored by ``score_variant``."""
    configs = configurations(runs)
    row_of = _scorer(dataset, exclude_inconsistent)
    results = _results(runs, configs)
    rows = []
    for config in configs:
        for query in sorted(dataset.queries.values(), key=lambda q: q.query_id):
            row = row_of(config, query, results.get((config.label, query.query_id)))
            if row is not None:
                rows.append(row)
    return configs, rows


def variant_configurations(runs: Sequence[Run], variant: str) -> list[Configuration]:
    """The configurations with at least one result of the variant's derived queries: those whose
    runs were run with it (a run saved before #1069, or without the switch, has none)."""
    found = {(run.manifest.run_id, r.configuration_id) for run in runs for r in run.results if r.variant == variant}
    return [c for c in configurations(runs) if (c.run_id, c.config.configuration_id) in found]


def score_variant(dataset: Dataset, runs: Sequence[Run], variant: Variant, exclude_inconsistent: bool = False
                  ) -> tuple[list[Configuration], list[Row]]:
    """One row per (configuration run with the variant, derived query): every dataset query the
    variant changes gets a copy, judged by its intent's qrels; a copy the run lacks is ``missing``.
    The copy's slices are its original's (the same intent and language)."""
    configs = variant_configurations(runs, variant)
    row_of = _scorer(dataset, exclude_inconsistent)
    results = _results(runs, configs, variant)
    copies = derive_queries(sorted(dataset.queries.values(), key=lambda q: q.query_id), (variant,))
    rows = []
    for config in configs:
        for query_id, (copy, original, _) in copies.items():
            if query_id in dataset.queries:  # a dataset query's id: the runner never derives it
                continue
            row = row_of(config, copy, results.get((config.label, query_id)), derived_from=original, variant=variant)
            if row is not None:
                rows.append(row)
    return configs, rows


# ---- aggregation --------------------------------------------------------------------------

def summarize(rows: Iterable[Row], *, key: tuple[Any, ...], seed: int = SEED,
              samples: int = BOOTSTRAP_SAMPLES, metrics: Sequence[str] = METRICS) -> dict[str, Any]:
    """Counts and the mean of every metric with its intent-bootstrap CI over the scored rows.
    One bootstrap seed per ``key`` and metric, so a cell does not depend on the others."""
    rows = list(rows)
    scored = [r for r in rows if r.status == SCORED]
    summary: dict[str, Any] = {
        "queries": len(rows), "scored": len(scored), "failed": sum(r.status == FAILED for r in rows),
        "missing": sum(r.status == MISSING for r in rows), "intents": len({r.intent_id for r in scored}),
        "no_relevant": sum(1 for r in scored if r.metrics.get("ndcg@10") is None), "metrics": {}}
    for metric in metrics:
        summary["metrics"][metric] = clustered_mean(((r.intent_id, r.metrics.get(metric)) for r in scored),
                                                    seed=stable_seed(seed, *key, metric), samples=samples)
    return summary


def slice_names(rows: Iterable[Row]) -> list[str]:
    seen: dict[str, None] = {}
    for row in rows:
        for name in row.slices:
            seen.setdefault(name, None)
    return list(seen)


def rows_by_configuration(rows: Iterable[Row]) -> dict[str, list[Row]]:
    """Configuration label -> its rows, in order (one pass instead of one per configuration)."""
    found: dict[str, list[Row]] = {}
    for row in rows:
        found.setdefault(row.configuration, []).append(row)
    return found


def aggregate(configs: Sequence[Configuration], rows: Sequence[Row], *, seed: int = SEED,
              samples: int = BOOTSTRAP_SAMPLES) -> list[dict[str, Any]]:
    """Summaries per configuration: overall and each group of each slice."""
    found = []
    by_configuration = rows_by_configuration(rows)
    for config in configs:
        mine = by_configuration.get(config.label, [])
        found.append({"configuration": config.label, "slice": "overall", "group": "all",
                      **summarize(mine, key=(config.label, "overall"), seed=seed, samples=samples)})
        for name in slice_names(mine):
            groups: dict[str, list[Row]] = {}
            for row in mine:
                groups.setdefault(row.slices[name], []).append(row)
            for group in sorted(groups):
                found.append({"configuration": config.label, "slice": name, "group": group,
                              **summarize(groups[group], key=(config.label, name, group), seed=seed,
                                          samples=samples)})
    return found


def latency(configs: Sequence[Configuration], rows: Sequence[Row]) -> list[dict[str, Any]]:
    """p50 and p95 of the query embedding, the search and their sum over the successful searches."""
    found = []
    by_configuration = rows_by_configuration(rows)
    for config in configs:
        mine = [r for r in by_configuration.get(config.label, []) if r.status == SCORED]
        total = [None if r.search_ms is None else (r.embed_ms or 0.0) + r.search_ms for r in mine]
        entry: dict[str, Any] = {"configuration": config.label, "searches": len(mine)}
        for name, values in (("embed_ms", [r.embed_ms for r in mine]), ("search_ms", [r.search_ms for r in mine]),
                             ("total_ms", total)):
            entry[f"{name}_n"] = sum(v is not None for v in values)
            entry[f"{name}_p50"] = percentile(values, 50)
            entry[f"{name}_p95"] = percentile(values, 95)
        found.append(entry)
    return found


def intent_means(rows: Iterable[Row], metric: str = "ndcg@10") -> dict[str, float]:
    """Intent id -> mean of a metric over its scored queries (intents without a value left out)."""
    values: dict[str, list[float]] = {}
    for row in rows:
        value = row.metrics.get(metric) if row.status == SCORED else None
        if value is not None:
            values.setdefault(row.intent_id, []).append(value)
    return {i: sum(v) / len(v) for i, v in values.items()}


def paired(rows_a: Iterable[Row], rows_b: Iterable[Row], metric: str, *, key: tuple[Any, ...],
           seed: int = SEED, samples: int = BOOTSTRAP_SAMPLES,
           where: Callable[[Row], bool] = lambda row: True,
           match: Callable[[Row], str] = lambda row: row.query_id) -> dict[str, Any]:
    """A and B means and the delta B - A over the queries both scored with a value of the metric,
    with an intent-bootstrap CI of the delta (the same intents resampled for both). ``match`` gives
    the query id of A a row of B is paired with (a derived query: its original)."""
    by_query = {r.query_id: r for r in rows_a if r.status == SCORED and where(r)}
    pairs = []
    for b in rows_b:
        a = by_query.get(match(b))
        if a is None or b.status != SCORED or a.metrics.get(metric) is None or b.metrics.get(metric) is None:
            continue
        pairs.append((b.intent_id, a.metrics[metric], b.metrics[metric]))
    stable = stable_seed(seed, *key, metric)
    a_mean = clustered_mean(((i, a) for i, a, _ in pairs), seed=stable, samples=0)
    b_mean = clustered_mean(((i, b) for i, _, b in pairs), seed=stable, samples=0)
    delta = clustered_mean(((i, b - a) for i, a, b in pairs), seed=stable, samples=samples)
    return {"metric": metric, "a": a_mean["mean"], "b": b_mean["mean"], "delta": delta["mean"],
            "low": delta["low"], "high": delta["high"], "n": delta["n"], "clusters": delta["clusters"]}

