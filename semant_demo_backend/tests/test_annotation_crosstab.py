"""Cross-tabulation of the annotation query (#820), with in-memory fakes.

Every cell equals a brute-force count of the fixture rows (Missing lines and multi-valued attributes
included), the KWIC query a cell leads to lists the same number of annotations, oversized axes are
reported as truncated, and denied or invalid requests read nothing. The Weaviate aggregations
themselves: tests/integration/test_annotation_crosstab.py.
"""
from itertools import permutations
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import ValidationError

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.annotations import crosstab, service
from semant_demo.features.annotations.schemas import AnnotationCrosstabRequest, AnnotationFilters, SpanType
from semant_demo.features.documents.criteria import DocumentFilters
from semant_demo.features.user_collections.access import ResourceNotFound
from tests.test_annotation_concordance import (  # noqa: F401  (fixtures)
    COLLECTION, DOC_A, DOC_B, DOC_GONE, DOC_NO_YEAR, DOCUMENTS, OTHER, OTHER_TAG, OWNER, TAG, row, store,
)

COLOR = UUID("00000000-0000-4000-8000-0000000000a1")
"""Multi-valued, applies to ``TAG`` only."""
SIZE = UUID("00000000-0000-4000-8000-0000000000a2")
"""Single-valued, applies to every tag."""
RED, GREEN, OLD = (UUID(f"00000000-0000-4000-8000-0000000000c{i}") for i in range(3))
BIG, SMALL = (UUID(f"00000000-0000-4000-8000-0000000000d{i}") for i in range(2))
WIDE = UUID("00000000-0000-4000-8000-0000000000a3")
"""Single-valued, applies to every tag, with 200 defined values (``MAX_VALUES_PER_ATTRIBUTE``)."""
WIDE_VALUES = [UUID(f"00000000-0000-4000-8000-000000001{i:03d}") for i in range(200)]


class Attributes:
    async def read(self, collection_id, attribute_id):
        if attribute_id == COLOR:
            values = [SimpleNamespace(id=RED, retired=False), SimpleNamespace(id=GREEN, retired=False),
                      SimpleNamespace(id=OLD, retired=True)]
            return SimpleNamespace(id=COLOR, values=values, all_tags=False, tag_ids=[TAG])
        if attribute_id == SIZE:
            values = [SimpleNamespace(id=BIG, retired=False), SimpleNamespace(id=SMALL, retired=False)]
            return SimpleNamespace(id=SIZE, values=values, all_tags=True, tag_ids=[])
        if attribute_id == WIDE:
            values = [SimpleNamespace(id=v, retired=False) for v in WIDE_VALUES]
            return SimpleNamespace(id=WIDE, values=values, all_tags=True, tag_ids=[])
        return None


ATTRIBUTES = {COLOR: (False, [TAG]), SIZE: (True, []), WIDE: (True, [])}
DIMENSIONS = ["tag", "type", "document", "year", "library", "language", f"attribute:{COLOR}", f"attribute:{SIZE}"]


@pytest.fixture
def populated(store):
    rows = [row(DOC_A, 0), row(DOC_A, 10, tag=OTHER_TAG), row(DOC_A, 20, type=SpanType.auto),
            row(DOC_B, 0), row(DOC_B, 10, type=SpanType.neg), row(DOC_NO_YEAR, 0), row(DOC_GONE, 0, tag=OTHER_TAG),
            row(DOC_B, 30), row(DOC_NO_YEAR, 10)]
    values = [[(COLOR, RED), (COLOR, GREEN), (SIZE, BIG)], [(COLOR, RED), (SIZE, SMALL)], [(COLOR, GREEN)],
              [(COLOR, GREEN), (SIZE, BIG)], [], [(SIZE, SMALL)], [(SIZE, BIG)], [(COLOR, OLD)], []]
    for r, held in zip(rows, values):
        r.attributeValues = [codec.encode(a, v) for a, v in held]
    store.spans.rows = rows
    return store


