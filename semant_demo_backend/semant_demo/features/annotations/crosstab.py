"""Two-dimensional cross-tabulation of an annotation query (#820): its annotations counted by a value
of one dimension and of another at once (for example tag by publication year).

The dimensions are those of the statistics (#818, #819): tag, status, source document, year, library,
language and the accepted values of an attribute. The population is the lexical query's own
annotations; with an attribute among the dimensions, its confirmed annotations whose tag the attribute
applies to (the accepted-value population of #819), so its values and its Missing line ("not assigned")
are current classifications.

Counting reuses the facet aggregations of #667 (Weaviate aggregations only, no rows are read):

* a tag, status or attribute dimension is the *outer* one: for each of its values (at most
  ``MAX_CROSSTAB_VALUES``) the other dimension is counted over the query narrowed to that value, so a
  cell is exact whatever the other dimension, multi-valued attributes and Missing included (an
  annotation holding two values counts in both lines);
* two document dimensions (year by library, ...) are counted from one read of the annotated documents
  with their per-document counts.

The Missing line of an outer attribute is counted (annotations without a value). A tag or status is
held by every annotation, so its Missing line is normally empty; annotations without one are the margins
less the lines (each annotation is in one line of a single-valued outer axis), unless values of the axis
are not shown. The lines read no documents: the population's documents (filtered once) and their
metadata are reused, a document dimension per line is one ``count_by_document`` aggregation.

The work is bounded by what is shown: at most ``MAX_CROSSTAB_VALUES`` outer lines (and Missing), and an
inner attribute counted per line only for its shown values with annotations (and Missing), not for every
defined value, so a request makes at most about 51 x 52 counts whatever the attribute's size.
"""
import asyncio
from dataclasses import dataclass
from uuid import UUID

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.annotations import facets, service
from semant_demo.features.annotations.schemas import (
    MAX_CROSSTAB_VALUES, AnnotationCrosstab, AnnotationCrosstabRequest, AnnotationQuery, AnnotationSort, CrosstabAxis,
    FacetValue, SpanType,
)
from semant_demo.features.documents.criteria import document_conditions
from semant_demo.features.user_collections import access
from semant_demo.features.user_collections.access import Principal

DOCUMENT_FACETS = ("document", "year", "library", "language")
_LINES_AT_ONCE = 4
"""Lines of the outer dimension counted at once (each runs its own aggregations)."""


@dataclass
class _Counts:
    """One dimension counted over one population: annotations per value (in display order), without a
    value, and in all."""
    values: dict[str, int]
    missing: int
    total: int


def _attribute_id(facet: str) -> UUID | None:
    name, _, attribute = facet.partition(":")
    return UUID(attribute) if name == "attribute" else None


def _population(request: AnnotationCrosstabRequest, attributes: list) -> AnnotationCrosstabRequest | None:
    """The query's annotations, or with attributes among the dimensions its confirmed annotations of the
    tags every attribute applies to (within the query's own tag filter); None when that is no annotation."""
    if not attributes:
        return request
    if SpanType.pos not in (request.types or service.DEFAULT_TYPES):
        return None
    tags = list(request.tag_ids) if request.tag_ids else None
    for attribute in attributes:
        if not attribute.all_tags:
            tags = [t for t in attribute.tag_ids if tags is None or t in tags]
    if tags is not None and not tags:
        return None
    return request.model_copy(update={"types": [SpanType.pos], "tag_ids": tags})


def _narrow(query: AnnotationQuery, facet: str, value: str | None) -> AnnotationQuery:
    """``query`` narrowed to the annotations with ``value`` of the tag, status or attribute ``facet``
    (``value`` None: an attribute's annotations without a value)."""
    if facet == "tag":
        return query.model_copy(update={"tag_ids": [UUID(value)]})
    if facet == "type":
        return query.model_copy(update={"types": [SpanType(value)]})
    attribute = _attribute_id(facet)
    if value is None:
        return query.model_copy(update={"attribute_unassigned": [*query.attribute_unassigned, attribute]})
    own = query.attribute_values.get(attribute)
    if own and UUID(value) not in own:
        # A value besides those the query filters by (a multi-valued attribute): holders of both.
        return query.model_copy(update={"holds_value": codec.encode(attribute, UUID(value))})
    return query.model_copy(update={"attribute_values": {**query.attribute_values, attribute: [UUID(value)]}})


def _shown(counts: _Counts) -> tuple[list[str], int]:
    """The values of an axis shown (at most ``MAX_CROSSTAB_VALUES``, those with most annotations, in
    their order) and how many values with annotations are not."""
    values = list(counts.values)
    if len(values) <= MAX_CROSSTAB_VALUES:
        return values, 0
    kept = set(sorted(values, key=lambda v: -counts.values[v])[:MAX_CROSSTAB_VALUES])
    return [v for v in values if v in kept], sum(1 for v in values if v not in kept and counts.values[v])


