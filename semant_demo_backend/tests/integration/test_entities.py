"""The entity store and its read API (#944) against the real test store.

The fixture corpus is extended with a public document ``ledger`` (1870; a non-BMP character and
a mention crossing its two chunks) and a restricted one ``secret``. Entities: Jan Novák (external
ids, attributes) with a duplicate merged into him, Karel Havlíček (only the cross-chunk mention),
Zdeňka (no external ids), Petr Skrytý (only in ``secret``: hidden) and the place Praha. Mentions
that must never count: one in ``secret``, one without ``documentPublic``, one with a rejected link.
"""
from uuid import UUID, uuid4

import pytest
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from semant_demo.adapters.weaviate.entities import ENTITY_PROPERTIES, create_entity_collections
from semant_demo.features.annotations.offsets import utf16_offset
from semant_demo.maintenance import entity_schema

pytestmark = pytest.mark.integration

LEDGER, SECRET = UUID("5e3a0000-0000-4000-8000-0000000e0001"), UUID("5e3a0000-0000-4000-8000-0000000e0002")
LEDGER_CHUNKS = (UUID("5e3a0000-0000-4000-8000-0000000e1c01"), UUID("5e3a0000-0000-4000-8000-0000000e1c02"))
SECRET_CHUNK = UUID("5e3a0000-0000-4000-8000-0000000e2c01")
LEDGER_TEXTS = ("Účet 😀 vyrovnal J. Novák. Svědek Karel Hav", "líček z Prahy.")
SECRET_TEXT = "Tajný zápis: Jan Novák a Petr Skrytý."

NOVAK, NOVAK_DUP, KAREL, ZDENKA, SKRYTY, PRAHA = (UUID(int=0xE0 + i) for i in range(6))


def _span(texts: tuple[str, ...], needle: str, occurrence: int = 0) -> tuple[int, int]:
    """Half-open UTF-16 offsets of ``needle`` in the anchor chunk ``texts[0]``, continuing into
    the following chunks (the document text joins chunks without separators)."""
    joined = "".join(texts)
    index = -1
    for _ in range(occurrence + 1):
        index = joined.index(needle, index + 1)
    assert index < len(texts[0]), "a mention starts in its anchor chunk"
    return utf16_offset(joined, index), utf16_offset(joined, index + len(needle))


def _mention(texts: tuple[str, ...], needle: str, *, document: UUID, chunk: UUID, entity: UUID | None,
             year: int | None, public: bool | None = True, link_state: str = "automatic",
             entity_type: str = "person", occurrence: int = 0, doc_base: int | None = None, **extra) -> DataObject:
    start, end = _span(texts, needle, occurrence)
    if doc_base is not None:  # the anchor chunk's startChar (#463)
        extra.update(docStart=doc_base + start, docEnd=doc_base + end)
    return DataObject(uuid=uuid4(), properties={
        **({"entityId": entity} if entity else {}), "entityType": entity_type,
        "documentId": document, "chunkId": chunk, "start": start, "end": end, "text": needle,
        "leftContext": "", "rightContext": "",
        **({"documentPublic": public} if public is not None else {}),
        **({"yearIssued": year} if year is not None else {}),
        "linkState": link_state, "origin": "model", "runId": "test-run", **extra})


