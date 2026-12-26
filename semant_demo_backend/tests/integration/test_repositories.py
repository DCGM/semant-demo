"""Weaviate repositories (adapters/weaviate) against the real test store (#202).

Covers missing ids, mapping to application schemas, reads spanning several pages,
cascading deletes over more than a page of matches, and repeated attach/remove.
"""
from uuid import UUID, uuid4

import pytest
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, QueryReference

from semant_demo.adapters.weaviate import documents as document_store, user_collections as collection_store
from semant_demo.adapters.weaviate.document_properties import DOCUMENT_PROPERTIES
from semant_demo.core.errors import NotFoundError
from semant_demo.features.documents import service as document_service
from semant_demo.features.documents.schemas import Document
from semant_demo.features.user_collections.schemas import PatchCollection
from semant_demo.features.annotations.schemas import PatchTag, PostTag, SpanType
from tests.fakes import fake_embedding
from tests.seed import FIXTURE_TIMESTAMP

pytestmark = pytest.mark.integration

UNKNOWN = UUID("5e3a0000-0000-4000-8000-00000000ffff")
BIG_DOCUMENT_CHUNKS = 205  # more than two pages of 100
SMALL_DOCUMENT_PAGE = 100
"""The page of the reads of one document's chunks in these tests, so that they take several
queries, as a document of more than QUERY_MAXIMUM_RESULTS chunks does (#939)."""


def col(corpus, key) -> UUID:
    return UUID(corpus.collections[key]["id"])


def doc(corpus, key) -> UUID:
    return UUID(corpus.documents[key]["id"])


async def insert(client, collection: str, objects: list[DataObject]) -> None:
    result = await client.collections.get(collection).data.insert_many(objects)
    assert not result.has_errors, result.errors


async def ref_list(client, collection: str, uuid, prop: str) -> list[str]:
    """The reference targets of one object, duplicates included."""
    obj = await client.collections.get(collection).query.fetch_object_by_id(
        uuid, return_properties=[], return_references=[QueryReference(link_on=prop)])
    refs = obj.references.get(prop) if obj.references else None
    return [str(r.uuid) for r in (refs.objects if refs else [])]


async def count(client, collection: str) -> int:
    return (await client.collections.get(collection).aggregate.over_all(total_count=True)).total_count


@pytest.fixture
async def big_document(seeded_store, collection_names):
    """A document in no collection with BIG_DOCUMENT_CHUNKS chunks (orders 0..n-1)."""
    names = collection_names
    document_id = uuid4()
    await insert(seeded_store, names.document_collection_name,
                 [DataObject(uuid=document_id, properties={"title": "Velký dokument"})])
    chunk_ids = [uuid4() for _ in range(BIG_DOCUMENT_CHUNKS)]
    await insert(seeded_store, names.chunks_collection_name, [
        DataObject(
            uuid=chunk_id,
            properties={"text": f"Odstavec {i}", "title": "Velký dokument", "order": i, "language": "ces",
                        "start_page_id": str(UUID(int=i + 1)), "from_page": i, "to_page": i,
                        "end_paragraph": True},
            references={"document": str(document_id)},
            vector={"default": fake_embedding(f"Odstavec {i}")},
        )
        for i, chunk_id in enumerate(chunk_ids)
    ])
    return document_id, chunk_ids


#############
# Missing ids #
#############

async def test_reads_of_missing_objects_return_none_or_empty(documents, tags, collections, corpus):
    chronicles = col(corpus, "chronicles")

    assert await documents.read(UNKNOWN) is None
    assert await documents.read_chunks(UNKNOWN, chronicles) is None
    assert await documents.count_chunks(UNKNOWN) == 0
    assert await tags.read(UNKNOWN) is None
    assert await tags.read_collection_ids([UNKNOWN]) == {}
    assert await tags.read_by_collection(UNKNOWN) == []
    assert await collections.read(UNKNOWN) is None
    assert await collections.read_access_record(UNKNOWN) is None
    assert await collections.read_collection_stats(UNKNOWN) is None
    assert await collections.read_all_documents(UNKNOWN) == []
    assert not await collections.document_in_collection(UNKNOWN, chronicles)
    assert await collections.chunk_ids_in_collection([UNKNOWN], chronicles) == set()