def _axis(facet: str, counts: _Counts, shown: list[str], truncated: int) -> CrosstabAxis:
    return CrosstabAxis(facet=facet, values=[FacetValue(value=v, count=counts.values[v]) for v in shown],
                        missing=counts.missing, truncated=truncated)


def _sorted(counts: dict[str, int]) -> dict[str, int]:
    return dict(sorted(((v, n) for v, n in counts.items() if n), key=lambda c: (-c[1], c[0])))


async def annotation_crosstab(store: service.AnnotationStore, user: Principal | None, collection_id: service.Id,
                              request: AnnotationCrosstabRequest,
                              attributes: "service.AttributeDefinitions | None" = None) -> AnnotationCrosstab:
    """
    The cross-tabulation of ``request.rows`` by ``request.columns`` for the lexical annotation query
    (#820); see the module. Order: authorization, validation (filters, attribute dimensions: 503 on a
    store without attribute properties, 404 for an attribute of another collection, 400 for two
    attributes both filtered by their values), then the reads.
    """
    grant = await access.require_collection_read(store.collections, user, collection_id)
    if request.ranking_query:
        raise InvalidRequestError("A cross-tabulation counts every match of the filters, without a similarity ranking.")
    query = service._filters_query(request)
    service._require_attribute_properties(store, query)
    wanted = [a for a in map(_attribute_id, (request.rows, request.columns)) if a is not None]
    if wanted and not store.spans.attributes:
        raise ServiceUnavailableError(service.ATTRIBUTES_NOT_ENABLED)
    definitions = {}
    for attribute_id in wanted:
        attribute = await attributes.read(grant.collection_id, attribute_id) if attributes is not None else None
        if attribute is None:
            raise NotFoundError("Attribute not found")
        definitions[attribute_id] = attribute
    if len(wanted) == 2 and all(a in query.attribute_values for a in wanted):
        raise InvalidRequestError("Both attributes are filtered by their values: clear the value filter of one "
                                  "of them to cross-tabulate them.")
    population = _population(request, list(definitions.values()))
    cid = await service.use_tenant(store, grant)

    def empty() -> AnnotationCrosstab:
        nothing = _Counts({}, 0, 0)
        return AnnotationCrosstab(rows=_axis(request.rows, nothing, [], 0), columns=_axis(request.columns, nothing, [], 0),
                                  total=0, confirmed_applicable=wanted, cells=[[0]])

    if population is None:
        return empty()
    document_ids = population.document_ids or None
    conditions = document_conditions(population.document_filters)
    base_query = service._filters_query(population)
    # The proximity filter (#333) restricts the annotations once, before any counting; every line keeps it.
    base_query, _ = await service._apply_near(store, cid, population, base_query, conditions)
    base = await facets.query_scope(store, cid, base_query, document_ids, conditions)
    if base.total == 0:
        return empty()
    limiter = asyncio.Semaphore(service._MAX_PARTITION_QUERIES)

    base_found: "service._Documents | None" = None

    async def population_documents() -> "service._Documents":
        """The population's annotated documents with their metadata: read once."""
        nonlocal base_found
        if base_found is None:
            base_found = base.found or await service._annotated_documents(
                store, cid, base.query, AnnotationSort.document, base.document_ids, [])
        return base_found

    async def count(scope: facets._Scope, facet: str, only: "set[str] | None" = None) -> _Counts:
        """``facet`` counted over ``scope``; ``only``: an attribute's values counted (a line's: those shown)."""
        if scope.total == 0:
            return _Counts({}, 0, 0)
        attribute = _attribute_id(facet)
        if attribute is not None:
            # The population holds only annotations of tags the attribute applies to: no inapplicable holders.
            counted = await facets._by_attribute(store, cid, facet, scope, definitions[attribute], limiter,
                                                 inapplicable=False, only=only)
            return _Counts({v.value: v.count for v in counted.values}, counted.missing, scope.total)
        if facet in ("tag", "type"):
            counted = await facets._by_property(store, cid, facet, scope)
            return _Counts({v.value: v.count for v in counted.values}, counted.missing, scope.total)
        found = await population_documents()
        # A line's annotations per document by one aggregation; the metadata is the population's.
        per_document = found.counts if scope is base else await store.spans.count_by_document(
            cid, scope.query, service._MAX_DOCUMENTS + 1, scope.document_ids)
        values: dict[str, int] = {}
        for document, n in per_document.items():
            value = facets.document_value(facet, document, found)
            if value is not None:
                values[value] = values.get(value, 0) + n
        return _Counts(_sorted(values), max(0, scope.total - sum(values.values())), scope.total)

    axes = (request.rows, request.columns)
    outer_candidates = [f for f in axes if f not in DOCUMENT_FACETS]
    if not outer_candidates:
        return await _documents_by_documents(request, base, await population_documents(), wanted)
    # A tag or status outer rather than an attribute; of two attributes the one the query does not filter
    # by its values (its lines then narrow by value without a second "holds" condition).
    outer = min(outer_candidates, key=lambda f: (_attribute_id(f) is not None, _attribute_id(f) in query.attribute_values))
    inner = request.columns if outer == request.rows else request.rows

    outer_margin, inner_margin = await asyncio.gather(count(base, outer), count(base, inner))
    outer_shown, outer_truncated = _shown(outer_margin)
    inner_shown, inner_truncated = _shown(inner_margin)
    # A line counts only the inner values shown that any annotation holds (the others are 0 in every line).
    inner_counted = {v for v in inner_shown if inner_margin.values[v]}
    lines_at_once = asyncio.Semaphore(_LINES_AT_ONCE)

    async def line(value: str | None) -> _Counts:
        if value is not None and not outer_margin.values[value]:
            return _Counts({}, 0, 0)  # a value no annotation holds (an attribute's): nothing to count
        async with lines_at_once:
            # Within the population's documents (those the document filters selected, already read): a line
            # reads no documents again.
            narrowed = _narrow(base.query, outer, value)
            async with limiter:
                total = await store.spans.count_rows(cid, narrowed, base.document_ids)
            return await count(facets._Scope(narrowed, base.document_ids, total), inner, inner_counted)

    counted_missing = outer_margin.missing > 0 and _attribute_id(outer) is not None
    lines = await asyncio.gather(*(line(v) for v in outer_shown), *([line(None)] if counted_missing else []))
    matrix: list[list[int | None]] = [[c.values.get(v, 0) for v in inner_shown] + [c.missing] for c in lines]
    if not counted_missing:
        # Every stored annotation has a tag and a status, so their Missing line is normally empty. Annotations
        # without one (not written by the application) are in no line: the margins less the lines, when every
        # value of the (single-valued) outer axis is a line; otherwise unknown.
        if outer_margin.missing == 0:
            matrix.append([0] * (len(inner_shown) + 1))
        elif outer_truncated:
            matrix.append([None] * (len(inner_shown) + 1))
        else:
            matrix.append([max(0, inner_margin.values[v] - sum(c.values.get(v, 0) for c in lines)) for v in inner_shown]
                          + [max(0, inner_margin.missing - sum(c.missing for c in lines))])
    outer_axis = _axis(outer, outer_margin, outer_shown, outer_truncated)
    inner_axis = _axis(inner, inner_margin, inner_shown, inner_truncated)
    if outer == request.rows:
        return AnnotationCrosstab(rows=outer_axis, columns=inner_axis, total=base.total,
                                  confirmed_applicable=wanted, cells=matrix)
    return AnnotationCrosstab(rows=inner_axis, columns=outer_axis, total=base.total, confirmed_applicable=wanted,
                              cells=[list(column) for column in zip(*matrix)])


