"""Comparison of two subsets of a collection's annotations (#821): how each is distributed over a
dimension and which annotations both hold.

A subset is a lexical annotation query (``AnnotationFilters``, #663): filters, or a fixed set of
annotations (``annotation_ids``, e.g. a snapshot of the workspace selection). Subsets may overlap and
are never assumed disjoint: every count is given for subset ``a``, subset ``b`` and ``both``; ``a`` only
and ``b`` only are their differences. Each figure is of its own subset (its own denominator).

The overlap is exact and unbounded: the stored-field conditions of one subset (with its proximity
matches and the documents its document filters select folded in) are nested into the other's query
(``AnnotationQuery.also``), and one subset without the other is ``also_not``. Counting reuses the facet
aggregations of #667 (no rows are read); an attribute is counted over the accepted-value population of
#819 (confirmed annotations of tags it applies to, applicable values only), as its statistics card.

The ids of a part, or of one value of a dimension within a part, are resolved with the same nested
queries (at most ``MAX_RESOLVED_IDS``, more is refused), so the list shows exactly what was counted.
"""
import asyncio
from dataclasses import dataclass
from uuid import UUID

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.annotations import facets, service
from semant_demo.features.annotations.schemas import (
    MAX_FACET_VALUES, MAX_RESOLVED_IDS, AnnotationComparison, AnnotationComparisonIdsRequest,
    AnnotationComparisonRequest, AnnotationFilters, AnnotationIds, AnnotationQuery, AnnotationSort, ComparisonFacet,
    ComparisonPart, ComparisonValue, PartCounts, SpanType,
)
from semant_demo.features.documents.criteria import document_conditions
from semant_demo.features.user_collections import access
from semant_demo.features.user_collections.access import Principal

DOCUMENT_FACETS = ("document", "year", "library", "language")
_PARTS = ("a", "b", "both")


@dataclass
class _Facet:
    """One dimension counted over one part."""
    values: dict[str, int]
    missing: int
    total: int


def _attribute_id(facet: str) -> UUID | None:
    name, _, attribute = facet.partition(":")
    return UUID(attribute) if name == "attribute" else None


def _check(filters: AnnotationFilters, side: str) -> AnnotationQuery:
    if filters.ranking_query:
        raise InvalidRequestError(f"Subset {side.upper()} has a similarity ranking: a comparison counts every match "
                                  "of the filters. Clear the ranking.")
    return service._filters_query(filters)


async def _subset(store: service.AnnotationStore, cid: UUID, filters: AnnotationFilters) -> AnnotationQuery:
    """The subset as one self-contained query: its proximity matches (#333) and the documents its
    document filters select (as ``in_documents``) folded in, so it can be nested in another."""
    query = service._filters_query(filters)
    conditions = document_conditions(filters.document_filters)
    query, _ = await service._apply_near(store, cid, filters, query, conditions)
    documents = list(filters.document_ids) if filters.document_ids else None
    if conditions:
        found = await service._annotated_documents(store, cid, query, AnnotationSort.document, documents, conditions)
        documents = found.order
    return query.model_copy(update={"in_documents": documents}) if documents is not None else query


def _part_query(part: ComparisonPart | str, a: AnnotationQuery, b: AnnotationQuery) -> AnnotationQuery:
    part = ComparisonPart(part)
    if part == ComparisonPart.a:
        return a
    if part == ComparisonPart.b:
        return b
    if part == ComparisonPart.both:
        return a.model_copy(update={"also": [*a.also, b]})
    if part == ComparisonPart.a_only:
        return a.model_copy(update={"also_not": [*a.also_not, b]})
    return b.model_copy(update={"also_not": [*b.also_not, a]})


def _applicable(attribute, query: AnnotationQuery) -> list[UUID] | None:
    """The tags whose annotations ``attribute`` applies to within the query's own tag filter (None: any)."""
    if attribute.all_tags:
        return list(query.tag_ids) if query.tag_ids else None
    return [t for t in attribute.tag_ids if not query.tag_ids or t in query.tag_ids]