OWNER_ID = UUID("5e3a0000-0000-4000-8000-00000000a001")
NEW_TAG = PostTag(name="Nový", shorthand="N", color="red", pictogram="x", definition="d")

MISSING_ID_OPERATIONS = {
    "create tag in unknown collection": lambda t, c, k: t.find_same(UNKNOWN, NEW_TAG),
    "update unknown tag": lambda t, c, k: t.update(UNKNOWN, PatchTag(name="x")),
    "delete unknown tag": lambda t, c, k: t.delete(UNKNOWN, UNKNOWN),
    "update unknown collection": lambda t, c, k: c.update(UNKNOWN, PatchCollection(name="x")),
    "set owner of unknown collection": lambda t, c, k: c.set_owner(UNKNOWN, OWNER_ID, "x"),
    "delete unknown collection": lambda t, c, k: c.delete(UNKNOWN),
    "share unknown collection": lambda t, c, k: c.share(UNKNOWN, OWNER_ID),
    "unshare unknown collection": lambda t, c, k: c.unshare(UNKNOWN, OWNER_ID),
    "members of unknown collection": lambda t, c, k: c.read_shared_user_ids(UNKNOWN),
    "add unknown chunk": lambda t, c, k: c.add_chunk(UNKNOWN, k),
    "remove unknown chunk": lambda t, c, k: c.remove_chunk(UNKNOWN, k),
    "add unknown document": lambda t, c, k: c.add_document(UNKNOWN, k),
    "remove unknown document": lambda t, c, k: c.remove_document(UNKNOWN, k),
}


@pytest.mark.parametrize("operation", MISSING_ID_OPERATIONS.values(), ids=MISSING_ID_OPERATIONS.keys())
async def test_operations_on_missing_objects_raise_not_found_and_write_nothing(
        operation, tags, collections, corpus, seeded_store, collection_names):
    names = collection_names
    before = {n: await count(seeded_store, n) for n in (names.tag_collection_name, names.user_collection_name)}

    with pytest.raises(NotFoundError):
        await operation(tags, collections, col(corpus, "newspapers"))

    assert {n: await count(seeded_store, n) for n in before} == before


###########
# Mapping #
###########

async def test_document_maps_stored_properties(documents, corpus):
    chronicle = corpus.documents["chronicle"]

    document = await documents.read(UUID(chronicle["id"]))

    assert str(document.id) == chronicle["id"]
    assert document.model_dump(exclude_none=True, exclude={"id"}) == chronicle["properties"]


@pytest.mark.parametrize("collection", ["newspapers", "outsider_notes", "chronicles"])
async def test_document_chunks_mark_membership_of_the_requested_collection(documents, corpus, collection):
    detail = await documents.read_chunks(doc(corpus, "gazette"), col(corpus, collection))

    assert detail.document.title == corpus.documents["gazette"]["properties"]["title"]
    assert {str(c.id): c.in_user_collection for c in detail.chunks} == {
        corpus.chunks[key]["id"]: collection in corpus.chunks[key]["collections"]
        for key in ("gazette_1", "gazette_2")
    }


@pytest.mark.parametrize("key", ["gazette", "chronicle", "letters"])  # no, one and two authors
async def test_document_chunks_map_stored_document_metadata(documents, corpus, key):
    # #215: documents with authors (stored as text[]) failed to map.
    stored = corpus.documents[key]

    detail = await documents.read_chunks(doc(corpus, key), col(corpus, "chronicles"))

    assert detail.document.model_dump(exclude_none=True, exclude={"id"}) == stored["properties"]
    assert detail.document.library is None  # never guessed: it would link to a wrong library (#255)
    assert {(str(c.id), c.text) for c in detail.chunks} == {(c["id"], c["text"]) for c in stored["chunks"]}


async def test_tag_maps_stored_properties(tags, corpus):
    person = corpus.tags["person"]

    tag = await tags.read(UUID(person["id"]))

    assert tag.model_dump(mode="json") == {
        "id": person["id"], "name": person["name"], "shorthand": person["shorthand"], "color": person["color"],
        "pictogram": person["pictogram"], "definition": person["definition"], "examples": person["examples"],
    }
    # By name (Místo before Osoba), not in the order Weaviate happens to return them (#348).
    assert [str(t.id) for t in await tags.read_by_collection(col(corpus, "chronicles"))] == [
        corpus.tags["place"]["id"], corpus.tags["person"]["id"]]
    assert await tags.read_collection_ids([UUID(person["id"])]) == {UUID(person["id"]): [col(corpus, "chronicles")]}


