"""The entity read rules (features/entities/service.py, #944) with in-memory fakes.

Every identity is public: readable and listed whatever its documents are, with an empty mention
list when none is in a public document. Individual mentions and source documents are shown only
for documents that are public now; a document's mentions are read only after the document is
found public. A store without the collections reads as one without entities.
"""
from uuid import UUID, uuid4

import pytest

from semant_demo.adapters.weaviate.entities import (
    SEARCH_WINDOW, DocumentMentions, EntityFilter, EntityRecord, Groups, MentionRecord, MentionStats)
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.documents.schemas import Document
from semant_demo.features.entities import service

PUBLIC, RESTRICTED, UNMENTIONED = uuid4(), uuid4(), uuid4()
A, B = UUID(int=1), UUID(int=2)


def entity(entity_id: UUID) -> EntityRecord:
    return EntityRecord(id=entity_id, type="person", name="Jan Novák", aliases=(), description=None, birth_year=None,
                        death_year=None, wikidata_id=None, nkcr_id=None, peoplegator_id=None)


def mention(document: UUID, linked: UUID | None = A) -> MentionRecord:
    return MentionRecord(
        id=uuid4(), entity_id=linked, entity_type="person", document_id=document, chunk_id=uuid4(), start=0, end=3,
        document_start_char=0, document_end_char=3, document_start_word=0, document_end_word=1, text="Jan",
        left_context="", right_context="", year_issued=None, confidence=None)


class FakeDocuments:
    async def is_public(self, document_id):
        return document_id == PUBLIC

    async def read_many(self, document_ids):
        return {d: Document(id=d, public=d == PUBLIC) for d in document_ids if d in (PUBLIC, RESTRICTED)}

    async def browse_of_entity(self, entity_id, *, offset, limit):
        return 2, [Document(id=PUBLIC, title="Kronika", public=True), Document(id=UNMENTIONED, public=True)]


class FakeEntities:
    """Records every read. ``flagged``: the entity mentions flagged public, in any document."""

    def __init__(self, *, available=True, records=(), flagged=()):
        self._available = available
        self._records = {r.id: r for r in records}
        self._flagged = list(flagged)
        self.reads: list[str] = []

    async def available(self):
        return self._available

    async def read_entities(self, ids):
        self.reads.append("read_entities")
        return {i: self._records[i] for i in ids if i in self._records}

    async def count_entities(self, selected):
        return len(self._records)

    async def browse(self, selected, *, offset, limit):
        self.reads.append("browse")
        return list(self._records.values())

    async def search(self, selected, *, offset, limit):
        self.reads.append("search")
        return list(self._records.values())

    async def stats(self, entity_id):
        return MentionStats(mentions=5, documents=2, first_year=1850, last_year=1900, complete=True)

    async def name_variants(self, entity_id):
        return Groups([("Jan", 5)], True)

    async def visible_documents(self, entity_id):
        return Groups([(m.document_id, 1) for m in self._flagged], True)

    async def entity_mentions(self, entity_id, *, ascending, offset, limit):
        return len(self._flagged), self._flagged

    async def mentions_in(self, entity_id, document_ids):
        found = {d: [m for m in self._flagged if m.document_id == d] for d in document_ids}
        return {d: DocumentMentions(len(ms), ms[0]) for d, ms in found.items() if ms}

    async def document_mentions(self, document_id, *, offset, limit):
        self.reads.append("document_mentions")
        return len(self._flagged), self._flagged


@pytest.mark.parametrize("document", [RESTRICTED, uuid4(), "not-a-uuid"])
async def test_mentions_of_a_document_that_is_not_public_are_never_read(document):
    entities = FakeEntities()
    with pytest.raises(NotFoundError):
        await service.document_mentions(entities, FakeDocuments(), collections=None, document_id=document,
                                        offset=0, limit=10)
    assert entities.reads == []


async def test_a_public_document_without_the_store_has_no_mentions():
    entities = FakeEntities(available=False)
    page = await service.document_mentions(entities, FakeDocuments(), None, PUBLIC, 0, 10)
    assert (page.total, page.items, entities.reads) == (0, [], [])


async def test_a_mention_whose_identity_does_not_exist_reads_as_unresolved():
    entities = FakeEntities(records=[entity(A)], flagged=[mention(PUBLIC, A), mention(PUBLIC, B), mention(PUBLIC, None)])
    page = await service.document_mentions(entities, FakeDocuments(), None, PUBLIC, 0, 10)
    assert [m.entity.id if m.entity else None for m in page.items] == [A, None, None]