def values_of(r, facet: str) -> set[str]:
    """The values a fixture row has of a dimension, as the statistics count them."""
    document = DOCUMENTS.get(r.documentId)
    if facet == "tag":
        return {str(r.tagId)}
    if facet == "type":
        return {r.type.value}
    if facet == "document":
        return {str(r.documentId)}
    if facet in ("year", "library", "language"):
        value = getattr(document, {"year": "yearIssued"}.get(facet, facet), None) if document else None
        return {str(value)} if value not in (None, "") else set()
    attribute = UUID(facet.partition(":")[2])
    if r.type != SpanType.pos:
        return set()
    return {e.partition(":")[2] for e in r.attributeValues or [] if e.startswith(f"{attribute}:")}


def expected_population(rows, request: AnnotationCrosstabRequest):
    attributes = [UUID(f.partition(":")[2]) for f in (request.rows, request.columns) if f.startswith("attribute:")]
    types = request.types or [SpanType.pos, SpanType.auto]
    population = [r for r in rows if r.type in types and (not request.tag_ids or r.tagId in request.tag_ids)]
    for attribute in attributes:
        all_tags, tags = ATTRIBUTES[attribute]
        population = [r for r in population if r.type == SpanType.pos and (all_tags or r.tagId in tags)]
    return population


def expected(rows, request: AnnotationCrosstabRequest):
    """Brute force: the population, then (row value, column value) -> annotations, None for Missing."""
    population = expected_population(rows, request)
    cells: dict[tuple, int] = {}
    for r in population:
        for a in values_of(r, request.rows) or {None}:
            for b in values_of(r, request.columns) or {None}:
                cells[(a, b)] = cells.get((a, b), 0) + 1
    return len(population), cells


def as_dict(result) -> dict[tuple, int]:
    rows = [v.value for v in result.rows.values] + [None]
    columns = [v.value for v in result.columns.values] + [None]
    return {(rows[i], columns[j]): n for i, line in enumerate(result.cells) for j, n in enumerate(line) if n}


async def tabulate(store, rows, columns, **filters):
    return await crosstab.annotation_crosstab(store, OWNER, COLLECTION,
                                              AnnotationCrosstabRequest(rows=rows, columns=columns, **filters), Attributes())


@pytest.mark.parametrize("rows,columns", list(permutations(DIMENSIONS, 2)))
async def test_every_cell_counts_the_annotations_with_both_values(populated, rows, columns):
    request = AnnotationCrosstabRequest(rows=rows, columns=columns)
    result = await crosstab.annotation_crosstab(populated, OWNER, COLLECTION, request, Attributes())
    total, cells = expected(populated.spans.rows, request)
    assert result.total == total
    assert as_dict(result) == cells
    assert len(result.cells) == len(result.rows.values) + 1
    assert all(len(line) == len(result.columns.values) + 1 for line in result.cells)
    # The margins: annotations of the population holding each value, and without one.
    population = expected_population(populated.spans.rows, request)
    for axis in (result.rows, result.columns):
        holders = {v.value: v.count for v in axis.values if v.count}
        assert holders == {value: sum(value in values_of(r, axis.facet) for r in population)
                           for value in set().union(*(values_of(r, axis.facet) for r in population))}
        assert axis.missing == sum(not values_of(r, axis.facet) for r in population)


async def test_a_multi_valued_attribute_counts_an_annotation_once_per_value_and_the_margins_exceed_the_total(populated):
    result = await tabulate(populated, f"attribute:{COLOR}", "library")
    margins = {v.value: v.count for v in result.rows.values}
    assert margins == {str(RED): 1, str(GREEN): 2, str(OLD): 1}  # confirmed annotations of TAG only
    assert result.total == 5 and result.rows.missing == 2
    assert sum(margins.values()) + result.rows.missing > result.total
    assert result.confirmed_applicable == [COLOR]


async def test_the_missing_lines_are_on_both_axes(populated):
    result = await tabulate(populated, "year", "language")
    cells = as_dict(result)
    assert cells[(None, None)] == 3  # DOC_NO_YEAR (two) and the unavailable DOC_GONE: neither year nor language
    assert result.rows.missing == 3 and result.columns.missing == 3
    assert result.total == 8 == sum(cells.values())


