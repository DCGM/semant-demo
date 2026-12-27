"""Subset comparison of #821 on a disposable tenant: the nested Weaviate filters (``also``, ``also_not``,
``in_documents``) against set arithmetic of the resolved ids of each subset.

Seeds the small tenant of the facet tests and compares a tag subset with a year-filtered subset of
confirmed annotations and with a fixed set of ids: the overlap and both differences equal the sets
computed from each subset's own ids, and every value's count per part equals the ids resolved for it.
"""
import random

import pytest

from semant_demo.features.annotations import compare, service
from semant_demo.features.annotations.schemas import (
    AnnotationComparisonIdsRequest, AnnotationComparisonRequest, AnnotationFilters, AnnotationIdsRequest, ComparisonPart,
    SpanType,
)
from semant_demo.features.documents.criteria import DocumentFilters
from tests.integration.test_annotation_facets_benchmark import USER, Definitions, _seed


@pytest.mark.integration
async def test_comparison_parts_equal_the_set_arithmetic_of_the_subsets(seeded_store, collection_names):
    cid, store, spans, attribute, tags = await _seed(seeded_store, collection_names, 1_500, random.Random(821))
    try:
        async def ids(filters: AnnotationFilters) -> set:
            resolved = await service.resolve_annotation_ids(store, USER, cid, AnnotationIdsRequest(
                **filters.model_dump(exclude_none=True)))
            return set(resolved.ids)

        tag_subset = AnnotationFilters(tag_ids=tags[:2])
        years = AnnotationFilters(types=[SpanType.pos], document_filters=DocumentFilters(year_min=1850, year_max=1900))
        fixed = AnnotationFilters(types=list(SpanType), annotation_ids=sorted(await ids(years))[::3])
        facet_names = ["tag", "year", f"attribute:{attribute.id}"]
        for a, b in ((tag_subset, years), (fixed, tag_subset)):
            in_a, in_b = await ids(a), await ids(b)
            assert in_a & in_b and in_a - in_b, "the fixture subsets overlap partly"
            result = await compare.annotation_comparison(store, USER, cid, AnnotationComparisonRequest(
                a=a, b=b, facets=facet_names), Definitions(attribute))
            assert (result.total.a, result.total.b, result.total.both) == (len(in_a), len(in_b), len(in_a & in_b))
            expected = {ComparisonPart.both: in_a & in_b, ComparisonPart.a_only: in_a - in_b,
                        ComparisonPart.b_only: in_b - in_a}
            for part, members in expected.items():
                found = await compare.comparison_ids(store, USER, cid, AnnotationComparisonIdsRequest(
                    a=a, b=b, part=part), Definitions(attribute))
                assert set(found.ids) == members, part
            for facet in result.facets:
                for value in facet.values[:4]:
                    for part in ("a", "b", "both"):
                        found = await compare.comparison_ids(store, USER, cid, AnnotationComparisonIdsRequest(
                            a=a, b=b, part=part, facet=facet.facet, value=value.value), Definitions(attribute))
                        assert len(found.ids) == getattr(value.counts, part), (facet.facet, value.value, part)
    finally:
        await spans.remove_tenant(cid)
