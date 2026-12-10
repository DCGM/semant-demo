"""Cross-tabulation of #820 on a disposable tenant: exact cells against real Weaviate, and latency.

``test_crosstab_cells_equal_the_totals_of_their_drill_down`` (integration, in CI) seeds the small
tenant of the facet tests (a multi-valued attribute applying to two of four tags, annotations holding
two values) and checks every cell, Missing lines included where the list can show them, against the
total the filtered list returns, so the array aggregation of ``attributeValues`` is verified on the
deployed Weaviate version rather than assumed.

``test_crosstab_latency_on_a_production_sized_tenant`` (benchmark) times cross-tabulations of the
production-sized tenant of the facet benchmark (28,000 annotations, 12 attribute values)::

    scripts/with-test-weaviate.sh sh -c 'cd semant_demo_backend && \\
        ../.venv/bin/python -m pytest -m benchmark tests/integration/test_annotation_crosstab.py -s'

It prints one JSON report of the median and maximum in milliseconds per cross-tabulation
(``SEMANT_CROSSTAB_BENCHMARK_REPORT`` also writes it to that file). Times depend on the machine.
"""
import json
import os
import random
import statistics
import time
from uuid import UUID

import pytest

from semant_demo.features.annotations import crosstab, service
from semant_demo.features.annotations.schemas import AnnotationCrosstabRequest, AnnotationFilters, SpanType
from semant_demo.features.documents.criteria import DocumentFilters
from tests.integration.test_annotation_facets_benchmark import SPANS, USER, Definitions, _seed

REPEAT = 5


def _narrowed(filters: dict, facet: str, value: str | None) -> dict | None:
    """The list's filters of one line of a cell (the frontend's drill-down); None: the list cannot show it.
    (The synthetic documents filter by year only.)"""
    if value is None:
        if facet.startswith("attribute:"):
            return {**filters, "attribute_unassigned": [UUID(facet[10:])]}
        return None
    if facet == "tag":
        return {**filters, "tag_ids": [UUID(value)]}
    if facet == "type":
        return {**filters, "types": [SpanType(value)]}
    if facet == "document":
        return {**filters, "document_ids": [UUID(value)]}
    if facet == "year":
        return {**filters, "document_filters": DocumentFilters(year_min=int(value), year_max=int(value))}
    return {**filters, "attribute_values": [f"{facet[10:]}:{value}"]}


@pytest.mark.integration
async def test_crosstab_cells_equal_the_totals_of_their_drill_down(seeded_store, collection_names):
    cid, store, spans, attribute, tags = await _seed(seeded_store, collection_names, 1_500, random.Random(820))
    try:
        attribute_facet = f"attribute:{attribute.id}"
        for rows, columns in ((attribute_facet, "tag"), ("year", attribute_facet), ("type", "year"),
                              ("tag", "year")):
            request = AnnotationCrosstabRequest(rows=rows, columns=columns)
            result = await crosstab.annotation_crosstab(store, USER, cid, request, Definitions(attribute))
            base = {"types": [SpanType.pos], "tag_ids": attribute.tag_ids} if attribute_facet in (rows, columns) else {}
            population = await service.query_annotations(store, USER, cid, AnnotationFilters(**base), limit=1)
            assert result.total == population.total, (rows, columns)
            row_values = [v.value for v in result.rows.values] + [None]
            column_values = [v.value for v in result.columns.values] + [None]
            checked = 0
            for i, line in enumerate(result.cells):
                for j, n in enumerate(line):
                    filters = _narrowed(base, rows, row_values[i])
                    filters = filters and _narrowed(filters, columns, column_values[j])
                    if filters is None:
                        continue
                    page = await service.query_annotations(store, USER, cid, AnnotationFilters(**filters), limit=1)
                    assert page.total == n, (rows, columns, row_values[i], column_values[j])
                    checked += 1
            assert checked, (rows, columns)
            if attribute_facet in (rows, columns):
                axis = result.rows if rows == attribute_facet else result.columns
                # Two values on some annotations: the value margins add up to more than those with a value.
                assert sum(v.count for v in axis.values) > result.total - axis.missing
    finally:
        await spans.remove_tenant(cid)


@pytest.mark.benchmark
async def test_crosstab_latency_on_a_production_sized_tenant(seeded_store, collection_names):
    cid, store, spans, attribute, tags = await _seed(seeded_store, collection_names, SPANS, random.Random(820))
    try:
        attribute_facet = f"attribute:{attribute.id}"
        pairs = {"tag x year": ("tag", "year"), "attribute x tag": (attribute_facet, "tag"),
                 "attribute x document": (attribute_facet, "document"), "year x library": ("year", "library"),
                 "status x attribute": ("type", attribute_facet)}
        report: dict = {"spans": SPANS, "attribute_values": len(attribute.values), "crosstabs": {}}
        for name, (rows, columns) in pairs.items():
            times = []
            for _ in range(REPEAT):
                start = time.perf_counter()
                result = await crosstab.annotation_crosstab(
                    store, USER, cid, AnnotationCrosstabRequest(rows=rows, columns=columns), Definitions(attribute))
                times.append((time.perf_counter() - start) * 1000)
            report["crosstabs"][name] = {"median_ms": round(statistics.median(times), 1), "max_ms": round(max(times), 1),
                                         "cells": sum(len(line) for line in result.cells), "total": result.total}
        text = json.dumps(report, indent=2, ensure_ascii=False)
        print(text)
        if os.environ.get("SEMANT_CROSSTAB_BENCHMARK_REPORT"):
            with open(os.environ["SEMANT_CROSSTAB_BENCHMARK_REPORT"], "w", encoding="utf-8") as f:
                f.write(text)
    finally:
        await spans.remove_tenant(cid)
