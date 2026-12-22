"""
Computed facts of an annotation set (#979): exact counts the annotation-set discussion
(``set_chat.py``) gives the model and shows under the answer, so a number in an answer is counted,
never estimated from the annotations the model read.

The facts are the facets of #667 counted over exactly the set's readable annotations
(``AnnotationFilters.annotation_ids``, every status, ``self_exclusion`` false: the statistics of
#334/#818), never a second statistics implementation: status, tag, document, year, library,
language and each current attribute of the collection. They always cover the whole set, also when
the model is given only a sample of its annotations.

Counting rules are those of the Statistics view (#334, ``statistics.ts``): annotations, not
documents or assignments; a dimension's annotations without a value are their own line (*unknown
year*, ...); an attribute counts the **confirmed** annotations whose current tag it applies to, each
value (*Unknown* and *Not applicable* are values of their own) and *not assigned* separately, never
merged. Values kept after an attribute stopped applying (#500) are another population and left out.

The set is fixed and small enough (at most ``MAX_RESOLVED_IDS``) that one fixed group of facts is
always sent; no planning call chooses them (the issue's alternative), so a question costs one model
call. The facts take their characters from the evidence budget.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Protocol
from uuid import UUID

from semant_demo.core.errors import InvalidRequestError, NotFoundError, ServiceUnavailableError
from semant_demo.features.annotations import facets as facets_service
from semant_demo.features.annotations.schemas import (
    AnnotationFacetsRequest, AnnotationSetFact, AnnotationSetFactValue, Facet, SpanType,
)
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.attributes.schemas import Attribute, Cardinality
from semant_demo.features.user_collections.access import Principal

logger = logging.getLogger(__name__)

DIMENSIONS = ("type", "tag", "document", "year", "library", "language")
NAMES = {"type": "Status", "tag": "Tag", "document": "Document", "year": "Year", "library": "Library",
         "language": "Language"}
MISSING = {"type": "no status", "tag": "no tag", "document": "no source document", "year": "unknown year",
           "library": "unknown library", "language": "unknown language"}
"""The line of a dimension's annotations without a value (as ``MISSING_LABELS`` of the Statistics view)."""
NOT_ASSIGNED = "not assigned"
STATUS_LABELS = {SpanType.pos.value: "confirmed", SpanType.auto.value: "proposal", SpanType.neg.value: "rejected"}
MAX_ATTRIBUTES = 20
"""Attributes counted at most (the first by name): about as many as fit ``ANNOTATION_CHAT_FACTS_CHARS``
(8,000) with the dimensions, so no question counts attributes whose lines would be left out. Each
costs one count per value and three more; the others are not available to the model."""
FACT_VALUES = 30
"""Values listed per dimension at most (most annotations first); the rest are summed in one line.
Attributes list every value (at most ``MAX_VALUES_PER_ATTRIBUTE``); years ``YEAR_VALUES``."""
YEAR_VALUES = 150
"""Years listed at most, in order (a year line is short; a question may ask about a decade)."""

FactCounter = Callable[[AnnotationStore, "AttributeSource | None", Principal | None, UUID, list[UUID]],
                       Awaitable[list[AnnotationSetFact]]]


class AttributeSource(Protocol):
    """The collection's attribute definitions (``AttributeRepository``)."""

    async def read_all(self, collection_id: UUID) -> list[Attribute]: ...


async def count_set_facts(store: AnnotationStore, definitions: AttributeSource | None, user: Principal | None,
                          collection_id: UUID, ids: list[UUID]) -> list[AnnotationSetFact]:
    """The facts of the annotations ``ids`` of an authorized collection, from the facets service. A fact
    that cannot be counted is left out (the model then says the number is not available)."""
    attributes = [a for a in await definitions.read_all(collection_id) if not a.retired][:MAX_ATTRIBUTES] \
        if definitions is not None and store.spans.attributes else []
    request = AnnotationFacetsRequest(annotation_ids=ids, types=list(SpanType), self_exclusion=False,
                                      facets=[*DIMENSIONS, *(f"attribute:{a.id}" for a in attributes)])
    try:
        # The definitions read above, not read again: an attribute deleted meanwhile is still counted
        # as it was (its values match nothing more), never a failed question.
        counted = await facets_service.annotation_facets(store, user, collection_id, request,
                                                         _Snapshot(attributes))
    except (InvalidRequestError, NotFoundError, ServiceUnavailableError) as e:
        logger.warning("Annotation set facts not counted: %s", type(e).__name__)
        return []
    by_facet = {f.facet: f for f in counted.facets}
    labels = await _document_titles(store, by_facet.get("document"))
    if "tag" in by_facet:
        labels |= {str(t.id): t.name for t in await store.tags.read_by_collection(collection_id)}
    found = [_dimension(name, by_facet[name], labels) for name in DIMENSIONS if name in by_facet]
    found += [_attribute(a, by_facet[f"attribute:{a.id}"]) for a in attributes if f"attribute:{a.id}" in by_facet]
    return [f for f in found if f is not None]