async def test_collection_maps_stored_properties(collections, corpus):
    chronicles = corpus.collections["chronicles"]

    collection = await collections.read(UUID(chronicles["id"]))

    assert (collection.name, collection.description, collection.color, collection.owner) == (
        chronicles["name"], chronicles["description"], chronicles["color"], corpus.users["owner"]["name"])
    assert collection.created_at == collection.updated_at == FIXTURE_TIMESTAMP
    assert await collections.read_access_record(UUID(chronicles["id"])) == (
        UUID(corpus.users["owner"]["id"]), {UUID(corpus.users["annotator"]["id"])})
    assert await collections.read_shared_user_ids(UUID(chronicles["id"])) == [UUID(corpus.users["annotator"]["id"])]


async def test_chunk_maps_stored_properties(collections, corpus):
    expected = corpus.chunks["chronicle_1"]

    [first, _] = await collections.read_all_chunks_by_document(doc(corpus, "chronicle"), col(corpus, "chronicles"))

    assert first.model_dump(mode="json", exclude_none=True) == {
        "id": expected["id"], "text": expected["text"], "order": expected["order"], "title": expected["title"],
        "start_page_id": expected["start_page_id"], "from_page": expected["from_page"],
        "to_page": expected["to_page"], "end_paragraph": True, "in_collection": True,
    }


async def test_neighbour_chunks_and_their_membership(collections, corpus):
    chronicle, chronicles = doc(corpus, "chronicle"), col(corpus, "chronicles")

    after_first = await collections.get_neighbour_chunk(chronicle, chronicles, "next", 0)
    before_last = await collections.get_neighbour_chunk(chronicle, chronicles, "prev", 2)
    after_last = await collections.get_neighbour_chunk(chronicle, chronicles, "next", 1)

    assert (after_first.order, after_first.in_collection) == (1, True)
    assert (before_last.order, before_last.in_collection) == (1, True)
    assert (after_last.order, after_last.in_collection) == (2, False)
    assert await collections.get_neighbour_chunk(chronicle, chronicles, "next", 2) is None


async def test_browse_scopes_filters_and_pages(documents, corpus):
    in_newspapers = await documents.browse(collection_id=col(corpus, "newspapers"), limit=1, sort_by="title")
    by_title = await documents.browse(title="Kronika")

    assert in_newspapers.total_count == 2 and in_newspapers.has_more and in_newspapers.next_offset == 1
    assert len(in_newspapers.items) == 1
    assert [str(d.id) for d in by_title.items] == [corpus.documents["chronicle"]["id"]]
    assert not by_title.has_more and by_title.next_offset is None


##############
# Many pages #
##############

@pytest.fixture
def small_document_page(monkeypatch):
    monkeypatch.setattr(document_store, "DOCUMENT_CHUNK_PAGE", SMALL_DOCUMENT_PAGE)
    monkeypatch.setattr(collection_store, "DOCUMENT_CHUNK_PAGE", SMALL_DOCUMENT_PAGE)


async def test_document_reads_span_several_pages(documents, collections, big_document, corpus, small_document_page):
    document_id, chunk_ids = big_document
    chronicles = col(corpus, "chronicles")

    detail = await documents.read_chunks(document_id, chronicles)
    all_chunks = await collections.get_chunks_in_range(document_id, chronicles, None, None)
    middle = await collections.get_chunks_in_range(document_id, chronicles, 99, 201)

    assert await documents.count_chunks(document_id) == BIG_DOCUMENT_CHUNKS
    assert sorted(c.id for c in detail.chunks) == sorted(chunk_ids)
    assert [c.order for c in all_chunks] == list(range(BIG_DOCUMENT_CHUNKS))
    assert [c.order for c in middle] == list(range(100, 201))
    assert all(not c.in_collection for c in all_chunks)