@pytest.fixture
async def entity_store(seeded_store, collection_names, corpus, ids):
    """The extended corpus with the entities and mentions of the module docstring."""
    client, names = seeded_store, collection_names
    await client.collections.get(names.document_collection_name).data.insert_many([
        DataObject(uuid=LEDGER, properties={"title": "Účetní kniha", "yearIssued": 1870, "library": "mzk",
                                            "public": True}),
        DataObject(uuid=SECRET, properties={"title": "Tajný zápis", "yearIssued": 1860, "public": False}),
    ])
    chunks = [(LEDGER_CHUNKS[i], LEDGER, LEDGER_TEXTS[i], i, True, 1870) for i in range(2)]
    chunks.append((SECRET_CHUNK, SECRET, SECRET_TEXT, 0, False, 1860))
    await client.collections.get(names.chunks_collection_name).data.insert_many([
        DataObject(uuid=chunk, properties={"text": text, "order": order, "documentPublic": public, "yearIssued": year},
                   references={"document": document})
        for chunk, document, text, order, public, year in chunks])
    await client.collections.get(names.entity_collection_name).data.insert_many([
        DataObject(uuid=NOVAK, properties={
            "type": "person", "name": "Jan Novák", "aliases": ["J. Novák"], "wikidataId": "Q1",
            "peoplegatorId": "pg-1", "attributes": {"birthYear": 1800}, "status": "automatic",
            "origin": "peoplegator", "runId": "test-run"}),
        DataObject(uuid=NOVAK_DUP, properties={"type": "person", "name": "J. Novák", "mergedInto": NOVAK,
                                               "status": "automatic"}),
        DataObject(uuid=KAREL, properties={"type": "person", "name": "Karel Havlíček", "nkcrId": "jk1"}),
        DataObject(uuid=ZDENKA, properties={"type": "person", "name": "Zdeňka"}),
        DataObject(uuid=SKRYTY, properties={"type": "person", "name": "Petr Skrytý", "peoplegatorId": "pg-9"}),
        DataObject(uuid=PRAHA, properties={"type": "location", "name": "Praha"}),
    ])
    text = {key: (chunk["text"],) for key, chunk in corpus.chunks.items()}
    chronicle, letters = ids.doc["chronicle"], ids.doc["letters"]
    c1, c2, c3 = (ids.chunk[f"chronicle_{i}"] for i in (1, 2, 3))
    l1, l2 = ids.chunk["letters_1"], ids.chunk["letters_2"]
    zdenku = text["letters_2"][0].split()[1]  # as the fixture spells it (decomposed)
    await client.collections.get(names.mention_collection_name).data.insert_many([
        _mention(text["chronicle_1"], "Jan Novák", document=chronicle, chunk=c1, entity=NOVAK, year=1851,
                 confidence=0.9, doc_base=0),
        _mention(text["chronicle_2"], "Jan Novák", document=chronicle, chunk=c2, entity=NOVAK, year=1851),
        _mention(text["chronicle_2"], "Kronikář", document=chronicle, chunk=c2, entity=NOVAK, year=1851,
                 link_state="rejected"),
        _mention(text["chronicle_3"], "Lhota", document=chronicle, chunk=c3, entity=KAREL, year=1851, public=None),
        _mention(LEDGER_TEXTS, "J. Novák", document=LEDGER, chunk=LEDGER_CHUNKS[0], entity=NOVAK_DUP, year=1870),
        _mention(LEDGER_TEXTS, "Karel Havlíček", document=LEDGER, chunk=LEDGER_CHUNKS[0], entity=KAREL,
                 year=1870),
        _mention(text["letters_1"], "Marie", document=letters, chunk=l1, entity=None, year=1902),
        _mention(text["letters_1"], "Prahy", document=letters, chunk=l1, entity=PRAHA, year=1902,
                 entity_type="location"),
        _mention(text["letters_2"], zdenku, document=letters, chunk=l2, entity=ZDENKA, year=1902),
        _mention((SECRET_TEXT,), "Jan Novák", document=SECRET, chunk=SECRET_CHUNK, entity=NOVAK, year=1860,
                 public=False),
        _mention((SECRET_TEXT,), "Petr Skrytý", document=SECRET, chunk=SECRET_CHUNK, entity=SKRYTY, year=1860,
                 public=False),
    ])
    return client