async def test_without_the_store_the_list_is_empty_and_entities_are_not_found():
    entities = FakeEntities(available=False)
    listed = await service.list_entities(entities, EntityFilter(type="person"), 0, 10)
    assert (listed.items, listed.total) == ([], 0)
    with pytest.raises(NotFoundError):
        await service.read_entity(entities, FakeDocuments(), A)
    assert entities.reads == []


async def test_an_identity_without_accessible_mentions_is_public_with_an_empty_mention_list():
    """Its statistics cover all documents; a mention still flagged public (#994) is not shown."""
    entities = FakeEntities(records=[entity(A)], flagged=[mention(RESTRICTED)])
    detail = await service.read_entity(entities, FakeDocuments(), A)
    assert (detail.name, detail.mention_count, detail.first_year) == ("Jan Novák", 5, 1850)
    assert [(v.text, v.count) for v in detail.name_variants] == [("Jan", 5)]
    assert detail.top_sources == []
    assert (await service.entity_mentions(entities, FakeDocuments(), A, "year_asc", 0, 10)).items == []


async def test_only_documents_that_are_public_now_are_shown_as_sources_and_mentions():
    entities = FakeEntities(records=[entity(A)], flagged=[mention(RESTRICTED), mention(PUBLIC)])
    detail = await service.read_entity(entities, FakeDocuments(), A)
    assert [s.document_id for s in detail.top_sources] == [PUBLIC]
    page = await service.entity_mentions(entities, FakeDocuments(), A, "year_asc", 0, 10)
    assert [(m.document_id, m.document.id, m.entity.id) for m in page.items] == [(PUBLIC, PUBLIC, A)]


async def test_listed_documents_carry_their_mentions_and_one_without_any_is_left_out():
    first = mention(PUBLIC)
    entities = FakeEntities(records=[entity(A)], flagged=[first, mention(PUBLIC)])
    page = await service.entity_documents(entities, FakeDocuments(), A, 0, 10)
    assert [(d.document_id, d.title, d.mention_count, d.chunk_id) for d in page.items] == [
        (PUBLIC, "Kronika", 2, first.chunk_id)]
    assert page.total == 2


@pytest.mark.parametrize("beyond, complete", [(0, True), (1, False)])
async def test_sources_that_may_be_missing_are_reported(beyond, complete):
    flagged = [mention(uuid4()) for _ in range(service.SOURCE_CANDIDATES + beyond)]  # none is public any more
    detail = await service.read_entity(FakeEntities(records=[entity(A)], flagged=flagged), FakeDocuments(), A)
    assert (detail.top_sources, detail.complete) == ([], complete)


async def test_an_unknown_identity_is_not_found():
    entities = FakeEntities(records=[entity(A)])
    for unknown in (B, "not-a-uuid"):
        with pytest.raises(NotFoundError):
            await service.read_entity(entities, FakeDocuments(), unknown)
        with pytest.raises(NotFoundError):
            await service.entity_mentions(entities, FakeDocuments(), unknown, "year_asc", 0, 10)


@pytest.mark.parametrize("words, read, window", [((), "browse", MAX_QUERY_RESULTS), (("novak",), "search", SEARCH_WINDOW)])
async def test_the_list_is_browsed_or_searched_within_what_the_store_orders(words, read, window):
    entities = FakeEntities(records=[entity(A)])
    await service.list_entities(entities, EntityFilter(words=words), window - 10, 10)
    assert entities.reads == [read]
    with pytest.raises(InvalidRequestError):
        await service.list_entities(entities, EntityFilter(words=words), window - 9, 10)


async def test_a_year_range_ending_before_it_starts_is_refused():
    for selected in (EntityFilter(birth_year_min=1900, birth_year_max=1800),
                     EntityFilter(death_year_min=1900, death_year_max=1800)):
        with pytest.raises(InvalidRequestError):
            await service.list_entities(FakeEntities(), selected, 0, 10)


def test_search_words_lose_their_diacritics_and_are_split_at_punctuation():
    assert service.search_words("  J. Nova\u0301k-Novák ") == ("J", "Novak")
    assert service.search_words("Marii\u0361a") == ("Mariia",)  # a mark with no composed form
    assert service.search_words(" ") == ()
    for refused in ("...", " ".join(f"w{i}" for i in range(service.MAX_SEARCH_WORDS + 1))):
        with pytest.raises(InvalidRequestError):
            service.search_words(refused)
