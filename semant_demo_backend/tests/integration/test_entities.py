"""The entity store and its read API (#944) against the real test store.

The fixture corpus is extended with a public document ``ledger`` (1870; a non-BMP character and
a mention crossing its two chunks) and a restricted one ``secret`` (1860). Identities: Jan Novák
(external ids, life years), a namesake without any mention or external id, Karel Havlíček (the
cross-chunk mention), Zdeňka, Petr Skrytý (only in ``secret``) and the place Praha. Mentions that
are never shown: those in ``secret`` and one without ``documentPublic``.
"""
from uuid import UUID, uuid4

import pytest
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from semant_demo.adapters.weaviate.entities import ENTITY_PROPERTIES, create_entity_collections
from semant_demo.maintenance import entity_schema
from tests.entity_seed import mention_object

pytestmark = pytest.mark.integration

LEDGER, SECRET = UUID("5e3a0000-0000-4000-8000-0000000e0001"), UUID("5e3a0000-0000-4000-8000-0000000e0002")
LEDGER_CHUNKS = (UUID("5e3a0000-0000-4000-8000-0000000e1c01"), UUID("5e3a0000-0000-4000-8000-0000000e1c02"))
SECRET_CHUNK = UUID("5e3a0000-0000-4000-8000-0000000e2c01")
LEDGER_TEXTS = ("Účet 😀 vyrovnal J. Novák. Svědek Karel Hav", "líček z Prahy.")
SECRET_TEXT = "Tajný zápis: Jan Novák a Petr Skrytý."

NOVAK, NAMESAKE, KAREL, ZDENKA, SKRYTY, PRAHA = (UUID(int=0xE0 + i) for i in range(6))


def _mention(document: UUID, chunks: list[tuple[UUID, str]], anchor: int, needle: str, **fields) -> DataObject:
    return mention_object(uuid4(), document, chunks, anchor, needle, **fields)


@pytest.fixture
def texts(corpus, ids) -> dict[str, list[tuple[UUID, str]]]:
    """The chunks (id, text) of each document in order, by document id."""
    def chunks(document):
        return [(UUID(str(ids.chunk[key])), chunk["text"]) for key, chunk in corpus.chunks.items() if chunk["document"] == document]
    return {**{str(ids.doc[d]): chunks(d) for d in ("chronicle", "letters")},
            str(LEDGER): list(zip(LEDGER_CHUNKS, LEDGER_TEXTS)), str(SECRET): [(SECRET_CHUNK, SECRET_TEXT)]}


@pytest.fixture
async def entity_store(seeded_store, collection_names, texts, ids):
    """The extended corpus with the identities and mentions of the module docstring."""
    client, names = seeded_store, collection_names
    await client.collections.get(names.document_collection_name).data.insert_many([
        DataObject(uuid=LEDGER, properties={"title": "Účetní kniha", "yearIssued": 1870, "library": "mzk",
                                            "public": True}),
        DataObject(uuid=SECRET, properties={"title": "Tajný zápis", "yearIssued": 1860, "public": False}),
    ])
    await client.collections.get(names.entity_collection_name).data.insert_many([
        DataObject(uuid=NOVAK, properties={
            "type": "person", "name": "Jan Novák", "aliases": ["J. Novák", "Johann Nowak"],
            "description": "kronikář ve Lhotě", "birthYear": 1800, "deathYear": 1875, "wikidataId": "Q1",
            "nkcrId": "jk1", "peoplegatorId": "pg-1", "source": "peoplegator", "runId": "test-run"}),
        DataObject(uuid=NAMESAKE, properties={"type": "person", "name": "Jan Novák", "description": "lékař",
                                              "birthYear": 1850}),
        DataObject(uuid=KAREL, properties={"type": "person", "name": "Karel Havlíček", "description": "novinář"}),
        DataObject(uuid=ZDENKA, properties={"type": "person", "name": "Zdeňka"}),
        DataObject(uuid=SKRYTY, properties={"type": "person", "name": "Petr Skrytý", "peoplegatorId": "pg-9"}),
        DataObject(uuid=PRAHA, properties={"type": "location", "name": "Praha"}),
    ])
    chronicle, letters = ids.doc["chronicle"], ids.doc["letters"]
    zdenku = texts[str(letters)][1][1].split()[1]  # as the fixture spells it (decomposed)

    def mention(document, anchor, needle, **fields):
        return _mention(document, texts[str(document)], anchor, needle, **fields)

    await client.collections.get(names.mention_collection_name).data.insert_many([
        mention(chronicle, 0, "Jan Novák", entity=NOVAK, year=1851, confidence=0.9),
        mention(chronicle, 1, "Jan Novák", entity=NOVAK, year=1851),
        mention(chronicle, 2, "Lhota", entity=KAREL, year=1851, public=None),
        mention(LEDGER, 0, "J. Novák", entity=NOVAK, year=1870),
        mention(LEDGER, 0, "Karel Havlíček", entity=KAREL, year=1870),
        mention(letters, 0, "Marie", entity=None, year=1902),
        mention(letters, 0, "Prahy", entity=PRAHA, year=1902, entity_type="location"),
        mention(letters, 1, zdenku, entity=ZDENKA, year=1902),
        mention(SECRET, 0, "Jan Novák", entity=NOVAK, year=1860, public=False),
        mention(SECRET, 0, "Petr Skrytý", entity=SKRYTY, year=1860, public=False),
    ])
    return client


