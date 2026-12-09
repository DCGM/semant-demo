"""Entities and their located mentions (#944): the read rules over ``adapters/weaviate/entities.py``.

Visibility (ADR 0007, decisions 6 and 7 of #944): public documents only. The store selects
``Mention.documentPublic == true`` inside every query; here an entity without such a mention is
"not found" and left out of the list, so a name known only from restricted documents is never
shown. ``document_mentions`` first requires the document itself to be public
(``readable_document`` without a collection).

Stale flags: ``Mention.documentPublic`` is lowered only by the import's audit (#945), so what is
shown is also checked against ``Documents.public``: an entity none of whose counted documents is
public now is not shown, nor is a mention row or source of such a document. Until the audit has
run, the aggregates (counts, ``total``, first / last year, name variants) may still include those
mentions: counts are upper bounds and a page may be short.

Merges (``resolve_entities``): an entity with ``mergedInto`` answers with the entity it was merged
into, followed while the target exists, and the mentions still linked to it count for that
entity. A chain that loops or is longer than ``MAX_MERGE_CHAIN`` is treated as not merged (the
entity answers for itself); a missing target ends the chain at the last existing entity. Only the
entities involved are read, never all merges. Counts and summaries are computed on read (decision
8), so link corrections and visibility changes apply at once. A store without the collections
reads as one without entities (``available``).
"""
import asyncio
from collections.abc import Sequence
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import LINKED_STATES, EntityRecord, EntityRepository, Groups, MentionRecord
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.core.errors import NotFoundError
from semant_demo.features.annotations.collation import collation_key
from semant_demo.features.documents.schemas import Document
from semant_demo.features.documents.service import readable_document
from semant_demo.features.entities.schemas import (
    EntityDetail, EntityList, EntityListItem, EntityRef, EntitySort, EntitySource, MentionDocument, MentionItem,
    MentionOrder, MentionPage, NameVariant)
from semant_demo.features.user_collections.access import parse_id

VARIANT_LIMIT = 20
SOURCE_LIMIT = 10
MAX_MERGE_CHAIN = 32
"""Longer ``mergedInto`` chains are treated as not merged."""
DOCUMENT_COUNT_CONCURRENCY = 8
DOCUMENT_READ_BATCH = 100
VISIBILITY_SCAN_BATCHES = 5
"""The most document batches a visibility check reads (the documents with most mentions first)."""


async def resolve_entities(entities: EntityRepository, entity_ids: Sequence[UUID]) -> dict[UUID, EntityRecord]:
    """Each existing id of ``entity_ids`` -> the entity it answers with (the module's merge rule).
    Reads one batch of entities per chain step."""
    starts = list(dict.fromkeys(entity_ids))
    records = await entities.read_entities(starts)
    paths = {start: [start] for start in starts if start in records}
    answer = {start: start for start in paths}
    active = set(paths)
    for _ in range(MAX_MERGE_CHAIN + 1):  # a move in the last round would be one hop too many
        targets = {records[answer[s]].merged_into for s in active} - {None} - records.keys()
        if targets:
            records.update(await entities.read_entities(list(targets)))
        moving = set()
        for start in active:
            target = records[answer[start]].merged_into
            if target is None or target not in records:
                continue  # the end of the chain, or a missing target: stop at the last existing entity
            if target in paths[start]:
                answer[start] = start  # a loop: not merged
                continue
            paths[start].append(target)
            answer[start] = target
            moving.add(start)
        active = moving
        if not active:
            break
    for start in active:
        answer[start] = start  # longer than MAX_MERGE_CHAIN: not merged
    return {start: records[answer[start]] for start in paths}


async def answering_with(entities: EntityRepository, target: EntityRecord) -> list[UUID]:
    """The ids whose mentions count for ``target``: ``target`` first, then the entities that
    answer with it."""
    candidates: list[UUID] = []
    seen, frontier = {target.id}, [target.id]
    for _ in range(MAX_MERGE_CHAIN):
        children = [r.id for r in await entities.merged_into_any(frontier) if r.id not in seen]
        if not children:
            break
        seen.update(children)
        candidates += children
        frontier = children
    resolved = await resolve_entities(entities, candidates)
    return [target.id, *sorted(c for c in candidates if c in resolved and resolved[c].id == target.id)]