async def test_add_and_remove_a_document_with_several_pages_of_chunks(collections, big_document, corpus,
                                                                      seeded_store, collection_names,
                                                                      small_document_page):
    document_id, chunk_ids = big_document
    newspapers = col(corpus, "newspapers")

    added = await collections.add_document(document_id, newspapers)

    assert added.outcome == "complete" and len(added.succeeded) == BIG_DOCUMENT_CHUNKS + 1
    members = await collections.read_all_chunks_by_document(document_id, newspapers)
    assert [c.order for c in members] == list(range(BIG_DOCUMENT_CHUNKS))
    texts = await collections.read_chunk_texts_in_collection(document_id, newspapers)
    assert sorted(c.id for c in texts) == sorted(chunk_ids)
    in_range = await collections.get_chunks_in_range(document_id, newspapers, None, None)
    assert [c.order for c in in_range] == list(range(BIG_DOCUMENT_CHUNKS)) and all(c.in_collection for c in in_range)
    stats = await collections.read_document_stats(newspapers, document_id)
    assert (stats.chunks_in_collection, stats.total_chunks) == (BIG_DOCUMENT_CHUNKS, BIG_DOCUMENT_CHUNKS)

    # Unlinking removes chunks from the listing filter while the operation runs.
    removed = await collections.remove_document(document_id, newspapers)

    assert removed.outcome == "complete" and len(removed.succeeded) == BIG_DOCUMENT_CHUNKS + 1
    assert await collections.read_all_chunks_by_document(document_id, newspapers) == []
    assert not await collections.document_in_collection(document_id, newspapers)
    assert await ref_list(seeded_store, collection_names.chunks_collection_name, chunk_ids[-1],
                          collection_names.user_collection_link_name) == []


async def test_collection_documents_beyond_the_default_query_limit(collections, corpus, seeded_store,
                                                                   collection_names):
    chronicles = col(corpus, "chronicles")
    extra = [uuid4() for _ in range(30)]
    await insert(seeded_store, collection_names.document_collection_name, [
        DataObject(uuid=d, properties={"title": f"Dopis {i}"}, references={"collection": str(chronicles)})
        for i, d in enumerate(extra)
    ])

    listed = {d.id for d in await collections.read_all_documents(chronicles)}

    assert listed == set(extra) | {doc(corpus, "chronicle"), doc(corpus, "letters")}


async def test_collection_tags_beyond_one_page(tags, corpus, seeded_store, collection_names):
    chronicles = col(corpus, "chronicles")
    extra = [uuid4() for _ in range(105)]
    await insert(seeded_store, collection_names.tag_collection_name, [
        DataObject(uuid=t, properties={"tag_name": f"Štítek {i}", "tag_shorthand": "Š", "tag_color": "red",
                                       "tag_pictogram": "x", "tag_definition": "d", "tag_examples": []},
                   references={"userCollection": str(chronicles)})
        for i, t in enumerate(extra)
    ])

    listed = {t.id for t in await tags.read_by_collection(chronicles)}

    assert listed == set(extra) | {UUID(corpus.tags["person"]["id"]), UUID(corpus.tags["place"]["id"])}


async def test_collection_listing_beyond_one_page(collections, corpus, seeded_store, collection_names):
    # read_all pages by 1000: one user with more than a page of own and shared collections.
    owner, annotator = (UUID(corpus.users[u]["id"]) for u in ("owner", "annotator"))
    before = {c.id for c in await collections.read_all(owner)}
    owned = [uuid4() for _ in range(1001)]
    shared = [uuid4() for _ in range(5)]
    await insert(seeded_store, collection_names.user_collection_name, [
        DataObject(uuid=c, properties={"name": f"Sbírka {i}", "owner": "Owner", "color": "red", "description": "",
                                       "user_id": str(owner), "shared_with": [],
                                       "created_at": FIXTURE_TIMESTAMP, "updated_at": FIXTURE_TIMESTAMP})
        for i, c in enumerate(owned)
    ] + [
        DataObject(uuid=c, properties={"name": f"Sdílená {i}", "owner": "Annotator", "color": "red",
                                       "description": "", "user_id": str(annotator),
                                       "shared_with": [str(owner)],
                                       "created_at": FIXTURE_TIMESTAMP, "updated_at": FIXTURE_TIMESTAMP})
        for i, c in enumerate(shared)
    ])

    listed = await collections.read_all(owner)

    assert len(listed) == len({c.id for c in listed}) == len(before) + 1006
    assert {c.id for c in listed} == before | set(owned) | set(shared)
    assert {c.id for c in listed if c.is_shared_with_me} >= set(shared)
    assert not any(c.is_shared_with_me for c in listed if c.id in set(owned))


