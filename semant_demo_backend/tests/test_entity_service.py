"""The entity read rules (features/entities/service.py, #944) with in-memory fakes.

A document's mentions are read only after the document is found public: for a restricted or
unknown document nothing is read from the entity store. An entity without a mention in a public
document is "not found". A store without the collections reads as one without entities. Merge
chains resolve to their end, also when they loop.
"""
from uuid import UUID, uuid4

import pytest

from semant_demo.adapters.weaviate.entities import EntityRecord, Groups, MentionStats
from semant_demo.core.errors import NotFoundError
from semant_demo.features.entities import service

PUBLIC, RESTRICTED = uuid4(), uuid4()
A, B, C = (UUID(int=i) for i in (1, 2, 3))


def entity(entity_id: UUID, merged_into: UUID | None = None) -> EntityRecord:
    return EntityRecord(id=entity_id, type="person", name=str(entity_id), aliases=(), wikidata_id=None,
                        nkcr_id=None, peoplegator_id=None, attributes={}, status=None, merged_into=merged_into)


class FakeDocuments:
    async def is_public(self, document_id):
        return document_id == PUBLIC

    async def read_many(self, document_ids):
        return {}


class FakeEntities:
    """Records every read; ``mentions`` = visible mentions per entity id."""

    def __init__(self, *, available=True, mentions=None, merges=None, records=()):
        self._available = available
        self._mentions = dict(mentions or {})
        self._merges = dict(merges or {})
        self._records = {r.id: r for r in records}
        self.reads: list[str] = []

    async def available(self):
        return self._available

    async def merges(self):
        self.reads.append("merges")
        return self._merges

    async def read_entities(self, ids, entity_type=None):
        self.reads.append("read_entities")
        return {i: self._records[i] for i in ids if i in self._records}

    async def mentions_per_entity(self):
        self.reads.append("mentions_per_entity")
        return Groups(list(self._mentions.items()), True)

    async def mentions_per_document(self, ids):
        return Groups([(PUBLIC, n) for n in [sum(self._mentions.get(i, 0) for i in ids)] if n], True)

    async def name_variants(self, ids):
        return Groups([], True)

    async def stats(self, ids):
        n = sum(self._mentions.get(i, 0) for i in ids)
        return MentionStats(mentions=n, documents=1 if n else 0, first_year=None, last_year=None,
                            per_document=Groups([(PUBLIC, n)] if n else [], True))

    async def count(self, ids):
        return sum(self._mentions.get(i, 0) for i in ids)

    async def document_mentions(self, document_id, *, offset, limit):
        self.reads.append("document_mentions")
        return 0, []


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


async def test_without_the_store_the_list_is_empty_and_entities_are_not_found():
    entities = FakeEntities(available=False)
    listed = await service.list_entities(entities, "person", "mentions", 0, 10)
    assert (listed.items, listed.total, listed.complete) == ([], 0, True)
    with pytest.raises(NotFoundError):
        await service.read_entity(entities, FakeDocuments(), A)
    assert entities.reads == []


async def test_an_entity_without_public_mentions_is_hidden_from_list_and_reads():
    entities = FakeEntities(mentions={A: 2}, records=[entity(A), entity(B)])
    listed = await service.list_entities(entities, "person", "mentions", 0, 10)
    assert [item.id for item in listed.items] == [A]
    for read in (service.read_entity(entities, FakeDocuments(), B),
                 service.entity_mentions(entities, FakeDocuments(), B, "year_asc", 0, 10)):
        with pytest.raises(NotFoundError):
            await read


async def test_a_merged_entity_counts_for_its_target_and_answers_with_it():
    entities = FakeEntities(mentions={A: 2, B: 1}, merges={B: A}, records=[entity(A), entity(B, merged_into=A)])
    listed = await service.list_entities(entities, None, "mentions", 0, 10)
    assert [(item.id, item.mention_count) for item in listed.items] == [(A, 3)]
    detail = await service.read_entity(entities, FakeDocuments(), B)
    assert (detail.id, detail.merged_ids, detail.mention_count) == (A, [B], 3)


def test_merge_chains_resolve_to_their_end_and_loops_terminate():
    assert service.resolve({A: B, B: C}, A) == C
    assert service.merged_into({A: B, B: C}, C) == [C, A, B]
    assert service.resolve({A: B, B: A}, A) in {A, B}
    assert service.resolve({}, A) == A


async def test_entities_in_a_merge_cycle_stay_listed_and_readable():
    entities = FakeEntities(mentions={A: 2, B: 1}, merges={A: B, B: A},
                            records=[entity(A, merged_into=B), entity(B, merged_into=A)])
    listed = await service.list_entities(entities, None, "mentions", 0, 10)
    assert {(item.id, item.mention_count) for item in listed.items} == {(A, 2), (B, 1)}
    assert (await service.read_entity(entities, FakeDocuments(), A)).id == A
