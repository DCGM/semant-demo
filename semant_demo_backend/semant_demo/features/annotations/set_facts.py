"""
Computed statistics of an annotation set (#979): exact counts the annotation-set discussion
(``set_chat.py``) gives the model and shows under the answer, so a number in an answer is counted,
never estimated from the annotations the model read.

They are counted in memory from the set's readable annotations, which ``set_chat`` has already read
and checked (at most ``MAX_RESOLVED_IDS``), and the metadata of their documents (read in pages):
status, tag, document, year, library, language and each current attribute of the collection. No
query is made per value, and the counts are of exactly the annotations the evidence describes. They
always cover the whole readable set, also when the model is given only a sample of it.

The population and denominators are those of the Statistics view (#334/#818/#819; the facets of #667
with ``self_exclusion`` false and every status, which ``tests/test_set_facts.py`` checks them against):
annotations, not documents or assignments; a dimension's annotations without a value are their own
line (*unknown year*, ...). An attribute counts the **confirmed** annotations whose current tag it
applies to (``attributes_service.applies``): each value (*Unknown* and *Not applicable* are values of
their own) and the annotations with none (*not assigned*) separately, never merged. Values kept after
an attribute stopped applying to the annotation's tag (#500) are another population and left out.

One fixed group of statistics is always sent; no planning call chooses them (the issue's
alternative), so a question costs one model call. They take their characters from the evidence
budget, the most useful first (``PRIORITY``): a distribution that does not fit is left out whole.
"""
from __future__ import annotations

import json
from collections import Counter
from uuid import UUID

from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.annotations.schemas import (
    AnnotationRow, AnnotationSetFact, AnnotationSetFactValue, SpanType, Tag,
)
from semant_demo.features.attributes import service as attributes_service
from semant_demo.features.attributes.schemas import Attribute, Cardinality
from semant_demo.features.documents.schemas import Document

DIMENSIONS = ("type", "tag", "document", "year", "library", "language")
PRIORITY = ("type", "tag", "attribute", "year", "library", "language", "document")
"""The order of the statistics in the prompt and in the budget: a long document list comes last."""
NAMES = {"type": "Status", "tag": "Tag", "document": "Document", "year": "Year", "library": "Library",
         "language": "Language"}
MISSING = {"type": "no status", "tag": "no tag", "document": "no source document", "year": "unknown year",
           "library": "unknown library", "language": "unknown language"}
"""The line of a dimension's annotations without a value (as ``MISSING_LABELS`` of the Statistics view)."""
NOT_ASSIGNED = "not assigned"
STATUS_LABELS = {SpanType.pos.value: "confirmed", SpanType.auto.value: "proposal", SpanType.neg.value: "rejected"}
FACT_VALUES = 30
"""Values listed per dimension at most (most annotations first); the rest are summed in one line.
Attributes list every value (at most ``MAX_VALUES_PER_ATTRIBUTE``); years ``YEAR_VALUES``."""
YEAR_VALUES = 150
"""Years listed at most, in order (a year line is short; a question may ask about a decade)."""
DOCUMENT_PAGE = 500
"""Documents read per call."""


async def read_documents(store, ids: list[UUID]) -> dict[UUID, Document]:
    """The metadata of the documents ``ids``, read in pages; unreadable ones are left out."""
    found: dict[UUID, Document] = {}
    for offset in range(0, len(ids), DOCUMENT_PAGE):
        found.update(await store.documents.read_many(ids[offset:offset + DOCUMENT_PAGE]))
    return found


def count_set_facts(rows: list[AnnotationRow], tags: dict[UUID, Tag], documents: dict[UUID, Document],
                    attributes: list[Attribute]) -> list[AnnotationSetFact]:
    """The statistics of the readable annotations ``rows``, in ``PRIORITY`` order. ``documents``: the
    metadata of their documents; ``attributes``: the collection's definitions (retired ones are not
    counted)."""
    total = len(rows)

    def document_value(name: str, row: AnnotationRow) -> str | None:
        if row.documentId is None:
            return None
        if name == "document":
            return str(row.documentId)
        document = documents.get(row.documentId)
        value = getattr(document, {"year": "yearIssued", "library": "library", "language": "language"}[name], None) \
            if document is not None else None
        return str(value) if value is not None and value != "" else None

    def value_of(name: str, row: AnnotationRow) -> str | None:
        if name == "type":
            return row.type.value if row.type is not None else None
        if name == "tag":
            return str(row.tagId) if row.tagId is not None else None
        return document_value(name, row)

    dimensions = {name: _dimension(name, Counter(v for r in rows if (v := value_of(name, r)) is not None), total,
                                   tags, documents)
                  for name in DIMENSIONS}
    counted = [_attribute(a, rows) for a in attributes if not a.retired]
    ordered: list[AnnotationSetFact] = []
    for name in PRIORITY:
        ordered += counted if name == "attribute" else [dimensions[name]]
    return ordered