async def test_tag_delete_removes_more_than_a_page_of_spans(
        tags, big_document, corpus, seeded_store, collection_names):
    names = collection_names
    _, chunk_ids = big_document
    place = UUID(corpus.tags["place"]["id"])
    tagged = chunk_ids[:150]
    chronicles = UUID(corpus.collections["chronicles"]["id"])
    tenant = seeded_store.collections.get(names.annotation_collection_name).with_tenant(str(chronicles))
    result = await tenant.data.insert_many([
        DataObject(properties={"start": 0, "end": 8, "type": SpanType.pos, "tagId": place, "chunkId": chunk_id},
                   references={"text_chunk": str(chunk_id)})
        for chunk_id in tagged
    ])
    assert not result.has_errors

    async def tenant_count():
        return (await tenant.aggregate.over_all(total_count=True)).total_count
    spans_before = await tenant_count()

    await tags.delete(place, chronicles)

    assert await tags.read(place) is None
    place_corpus_spans = sum(1 for s in corpus.spans.values() if s["tag"] == "place")
    assert await tenant_count() == spans_before - 150 - place_corpus_spans
    # Other tags keep their spans.
    person = sum(1 for s in corpus.spans.values() if s["tag"] == "person")
    remaining = await tenant.query.fetch_objects(
        filters=Filter.by_property("tagId").equal(UUID(corpus.tags["person"]["id"])))
    assert len(remaining.objects) == person


async def test_collection_delete_unlinks_more_than_a_page_of_chunks(
        collections, tags, big_document, corpus, seeded_store, collection_names):
    names = collection_names
    document_id, chunk_ids = big_document
    newspapers = col(corpus, "newspapers")
    await collections.add_document(document_id, newspapers)

    await collections.delete(newspapers)

    assert await collections.read(newspapers) is None
    assert await tags.read(UUID(corpus.tags["event"]["id"])) is None
    for chunk_id in (chunk_ids[0], chunk_ids[150], chunk_ids[-1]):
        assert await ref_list(seeded_store, names.chunks_collection_name, chunk_id, names.user_collection_link_name) == []
    assert str(newspapers) not in await ref_list(seeded_store, names.document_collection_name,
                                                 doc(corpus, "chronicle"), "collection")
    # Other collections keep their members.
    assert await collections.document_in_collection(doc(corpus, "chronicle"), col(corpus, "chronicles"))
    assert await collections.document_in_collection(doc(corpus, "gazette"), col(corpus, "outsider_notes"))


async def test_tag_deduplication_finds_a_match_beyond_2000_limit(
        tags, corpus, seeded_store, collection_names):
    chronicles = col(corpus, "chronicles")
    paged_name = "Paged dedup tag"

    extra = [
        (
            uuid4(),
            PostTag(
                name=paged_name if i < 110 else f"Dedup tag {i}",
                shorthand=f"D{i}",
                color="red",
                pictogram="label",
                definition=f"Definition {i}",
                examples=[f"Example {i}"],
            ),
        )
        for i in range(2001)
    ]

    await insert(seeded_store, collection_names.tag_collection_name, [
        DataObject(
            uuid=tag_id,
            properties={
                "tag_name": tag.name,
                "tag_shorthand": tag.shorthand,
                "tag_color": tag.color,
                "tag_pictogram": tag.pictogram,
                "tag_definition": tag.definition,
                "tag_examples": tag.examples,
            },
            references={"userCollection": str(chronicles)},
        )
        for tag_id, tag in extra
    ])

    tag_collection = seeded_store.collections.get(collection_names.tag_collection_name)

    # The exact tag is outside the first 2000 tags of the collection.
    first_2000 = await tag_collection.query.fetch_objects(
        filters=Filter.by_ref("userCollection").by_id().equal(chronicles),
        limit=2000,
        return_properties=[],
    )
    first_2000_ids = {obj.uuid for obj in first_2000.objects}

    target_id, target = next(
        (tag_id, tag)
        for tag_id, tag in extra
        if tag_id not in first_2000_ids
    )

    found = await tags.find_same(chronicles, target)

    assert found is not None
    assert found.id == target_id

    # Exercise fetch_all() pagination: 110 candidates have the same name,
    # while its page size is 100. Pick the exact match outside page one.
    same_name_filter = (
        Filter.by_ref("userCollection").by_id().equal(chronicles)
        & Filter.by_property("tag_name").equal(paged_name)
    )
    first_page = await tag_collection.query.fetch_objects(
        filters=same_name_filter,
        limit=100,
        return_properties=[],
    )
    assert len(first_page.objects) == 100
    first_page_ids = {obj.uuid for obj in first_page.objects}

    paged_target_id, paged_target = next(
        (tag_id, tag)
        for tag_id, tag in extra
        if tag.name == paged_name and tag_id not in first_page_ids
    )

    paged_found = await tags.find_same(chronicles, paged_target)

    assert paged_found is not None
    assert paged_found.id == paged_target_id

    assert await tags.find_same(
        chronicles,
        paged_target.model_copy(update={"color": "blue"}),
    ) is None


