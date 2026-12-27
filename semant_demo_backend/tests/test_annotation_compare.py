"""Comparison of two subsets of the annotations (#821), with in-memory fakes.

Every count equals a brute-force count of the fixture rows: each subset, their overlap (subsets are not
assumed disjoint), every value of every dimension (Missing and multi-valued attributes included), and the
ids of each part and value are exactly the annotations counted there. A fixed set of annotations (a
selection snapshot) is a subset as filters are. Denied and invalid requests read nothing. The nested
Weaviate filters themselves: tests/integration/test_annotation_compare.py.
"""
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations import compare, service
from semant_demo.features.annotations.schemas import (
    AnnotationComparisonIdsRequest, AnnotationComparisonRequest, AnnotationFilters, ComparisonPart, SpanType,
)
from semant_demo.features.documents.criteria import DocumentFilters
from semant_demo.features.saved_selections.schemas import LiveQuery
from semant_demo.features.user_collections.access import ResourceNotFound
from tests.test_annotation_concordance import (  # noqa: F401  (fixtures)
    COLLECTION, DOC_A, DOCUMENTS, OTHER, OTHER_TAG, OWNER, TAG, store,
)
from tests.test_annotation_crosstab import (  # noqa: F401  (fixtures)
    ATTRIBUTES, COLOR, DIMENSIONS, GREEN, OLD, RED, SIZE, Attributes, populated, values_of,
)

ALL = list(SpanType)


def members(rows, filters: AnnotationFilters) -> list:
    """Brute force: the rows a subset holds (the filters the tests use: tags, types, documents, years, ids)."""
    types = filters.types or [SpanType.pos, SpanType.auto]
    years = filters.document_filters

    def year(r):
        document = DOCUMENTS.get(r.documentId)
        return getattr(document, "yearIssued", None) if document else None
    return [r for r in rows if r.type in types and (not filters.tag_ids or r.tagId in filters.tag_ids)
            and (not filters.document_ids or r.documentId in filters.document_ids)
            and (filters.annotation_ids is None or r.id in filters.annotation_ids)
            and (years.year_min is None or (year(r) is not None and year(r) >= years.year_min))]


def counted(rows, facet: str) -> list:
    """The rows a dimension counts: an attribute's confirmed annotations of tags it applies to (#819)."""
    if not facet.startswith("attribute:"):
        return rows
    all_tags, tags = ATTRIBUTES[UUID(facet[10:])]
    return [r for r in rows if r.type == SpanType.pos and (all_tags or r.tagId in tags)]


def subsets(rows) -> list[tuple[AnnotationFilters, AnnotationFilters]]:
    pick = [rows[0].id, rows[1].id, rows[3].id, rows[4].id, uuid4()]  # a rejected one and one that does not exist
    return [
        (AnnotationFilters(tag_ids=[TAG]), AnnotationFilters(types=[SpanType.pos])),  # overlapping
        (AnnotationFilters(tag_ids=[TAG]), AnnotationFilters(tag_ids=[OTHER_TAG])),  # disjoint
        (AnnotationFilters(document_filters=DocumentFilters(year_min=1900)), AnnotationFilters(types=ALL, annotation_ids=pick)),
        (AnnotationFilters(document_ids=[DOC_A]), AnnotationFilters()),  # one within the other
    ]


async def compared(populated, a, b, facets=DIMENSIONS):
    return await compare.annotation_comparison(populated, OWNER, COLLECTION,
                                               AnnotationComparisonRequest(a=a, b=b, facets=facets), Attributes())


@pytest.mark.parametrize("case", range(4))
async def test_every_count_is_of_its_own_subset_and_of_the_overlap(populated, case):
    rows = populated.spans.rows
    a, b = subsets(rows)[case]
    result = await compared(populated, a, b)
    in_a, in_b = members(rows, a), members(rows, b)
    both = [r for r in in_a if r in in_b]
    assert (result.total.a, result.total.b, result.total.both) == (len(in_a), len(in_b), len(both))
    assert [f.facet for f in result.facets] == DIMENSIONS
    for facet in result.facets:
        parts = {"a": counted(in_a, facet.facet), "b": counted(in_b, facet.facet), "both": counted(both, facet.facet)}
        for part, population in parts.items():
            assert getattr(facet.total, part) == len(population), (facet.facet, part)
            assert getattr(facet.missing, part) == sum(not values_of(r, facet.facet) for r in population)
            holders = {v.value: getattr(v.counts, part) for v in facet.values if getattr(v.counts, part)}
            assert holders == {value: sum(value in values_of(r, facet.facet) for r in population)
                               for value in set().union(*(values_of(r, facet.facet) for r in population))}, (facet.facet, part)