async def test_the_person_list_counts_public_mentions_only_with_merges_folded(entity_store, api_client):
    response = await api_client.get("/api/entities", params={"type": "person"})
    assert response.status_code == 200
    body = response.json()
    rows = [(r["name"], r["mention_count"], r["document_count"]) for r in body["items"]]
    assert rows == [("Jan Novák", 3, 2), ("Karel Havlíček", 1, 1), ("Zdeňka", 1, 1)]
    assert (body["total"], body["complete"]) == (3, True)
    novak = body["items"][0]
    assert (novak["id"], novak["peoplegator_id"], novak["wikidata_id"]) == (str(NOVAK), "pg-1", "Q1")
    assert body["items"][2]["peoplegator_id"] is None  # an entity without external ids is normal

    by_name = (await api_client.get("/api/entities", params={"type": "person", "sort": "name", "limit": 2,
                                                            "offset": 1})).json()
    assert [r["name"] for r in by_name["items"]] == ["Karel Havlíček", "Zdeňka"]
    assert by_name["total"] == 3
    every_type = (await api_client.get("/api/entities")).json()
    assert {r["name"] for r in every_type["items"]} == {"Jan Novák", "Karel Havlíček", "Zdeňka", "Praha"}


async def test_the_entity_summary_and_a_merged_id_answering_with_its_target(entity_store, api_client):
    response = await api_client.get(f"/api/entities/{NOVAK}")
    assert response.status_code == 200
    detail = response.json()
    assert detail["merged_ids"] == [str(NOVAK_DUP)]
    assert (detail["mention_count"], detail["document_count"]) == (3, 2)
    assert (detail["first_year"], detail["last_year"]) == (1851, 1870)
    assert detail["attributes"] == {"birthYear": 1800}
    assert detail["name_variants"] == [{"text": "Jan Novák", "count": 2}, {"text": "J. Novák", "count": 1}]
    assert [(s["title"], s["mention_count"]) for s in detail["top_sources"]] == [
        ("Kronika obce Lhota", 2), ("Účetní kniha", 1)]
    assert detail["complete"] is True

    merged = await api_client.get(f"/api/entities/{NOVAK_DUP}")
    assert merged.status_code == 200
    assert merged.json() == detail


@pytest.mark.parametrize("entity", [SKRYTY, uuid4(), "not-a-uuid"])
async def test_an_entity_without_public_mentions_is_not_found(entity_store, api_client, entity):
    assert (await api_client.get(f"/api/entities/{entity}")).status_code == 404
    assert (await api_client.get(f"/api/entities/{entity}/mentions")).status_code == 404


async def test_entity_mentions_are_sorted_and_paged_by_year(entity_store, api_client):
    ascending = (await api_client.get(f"/api/entities/{NOVAK}/mentions")).json()
    assert ascending["total"] == 3
    assert [(m["year_issued"], m["text"]) for m in ascending["items"]] == [
        (1851, "Jan Novák"), (1851, "Jan Novák"), (1870, "J. Novák")]
    assert all(m["entity"]["id"] == str(NOVAK) for m in ascending["items"])  # the merged link resolved
    assert ascending["items"][2]["document"] == {"id": str(LEDGER), "title": "Účetní kniha", "library": "mzk",
                                                 "year_issued": 1870}

    page = (await api_client.get(f"/api/entities/{NOVAK}/mentions",
                                 params={"order": "year_desc", "limit": 1, "offset": 0})).json()
    assert [(m["year_issued"], m["text"]) for m in page["items"]] == [(1870, "J. Novák")]
    assert (page["total"], page["limit"]) == (3, 1)


async def test_document_mentions_include_unresolved_and_rejected_ones_of_public_documents(
        entity_store, api_client, ids):
    letters = (await api_client.get(f"/api/documents/{ids.doc['letters']}/mentions")).json()
    assert {(m["entity"]["name"] if m["entity"] else m["text"], m["entity_type"]) for m in letters["items"]} == {
        ("Marie", "person"), ("Praha", "location"), ("Zdeňka", "person")}
    chronicle = (await api_client.get(f"/api/documents/{ids.doc['chronicle']}/mentions")).json()
    assert chronicle["total"] == 3  # the mention without documentPublic is not public
    rejected = next(m for m in chronicle["items"] if m["text"] == "Kronikář")
    assert (rejected["link_state"], rejected["entity"]) == ("rejected", None)


