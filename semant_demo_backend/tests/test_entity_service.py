"""The entity read rules (features/entities/service.py, #944) with in-memory fakes.

A document's mentions are read only after the document is found public: for a restricted or
unknown document nothing is read from the entity store. An entity without a mention in a public
document is "not found". A store without the collections reads as one without entities. Merge
chains resolve while their targets exist; a loop or a cut chain counts as not merged.
"""
from uuid import UUID, uuid4

import pytest

from semant_demo.adapters.weaviate.entities import EntityRecord, Groups, MentionStats
from semant_demo.core.errors import NotFoundError
from semant_demo.features.documents.schemas import Document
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
        return {d: Document(id=d, public=True) for d in document_ids if d == PUBLIC}


class FakeEntities:
    """Records every read; ``mentions`` = visible mentions per entity id."""

    def __init__(self, *, available=True, mentions=None, records=()):
        self._available = available
        self._mentions = dict(mentions or {})
        self._records = {r.id: r for r in records}
        self.reads: list[str] = []

    async def available(self):
        return self._available

    async def merged_into_any(self, ids):
        return [r for r in self._records.values() if r.merged_into in ids]

    async def read_entities(self, ids, entity_type=None):
        self.reads.append("read_entities")
        return {i: self._records[i] for i in ids if i in self._records
                and (entity_type is None or self._records[i].type == entity_type)}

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

    async def entity_mentions(self, ids, *, ascending, offset, limit):
        return []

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
    listed = await service.list_entities(entities, FakeDocuments(), "person", "mentions", 0, 10)
    assert (listed.items, listed.total, listed.complete) == ([], 0, True)
    with pytest.raises(NotFoundError):
        await service.read_entity(entities, FakeDocuments(), A)
    assert entities.reads == []


async def test_an_entity_without_public_mentions_is_hidden_from_list_and_reads():
    entities = FakeEntities(mentions={A: 2}, records=[entity(A), entity(B)])
    listed = await service.list_entities(entities, FakeDocuments(), "person", "mentions", 0, 10)
    assert [item.id for item in listed.items] == [A]
    for read in (service.read_entity(entities, FakeDocuments(), B),
                 service.entity_mentions(entities, FakeDocuments(), B, "year_asc", 0, 10)):
        with pytest.raises(NotFoundError):
            await read


async def test_a_merged_entity_counts_for_its_target_and_answers_with_it():
    entities = FakeEntities(mentions={A: 2, B: 1}, records=[entity(A), entity(B, merged_into=A)])
    listed = await service.list_entities(entities, FakeDocuments(), None, "mentions", 0, 10)
    assert [(item.id, item.mention_count) for item in listed.items] == [(A, 3)]
    detail = await service.read_entity(entities, FakeDocuments(), B)
    assert (detail.id, detail.merged_ids, detail.mention_count) == (A, [B], 3)


async def resolved(records, ids):
    return {k: v.id for k, v in (await service.resolve_entities(FakeEntities(records=records), ids)).items()}


async def test_merge_chains_resolve_while_their_targets_exist():
    assert await resolved([entity(A, B), entity(B, C), entity(C)], [A, B, C]) == {A: C, B: C, C: C}
    assert await resolved([entity(A, B)], [A]) == {A: A}  # missing target: the last existing entity
    assert await resolved([entity(A, B), entity(B, A)], [A, B]) == {A: A, B: B}  # a loop: not merged
    assert await resolved([], [A]) == {}


async def test_a_chain_longer_than_the_limit_counts_as_not_merged():
    chain = [UUID(int=100 + i) for i in range(service.MAX_MERGE_CHAIN + 2)]
    records = [entity(e, nxt) for e, nxt in zip(chain, chain[1:])] + [entity(chain[-1])]
    assert (await resolved(records, [chain[0]]))[chain[0]] == chain[0]  # MAX_MERGE_CHAIN + 1 hops
    assert (await resolved(records, [chain[1]]))[chain[1]] == chain[-1]  # exactly MAX_MERGE_CHAIN hops


async def test_an_entity_merged_into_a_missing_one_keeps_its_mentions():
    entities = FakeEntities(mentions={B: 2}, records=[entity(B, merged_into=A)])
    listed = await service.list_entities(entities, FakeDocuments(), None, "mentions", 0, 10)
    assert [(item.id, item.mention_count) for item in listed.items] == [(B, 2)]
    assert (await service.read_entity(entities, FakeDocuments(), B)).id == B


async def test_a_visibility_check_reads_a_bounded_number_of_documents():
    reads = []

    class CountingDocuments(FakeDocuments):
        async def read_many(self, document_ids):
            reads.append(len(document_ids))
            return {}

    many = Groups([(uuid4(), 1) for _ in range(service.VISIBILITY_SCAN_BATCHES * service.DOCUMENT_READ_BATCH + 1)],
                  True)
    assert await service.any_public(CountingDocuments(), many) is True  # beyond the scan the flag is trusted
    assert len(reads) == service.VISIBILITY_SCAN_BATCHES
    few = Groups(many.counts[:3], True)
    assert await service.any_public(CountingDocuments(), few) is False