async def test_disjoint_subsets_have_no_overlap_and_unequal_sizes(populated):
    result = await compared(populated, AnnotationFilters(tag_ids=[TAG]), AnnotationFilters(tag_ids=[OTHER_TAG]), ["tag"])
    assert (result.total.a, result.total.b, result.total.both) == (6, 2, 0)
    assert {v.value: (v.counts.a, v.counts.b, v.counts.both) for v in result.facets[0].values} == {
        str(TAG): (6, 0, 0), str(OTHER_TAG): (0, 2, 0)}


async def test_an_attribute_lists_every_active_value_in_definition_order(populated):
    result = await compared(populated, AnnotationFilters(tag_ids=[OTHER_TAG]), AnnotationFilters(), [f"attribute:{COLOR}"])
    facet = result.facets[0]
    assert facet.total.a == 0  # COLOR does not apply to OTHER_TAG: a holder there is no current classification
    assert facet.values[0].counts.a == 0 and facet.values[0].counts.b == 1
    # Active values also without annotations, the retired one only because B holds it.
    assert [v.value for v in facet.values] == [str(RED), str(GREEN), str(OLD)]


async def parts_of(populated, a, b, part, facet=None, value=None):
    return await compare.comparison_ids(populated, OWNER, COLLECTION, AnnotationComparisonIdsRequest(
        a=a, b=b, facets=[], part=part, facet=facet, value=value), Attributes())


@pytest.mark.parametrize("case", range(4))
async def test_the_ids_of_each_part_and_value_are_the_annotations_counted_there(populated, case):
    rows = populated.spans.rows
    a, b = subsets(rows)[case]
    result = await compared(populated, a, b)
    in_a, in_b = members(rows, a), members(rows, b)
    expected_parts = {ComparisonPart.a: in_a, ComparisonPart.b: in_b,
                      ComparisonPart.both: [r for r in in_a if r in in_b],
                      ComparisonPart.a_only: [r for r in in_a if r not in in_b],
                      ComparisonPart.b_only: [r for r in in_b if r not in in_a]}
    for part, population in expected_parts.items():
        assert set((await parts_of(populated, a, b, part)).ids) == {r.id for r in population}, part
    checked = 0
    for facet in result.facets:
        for value in [*(v.value for v in facet.values), None]:
            for part, population in expected_parts.items():
                wanted = {r.id for r in counted(population, facet.facet)
                          if (value in values_of(r, facet.facet) if value else not values_of(r, facet.facet))}
                found = await parts_of(populated, a, b, part, facet.facet, value)
                assert set(found.ids) == wanted, (facet.facet, value, part)
                if part in (ComparisonPart.a, ComparisonPart.b, ComparisonPart.both) and value is not None:
                    shown = next(v for v in facet.values if v.value == value)
                    assert len(found.ids) == getattr(shown.counts, part.value)
                checked += 1
    assert checked
    found = await parts_of(populated, a, b, ComparisonPart.a)
    assert set(found.versions) == set(found.ids)


async def test_a_part_larger_than_a_selection_is_refused(populated, monkeypatch):
    monkeypatch.setattr(compare, "MAX_RESOLVED_IDS", 2)
    with pytest.raises(InvalidRequestError):
        await parts_of(populated, AnnotationFilters(), AnnotationFilters(tag_ids=[OTHER_TAG]), ComparisonPart.a_only)
    assert len((await parts_of(populated, AnnotationFilters(), AnnotationFilters(tag_ids=[OTHER_TAG]),
                               ComparisonPart.both)).ids) == 2


@pytest.mark.parametrize("facet", ["tag", "type", f"attribute:{SIZE}"])
async def test_a_malformed_value_is_refused_as_invalid(populated, facet):
    with pytest.raises(InvalidRequestError):
        await parts_of(populated, AnnotationFilters(), AnnotationFilters(), ComparisonPart.a, facet, "x")


async def test_denied_and_invalid_requests_read_nothing(populated):
    request = AnnotationComparisonRequest(a=AnnotationFilters(), b=AnnotationFilters(), facets=["tag"])
    with pytest.raises(ResourceNotFound):
        await compare.annotation_comparison(populated, OTHER, COLLECTION, request)
    with pytest.raises(ResourceNotFound):
        await compare.comparison_ids(populated, OTHER, COLLECTION, AnnotationComparisonIdsRequest(
            a=AnnotationFilters(), b=AnnotationFilters(), part=ComparisonPart.both))
    with pytest.raises(InvalidRequestError):
        await compared(populated, AnnotationFilters(), AnnotationFilters(ranking_query="text"), ["tag"])
    with pytest.raises(NotFoundError):
        await compared(populated, AnnotationFilters(), AnnotationFilters(), ["attribute:00000000-0000-4000-8000-0000000000ff"])
    populated.spans.attributes = False
    with pytest.raises(ServiceUnavailableError):
        await compared(populated, AnnotationFilters(), AnnotationFilters(), [f"attribute:{SIZE}"])
    assert populated.spans.queries == 0 and populated.documents.reads == []