def drill(request: AnnotationCrosstabRequest, facet: str, value: str | None, filters: dict) -> dict | None:
    """The KWIC filters of a cell's line (the frontend's drill-down); None: no such filter (Missing)."""
    if value is None:
        if facet.startswith("attribute:"):
            return {**filters, "attribute_unassigned": [*filters.get("attribute_unassigned", []), UUID(facet[10:])]}
        return None
    documents = filters.get("document_filters", DocumentFilters())
    if facet == "tag":
        return {**filters, "tag_ids": [UUID(value)]}
    if facet == "type":
        return {**filters, "types": [SpanType(value)]}
    if facet == "document":
        return {**filters, "document_ids": [UUID(value)]}
    if facet == "year":
        return {**filters, "document_filters": documents.model_copy(update={"year_min": int(value), "year_max": int(value)})}
    if facet in ("library", "language"):
        return {**filters, "document_filters": documents.model_copy(update={{"library": "libraries", "language": "languages"}[facet]: [value]})}
    return {**filters, "attribute_values": [*filters.get("attribute_values", []), f"{facet[10:]}:{value}"]}


@pytest.mark.parametrize("rows,columns", [("tag", "year"), (f"attribute:{COLOR}", "language"),
                                          ("type", f"attribute:{SIZE}"), (f"attribute:{SIZE}", f"attribute:{COLOR}")])
async def test_each_cell_drill_down_lists_as_many_annotations(populated, rows, columns):
    request = AnnotationCrosstabRequest(rows=rows, columns=columns)
    result = await crosstab.annotation_crosstab(populated, OWNER, COLLECTION, request, Attributes())
    base: dict = {}
    for facet in (rows, columns):  # an attribute's population: its confirmed annotations of tags it applies to
        if facet.startswith("attribute:"):
            all_tags, tags = ATTRIBUTES[UUID(facet[10:])]
            base["types"] = [SpanType.pos]
            if not all_tags:
                base["tag_ids"] = tags
    checked = 0
    for (a, b), n in as_dict(result).items():
        filters = drill(request, rows, a, base)
        filters = filters and drill(request, columns, b, filters)
        if filters is None:
            continue
        page = await service.query_annotations(populated, OWNER, COLLECTION, AnnotationFilters(**filters))
        assert page.total == n, (a, b)
        checked += 1
    assert checked


async def test_a_value_beside_the_queried_ones_counts_the_holders_of_both(populated):
    """The query keeps red annotations; green is also counted, of the red ones holding it too."""
    populated.spans.rows[3].attributeValues.append(codec.encode(COLOR, RED))  # green and red
    result = await tabulate(populated, f"attribute:{COLOR}", "tag", attribute_values=[codec.encode(COLOR, RED)])
    assert {v.value: v.count for v in result.rows.values} == {str(RED): 2, str(GREEN): 2}
    assert result.total == 2 and as_dict(result) == {(str(RED), str(TAG)): 2, (str(GREEN), str(TAG)): 2}


async def test_oversized_axes_are_truncated_visibly(populated, monkeypatch):
    monkeypatch.setattr(crosstab, "MAX_CROSSTAB_VALUES", 1)
    result = await tabulate(populated, "tag", "document")
    assert [v.value for v in result.rows.values] == [str(TAG)] and result.rows.truncated == 1
    assert len(result.columns.values) == 1 and result.columns.truncated == 3
    assert result.cells[-1] == [0, 0]  # every annotation has a tag
    populated.spans.rows[0].tagId = None  # one without (a remainder of the tags not shown would mix with it)
    result = await tabulate(populated, "tag", "document")
    assert result.rows.missing == 1 and result.cells[-1] == [None, None]
    years = await tabulate(populated, "year", "library")
    assert years.rows.truncated == 1 and years.cells[-1] == [2, 1]  # Missing stays exact: no year, mzk or unknown


async def test_a_status_without_confirmed_annotations_has_no_attribute_population(populated):
    result = await tabulate(populated, f"attribute:{COLOR}", "tag", types=[SpanType.auto])
    assert result.total == 0 and result.cells == [[0]]
    result = await tabulate(populated, f"attribute:{COLOR}", "tag", tag_ids=[OTHER_TAG])
    assert result.total == 0