@pytest.mark.parametrize("document", [SECRET, uuid4(), "not-a-uuid"])
async def test_document_mentions_of_a_restricted_or_unknown_document_are_not_found(
        entity_store, api_client, document):
    assert (await api_client.get(f"/api/documents/{document}/mentions")).status_code == 404


async def test_returned_offsets_select_the_mention_text_in_the_stored_chunks(entity_store, api_client,
                                                                             collection_names, ids):
    chunks = entity_store.collections.get(collection_names.chunks_collection_name)
    mentions = []
    for document in (ids.doc["chronicle"], ids.doc["letters"], LEDGER):
        mentions += (await api_client.get(f"/api/documents/{document}/mentions")).json()["items"]
    karel = next(m for m in mentions if m["text"] == "Karel Havlíček")
    assert karel["chunk_id"] == str(LEDGER_CHUNKS[0])
    for mention in mentions:
        anchor = await chunks.query.fetch_object_by_id(mention["chunk_id"])
        text = anchor.properties["text"]
        if mention["chunk_id"] == str(LEDGER_CHUNKS[0]):
            following = await chunks.query.fetch_object_by_id(LEDGER_CHUNKS[1])
            text += following.properties["text"]
        units = text.encode("utf-16-le")
        selected = units[2 * mention["start"]:2 * mention["end"]].decode("utf-16-le")
        assert selected == mention["text"]
    # the non-BMP character before them counts two UTF-16 units; the cross-chunk mention ends past its anchor
    assert karel["end"] > len(LEDGER_TEXTS[0].encode("utf-16-le")) // 2
    assert karel["start"] == LEDGER_TEXTS[0].index("Karel") + 1


async def test_paging_past_the_query_window_is_refused(entity_store, api_client):
    response = await api_client.get(f"/api/entities/{NOVAK}/mentions", params={"offset": 9_950, "limit": 100})
    assert response.status_code == 400


@pytest.fixture
async def without_entity_store(seeded_store, collection_names, store_token):
    """``seeded_store`` without ``Entity`` and ``Mention``, as production after a deploy before the
    schema command; the next ``seeded_store`` recreates them (its schema differs)."""
    for name in (collection_names.mention_collection_name, collection_names.entity_collection_name):
        await seeded_store.collections.delete(name)
    return seeded_store


async def test_without_the_collections_the_app_starts_and_answers_as_without_persons(
        without_entity_store, api_client, collection_names, ids):
    listed = await api_client.get("/api/entities", params={"type": "person"})
    assert (listed.status_code, listed.json()["items"], listed.json()["total"]) == (200, [], 0)
    assert (await api_client.get(f"/api/entities/{NOVAK}")).status_code == 404
    assert (await api_client.get(f"/api/entities/{NOVAK}/mentions")).status_code == 404
    document = await api_client.get(f"/api/documents/{ids.doc['chronicle']}/mentions")
    assert (document.status_code, document.json()["total"]) == (200, 0)
    for name in (collection_names.entity_collection_name, collection_names.mention_collection_name):
        assert not await without_entity_store.collections.exists(name)  # nothing created them


async def test_the_schema_command_adds_the_collections_once_and_touches_nothing_else(
        without_entity_store, collection_names):
    client, names = without_entity_store, collection_names
    others = {name: config for name, config in (await client.collections.list_all(simple=False)).items()}

    checked = await entity_schema.update(client, names, apply=False)
    assert (checked["missing"], checked["created"]) == (["Entity", "Mention"], [])
    assert not await client.collections.exists("Entity")

    applied = await entity_schema.update(client, names, apply=True)
    again = await entity_schema.update(client, names, apply=True)
    assert (applied["missing"], applied["created"]) == ([], ["Entity", "Mention"])
    assert (again["missing"], again["created"]) == ([], [])
    after = await client.collections.list_all(simple=False)
    assert {name: after[name] for name in others} == others
    declared = {p.name for p in (await client.collections.get("Mention").config.get()).properties}
    assert {"entityId", "documentPublic", "yearIssued", "start", "end", "leftContext"} <= declared