async def _definitions(store: service.AnnotationStore, collection_id: UUID, wanted: list[UUID],
                       attributes: "service.AttributeDefinitions | None") -> dict:
    if wanted and not store.spans.attributes:
        raise ServiceUnavailableError(service.ATTRIBUTES_NOT_ENABLED)
    definitions = {}
    for attribute_id in dict.fromkeys(wanted):
        attribute = await attributes.read(collection_id, attribute_id) if attributes is not None else None
        if attribute is None:
            raise NotFoundError("Attribute not found")
        definitions[attribute_id] = attribute
    return definitions


async def _authorized(store, user, collection_id, request: AnnotationComparisonRequest, facet_names: list[str],
                      attributes) -> tuple[UUID, dict]:
    """Authorization, then validation of both subsets and the attribute dimensions, before any read."""
    grant = await access.require_collection_read(store.collections, user, collection_id)
    for filters, side in ((request.a, "a"), (request.b, "b")):
        service._require_attribute_properties(store, _check(filters, side))
    wanted = [a for a in map(_attribute_id, facet_names) if a is not None]
    definitions = await _definitions(store, grant.collection_id, wanted, attributes)
    return await service.use_tenant(store, grant), definitions


async def annotation_comparison(store: service.AnnotationStore, user: Principal | None, collection_id: service.Id,
                                request: AnnotationComparisonRequest,
                                attributes: "service.AttributeDefinitions | None" = None) -> AnnotationComparison:
    """
    Subsets ``request.a`` and ``request.b`` compared (#821); see the module. Order: authorization,
    validation (both subsets, ranked ones refused; attribute dimensions: 503 on a store without attribute
    properties, 404 for an attribute of another collection), then the reads.
    """
    cid, definitions = await _authorized(store, user, collection_id, request, request.facets, attributes)
    a, b = await asyncio.gather(_subset(store, cid, request.a), _subset(store, cid, request.b))
    queries = {p: _part_query(p, a, b) for p in _PARTS}
    totals = dict(zip(_PARTS, await asyncio.gather(*(store.spans.count_rows(cid, q) for q in queries.values()))))
    limiter = asyncio.Semaphore(service._MAX_PARTITION_QUERIES)

    async def counted(facet: str, part: str) -> _Facet:
        scope = facets._Scope(queries[part], None, totals[part])
        attribute_id = _attribute_id(facet)
        if attribute_id is not None:
            attribute = definitions[attribute_id]
            found = await facets._by_attribute(store, cid, facet, scope, attribute, limiter, statistics=True)
            eligible = found.eligible or 0
            return _Facet({v.value: v.count - v.inapplicable for v in found.values}, eligible - (found.with_value or 0),
                          eligible)
        if scope.total == 0:
            return _Facet({}, 0, 0)
        if facet in ("tag", "type"):
            found = await facets._by_property(store, cid, facet, scope)
            return _Facet({v.value: v.count for v in found.values}, found.missing, scope.total)
        documents = await service._annotated_documents(store, cid, scope.query, AnnotationSort.document, None, [])
        values: dict[str, int] = {}
        for document, n in documents.counts.items():
            value = facets.document_value(facet, document, documents)
            if value is not None:
                values[value] = values.get(value, 0) + n
        return _Facet(values, max(0, scope.total - sum(values.values())), scope.total)

    async def compared(facet: str) -> ComparisonFacet | None:
        try:
            a_facet, b_facet, both = await asyncio.gather(*(counted(facet, p) for p in _PARTS))
        except InvalidRequestError:
            return None  # annotations in more than 10,000 documents: this dimension cannot be counted
        attribute_id = _attribute_id(facet)
        if attribute_id is not None:
            # Every active value in definition order, retired ones only with annotations (as the facet).
            order = [str(v.id) for v in definitions[attribute_id].values
                     if not v.retired or a_facet.values.get(str(v.id)) or b_facet.values.get(str(v.id))]
        else:
            seen = set(a_facet.values) | set(b_facet.values)
            union = {v: a_facet.values.get(v, 0) + b_facet.values.get(v, 0) - both.values.get(v, 0) for v in seen}
            order = [v for v, n in sorted(union.items(), key=lambda c: (-c[1], c[0])) if n]
        truncated = facet == "document" and len(order) > MAX_FACET_VALUES
        values = [ComparisonValue(value=v, counts=PartCounts(a=a_facet.values.get(v, 0), b=b_facet.values.get(v, 0),
                                                             both=both.values.get(v, 0)))
                  for v in order[:MAX_FACET_VALUES]]
        return ComparisonFacet(facet=facet, values=values, truncated=truncated,
                               total=PartCounts(a=a_facet.total, b=b_facet.total, both=both.total),
                               missing=PartCounts(a=a_facet.missing, b=b_facet.missing, both=both.missing))

    found = await asyncio.gather(*(compared(f) for f in request.facets))
    return AnnotationComparison(total=PartCounts(**totals), facets=[f for f in found if f is not None])


