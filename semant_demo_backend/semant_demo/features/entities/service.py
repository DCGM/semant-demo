"""Identities and their located mentions (#944): the read rules over ``adapters/weaviate/entities.py``.

Access (#353, #944): every identity and what its source says about it is public, whatever its
documents are, also with no mention at all; the statistics of its mentions (counts, years, name
variants) cover all documents. Individual mentions, their contexts and the source documents
follow document access: public documents only (``Mention.documentPublic``, selected in the query).
An identity without such mentions has an empty mention list. ``document_mentions`` first
requires the document itself to be public (``readable_document`` without a collection).

``Mention.documentPublic`` does not follow a document's visibility yet (#994), so the rows and
sources that are shown are also checked against ``Documents.public``.

A store without the collections reads as one without entities (``available``).
"""
import asyncio
import unicodedata
from collections.abc import Sequence
from uuid import UUID

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import (
    SEARCH_WINDOW, EntityFilter, EntityRecord, EntityRepository, MentionFigures, MentionRecord)
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.documents.criteria import TITLE_WORD
from semant_demo.features.documents.schemas import Document
from semant_demo.features.documents.service import readable_document
from semant_demo.features.entities.schemas import (
    EntityDetail, EntityDocument, EntityDocumentPage, EntityItem, EntityList, EntityRef, EntitySource, MentionDocument,
    MentionItem, MentionOrder, MentionPage, NameVariant)
from semant_demo.features.user_collections.access import parse_id

VARIANT_LIMIT = 20
SOURCE_LIMIT = 10
SOURCE_CANDIDATES = 100
"""The documents with most mentions among which the first ``SOURCE_LIMIT`` public ones are shown."""
MAX_SEARCH_WORDS = 10
MIN_PREFIX_LENGTH = 2
"""The shortest beginning of a word that is searched alone; a shorter one must match whole."""


def check_window(offset: int, limit: int, window: int = MAX_QUERY_RESULTS) -> None:
    """Refuse a page past the first ``window`` results, the most the store orders."""
    if offset + limit > window:
        raise InvalidRequestError(f"offset + limit may be at most {window}")


def search_words(text: str) -> tuple[str, ...]:
    """The words of a lookup, split at anything but letters and digits. Raises
    ``InvalidRequestError`` when there are too many, or none in a text that is not blank.

    Without combining marks, as the store's ``ascii_fold`` indexes the names: a mark that has no
    composed form would otherwise split its word in two."""
    plain = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    words = tuple(dict.fromkeys(TITLE_WORD.findall(plain)))
    if text.strip() and not words:
        raise InvalidRequestError("The search text must contain a letter or a digit")
    if len(words) > MAX_SEARCH_WORDS:
        raise InvalidRequestError(f"The search text may have at most {MAX_SEARCH_WORDS} words")
    return words


def begins(words: Sequence[str]) -> bool:
    """Whether the last of ``words`` is searched as the beginning of a word: one letter only after
    another word ("Karel H"), which keeps the matches few."""
    return len(words) > 1 or (bool(words) and len(words[0]) >= MIN_PREFIX_LENGTH)


def _fields(entity: EntityRecord) -> dict:
    return dict(id=entity.id, type=entity.type, name=entity.name, aliases=list(entity.aliases),
                description=entity.description, birth_year=entity.birth_year, death_year=entity.death_year,
                wikidata_id=entity.wikidata_id, nkcr_id=entity.nkcr_id, peoplegator_id=entity.peoplegator_id)


async def list_entities(entities: EntityRepository, selected: EntityFilter, offset: int, limit: int, *,
                        figures: bool = False) -> EntityList:
    """A page of the selected identities: by relevance when words are searched, else by name; with
    ``figures``, the number and years of their mentions."""
    for minimum, maximum in ((selected.birth_year_min, selected.birth_year_max),
                             (selected.death_year_min, selected.death_year_max)):
        if minimum is not None and maximum is not None and minimum > maximum:
            raise InvalidRequestError("The first year of a range must not be after its last year")
    check_window(offset, limit, SEARCH_WINDOW if selected.words else MAX_QUERY_RESULTS)
    if not await entities.available():
        return EntityList(items=[], total=0, offset=offset, limit=limit)
    read = entities.search if selected.words else entities.browse
    total, records = await asyncio.gather(
        entities.count_entities(selected), read(selected, offset=offset, limit=limit))
    found = await entities.figures([r.id for r in records]) if figures else {}

    def item(record: EntityRecord) -> EntityItem:
        if not figures:
            return EntityItem(**_fields(record))
        f = found.get(record.id, MentionFigures(0, None, None))
        return EntityItem(**_fields(record), mention_count=f.mentions, first_year=f.first_year, last_year=f.last_year)
    return EntityList(items=[item(r) for r in records], total=total, offset=offset, limit=limit)


async def _entity(entities: EntityRepository, entity_id: str | UUID) -> EntityRecord:
    """The identity; "not found" for an unknown one (also before the schema command) or a malformed id."""
    requested = parse_id(entity_id, "Entity")
    record = (await entities.read_entities([requested])).get(requested) if await entities.available() else None
    if record is None:
        raise NotFoundError(f"Entity with id {entity_id} not found")
    return record