async def test_tag_deduplication_finds_punctuation_only_name(
        tags, corpus, seeded_store, collection_names):
    chronicles = col(corpus, "chronicles")
    tag_id = uuid4()

    tag = PostTag(
        name="§",
        shorthand="P",
        color="red",
        pictogram="label",
        definition="Section",
        examples=["§ 5"],
    )

    await insert(
        seeded_store,
        collection_names.tag_collection_name,
        [
            DataObject(
                uuid=tag_id,
                properties={
                    "tag_name": tag.name,
                    "tag_shorthand": tag.shorthand,
                    "tag_color": tag.color,
                    "tag_pictogram": tag.pictogram,
                    "tag_definition": tag.definition,
                    "tag_examples": tag.examples,
                },
                references={"userCollection": str(chronicles)},
            )
        ],
    )

    found = await tags.find_same(chronicles, tag)

    assert found is not None
    assert found.id == tag_id

    
#########################
# Repeated attach/remove #
#########################

async def test_adding_a_chunk_twice_links_it_once(collections, corpus, seeded_store, collection_names):
    names = collection_names
    chunk = UUID(corpus.chunks["letters_1"]["id"])
    newspapers = col(corpus, "newspapers")

    first = await collections.add_chunk(chunk, newspapers)
    second = await collections.add_chunk(chunk, newspapers)

    assert first.outcome == second.outcome == "complete"
    assert first.succeeded == second.succeeded == [str(chunk), str(doc(corpus, "letters"))]
    assert (await ref_list(seeded_store, names.chunks_collection_name, chunk, names.user_collection_link_name)
            ).count(str(newspapers)) == 1
    assert (await ref_list(seeded_store, names.document_collection_name, doc(corpus, "letters"), "collection")
            ).count(str(newspapers)) == 1


async def test_removing_a_chunk_twice_is_a_no_op_the_second_time(collections, corpus):
    chunk = UUID(corpus.chunks["chronicle_1"]["id"])
    chronicles = col(corpus, "chronicles")

    await collections.remove_chunk(chunk, chronicles)
    await collections.remove_chunk(chunk, chronicles)

    assert await collections.chunk_ids_in_collection([chunk], chronicles) == set()
    # Removing a chunk does not unlink its document.
    assert await collections.document_in_collection(doc(corpus, "chronicle"), chronicles)


async def test_adding_and_removing_a_document_twice(collections, corpus, seeded_store, collection_names):
    names = collection_names
    gazette, chronicles = doc(corpus, "gazette"), col(corpus, "chronicles")
    gazette_chunks = [corpus.chunks["gazette_1"]["id"], corpus.chunks["gazette_2"]["id"]]

    added = [await collections.add_document(gazette, chronicles) for _ in range(2)]

    assert [r.outcome for r in added] == ["complete", "complete"]
    assert (await ref_list(seeded_store, names.document_collection_name, gazette, "collection")
            ).count(str(chronicles)) == 1
    for chunk in gazette_chunks:
        assert (await ref_list(seeded_store, names.chunks_collection_name, chunk, names.user_collection_link_name)
                ).count(str(chronicles)) == 1

    removed = [await collections.remove_document(gazette, chronicles) for _ in range(2)]

    assert [r.outcome for r in removed] == ["complete", "complete"]
    assert set(removed[0].succeeded) == set(gazette_chunks) | {str(gazette)}
    assert removed[1].succeeded == [str(gazette)] and removed[1].failed == []
    assert not await collections.document_in_collection(gazette, chronicles)
    # Its other collections are untouched.
    assert await collections.document_in_collection(gazette, col(corpus, "outsider_notes"))