async def test_denied_and_invalid_requests_read_nothing(populated):
    with pytest.raises(ResourceNotFound):
        await crosstab.annotation_crosstab(populated, OTHER, COLLECTION, AnnotationCrosstabRequest(rows="tag", columns="year"))
    with pytest.raises(InvalidRequestError):
        await tabulate(populated, "tag", "year", ranking_query="text")
    with pytest.raises(NotFoundError):
        await tabulate(populated, "tag", "attribute:00000000-0000-4000-8000-0000000000ff")
    with pytest.raises(InvalidRequestError):
        await tabulate(populated, f"attribute:{COLOR}", f"attribute:{SIZE}",
                       attribute_values=[codec.encode(COLOR, RED), codec.encode(SIZE, BIG)])
    populated.spans.attributes = False
    with pytest.raises(ServiceUnavailableError):
        await tabulate(populated, "tag", f"attribute:{COLOR}")
    assert populated.spans.queries == 0 and populated.documents.reads == []


def test_the_dimensions_are_validated():
    for rows, columns in (("tag", "tag"), ("tags", "year"), ("attribute:x", "year")):
        with pytest.raises(ValidationError):
            AnnotationCrosstabRequest(rows=rows, columns=columns)


async def test_lines_reuse_the_population_documents_and_keep_its_document_filters(populated):
    """The review of #820: a document dimension inside a tag or attribute reads the documents once,
    not once per line; with document filters the lines stay within the filtered documents."""
    result = await tabulate(populated, "tag", "year")
    assert len(populated.documents.reads) == 1
    filtered = await tabulate(populated, f"attribute:{SIZE}", "language", document_filters=DocumentFilters(year_min=1900))
    listed = await service.query_annotations(populated, OWNER, COLLECTION, AnnotationFilters(
        types=[SpanType.pos], document_filters=DocumentFilters(year_min=1900)))
    assert filtered.total == listed.total
    assert {key: n for key, n in as_dict(filtered).items()} == {(str(BIG), "ces"): 1, (str(SMALL), "ces"): 1}
    assert result.total == 8


async def test_an_untruncated_tag_axis_counts_the_annotations_without_a_tag(populated):
    """The review of #915: with every tag shown, the No tag line is the margins less the tag lines."""
    populated.spans.rows[0].tagId = None
    request = AnnotationCrosstabRequest(rows="tag", columns=f"attribute:{COLOR}")
    result = await tabulate(populated, request.rows, request.columns)
    assert result.rows.truncated == 0 and None not in result.cells[-1]
    total, cells = expected(populated.spans.rows, request)
    assert result.total == total and as_dict(result) == cells


async def test_a_line_counts_only_the_shown_values_of_a_large_attribute(populated, monkeypatch):
    """The review of #915: a breakdown by an attribute with 200 values counts its values once for the margin,
    and in each line only the values shown that annotations hold, not every defined value."""
    for i, r in enumerate(populated.spans.rows):
        r.attributeValues = [codec.encode(WIDE, WIDE_VALUES[i % 3])]
    calls: list = []
    count_rows = populated.spans.count_rows

    async def counted(cid, query, document_ids=None):
        calls.append(query)
        return await count_rows(cid, query, document_ids)
    monkeypatch.setattr(populated.spans, "count_rows", counted)
    request = AnnotationCrosstabRequest(rows="tag", columns=f"attribute:{WIDE}")
    result = await tabulate(populated, request.rows, request.columns)
    total, cells = expected(populated.spans.rows, request)
    assert result.total == total and as_dict(result) == cells
    in_lines = [q for q in calls if q.holds_value and len(q.tag_ids or []) == 1]
    assert {q.holds_value for q in in_lines} == {codec.encode(WIDE, v) for v in WIDE_VALUES[:3]}
    assert len(in_lines) <= 2 * 3  # two tag lines, three values held (not 2 x 200)
    assert len(calls) <= 201 + 12  # the margin's 200 values and Not assigned, then a few per line
