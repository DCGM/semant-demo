"""Entities and their located mentions (#944): the read rules over ``adapters/weaviate/entities.py``.

Visibility (ADR 0007, decisions 6 and 7 of #944): public documents only. The store selects
``Mention.documentPublic == true`` inside every query; here an entity without such a mention is
"not found" and left out of the list, so a name known only from restricted documents is never
shown. ``document_mentions`` first requires the document itself to be public
(``readable_document`` without a collection).

Merges: an entity with ``mergedInto`` answers with the entity it was merged into (followed to
the end of the chain), and the mentions still linked to it count for that entity. Counts and
summaries are computed on read (decision 8), so link corrections and visibility changes apply at
once. A store without the collections reads as one without entities (``available``).
"""
import asyncio
from collections.abc import Sequence
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import LINKED_STATES, EntityRecord, EntityRepository, MentionRecord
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
"""Longer ``mergedInto`` chains (or cycles) end where they are cut."""
DOCUMENT_COUNT_CONCURRENCY = 8


def resolve(merges: dict[UUID, UUID], entity_id: UUID) -> UUID:
    """The entity ``entity_id`` answers with: the end of its ``mergedInto`` chain."""
    seen = {entity_id}
    while entity_id in merges and len(seen) <= MAX_MERGE_CHAIN:
        entity_id = merges[entity_id]
        if entity_id in seen:
            break
        seen.add(entity_id)
    return entity_id


def merged_into(merges: dict[UUID, UUID], target: UUID) -> list[UUID]:
    """The ids that answer with ``target``, ``target`` first."""
    return [target, *sorted(source for source in merges if source != target and resolve(merges, source) == target)]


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


async def list_entities(entities: EntityRepository, entity_type: str | None, sort: EntitySort,
                        offset: int, limit: int) -> EntityList:
    """A page of the entities with a mention in a public document."""
    if not await entities.available():
        return EntityList(items=[], total=0, offset=offset, limit=limit, complete=True)
    per_entity, merges = await asyncio.gather(entities.mentions_per_entity(), entities.merges())
    counts: dict[UUID, int] = {}
    for entity_id, mentions in per_entity.counts:
        target = resolve(merges, entity_id)
        counts[target] = counts.get(target, 0) + mentions
    records = await entities.read_entities(list(counts), entity_type)
    rows = [(record, counts[record.id]) for record in records.values() if resolve(merges, record.id) == record.id]
    if sort == "name":
        rows.sort(key=lambda row: _name_key(row[0]))
    else:
        rows.sort(key=lambda row: (-row[1], *_name_key(row[0])))
    page = rows[offset:offset + limit]
    limiter = asyncio.Semaphore(DOCUMENT_COUNT_CONCURRENCY)

    async def documents_of(record: EntityRecord) -> int:
        async with limiter:
            return len((await entities.mentions_per_document(merged_into(merges, record.id))).counts)

    documents = await asyncio.gather(*(documents_of(record) for record, _ in page))
    items = [_list_item(record, mentions, n) for (record, mentions), n in zip(page, documents)]
    return EntityList(items=items, total=len(rows), offset=offset, limit=limit, complete=per_entity.complete)


async def _visible_entity(entities: EntityRepository, entity_id: str | UUID
                          ) -> tuple[EntityRecord, list[UUID], dict[UUID, UUID]]:
    """The entity ``entity_id`` answers with, the ids whose mentions are its own and the merges;
    "not found" for an unknown entity (also before the schema command) or a malformed id."""
    requested = parse_id(entity_id, "Entity")
    if not await entities.available():
        raise _not_found(entity_id)
    merges = await entities.merges()
    target = resolve(merges, requested)
    record = (await entities.read_entities([target])).get(target)
    if record is None:
        raise _not_found(entity_id)
    return record, merged_into(merges, target), merges


