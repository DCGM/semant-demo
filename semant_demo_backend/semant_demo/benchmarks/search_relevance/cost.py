"""What a configuration costs to store and to prepare (#1068): the report's Cost section.

From the run records only: the store's size on disk measured by the runner after loading
(``environment.index_size``, ``store.index_sizes``), the ingestion normalization of each extra
field (``environment.fields``) and each search's query normalization (``RunResult.preprocess_ms``).
A run saved before #1068 has none of them: its numbers are ``None`` and the section says they
are missing, while a newer configuration without an extra field or a query normalizer has 0.

A run may have several sessions (resumed or extended, ``environment.sessions``), and the session
that writes the run may have searched nothing, or run a config that no longer declares a field
an earlier session wrote. So the fields are those any session recorded (its ``fields`` and its
store's ``store.fields``; a later session's record wins), and the size is the latest session's
measurement, the latest *available* one when a later session could not read the disk. Query
times are those of the report's scored queries (``analysis.Row``), as for latency.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .analysis import SCORED, Configuration, Row
from .contracts import Run
from .metrics import percentile

TEXT_FIELD = "text"
MISSING = "not recorded (run saved before cost recording, #1068)"

COST_HEAD = ["configuration", "run_id", "status", "store_bytes", "chunks_bytes", "chunks_vector_bytes",
             "text_field_bytes", "extra_fields", "extra_field_bytes", "extra_share_of_text",
             "ingest_chunks", "ingest_ms", "ingest_ms_per_1000_chunks", "query_searches", "query_preprocess_n",
             "query_preprocess_ms_p50", "query_preprocess_ms_p95"]


def _environment(run: Run) -> dict[str, Any]:
    return run.manifest.environment if isinstance(run.manifest.environment, dict) else {}


def sessions(run: Run) -> list[dict[str, Any]]:
    """The environments of the run's sessions, oldest first; the run's own (latest) last."""
    environment = _environment(run)
    earlier = environment.get("sessions")
    if not isinstance(earlier, list):
        earlier = []
    return [*(s for s in earlier if isinstance(s, dict)), environment]


def recorded_fields(run: Run) -> dict[str, dict[str, Any]] | None:
    """Extra field -> its ingestion record, from every session (later ones win; within one, the
    runner's ``fields`` over its store's ``store.fields``); None when no session recorded fields
    (a run saved before #1068)."""
    found: dict[str, dict[str, Any]] | None = None
    for environment in sessions(run):
        store = environment.get("store")
        held = store.get("fields") if isinstance(store, dict) else None
        if isinstance(held, dict):
            found = found if found is not None else {}
            found.update({name: {**record, "field": name} for name, record in held.items()
                          if isinstance(record, dict) and record.get("state") == "ready"})
        written = environment.get("fields")
        if isinstance(written, dict):
            found = found if found is not None else {}
            found.update({name: record for name, record in written.items() if isinstance(record, dict)})
    return found


def store_size(run: Run) -> dict[str, Any] | None:
    """The latest session's ``index_size`` record, the latest available one if any session
    measured the disk; None when no session recorded one (a run saved before #1068)."""
    records = [e["index_size"] for e in reversed(sessions(run)) if isinstance(e.get("index_size"), dict)]
    return next((r for r in records if r.get("available")), records[0] if records else None)


def chunks_size(size: dict[str, Any] | None) -> dict[str, Any] | None:
    """The chunks collection's entry of an available ``index_size``."""
    if not size or not size.get("available"):
        return None
    collections = size.get("collections") or {}
    return collections.get(size.get("chunks_collection") or "Chunks")


def configuration_cost(config: Configuration, run: Run, rows: Sequence[Row]) -> dict[str, Any]:
    """One configuration's cost entry (``COST_HEAD`` plus the per-field details); ``rows`` are
    the report's rows of this configuration (query times of the scored ones)."""
    fields = recorded_fields(run)
    size = store_size(run)
    chunks = chunks_size(size)
    recorded = fields is not None
    known = fields or {}
    mine = [] if config.config.mode == "vector" else [n for n in (config.config.properties or {}) if n in known]
    entry: dict[str, Any] = {"configuration": config.label, "run_id": config.run_id}
    if not recorded and size is None:
        entry["status"] = MISSING
    elif chunks is None:
        entry["status"] = "sizes not measured: " + str((size or {}).get("reason") or "no record")
    else:
        entry["status"] = "measured"
    entry["store_bytes"] = size.get("store_bytes") if chunks is not None else None
    entry["chunks_bytes"] = chunks.get("bytes") if chunks is not None else None
    entry["chunks_vector_bytes"] = chunks.get("vector_bytes") if chunks is not None else None
    field_bytes = (chunks or {}).get("fields") or {}
    text = field_bytes.get(TEXT_FIELD)
    entry["text_field_bytes"] = text
    details = []
    for name in mine:
        record = known[name]
        count, ms = record.get("chunks") or 0, record.get("normalize_ms") or 0.0
        value = field_bytes.get(name)
        details.append({"field": name, "source": record.get("source"), "normalizer": record.get("normalizer"),
                        "normalizer_version": record.get("normalizer_version"), "bytes": value,
                        "share_of_text": value / text if value is not None and text else None,
                        "chunks": count, "normalize_ms": ms,
                        "ms_per_1000_chunks": ms / count * 1000 if count else 0.0})
    entry["extra_fields"] = " ".join(d["field"] for d in details)
    sizes = [d["bytes"] for d in details]
    if not recorded:
        entry["extra_field_bytes"] = None
    elif not details:
        entry["extra_field_bytes"] = 0
    else:
        entry["extra_field_bytes"] = None if chunks is None or None in sizes else sum(sizes)
    entry["extra_share_of_text"] = (entry["extra_field_bytes"] / text
                                    if entry["extra_field_bytes"] is not None and text else None)
    entry["ingest_chunks"] = max((d["chunks"] for d in details), default=0) if recorded else None
    entry["ingest_ms"] = sum((d["normalize_ms"] for d in details), 0.0) if recorded else None
    entry["ingest_ms_per_1000_chunks"] = sum((d["ms_per_1000_chunks"] for d in details), 0.0) if recorded else None
    scored = [r for r in rows if r.configuration == config.label and r.status == SCORED]
    present = [r.preprocess_ms for r in scored if r.preprocess_ms is not None]
    entry["query_searches"] = len(scored)
    entry["query_preprocess_n"] = len(present)
    entry["query_preprocess_ms_p50"] = percentile(present, 50)
    entry["query_preprocess_ms_p95"] = percentile(present, 95)
    entry["field_details"] = details
    return entry


def cost(configs: Sequence[Configuration], runs: Sequence[Run], rows: Sequence[Row]) -> dict[str, Any]:
    """``configurations``: an entry per configuration, its query times over the report's scored
    ``rows`` (``analysis.score``); ``stores``: each run's size record."""
    by_id = {r.manifest.run_id: r for r in runs}
    by_configuration: dict[str, list[Row]] = {}
    for row in rows:
        by_configuration.setdefault(row.configuration, []).append(row)
    return {"configurations": [configuration_cost(c, by_id[c.run_id], by_configuration.get(c.label, []))
                               for c in configs],
            "stores": {r.manifest.run_id: store_size(r) for r in runs}}


def size_text(value: int | None) -> str:
    if value is None:
        return "–"
    for unit, factor in (("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if value >= factor:
            return f"{value / factor:.1f} {unit}"
    return f"{value} B"


def _share(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:+.0f} %" if value else "0 %"


def _ms(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f}"


def _query_cell(entry: dict[str, Any], missing: bool) -> str:
    """Query preprocessing p50 / p95; "not recorded" only for a run (or results) saved before
    #1068, "–" for a configuration without a successful search."""
    if entry["query_preprocess_ms_p50"] is not None:
        return f"{_ms(entry['query_preprocess_ms_p50'])} / {_ms(entry['query_preprocess_ms_p95'])}"
    return "not recorded" if missing or entry["query_searches"] else "–"


COST_TEXT = (
    "What each configuration costs to store and to prepare. **On disk** is the size of the chunks collection in "
    "the run's benchmark store, measured after loading the corpus, vectors and extra fields (every "
    "configuration of a run shares that store). An **extra field** is a chunk property normalized at ingestion "
    "(e.g. folded or lemmatized text) that the configuration's BM25 searches; its size is that of its index "
    "buckets, and **share of `text`** compares it with the `text` field's index. **Ingestion** is the time spent "
    "normalizing chunk texts for those fields, per 1,000 chunks; **query** the time spent normalizing each query "
    "(p50 / p95 over the successful searches). Neither is part of the latency above. Sizes come from the "
    "benchmark's small isolated store and do not predict production size exactly; values a field keeps in the "
    "object store are counted in the collection, not in the field.")


def cost_markdown(entry_cost: dict[str, Any], names: dict[str, str],
                  table: Callable[[Sequence[str], Sequence[Sequence[Any]]], list[str]]) -> list[str]:
    """The Cost section's body."""
    entries = entry_cost["configurations"]
    lines = [COST_TEXT, ""]
    rows = []
    for e in entries:
        missing = e["status"] == MISSING
        rows.append([
            names.get(e["configuration"], e["configuration"]),
            "not recorded" if missing else size_text(e["chunks_bytes"]),
            e["extra_fields"] or ("–" if missing else "none"),
            "not recorded" if missing else size_text(e["extra_field_bytes"]),
            "not recorded" if missing else _share(e["extra_share_of_text"]),
            "not recorded" if e["ingest_ms_per_1000_chunks"] is None
            else f"{e['ingest_ms_per_1000_chunks'] / 1000:.3f}",
            _query_cell(e, missing),
        ])
    lines += table(["configuration", "on disk", "extra fields", "extra field size", "share of `text`",
                    "ingestion s / 1,000 chunks", "query ms p50 / p95"], rows)
    lines.append("")
    for run_id, size in entry_cost["stores"].items():
        if size is None:
            lines.append(f"- Run `{run_id}`: sizes {MISSING}.")
            continue
        if not size.get("available"):
            lines.append(f"- Run `{run_id}`: sizes not measured ({size.get('reason') or 'no reason recorded'}).")
            continue
        parts = []
        for name, c in (size.get("collections") or {}).items():
            fields = ", ".join(f"`{f}` {size_text(b)}" for f, b in (c.get("fields") or {}).items())
            text = f"{name} {size_text(c.get('bytes'))} (objects {size_text(c.get('objects_bytes'))}, vectors " \
                   f"{size_text(c.get('vector_bytes'))}, property indexes {size_text(c.get('property_bytes'))}"
            text += f"; searchable text fields: {fields})" if fields else ")"
            if c.get("unseparated"):
                text += f" — not separated, counted in the total only: {', '.join(c['unseparated'])}"
            parts.append(text)
        lines.append(f"- Run `{run_id}`: store {size_text(size.get('store_bytes'))} on disk; " + "; ".join(parts) + ".")
    if any(e["status"] == MISSING for e in entries):
        lines += ["", "Cost numbers are missing for runs saved before cost recording (#1068); run them again to "
                      "measure them."]
    return lines


def cost_rows(entry_cost: dict[str, Any]) -> list[list[Any]]:
    return [[e[k] for k in COST_HEAD] for e in entry_cost["configurations"]]