def test_requests_are_validated():
    with pytest.raises(ValidationError):
        AnnotationComparisonRequest(a=AnnotationFilters(), b=AnnotationFilters(), facets=["tags"])
    with pytest.raises(ValidationError):
        AnnotationComparisonIdsRequest(a=AnnotationFilters(), b=AnnotationFilters(), part="both", value="x")
    with pytest.raises(ValidationError):
        AnnotationFilters(annotation_ids=[uuid4() for _ in range(5001)])


async def test_fixed_annotations_combine_with_the_other_filters_in_every_read(populated):
    """``annotation_ids`` (#821) restricts the list, its POST form and the facets like any other filter."""
    rows = populated.spans.rows
    chosen = [rows[0].id, rows[1].id, rows[4].id]  # the third is rejected: only with its status
    page = await service.query_annotations(populated, OWNER, COLLECTION, AnnotationFilters(annotation_ids=chosen))
    assert {r.id for r in page.rows} == set(chosen[:2]) and page.total == 2
    page = await service.query_annotations(populated, OWNER, COLLECTION,
                                           AnnotationFilters(annotation_ids=chosen, types=ALL, tag_ids=[TAG]))
    assert {r.id for r in page.rows} == {chosen[0], chosen[2]}
    # Intersected with the GET list's own annotation_id.
    page = await service.query_annotations(populated, OWNER, COLLECTION, AnnotationFilters(annotation_ids=chosen),
                                           annotation_ids=[str(chosen[1]), str(rows[2].id)])
    assert [r.id for r in page.rows] == [chosen[1]]
    page = await service.query_annotations(populated, OWNER, COLLECTION, AnnotationFilters(annotation_ids=[]))
    assert page.total == 0


def test_a_live_filter_keeps_no_fixed_annotations():
    with pytest.raises(ValidationError):
        LiveQuery(filters=AnnotationFilters(annotation_ids=[uuid4()]))


# ── HTTP contract ─────────────────────────────────────────────────────────

async def test_routes_take_fixed_annotations_and_compare_subsets(tmp_path, populated, monkeypatch):
    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    from semant_demo.main import create_app
    from semant_demo.routes.dependencies import get_annotation_store
    from tests.app_support import make_test_config, offline_weaviate
    from tests.auth_support import auth_headers, register

    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_annotation_store] = lambda: populated
    rows = populated.spans.rows
    chosen = [str(r.id) for r in rows[:3]]
    path = f"/api/user_collections/{COLLECTION}/annotations"
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await register(client, email="compare@example.com", password="StrongPassw0rd!")).status_code == 201
        headers = await auth_headers(client, "compare@example.com", "StrongPassw0rd!")
        monkeypatch.setattr(OWNER, "id", UUID((await client.get("/api/users/me", headers=headers)).json()["id"]))

        anonymous = await client.post(f"{path}/query", json={})
        page = await client.post(f"{path}/query", headers=headers,
                                 json={"annotation_ids": chosen, "types": ["pos", "auto"], "limit": 2, "sort": "year"})
        bad = [await client.post(f"{path}/query", headers=headers, json=body)
               for body in ({"limit": 201}, {"sort": "random"}, {"annotation_ids": ["x"]}, {"unknown": 1})]
        compared_ = await client.post(f"{path}/compare", headers=headers, json={
            "a": {"tag_ids": [str(TAG)]}, "b": {"types": ["pos", "auto", "neg"], "annotation_ids": chosen},
            "facets": ["type"]})
        part = await client.post(f"{path}/compare/ids", headers=headers, json={
            "a": {"tag_ids": [str(TAG)]}, "b": {"types": ["pos", "auto", "neg"], "annotation_ids": chosen},
            "part": "b_only"})
        ranked = await client.post(f"{path}/compare", headers=headers, json={"a": {"ranking_query": "x"}, "b": {}})

    assert anonymous.status_code == 401
    assert page.status_code == 200, page.text
    assert (page.json()["total"], len(page.json()["rows"])) == (3, 2)
    assert [r.status_code for r in bad] == [422] * 4
    assert compared_.status_code == 200, compared_.text
    assert compared_.json()["total"] == {"a": 6, "b": 3, "both": 2}
    assert part.status_code == 200 and part.json()["ids"] == [chosen[1]]
    assert ranked.status_code == 400