async def listed(api_client, **params) -> list[str]:
    response = await api_client.get("/api/entities", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == len(body["items"])
    return [item["id"] for item in body["items"]]


async def test_the_list_holds_every_identity_by_name_also_without_public_mentions(entity_store, api_client):
    body = (await api_client.get("/api/entities", params={"type": "person"})).json()
    assert [r["name"] for r in body["items"]] == ["Jan Novák", "Jan Novák", "Karel Havlíček", "Petr Skrytý", "Zdeňka"]
    assert body["total"] == 5
    novak = next(r for r in body["items"] if r["id"] == str(NOVAK))
    assert novak == {"id": str(NOVAK), "type": "person", "name": "Jan Novák", "aliases": ["J. Novák", "Johann Nowak"],
                     "description": "kronikář ve Lhotě", "birth_year": 1800, "death_year": 1875,
                     "wikidata_id": "Q1", "nkcr_id": "jk1", "peoplegator_id": "pg-1",
                     "mention_count": None, "first_year": None, "last_year": None}  # not asked for
    assert body["items"][-1]["peoplegator_id"] is None  # an identity without external ids is normal

    page = (await api_client.get("/api/entities", params={"type": "person", "limit": 2, "offset": 2})).json()
    assert [r["name"] for r in page["items"]] == ["Karel Havlíček", "Petr Skrytý"]
    assert page["total"] == 5
    assert str(PRAHA) in await listed(api_client)  # every type


@pytest.mark.parametrize("q, found", [
    ("Novák", {NOVAK, NAMESAKE}),
    ("novak", {NOVAK, NAMESAKE}),  # ignoring case and diacritics
    ("Nova\u0301k jan", {NOVAK, NAMESAKE}),  # decomposed, any order
    ("nowak", {NOVAK}),  # an alias
    ("novak lekar", {NAMESAKE}),  # words of the name and of the description
    ("Skrytý", {SKRYTY}),  # known only from a restricted document
    ("Nov", set()),  # whole words only
    ("novak havlicek", set()),  # every word is required
])
async def test_identities_are_found_by_words_of_name_alias_and_description(entity_store, api_client, q, found):
    assert set(await listed(api_client, q=q)) == {str(i) for i in found}


@pytest.mark.parametrize("q, found", [
    ("nov", [NOVAK, NAMESAKE]),  # of a name; not of a description ("novinář")
    ("Nová", [NOVAK, NAMESAKE]),
    ("now", [NOVAK]),  # of an alias
    ("jan no", [NOVAK, NAMESAKE]),
    ("no jan", []),  # only the last word is being typed
    ("n", []),  # one letter alone is not searched as a beginning ...
    ("jan n", [NOVAK, NAMESAKE]),  # ... but after another word
    ("novak lekar", [NAMESAKE]),  # a whole word of the description is still found
    ("novak leka", []),
])
async def test_identities_are_found_while_their_name_is_typed(entity_store, api_client, q, found):
    assert set(await listed(api_client, q=q, prefix=True)) == {str(i) for i in found}


async def test_whole_words_come_before_words_only_begun_and_pages_join_them(entity_store, api_client, collection_names):
    whole, *begun = [uuid4() for _ in range(6)]
    await entity_store.collections.get(collection_names.entity_collection_name).data.insert_many(
        [DataObject(uuid=whole, properties={"type": "person", "name": "Zikmund Král"}),
         *(DataObject(uuid=i, properties={"type": "person", "name": f"Adam Králík {n}"}) for n, i in enumerate(begun))])
    seen: list[str] = []
    for offset in (0, 2, 4):
        page = (await api_client.get("/api/entities", params={
            "q": "král", "prefix": True, "limit": 2, "offset": offset})).json()
        assert page["total"] == 6
        seen += [r["id"] for r in page["items"]]
    assert seen == [str(i) for i in (whole, *begun)]


async def test_named_identities_are_read_by_id_and_unknown_ones_left_out(entity_store, api_client):
    ids = [str(ZDENKA), str(PRAHA), str(uuid4())]
    assert set(await listed(api_client, ids=ids)) == {str(ZDENKA), str(PRAHA)}
    assert await listed(api_client, ids=ids, type="person") == [str(ZDENKA)]
    for refused in (["x"], [str(uuid4()) for _ in range(51)]):
        assert (await api_client.get("/api/entities", params={"ids": refused})).status_code == 422


async def test_figures_cover_the_mentions_in_all_documents(entity_store, api_client):
    body = (await api_client.get("/api/entities", params={"type": "person", "figures": True})).json()
    figures = {r["id"]: (r["mention_count"], r["first_year"], r["last_year"]) for r in body["items"]}
    assert figures == {
        str(NOVAK): (4, 1851, 1870),  # one of them in a restricted document
        str(NAMESAKE): (0, None, None), str(KAREL): (2, 1851, 1870), str(SKRYTY): (1, 1860, 1860),
        str(ZDENKA): (1, 1902, 1902)}
    detail = (await api_client.get(f"/api/entities/{NOVAK}")).json()
    assert (detail["mention_count"], detail["first_year"], detail["last_year"]) == figures[str(NOVAK)]


async def test_a_name_with_a_mark_that_has_no_composed_form_is_found(entity_store, api_client, collection_names):
    maria = uuid4()
    await entity_store.collections.get(collection_names.entity_collection_name).data.insert(
        {"type": "person", "name": "Marii\u0361a"}, uuid=maria)
    for q in ("Marii\u0361a", "mariia"):
        assert await listed(api_client, q=q) == [str(maria)]


async def test_a_name_match_ranks_above_a_description_match(entity_store, api_client, collection_names):
    other = uuid4()
    await entity_store.collections.get(collection_names.entity_collection_name).data.insert(
        {"type": "person", "name": "Anna", "description": "žákyně, kterou učil Karel Havlíček"}, uuid=other)
    assert await listed(api_client, q="havlíček") == [str(KAREL), str(other)]


@pytest.mark.parametrize("params, found", [
    ({"birth_year_min": 1800, "birth_year_max": 1800}, {NOVAK}),
    ({"birth_year_min": 1801}, {NAMESAKE}),
    ({"death_year_max": 1900}, {NOVAK}),  # an unknown year matches no range
    ({"q": "novák", "birth_year_min": 1840}, {NAMESAKE}),
    ({"q": "praha", "type": "person"}, set()),
])
async def test_identities_are_filtered_by_type_and_life_years(entity_store, api_client, params, found):
    assert set(await listed(api_client, **params)) == {str(i) for i in found}


async def test_pages_of_equally_relevant_namesakes_neither_repeat_nor_skip_one(entity_store, api_client,
                                                                               collection_names):
    namesakes = [uuid4() for _ in range(60)]
    await entity_store.collections.get(collection_names.entity_collection_name).data.insert_many(
        [DataObject(uuid=i, properties={"type": "person", "name": "Josef Svoboda"}) for i in namesakes])
    seen: list[str] = []
    for offset in range(0, 60, 7):
        page = (await api_client.get("/api/entities", params={"q": "svoboda", "limit": 7, "offset": offset})).json()
        assert page["total"] == 60
        seen += [r["id"] for r in page["items"]]
    assert sorted(seen) == sorted(str(i) for i in namesakes)


@pytest.mark.parametrize("params", [
    {"q": "novák", "offset": 990, "limit": 11}, {"offset": 9_950, "limit": 100}, {"q": "..."},
    {"birth_year_min": 1900, "birth_year_max": 1800},
])
async def test_a_list_that_cannot_be_read_is_refused(entity_store, api_client, params):
    assert (await api_client.get("/api/entities", params=params)).status_code == 400


async def test_the_statistics_of_an_identity_cover_all_documents_its_sources_public_ones(entity_store, api_client):
    response = await api_client.get(f"/api/entities/{NOVAK}")
    assert response.status_code == 200
    detail = response.json()
    assert (detail["name"], detail["description"], detail["birth_year"]) == ("Jan Novák", "kronikář ve Lhotě", 1800)
    assert (detail["mention_count"], detail["document_count"]) == (4, 3)  # one in the restricted document
    assert (detail["first_year"], detail["last_year"]) == (1851, 1870)
    assert detail["name_variants"] == [{"text": "Jan Novák", "count": 3}, {"text": "J. Novák", "count": 1}]
    assert [(s["title"], s["mention_count"]) for s in detail["top_sources"]] == [
        ("Kronika obce Lhota", 2), ("Účetní kniha", 1)]
    assert detail["complete"] is True


@pytest.mark.parametrize("identity, mentions", [(NAMESAKE, 0), (SKRYTY, 1)], ids=["no mention", "only restricted"])
async def test_an_identity_without_public_mentions_is_readable_with_an_empty_mention_list(
        entity_store, api_client, identity, mentions):
    detail = await api_client.get(f"/api/entities/{identity}")
    assert detail.status_code == 200
    assert (detail.json()["mention_count"], detail.json()["top_sources"]) == (mentions, [])
    page = await api_client.get(f"/api/entities/{identity}/mentions")
    assert (page.status_code, page.json()["items"], page.json()["total"]) == (200, [], 0)


@pytest.mark.parametrize("entity", [uuid4(), "not-a-uuid"])
async def test_an_unknown_identity_is_not_found(entity_store, api_client, entity):
    assert (await api_client.get(f"/api/entities/{entity}")).status_code == 404
    assert (await api_client.get(f"/api/entities/{entity}/mentions")).status_code == 404
    assert (await api_client.get(f"/api/entities/{entity}/documents")).status_code == 404


async def test_entity_mentions_are_sorted_and_paged_by_year(entity_store, api_client):
    ascending = (await api_client.get(f"/api/entities/{NOVAK}/mentions")).json()
    assert ascending["total"] == 3
    assert [(m["year_issued"], m["text"]) for m in ascending["items"]] == [
        (1851, "Jan Novák"), (1851, "Jan Novák"), (1870, "J. Novák")]
    starts = [m["document_start_char"] for m in ascending["items"][:2]]
    assert starts == sorted(starts)  # by position within the document
    assert all(m["entity"] == {"id": str(NOVAK), "name": "Jan Novák", "type": "person"} for m in ascending["items"])
    assert ascending["items"][2]["document"] == {"id": str(LEDGER), "title": "Účetní kniha", "library": "mzk",
                                                 "year_issued": 1870}

    page = (await api_client.get(f"/api/entities/{NOVAK}/mentions",
                                 params={"order": "year_desc", "limit": 1, "offset": 0})).json()
    assert [(m["year_issued"], m["text"]) for m in page["items"]] == [(1870, "J. Novák")]
    assert (page["total"], page["limit"]) == (3, 1)


async def listing(client, names, *documents: UUID, entity: UUID = NOVAK) -> None:
    """Put ``entity`` in the identity lists of ``documents`` (#995), as the import does."""
    for document in documents:
        await client.collections.get(names.document_collection_name).data.update(
            uuid=document, properties={"entityIds": [str(entity)]})


async def test_an_identitys_public_documents_are_listed_once_with_their_first_mention(
        entity_store, api_client, collection_names, ids):
    chronicle = ids.doc["chronicle"]
    await listing(entity_store, collection_names, chronicle, LEDGER, SECRET)
    body = (await api_client.get(f"/api/entities/{NOVAK}/documents")).json()
    assert [(d["document_id"], d["title"], d["library"], d["year_issued"], d["mention_count"]) for d in body["items"]] == [
        (str(chronicle), "Kronika obce Lhota", None, 1851, 2), (str(LEDGER), "Účetní kniha", "mzk", 1870, 1)]
    assert body["total"] == 2  # not the restricted one
    mentions = (await api_client.get(f"/api/entities/{NOVAK}/mentions")).json()["items"]
    for document in body["items"]:
        first = next(m for m in mentions if m["document_id"] == document["document_id"])
        assert {k: document[k] for k in ("chunk_id", "start", "end")} == {k: first[k] for k in ("chunk_id", "start", "end")}

    page = (await api_client.get(f"/api/entities/{NOVAK}/documents", params={"limit": 1, "offset": 1})).json()
    assert ([d["document_id"] for d in page["items"]], page["total"]) == ([str(LEDGER)], 2)


async def test_documents_of_an_identity_are_ordered_by_year_then_title(entity_store, api_client, collection_names, ids):
    documents = entity_store.collections.get(collection_names.document_collection_name)
    mentions = entity_store.collections.get(collection_names.mention_collection_name)
    added = {title: uuid4() for title in ("Alfa", "Beta", "Gama")}
    for title, year in (("Gama", 1870), ("Beta", None), ("Alfa", 1870)):
        await documents.data.insert({"title": title, "public": True, "entityIds": [str(NOVAK)],
                                     **({"yearIssued": year} if year else {})}, uuid=added[title])
        await mentions.data.insert({"entityId": NOVAK, "documentId": added[title], "chunkId": uuid4(), "start": 0,
                                    "end": 3, "documentStartChar": 0, "documentPublic": True, "text": "Jan"})
    items = (await api_client.get(f"/api/entities/{NOVAK}/documents")).json()["items"]
    assert [d["title"] for d in items] == ["Beta", "Alfa", "Gama"]


async def test_a_listed_document_without_a_visible_mention_is_counted_but_not_shown(
        entity_store, api_client, collection_names, ids):
    await listing(entity_store, collection_names, ids.doc["chronicle"], ids.doc["gazette"])
    body = (await api_client.get(f"/api/entities/{NOVAK}/documents")).json()
    assert ([d["document_id"] for d in body["items"]], body["total"]) == ([str(ids.doc["chronicle"])], 2)


async def test_an_identity_only_in_restricted_documents_has_no_documents(entity_store, api_client, collection_names):
    await listing(entity_store, collection_names, SECRET, entity=SKRYTY)
    response = await api_client.get(f"/api/entities/{SKRYTY}/documents")
    assert (response.status_code, response.json()["items"], response.json()["total"]) == (200, [], 0)


async def test_without_identity_lists_the_documents_are_unavailable_not_empty(
        legacy_documents, api_client, collection_names):
    await legacy_documents.collections.get(collection_names.entity_collection_name).data.insert(
        {"type": "person", "name": "Jan Novák"}, uuid=NOVAK)
    response = await api_client.get(f"/api/entities/{NOVAK}/documents")
    assert (response.status_code, "entityIds" in response.json()["detail"]) == (422, True)


async def test_document_mentions_include_unresolved_ones_of_public_documents_by_position(
        entity_store, api_client, ids):
    letters = (await api_client.get(f"/api/documents/{ids.doc['letters']}/mentions")).json()
    assert {(m["entity"]["name"] if m["entity"] else m["text"], m["entity_type"]) for m in letters["items"]} == {
        ("Marie", "person"), ("Praha", "location"), ("Zdeňka", "person")}
    starts = [m["document_start_char"] for m in letters["items"]]
    assert starts == sorted(starts)
    chronicle = (await api_client.get(f"/api/documents/{ids.doc['chronicle']}/mentions")).json()
    assert chronicle["total"] == 2  # the mention without documentPublic is not public


@pytest.mark.parametrize("document", [SECRET, uuid4(), "not-a-uuid"])
async def test_document_mentions_of_a_restricted_or_unknown_document_are_not_found(
        entity_store, api_client, document):
    assert (await api_client.get(f"/api/documents/{document}/mentions")).status_code == 404


async def test_offsets_contexts_and_positions_select_the_mention_in_the_canonical_text(entity_store, api_client,
                                                                                       texts):
    mentions = []
    for document in texts:
        if document != str(SECRET):
            mentions += (await api_client.get(f"/api/documents/{document}/mentions")).json()["items"]
    assert len(mentions) == 7
    for mention in mentions:
        chunks = texts[mention["document_id"]]
        anchor = [chunk_id for chunk_id, _ in chunks].index(UUID(mention["chunk_id"]))
        whole, local = "".join(t for _, t in chunks), "".join(t for _, t in chunks[anchor:])

        def selected(text, start, end):
            return text.encode("utf-16-le")[2 * start:2 * end].decode("utf-16-le")

        assert selected(local, mention["start"], mention["end"]) == mention["text"]
        assert selected(whole, mention["document_start_char"], mention["document_end_char"]) == mention["text"]
        before = selected(whole, 0, mention["document_start_char"])
        after = selected(whole, mention["document_end_char"], len(whole) * 2)
        assert before.endswith(mention["left_context"]) and after.startswith(mention["right_context"])
        assert mention["left_context"] or not before
        assert mention["right_context"] or not after

    karel = next(m for m in mentions if m["text"] == "Karel Havlíček")
    assert karel["chunk_id"] == str(LEDGER_CHUNKS[0])
    # the non-BMP character before it counts two UTF-16 units; it ends past its anchor chunk
    assert karel["start"] == LEDGER_TEXTS[0].index("Karel") + 1
    assert karel["end"] > len(LEDGER_TEXTS[0].encode("utf-16-le")) // 2
    # Účet vyrovnal J Novák Svědek [Karel Havlíček]: a word split between chunks counts once
    assert (karel["document_start_word"], karel["document_end_word"]) == (5, 7)
    assert karel["left_context"] == LEDGER_TEXTS[0][:LEDGER_TEXTS[0].index("Karel")]
    assert karel["right_context"] == " z Prahy."


@pytest.mark.parametrize("listed", ["mentions", "documents"])
async def test_paging_past_the_query_window_is_refused(entity_store, api_client, listed):
    response = await api_client.get(f"/api/entities/{NOVAK}/{listed}", params={"offset": 9_950, "limit": 100})
    assert response.status_code == 400


async def test_a_document_no_longer_public_is_not_shown_before_its_flags_are_lowered(
        entity_store, api_client, collection_names, ids):
    """``Mention.documentPublic`` does not follow a visibility change yet (#994)."""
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
        "documentId": ids.doc["letters"], "text": "Karel", "documentPublic": True, "entityType": "person"})
    response = await api_client.get(f"/api/documents/{ids.doc['letters']}/mentions")
    assert response.status_code == 200
    assert {m["text"] for m in response.json()["items"]} >= {"Marie", "Prahy"}
    assert "Karel" not in {m["text"] for m in response.json()["items"]}