async def test_sharing_and_unsharing_twice(collections, corpus):
    newspapers, annotator = col(corpus, "newspapers"), UUID(corpus.users["annotator"]["id"])

    for _ in range(2):
        await collections.share(newspapers, annotator)
    assert await collections.read_shared_user_ids(newspapers) == [annotator]

    for _ in range(2):
        await collections.unshare(newspapers, annotator)
    assert await collections.read_shared_user_ids(newspapers) == []


async def test_chunk_and_adjacent_chunks_in_document_order(documents, big_document):
    # #244: the passage around a search hit.
    document_id, chunk_ids = big_document

    anchor = await documents.read_chunk(chunk_ids[150])
    before = await documents.read_adjacent_chunks(document_id, 150, "before", 3)
    after = await documents.read_adjacent_chunks(document_id, 150, "after", 2)
    at_end = await documents.read_adjacent_chunks(document_id, BIG_DOCUMENT_CHUNKS - 1, "after", 5)

    assert (anchor.document, anchor.order, anchor.text) == (document_id, 150, "Odstavec 150")
    assert [c.id for c in before] == chunk_ids[147:150]
    assert [c.id for c in after] == chunk_ids[151:153]
    assert {c.document for c in before + after} == {document_id}
    assert at_end == []
    assert await documents.read_chunk(UNKNOWN) is None


async def insert_document(client, names, orders: list[int]) -> tuple[UUID, list[UUID]]:
    """A document in no collection with one chunk per entry of ``orders`` (text "Část <order>")."""
    document_id = uuid4()
    await insert(client, names.document_collection_name,
                 [DataObject(uuid=document_id, properties={"title": "Části", "public": True})])
    chunk_ids = [uuid4() for _ in orders]
    await insert(client, names.chunks_collection_name, [
        DataObject(uuid=chunk_id, properties={"text": f"Část {order}", "order": order, "start_page_id": str(UUID(int=1)),
                                              "from_page": 0, "to_page": 0, "end_paragraph": True},
                   references={"document": str(document_id)}, vector={"default": fake_embedding(f"Část {order}")})
        for order, chunk_id in zip(orders, chunk_ids)
    ])
    return document_id, chunk_ids


async def test_adjacent_chunks_stop_at_both_ends_of_the_document(documents, big_document):
    # #376: the orders next to the anchor are read without a sort; a short read is the edge.
    document_id, chunk_ids = big_document
    last = BIG_DOCUMENT_CHUNKS - 1

    assert await documents.read_adjacent_chunks(document_id, 0, "before", 5) == []
    assert [c.id for c in await documents.read_adjacent_chunks(document_id, 2, "before", 5)] == chunk_ids[:2]
    assert [c.id for c in await documents.read_adjacent_chunks(document_id, last - 2, "after", 5)] == chunk_ids[-2:]
    assert [c.id for c in await documents.read_adjacent_chunks(document_id, 100, "after", 51)] == chunk_ids[101:152]
    assert await documents.read_adjacent_chunks(document_id, 100, "after", 0) == []


async def test_chunk_window_flags_the_ends_of_a_document_not_starting_at_order_zero(
        documents, collections, seeded_store, collection_names):
    # #376: orders 7..16 (the first order may be any integer, ADR 0009).
    document_id, chunk_ids = await insert_document(seeded_store, collection_names, list(range(7, 17)))

    async def window(chunk, before, after):
        return await document_service.read_chunk_window(documents, collections, None, document_id, chunk, before, after)

    async def adjacent(chunk, limit):
        return await document_service.read_adjacent_chunks(documents, collections, None, document_id, chunk, "before", limit)

    middle = await window(chunk_ids[5], 2, 2)
    start = await window(chunk_ids[1], 3, 1)
    end = await window(chunk_ids[8], 1, 1)
    more = await adjacent(chunk_ids[9], 8)
    all_before = await adjacent(chunk_ids[9], 10)

    assert ([c.id for c in middle.chunks], middle.has_before, middle.has_after) == (chunk_ids[3:8], True, True)
    assert ([c.id for c in start.chunks], start.has_before, start.has_after) == (chunk_ids[:3], False, True)
    assert ([c.id for c in end.chunks], end.has_before, end.has_after) == (chunk_ids[7:10], True, False)
    assert ([c.id for c in more.chunks], more.has_more) == (chunk_ids[1:9], True)
    assert ([c.id for c in all_before.chunks], all_before.has_more) == (chunk_ids[:9], False)
    assert middle.total_chunks == 10