async def _documents_by_documents(request: AnnotationCrosstabRequest, base: facets._Scope, found: "service._Documents",
                                  wanted: list[UUID]) -> AnnotationCrosstab:
    """Two document dimensions: every annotated document's count under its pair of values."""
    pairs: dict[tuple[str | None, str | None], int] = {}
    for document, n in found.counts.items():
        key = (facets.document_value(request.rows, document, found), facets.document_value(request.columns, document, found))
        pairs[key] = pairs.get(key, 0) + n
    unplaced = base.total - sum(found.counts.values())  # annotations without a document: no value of either
    if unplaced > 0:
        pairs[(None, None)] = pairs.get((None, None), 0) + unplaced

    def margin(index: int) -> _Counts:
        values: dict[str, int] = {}
        missing = 0
        for key, n in pairs.items():
            if key[index] is None:
                missing += n
            else:
                values[key[index]] = values.get(key[index], 0) + n
        return _Counts(_sorted(values), missing, base.total)

    rows, columns = margin(0), margin(1)
    row_values, row_truncated = _shown(rows)
    column_values, column_truncated = _shown(columns)
    cells: list[list[int | None]] = [[pairs.get((r, c), 0) for c in [*column_values, None]] for r in [*row_values, None]]
    return AnnotationCrosstab(rows=_axis(request.rows, rows, row_values, row_truncated),
                              columns=_axis(request.columns, columns, column_values, column_truncated),
                              total=base.total, confirmed_applicable=wanted, cells=cells)