@pytest.fixture
async def without_entity_store(seeded_store, collection_names, store_token):
    """``seeded_store`` without ``Entity``, ``Mention`` and ``EntityImport``, as production after a
    deploy before the schema command; the next ``seeded_store`` recreates them (its schema differs)."""
    for name in (collection_names.entity_import_collection_name, collection_names.mention_collection_name,
                 collection_names.entity_collection_name):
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
    assert (checked["missing"], checked["created"]) == (["Entity", "Mention", "EntityImport"], [])
    assert not await client.collections.exists("Entity")

    applied = await entity_schema.update(client, names, apply=True)
    again = await entity_schema.update(client, names, apply=True)
    assert (applied["missing"], applied["created"]) == ([], ["Entity", "Mention", "EntityImport"])
    assert (again["missing"], again["created"]) == ([], [])
    after = await client.collections.list_all(simple=False)
    assert {name: after[name] for name in others} == others
    declared = {p.name for p in (await client.collections.get("Mention").config.get()).properties}
    assert {"entityId", "documentPublic", "yearIssued", "start", "end", "documentStartWord"} <= declared
    recorded = {p.name for p in (await client.collections.get("EntityImport").config.get()).properties}
    assert {"source", "identityInstance", "documentId", "textFingerprint", "status"} <= recorded


async def test_the_schema_command_creates_only_the_missing_collection(without_entity_store, collection_names):
    client, names = without_entity_store, collection_names
    await create_entity_collections(client, names, only=["Entity"])
    await client.collections.get("Entity").data.insert({"type": "person", "name": "Kept"})

    applied = await entity_schema.update(client, names, apply=True)
    assert applied["created"] == ["Mention", "EntityImport"]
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


@pytest.mark.parametrize("name", ["name", "birthYear"], ids=["text analysis", "range index"])
async def test_the_schema_command_refuses_an_index_declared_differently(without_entity_store, collection_names, name):
    client, names = without_entity_store, collection_names
    plain = {"name": Property(name="name", data_type=DataType.TEXT),
             "birthYear": Property(name="birthYear", data_type=DataType.INT)}
    await client.collections.create("Entity", properties=[
        plain[name] if p.name == name else p for p in ENTITY_PROPERTIES])

    with pytest.raises(entity_schema.Refused, match=name):
        await entity_schema.update(client, names, apply=True)
    assert not await client.collections.exists("Mention")  # nothing created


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