async def test_the_schema_command_creates_only_the_missing_collection(without_entity_store, collection_names):
    client, names = without_entity_store, collection_names
    await create_entity_collections(client, names, only=["Entity"])
    await client.collections.get("Entity").data.insert({"type": "person", "name": "Kept"})

    applied = await entity_schema.update(client, names, apply=True)
    assert applied["created"] == ["Mention"]
    kept = await client.collections.get("Entity").query.fetch_objects(
        filters=Filter.by_property("name").equal("Kept"))
    assert len(kept.objects) == 1


async def test_the_schema_command_refuses_a_collection_declared_differently(without_entity_store,
                                                                            collection_names):
    client, names = without_entity_store, collection_names
    await client.collections.create("Mention", properties=[Property(name="entityId", data_type=DataType.TEXT)])

    with pytest.raises(entity_schema.Refused, match="entityId"):
        await entity_schema.update(client, names, apply=True)
    assert not await client.collections.exists("Entity")  # nothing created


async def test_a_document_no_longer_public_is_not_shown_before_its_flags_are_lowered(
        entity_store, api_client, collection_names, ids):
    """``Mention.documentPublic`` is lowered by the import's audit (#945); until then the shown rows
    are checked against ``Documents.public`` too."""
    documents = entity_store.collections.get(collection_names.document_collection_name)
    await documents.data.update(uuid=ids.doc["chronicle"], properties={"public": False})

    mentions = (await api_client.get(f"/api/entities/{NOVAK}/mentions")).json()
    assert [m["document_id"] for m in mentions["items"]] == [str(LEDGER)]
    detail = (await api_client.get(f"/api/entities/{NOVAK}")).json()
    assert [s["document_id"] for s in detail["top_sources"]] == [str(LEDGER)]
    assert (await api_client.get(f"/api/documents/{ids.doc['chronicle']}/mentions")).status_code == 404


async def test_a_mention_lacking_its_location_is_left_out_not_failing_the_page(
        entity_store, api_client, collection_names, ids):
    await entity_store.collections.get(collection_names.mention_collection_name).data.insert({
        "documentId": ids.doc["letters"], "text": "Karel", "documentPublic": True, "linkState": "automatic",
        "entityType": "person"})
    response = await api_client.get(f"/api/documents/{ids.doc['letters']}/mentions")
    assert response.status_code == 200
    assert {m["text"] for m in response.json()["items"]} >= {"Marie", "Prahy"}
    assert "Karel" not in {m["text"] for m in response.json()["items"]}


async def test_an_entity_whose_documents_all_stopped_being_public_is_hidden_before_the_audit(
        entity_store, api_client, collection_names):
    documents = entity_store.collections.get(collection_names.document_collection_name)
    await documents.data.update(uuid=LEDGER, properties={"public": False})

    listed = (await api_client.get("/api/entities", params={"type": "person"})).json()
    assert "Karel Havlíček" not in {r["name"] for r in listed["items"]}
    assert (await api_client.get(f"/api/entities/{KAREL}")).status_code == 404
    assert (await api_client.get(f"/api/entities/{KAREL}/mentions")).status_code == 404


@pytest.mark.parametrize("config", [
    {"multi_tenancy_config": Configure.multi_tenancy(enabled=True)},
], ids=["multi-tenant"])
async def test_the_schema_command_refuses_a_collection_configured_differently(without_entity_store,
                                                                           collection_names, config):
    client, names = without_entity_store, collection_names
    await client.collections.create("Entity", properties=list(ENTITY_PROPERTIES), **config)

    with pytest.raises(entity_schema.Refused, match="multiTenancy"):
        await entity_schema.update(client, names, apply=True)
    assert not await client.collections.exists("Mention")