class _Snapshot:
    """The attributes ``count_set_facts`` read, as the facets service reads definitions."""

    def __init__(self, attributes: list[Attribute]):
        self.attributes = {a.id: a for a in attributes}

    async def read(self, collection_id: UUID, attribute_id: UUID) -> Attribute | None:
        return self.attributes.get(attribute_id)


async def _document_titles(store: AnnotationStore, facet: Facet | None) -> dict[str, str]:
    if facet is None or not facet.values:
        return {}
    documents = await store.documents.read_many([UUID(v.value) for v in facet.values[:FACT_VALUES]])
    titles = {}
    for document_id, document in documents.items():
        title = f"\"{document.title or 'untitled'}\""
        titles[str(document_id)] = title + (f" ({document.yearIssued})" if document.yearIssued else "")
    return titles


def _dimension(name: str, facet: Facet, labels: dict[str, str]) -> AnnotationSetFact:
    """``labels``: document titles and tag names by id."""
    def label(value: str) -> str:
        if name == "type":
            return STATUS_LABELS.get(value, value)
        if name == "document":
            return labels.get(value, "a document that cannot be read")
        if name == "tag":
            return labels.get(value, "a deleted tag")
        return value

    if name == "year":  # in order, the earliest first
        ordered = sorted(facet.values, key=lambda v: (not v.value.lstrip("-").isdigit(), int(v.value)
                                                      if v.value.lstrip("-").isdigit() else 0, v.value))
        shown = ordered[:YEAR_VALUES]
    else:
        shown = facet.values[:FACT_VALUES]
    values = [AnnotationSetFactValue(value=v.value, label=label(v.value), count=v.count) for v in shown]
    if facet.missing:
        values.append(AnnotationSetFactValue(label=MISSING[name], count=facet.missing, missing=True))
    distinct = facet.distinct if facet.distinct is not None else len(facet.values)
    omitted = distinct - len(shown)
    omitted_count = facet.total - facet.missing - sum(v.count for v in shown) if omitted else 0
    return AnnotationSetFact(facet=name, name=NAMES[name], total=facet.total, values=values,
                             omitted=max(0, omitted), omitted_count=max(0, omitted_count) if omitted else 0,
                             distinct=distinct if name == "document" else None)


def _attribute(attribute: Attribute, facet: Facet) -> AnnotationSetFact | None:
    if facet.eligible is None or facet.with_value is None:
        return None
    counted = {v.value: v.count - v.inapplicable for v in facet.values}
    values = [AnnotationSetFactValue(value=str(v.id), label=v.label, count=counted.get(str(v.id), 0))
              for v in attribute.values if not v.retired or counted.get(str(v.id), 0) > 0]
    missing = max(0, facet.eligible - facet.with_value)
    if missing:
        values.append(AnnotationSetFactValue(label=NOT_ASSIGNED, count=missing, missing=True))
    return AnnotationSetFact(facet=f"attribute:{attribute.id}", name=attribute.name, total=facet.eligible,
                             values=values, attribute=True,
                             multi_valued=attribute.cardinality == Cardinality.multi)


def _quoted(text: str) -> str:
    return text.replace("<", "‹").replace(">", "›").replace("\n", " ")


def describe_fact(fact: AnnotationSetFact) -> str:
    """One line of the facts block. Names, labels and titles are quoted data (``<`` and ``>`` replaced)."""
    values = [f"{_quoted(v.label)}: {v.count}" for v in fact.values]
    if fact.omitted:
        what = "documents" if fact.facet == "document" else "values"
        values.append(f"{fact.omitted} more {what} with {fact.omitted_count} annotations together")
    if fact.attribute:
        what = (f"Attribute \"{_quoted(fact.name)}\" ({'several values per annotation, so values may add up to more'
                f' than {fact.total}' if fact.multi_valued else 'one value per annotation'}), over the "
                f"{fact.total} confirmed annotations of tags it applies to")
    else:
        what = f"{fact.name} of the {fact.total} annotations"
        if fact.distinct is not None:
            what += f" ({fact.distinct} documents)"
    return f"- {what}: " + ("; ".join(values) if values else "none")


def facts_block(facts: list[AnnotationSetFact], counted: int, limit: int) -> tuple[str, list[AnnotationSetFact]]:
    """The facts block of at most ``limit`` characters and the facts in it (whole lines; those that do not
    fit are left out, so their numbers are not available)."""
    head = (f"COUNTS (computed exactly over all {counted} readable annotations of the set, also those not "
            "given below; they count annotations, not documents or values):")
    if not facts:
        return f"{head}\n(none available)", []
    lines, kept, size = [head], [], len(head) + len("\n<counts>\n</counts>\n")
    for fact in facts:
        line = describe_fact(fact)
        if size + len(line) + 1 > limit:
            continue
        lines.append(line)
        kept.append(fact)
        size += len(line) + 1
    return "\n".join(lines), kept