def _parsed(parse, value: str, facet: str):
    """A requested value of `facet` as the facet names it; a malformed one is a 400, not a 500."""
    try:
        return parse(value)
    except ValueError as e:
        raise InvalidRequestError(f"{value!r} is not a value of {facet}.") from e


async def _narrowed(store: service.AnnotationStore, cid: UUID, query: AnnotationQuery, facet: str, value: str | None,
                    attribute) -> AnnotationQuery | None:
    """``query`` narrowed to the annotations the comparison counted under ``value`` of ``facet`` (None: its
    Missing line); None when that cannot hold any annotation."""
    every = list(SpanType)
    if facet == "tag":
        if value is None:
            return None  # every annotation has a tag
        return query.model_copy(update={"also": [*query.also, AnnotationQuery(types=every, tag_ids=[_parsed(UUID, value, facet)])]})
    if facet == "type":
        if value is None:
            return None
        return query.model_copy(update={"also": [*query.also, AnnotationQuery(types=[_parsed(SpanType, value, facet)])]})
    if attribute is not None:
        # The accepted-value population of #819: confirmed annotations of tags the attribute applies to.
        tags = _applicable(attribute, query)
        if tags is not None and not tags:
            return None
        if value is None:
            held = AnnotationQuery(types=[SpanType.pos], tag_ids=tags, attribute_unassigned=[attribute.id])
        else:
            held = AnnotationQuery(types=[SpanType.pos], tag_ids=tags,
                                   holds_value=codec.encode(attribute.id, _parsed(UUID, value, facet)))
        return query.model_copy(update={"also": [*query.also, held]})
    found = await service._annotated_documents(store, cid, query, AnnotationSort.document, None, [])
    if value is None:
        # Annotations without a document are without a value too: exclude the documents that have one.
        valued = [d for d in found.counts if facets.document_value(facet, d, found) is not None]
        return query.model_copy(update={"also_not": [*query.also_not, AnnotationQuery(types=every, in_documents=valued)]})
    matching = [d for d in found.counts if facets.document_value(facet, d, found) == value]
    if not matching:
        return None
    return query.model_copy(update={"also": [*query.also, AnnotationQuery(types=every, in_documents=matching)]})


async def comparison_ids(store: service.AnnotationStore, user: Principal | None, collection_id: service.Id,
                         request: AnnotationComparisonIdsRequest,
                         attributes: "service.AttributeDefinitions | None" = None) -> AnnotationIds:
    """
    The ids of the annotations of one part of a comparison (#821), of one value of a dimension when asked:
    exactly those the comparison counted there. At most ``MAX_RESOLVED_IDS``; more is refused (400), never
    truncated. Order as ``annotation_comparison``.
    """
    names = [request.facet] if request.facet else []
    cid, definitions = await _authorized(store, user, collection_id, request, names, attributes)
    a, b = await asyncio.gather(_subset(store, cid, request.a), _subset(store, cid, request.b))
    query: AnnotationQuery | None = _part_query(request.part, a, b)
    if request.facet:
        attribute_id = _attribute_id(request.facet)
        query = await _narrowed(store, cid, query, request.facet, request.value,
                                definitions[attribute_id] if attribute_id is not None else None)
    if query is None:
        return AnnotationIds(ids=[])
    total = await store.spans.count_rows(cid, query)
    if total > MAX_RESOLVED_IDS:
        raise InvalidRequestError(
            f"{total} annotations; at most {MAX_RESOLVED_IDS} can be selected at once. Narrow the subsets.")
    versions = await store.spans.query_ids(cid, query, limit=MAX_RESOLVED_IDS)
    return AnnotationIds(ids=list(versions), versions={i: v[0] for i, v in versions.items()},
                         attribute_versions={i: v[1] for i, v in versions.items()})