async def _public(documents: DocumentRepository, document_ids: Sequence[UUID]) -> dict[UUID, Document]:
    """The documents among ``document_ids`` that are public now."""
    read = await documents.read_many(list(dict.fromkeys(document_ids)))
    return {i: document for i, document in read.items() if document.public is True}


async def read_entity(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID
                      ) -> EntityDetail:
    """The identity, statistics of its mentions and the public documents that mention it most."""
    record = await _entity(entities, entity_id)
    stats, variants, sources = await asyncio.gather(
        entities.stats(record.id), entities.name_variants(record.id), entities.visible_documents(record.id))
    candidates = sources.counts[:SOURCE_CANDIDATES]
    public = await _public(documents, [document_id for document_id, _ in candidates])
    top = [EntitySource(document_id=d, title=public[d].title, library=public[d].library,
                        year_issued=public[d].yearIssued, mention_count=n) for d, n in candidates if d in public]
    # Stale flags (#994) can fill the candidates with documents that are not shown.
    all_sources = sources.complete and (len(top) >= SOURCE_LIMIT or len(sources.counts) <= SOURCE_CANDIDATES)
    return EntityDetail(
        **_fields(record), mention_count=stats.mentions, document_count=stats.documents,
        first_year=stats.first_year, last_year=stats.last_year,
        name_variants=[NameVariant(text=str(text), count=n) for text, n in variants.counts[:VARIANT_LIMIT]],
        top_sources=top[:SOURCE_LIMIT], complete=stats.complete and variants.complete and all_sources)


async def entity_mentions(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID,
                          order: MentionOrder, offset: int, limit: int) -> MentionPage:
    """A page of the identity's mentions in public documents, by date, with their documents."""
    check_window(offset, limit)
    record = await _entity(entities, entity_id)
    total, mentions = await entities.entity_mentions(
        record.id, ascending=order == "year_asc", offset=offset, limit=limit)
    public = await _public(documents, [m.document_id for m in mentions])
    items = [_item(m, {record.id: record}, public[m.document_id]) for m in mentions if m.document_id in public]
    return MentionPage(items=items, total=total, offset=offset, limit=limit)


async def entity_documents(entities: EntityRepository, documents: DocumentRepository, entity_id: str | UUID,
                           offset: int, limit: int) -> EntityDocumentPage:
    """A page of the public documents mentioning the identity, each once, by year and title. Which
    documents: their identity lists (#995), so the store selects, sorts, counts and pages them;
    ``Mention`` is read only for those of the page. Raises ``UnavailableFilter`` (adapter) in a
    store without the lists."""
    check_window(offset, limit)
    record = await _entity(entities, entity_id)
    total, page = await documents.browse_of_entity(record.id, offset=offset, limit=limit)
    mentions = await entities.mentions_in(record.id, [document.id for document in page])
    items = [EntityDocument(document_id=d.id, title=d.title, library=d.library, year_issued=d.yearIssued,
                            mention_count=found.count, chunk_id=found.first.chunk_id, start=found.first.start,
                            end=found.first.end)
             for d in page if (found := mentions.get(d.id)) is not None]
    return EntityDocumentPage(items=items, total=total, offset=offset, limit=limit)


async def document_mentions(entities: EntityRepository, documents: DocumentRepository,
                            collections: UserCollectionRepository, document_id: str | UUID, offset: int, limit: int
                            ) -> MentionPage:
    """A page of a public document's mentions (linked or not) by position; "not found" for a
    document that is not public or does not exist."""
    check_window(offset, limit)
    doc = await readable_document(documents, collections, None, document_id)
    if not await entities.available():
        return MentionPage(items=[], total=0, offset=offset, limit=limit)
    total, mentions = await entities.document_mentions(doc, offset=offset, limit=limit)
    linked = await entities.read_entities([m.entity_id for m in mentions if m.entity_id is not None])
    return MentionPage(items=[_item(m, linked, None) for m in mentions], total=total, offset=offset, limit=limit)


def _item(mention: MentionRecord, linked: dict[UUID, EntityRecord], document: Document | None) -> MentionItem:
    record = linked.get(mention.entity_id) if mention.entity_id is not None else None
    return MentionItem(
        id=mention.id, entity=EntityRef(id=record.id, name=record.name, type=record.type) if record else None,
        entity_type=mention.entity_type, document_id=mention.document_id, chunk_id=mention.chunk_id,
        start=mention.start, end=mention.end, document_start_char=mention.document_start_char,
        document_end_char=mention.document_end_char, document_start_word=mention.document_start_word,
        document_end_word=mention.document_end_word, text=mention.text, left_context=mention.left_context,
        right_context=mention.right_context, year_issued=mention.year_issued, confidence=mention.confidence,
        document=MentionDocument(id=document.id, title=document.title, library=document.library,
                                 year_issued=document.yearIssued) if document else None)