async def read_entity(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID
                      ) -> EntityDetail:
    """The entity, its external ids and a summary of its mentions in public documents."""
    record, ids, _ = await _visible_entity(entities, entity_id)
    stats, variants = await asyncio.gather(entities.stats(ids), entities.name_variants(ids))
    if stats.mentions == 0:
        raise _not_found(entity_id)
    top = stats.per_document.counts[:SOURCE_LIMIT]
    sources = await _public_documents(documents, [document_id for document_id, _ in top])
    return EntityDetail(
        id=record.id, type=record.type, name=record.name, aliases=list(record.aliases),
        wikidata_id=record.wikidata_id, nkcr_id=record.nkcr_id, peoplegator_id=record.peoplegator_id,
        attributes=record.attributes, status=record.status, merged_ids=ids[1:],
        mention_count=stats.mentions, document_count=stats.documents,
        first_year=stats.first_year, last_year=stats.last_year,
        name_variants=[NameVariant(text=str(text), count=n) for text, n in variants.counts[:VARIANT_LIMIT]],
        top_sources=[_source(document_id, n, sources[document_id]) for document_id, n in top
                     if document_id in sources],
        complete=stats.complete and variants.complete)


async def _public_documents(documents: DocumentRepository, document_ids: Sequence[UUID]) -> dict[UUID, Document]:
    """The documents among ``document_ids`` that are public now. ``Mention.documentPublic`` is
    lowered only by the import's audit (#945), so the rows shown are checked against
    ``Documents.public`` as well: a mention of a document that stopped being public is not shown
    (counts may include it until the audit)."""
    found = await documents.read_many(list(dict.fromkeys(document_ids)))
    return {document_id: document for document_id, document in found.items() if document.public is True}


def _source(document_id: UUID, mentions: int, document: Document) -> EntitySource:
    return EntitySource(document_id=document_id, title=document.title, library=document.library,
                        year_issued=document.yearIssued, mention_count=mentions)


async def entity_mentions(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID,
                          order: MentionOrder, offset: int, limit: int) -> MentionPage:
    """A page of the entity's mentions in public documents, by date, with their documents."""
    record, ids, merges = await _visible_entity(entities, entity_id)
    total = await entities.count(ids)
    if total == 0:
        raise _not_found(entity_id)
    mentions = await entities.entity_mentions(ids, ascending=order == "year_asc", offset=offset, limit=limit)
    public = await _public_documents(documents, [m.document_id for m in mentions])
    items = [_item(m, merges, {record.id: record}, public[m.document_id]) for m in mentions
             if m.document_id in public]
    return MentionPage(items=items, total=total, offset=offset, limit=limit)


async def document_mentions(entities: EntityRepository, documents: DocumentRepository,
                            collections: UserCollectionRepository, document_id: str | UUID, offset: int, limit: int
                            ) -> MentionPage:
    """A page of a public document's mentions (linked or not) by position; "not found" for a
    document that is not public or does not exist."""
    doc = await readable_document(documents, collections, None, document_id)
    if not await entities.available():
        return MentionPage(items=[], total=0, offset=offset, limit=limit)
    (total, mentions), merges = await asyncio.gather(
        entities.document_mentions(doc, offset=offset, limit=limit), entities.merges())
    linked = await entities.read_entities(_linked_targets(mentions, merges))
    items = [_item(m, merges, linked, None) for m in mentions]
    return MentionPage(items=items, total=total, offset=offset, limit=limit)


def _linked_targets(mentions: Sequence[MentionRecord], merges: dict[UUID, UUID]) -> list[UUID]:
    return list({resolve(merges, m.entity_id) for m in mentions
                 if m.entity_id is not None and m.link_state in LINKED_STATES})


def _item(mention: MentionRecord, merges: dict[UUID, UUID], linked: dict[UUID, EntityRecord],
          document: Document | None) -> MentionItem:
    entity = None
    if mention.entity_id is not None and mention.link_state in LINKED_STATES:
        record = linked.get(resolve(merges, mention.entity_id))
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