def _not_found(entity_id: object) -> NotFoundError:
    return NotFoundError(f"Entity with id {entity_id} not found")


def _list_item(entity: EntityRecord, mentions: int, documents: int) -> EntityListItem:
    return EntityListItem(
        id=entity.id, type=entity.type, name=entity.name, aliases=list(entity.aliases),
        wikidata_id=entity.wikidata_id, nkcr_id=entity.nkcr_id, peoplegator_id=entity.peoplegator_id,
        mention_count=mentions, document_count=documents)


def _name_key(entity: EntityRecord) -> tuple[str, str]:
    name = entity.name or ""
    return collation_key(name.split()), str(entity.id)


async def public_in_order(documents: DocumentRepository, document_ids: Sequence[UUID], want: int,
                          max_batches: int | None = None) -> list[Document]:
    """The first ``want`` documents of ``document_ids`` (in that order) that are public now
    (``Documents.public`` true), read in batches until enough are found (at most ``max_batches``)."""
    found: list[Document] = []
    ids = list(dict.fromkeys(document_ids))
    for i in range(0, min(len(ids), (max_batches or len(ids)) * DOCUMENT_READ_BATCH), DOCUMENT_READ_BATCH):
        batch = ids[i:i + DOCUMENT_READ_BATCH]
        read = await documents.read_many(batch)
        found += [read[d] for d in batch if d in read and read[d].public is True]
        if len(found) >= want:
            break
    return found[:want]


async def any_public(documents: DocumentRepository, per_document: Groups) -> bool:
    """Whether a counted document is public now. Checks the documents with most mentions, at most
    ``VISIBILITY_SCAN_BATCHES`` batches; beyond them the stored flag is trusted (the issue's
    enforcement), so one check never reads an unbounded number of documents."""
    ids = [d for d, _ in per_document.counts]
    if await public_in_order(documents, ids, 1, VISIBILITY_SCAN_BATCHES):
        return True
    return len(ids) > VISIBILITY_SCAN_BATCHES * DOCUMENT_READ_BATCH


async def list_entities(entities: EntityRepository, documents: DocumentRepository, entity_type: str | None,
                        sort: EntitySort, offset: int, limit: int) -> EntityList:
    """A page of the entities with a mention in a public document."""
    if not await entities.available():
        return EntityList(items=[], total=0, offset=offset, limit=limit, complete=True)
    per_entity = await entities.mentions_per_entity()
    answers = await resolve_entities(entities, [entity_id for entity_id, _ in per_entity.counts])
    counts: dict[UUID, int] = {}
    records: dict[UUID, EntityRecord] = {}
    sources: dict[UUID, list[UUID]] = {}
    for entity_id, mentions in per_entity.counts:
        record = answers.get(entity_id)
        if record is None or (entity_type is not None and record.type != entity_type):
            continue
        counts[record.id] = counts.get(record.id, 0) + mentions
        records[record.id] = record
        sources.setdefault(record.id, []).append(entity_id)
    rows = [(records[i], n) for i, n in counts.items()]
    if sort == "name":
        rows.sort(key=lambda row: _name_key(row[0]))
    else:
        rows.sort(key=lambda row: (-row[1], *_name_key(row[0])))
    page = rows[offset:offset + limit]
    limiter = asyncio.Semaphore(DOCUMENT_COUNT_CONCURRENCY)

    async def documents_of(record: EntityRecord) -> tuple[Groups, bool]:
        async with limiter:
            per_document = await entities.mentions_per_document(sources[record.id])
            return per_document, await any_public(documents, per_document)

    checked = await asyncio.gather(*(documents_of(record) for record, _ in page))
    items = [_list_item(record, mentions, len(per_document.counts))
             for (record, mentions), (per_document, public) in zip(page, checked) if public]
    complete = per_entity.complete and all(per_document.complete for per_document, _ in checked)
    return EntityList(items=items, total=len(rows), offset=offset, limit=limit, complete=complete)


async def _visible_entity(entities: EntityRepository, entity_id: str | UUID) -> tuple[EntityRecord, list[UUID]]:
    """The entity ``entity_id`` answers with and the ids whose mentions are its own; "not found"
    for an unknown entity (also before the schema command) or a malformed id."""
    requested = parse_id(entity_id, "Entity")
    if not await entities.available():
        raise _not_found(entity_id)
    record = (await resolve_entities(entities, [requested])).get(requested)
    if record is None:
        raise _not_found(entity_id)
    return record, await answering_with(entities, record)