async def test_adjacent_chunks_of_documents_violating_consecutive_orders(documents, seeded_store, collection_names):
    # ADR 0009: a gap or duplicate order violates the model and is reported by maintenance.
    # No gap-repair logic is required; reads remain document-scoped even on invalid data.
    gap, gap_ids = await insert_document(seeded_store, collection_names, [0, 1, 2, 5, 6])
    duplicate, duplicate_ids = await insert_document(seeded_store, collection_names, [0, 1, 1, 2, 3])

    assert [c.id for c in await documents.read_adjacent_chunks(gap, 1, "after", 3)] == gap_ids[2:3]
    assert [c.id for c in await documents.read_adjacent_chunks(gap, 5, "before", 2)] == []
    after = await documents.read_adjacent_chunks(duplicate, 0, "after", 3)
    before = await documents.read_adjacent_chunks(duplicate, 3, "before", 2)

    assert [c.order for c in after] == [1, 1, 2] and set(duplicate_ids[1:3]) <= {c.id for c in after}
    assert [c.order for c in before] == [1, 2]
    assert {c.document for c in after + before} == {duplicate}


##########################
# Document properties #
##########################

async def test_document_reads_return_the_model_properties_but_not_the_identity_lists(
        seeded_store, monkeypatch, collection_names, corpus):
    """Every read that builds a ``Document`` requests only the model's properties the store
    declares (#1043): never ``entityIds``, which a volume holds hundreds of."""
    await check_document_reads(seeded_store, monkeypatch, collection_names, corpus, legacy=False)


async def test_document_reads_skip_the_properties_a_legacy_store_lacks(
        legacy_documents, monkeypatch, collection_names, corpus):
    await check_document_reads(legacy_documents, monkeypatch, collection_names, corpus, legacy=True)


async def check_document_reads(client, monkeypatch, names, corpus, legacy: bool) -> None:
    """The eight document reads return the documents built from every stored property, requesting
    only declared properties of the model (no ``library`` in a legacy store)."""
    stored_documents = client.collections.get(names.document_collection_name)
    every = (await stored_documents.query.fetch_objects(limit=100)).objects
    if not legacy:
        for obj in every:
            await stored_documents.data.update(uuid=obj.uuid, properties={"entityIds": [str(UUID(int=7))]})
    expected = {o.uuid: Document(id=o.uuid, **o.properties) for o in every}

    transferred: list[set[str]] = []

    def recording(**properties):
        transferred.append(set(properties) - {"id"})
        return Document(**properties)
    monkeypatch.setattr(document_store, "Document", recording)
    monkeypatch.setattr(collection_store, "Document", recording)
    documents = document_store.DocumentRepository(client, names)
    collections = collection_store.UserCollectionRepository(client, names, spans=None)
    chronicle, chronicles = doc(corpus, "chronicle"), col(corpus, "chronicles")

    read = [await documents.read(chronicle), (await documents.read_chunks(chronicle, chronicles)).document,
            *(await documents.read_many(list(expected))).values(), *(await documents.browse(limit=100)).items,
            *(await documents.browse_by_year(limit=100)).items,
            *(await documents.read_eligible(list(expected), include_restricted=True)).values(),
            *await collections.read_all_documents(chronicles)]
    in_chronicles = [d for d in corpus.documents.values() if "chronicles" in d.get("collections", ())]
    assert len(read) == 2 + 4 * len(expected) + len(in_chronicles)
    assert all(document == expected[document.id] for document in read)
    declared = {p.name for p in (await stored_documents.config.get()).properties}
    assert transferred and all(names_read <= set(DOCUMENT_PROPERTIES) & declared for names_read in transferred)
    assert ("entityIds" in declared, "library" in declared) == (not legacy, not legacy)

    chunk = UUID(corpus.chunks["chronicle_1"]["id"])
    assert await collections.read_chunk_document(chunk) == (True, chronicle)