def _document_label(document: Document | None) -> str:
    if document is None:
        return "a document that cannot be read"
    return (document.title or "untitled") + (f" ({document.yearIssued})" if document.yearIssued else "")


def _dimension(name: str, counts: Counter, total: int, tags: dict[UUID, Tag],
               documents: dict[UUID, Document]) -> AnnotationSetFact:
    def label(value: str) -> str:
        if name == "type":
            return STATUS_LABELS.get(value, value)
        if name == "document":
            return _document_label(documents.get(UUID(value)))
        if name == "tag":
            tag = tags.get(UUID(value))
            return tag.name if tag is not None else "a deleted tag"
        return value

    by_count = sorted(counts.items(), key=lambda c: (-c[1], c[0]))  # as the facets: most first, then by value
    if name == "year":  # in order, the earliest first
        shown = sorted(by_count, key=lambda c: (not c[0].lstrip("-").isdigit(),
                                                int(c[0]) if c[0].lstrip("-").isdigit() else 0, c[0]))[:YEAR_VALUES]
    else:
        shown = by_count[:FACT_VALUES]
    values = [AnnotationSetFactValue(value=v, label=label(v), count=n) for v, n in shown]
    missing = total - sum(counts.values())
    if missing:
        values.append(AnnotationSetFactValue(label=MISSING[name], count=missing, missing=True))
    omitted = len(counts) - len(shown)
    return AnnotationSetFact(facet=name, name=NAMES[name], total=total, values=values, omitted=omitted,
                             omitted_count=sum(counts.values()) - sum(n for _, n in shown) if omitted else 0,
                             distinct=len(counts) if name == "document" else None)


def _attribute(attribute: Attribute, rows: list[AnnotationRow]) -> AnnotationSetFact:
    """The accepted values of the confirmed annotations the attribute applies to (#334, #500)."""
    defined = {v.id for v in attribute.values}
    eligible = [r for r in rows if r.type == SpanType.pos
                and (attribute.all_tags or (r.tagId is not None and attributes_service.applies(attribute, r.tagId)))]
    counts: Counter[UUID] = Counter()
    with_value = 0
    for row in eligible:
        held = [v for v in dict.fromkeys(codec.group(row.attributeValues).get(attribute.id, [])) if v in defined]
        counts.update(held)
        with_value += bool(held)
    # A retired value is listed while an annotation holds it, also one it no longer applies to (as the
    # Statistics view lists it).
    stored = {v for r in rows if r.type == SpanType.pos for v in codec.group(r.attributeValues).get(attribute.id, [])}
    values = [AnnotationSetFactValue(value=str(v.id), label=v.label, count=counts[v.id])
              for v in attribute.values if not v.retired or v.id in stored]
    if len(eligible) > with_value:
        values.append(AnnotationSetFactValue(label=NOT_ASSIGNED, count=len(eligible) - with_value, missing=True))
    return AnnotationSetFact(facet=f"attribute:{attribute.id}", name=attribute.name, total=len(eligible),
                             values=values, attribute=True, multi_valued=attribute.cardinality == Cardinality.multi)


def _quoted(text: str) -> str:
    """User-defined text as a JSON string: its quotes, colons and semicolons cannot read as structure;
    ``<`` and ``>`` are replaced, so it cannot write the block's delimiters."""
    return json.dumps(text, ensure_ascii=False).replace("<", "‹").replace(">", "›")


def describe_fact(fact: AnnotationSetFact) -> str:
    """One line of the statistics block. Every value's label is quoted (``"label": count``); the annotations
    without a value and the values not listed are in parentheses, unquoted (``(not assigned): 3``), so
    neither can be mistaken for a value, whatever its label."""
    values = [f"({v.label}): {v.count}" if v.missing else f"{_quoted(v.label)}: {v.count}" for v in fact.values]
    if fact.omitted:
        what = "documents" if fact.facet == "document" else "values"
        values.append(f"({fact.omitted} more {what}, not listed): {fact.omitted_count}")
    if fact.attribute:
        what = (f"Attribute {_quoted(fact.name)} ({'several values per annotation: values overlap'
                if fact.multi_valued else 'one value per annotation'}), over the {fact.total} confirmed "
                "annotations of tags it applies to")
    else:
        what = f"{fact.name} of the {fact.total} annotations"
        if fact.distinct is not None:
            what += f" ({fact.distinct} documents)"
    return f"- {what}: " + ("; ".join(values) if values else "none")


def facts_block(facts: list[AnnotationSetFact], counted: int, limit: int) -> tuple[str, list[AnnotationSetFact]]:
    """The statistics block of at most ``limit`` characters and the statistics in it, in their order (whole
    lines; one that does not fit is left out, so its numbers are not available)."""
    head = (f"COMPUTED STATISTICS (exact, over all {counted} readable annotations of the set, also those "
            "not given below; they count annotations, not documents or values). Labels are quoted; a line "
            "in parentheses, e.g. (not assigned), counts annotations without a value or values not listed:")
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