async def read_entity(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID
                      ) -> EntityDetail:
    """The entity, its external ids and a summary of its mentions in public documents."""
    record, ids = await _visible_entity(entities, entity_id)
    stats, variants = await asyncio.gather(entities.stats(ids), entities.name_variants(ids))
    per_document = dict(stats.per_document.counts)
    sources = await public_in_order(documents, list(per_document), SOURCE_LIMIT, VISIBILITY_SCAN_BATCHES)
    if stats.mentions == 0 or not (sources or await any_public(documents, stats.per_document)):
        raise _not_found(entity_id)
    return EntityDetail(
        id=record.id, type=record.type, name=record.name, aliases=list(record.aliases),
        wikidata_id=record.wikidata_id, nkcr_id=record.nkcr_id, peoplegator_id=record.peoplegator_id,
        attributes=record.attributes, status=record.status, merged_ids=ids[1:],
        mention_count=stats.mentions, document_count=stats.documents,
        first_year=stats.first_year, last_year=stats.last_year,
        name_variants=[NameVariant(text=str(text), count=n) for text, n in variants.counts[:VARIANT_LIMIT]],
        top_sources=[_source(document, per_document[document.id]) for document in sources],
        complete=stats.complete and variants.complete)


def _source(document: Document, mentions: int) -> EntitySource:
    return EntitySource(document_id=document.id, title=document.title, library=document.library,
                        year_issued=document.yearIssued, mention_count=mentions)


async def entity_mentions(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID,
                          order: MentionOrder, offset: int, limit: int) -> MentionPage:
    """A page of the entity's mentions in public documents, by date, with their documents."""
    record, ids = await _visible_entity(entities, entity_id)
    total, mentions = await asyncio.gather(
        entities.count(ids), entities.entity_mentions(ids, ascending=order == "year_asc", offset=offset, limit=limit))
    public = {d.id: d for d in await public_in_order(documents, [m.document_id for m in mentions], len(mentions))}
    if not public:  # nothing to show on this page: is any counted document public now?
        per_document = await entities.mentions_per_document(ids)
        if total == 0 or not await any_public(documents, per_document):
            raise _not_found(entity_id)
    answers = dict.fromkeys(ids, record)
    items = [_item(m, answers, public[m.document_id]) for m in mentions if m.document_id in public]
    return MentionPage(items=items, total=total, offset=offset, limit=limit)


async def document_mentions(entities: EntityRepository, documents: DocumentRepository,
                            collections: UserCollectionRepository, document_id: str | UUID, offset: int, limit: int
                            ) -> MentionPage:
    """A page of a public document's mentions (linked or not) by position; "not found" for a
    document that is not public or does not exist."""
    doc = await readable_document(documents, collections, None, document_id)
    if not await entities.available():
        return MentionPage(items=[], total=0, offset=offset, limit=limit)
    total, mentions = await entities.document_mentions(doc, offset=offset, limit=limit)
    answers = await resolve_entities(entities, [m.entity_id for m in mentions
                                                if m.entity_id is not None and m.link_state in LINKED_STATES])
    items = [_item(m, answers, None) for m in mentions]
    return MentionPage(items=items, total=total, offset=offset, limit=limit)


def _item(mention: MentionRecord, answers: dict[UUID, EntityRecord], document: Document | None) -> MentionItem:
    entity = None
    if mention.entity_id is not None and mention.link_state in LINKED_STATES:
        record = answers.get(mention.entity_id)
        if record is not None:
            entity = EntityRef(id=record.id, name=record.name, type=record.type)
    return MentionItem(
        id=mention.id, entity=entity, entity_type=mention.entity_type, document_id=mention.document_id,
        chunk_id=mention.chunk_id, start=mention.start, end=mention.end, doc_start=mention.doc_start,
        doc_end=mention.doc_end, text=mention.text, left_context=mention.left_context,
        right_context=mention.right_context, year_issued=mention.year_issued, link_state=mention.link_state,
        confidence=mention.confidence, origin=mention.origin,
        document=MentionDocument(id=document.id, title=document.title, library=document.library,
                                 year_issued=document.yearIssued) if document else None)
