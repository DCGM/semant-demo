"""The identity filter (#996, ``ChunkFilters.entities``) against the real test store, through the API,
on the synthetic identities of ``tests/entity_seed.py``: *Pamětní kniha města* mentions Anna Králová
and Karel Havlíček in its first chunk and a flood ("povodeň") in its last; *Paměti kupce* mentions
both in other chunks.
"""
import pytest
from weaviate.classes.config import DataType, Property

from tests import entity_seed as seed

pytestmark = pytest.mark.integration

UNKNOWN = "5e3a0000-0000-4000-8000-0000000e4199"


@pytest.fixture
async def identities(seeded_store, collection_names, corpus):
    await seed.seed_entities(seeded_store, collection_names, corpus, memoir=True)


@pytest.fixture
def post(api_client, login):
    async def run(path, text, entities, *, user=None, status=200, chunk_filters=None, document_filters=None, **body):
        response = await api_client.post(f"/api/{path}", headers=await login(user), json={
            **({"type": "text"} if not path.endswith("/read") else {}), **body,
            "criteria": {"text_query": text, "document_filters": document_filters or {},
                         "chunk_filters": {**(chunk_filters or {}), "entities": [str(e) for e in entities]}}})
        assert response.status_code == status, response.text
        return response.json()
    return run


def documents(body) -> set[str]:
    return {item["document"]["id"] for item in body["items"]}


async def test_a_passage_must_mention_the_person_a_document_anywhere(identities, post):
    found = await post("search/documents", "povodeň", [seed.ANNA])
    [hit] = found["items"]
    assert hit["document"]["id"] == str(seed.TOWN_BOOK)
    assert hit["chunk"]["id"] == str(seed.chunk_id(seed.TOWN_BOOK, 2))  # which mentions nobody
    assert (found["eligible_count"], found["total_count"]) == (2, 1)
    assert found["criteria"]["chunk_filters"]["entities"] == [str(seed.ANNA)]

    assert (await post("search/passages", "povodeň", [seed.ANNA]))["items"] == []
    passages = await post("search/passages", "Králová", [seed.ANNA])
    assert {i["id"] for i in passages["items"]} == {
        str(seed.chunk_id(seed.TOWN_BOOK, 0)), str(seed.chunk_id(seed.MEMOIR, 2))}


async def test_namesakes_are_different_people(identities, post, ids):
    for person, document in ((seed.NOVAK, ids.doc["chronicle"]), (seed.NAMESAKE, str(seed.MEMOIR))):
        assert documents(await post("search/documents", None, [person])) == {str(document)}
        assert {i["document"] for i in (await post("search/passages", "Novák", [person]))["items"]} == {str(document)}


async def test_people_are_alternatives_and_combine_with_other_filters(identities, post, ids):
    both = await post("search/documents", None, [seed.NOVAK, seed.ANNA])
    assert documents(both) == {str(ids.doc["chronicle"]), str(seed.MEMOIR), str(seed.TOWN_BOOK)}
    assert both["total_count"] == 3
    later = await post("search/documents", None, [seed.NOVAK, seed.ANNA], document_filters={"year_min": 1880})
    assert documents(later) == {str(seed.TOWN_BOOK)}
    german = await post("search/passages", "Králová", [seed.ANNA], chunk_filters={"languages": ["deu"]})
    assert german["items"] == []


async def test_the_filter_applies_before_the_ranking_is_cut(identities, post, api_app):
    # Of the passages with "Novák", those of the memoir are not the best; with room for one, the
    # person's own is still found.
    api_app.state.config.SEARCH_PASSAGES_LIMIT = 1
    api_app.state.config.SEARCH_DOCUMENTS_CHUNK_LIMIT = 1
    for person in (seed.NOVAK, seed.NAMESAKE):
        assert len((await post("search/passages", "Novák", [person]))["items"]) == 1
        assert len((await post("search/documents", "Novák", [person]))["items"]) == 1


async def test_every_count_and_page_is_of_the_same_documents(identities, post, api_client, ids):
    entities = [str(seed.NOVAK), str(seed.ANNA)]
    expected = {str(ids.doc["chronicle"]), str(seed.MEMOIR), str(seed.TOWN_BOOK)}
    browsed = await api_client.get("/api/documents/browse", params={"entities": entities})
    assert {d["id"] for d in browsed.json()["items"]} == expected
    counted = await api_client.post("/api/analytics/corpus/distributions", json={"chunk_filters": {"entities": entities}})
    assert counted.status_code == 200, counted.text
    assert counted.json()["chunk_filters"]["entities"] == entities
    assert counted.json()["total_documents"] == len(expected)

    ranking = [{"id": str(d), "match": "text"} for d in (seed.TOWN_BOOK, seed.SECRET, ids.doc["letters"])]
    read = await post("search/documents/read", "povodeň", [seed.ANNA], ranked=ranking)
    assert documents(read) == {str(seed.TOWN_BOOK)}
    chunks = [str(seed.chunk_id(seed.TOWN_BOOK, i)) for i in range(3)]
    read = await post("search/passages/read", "povodeň", [seed.ANNA], ids=chunks)
    assert [i["id"] for i in read["items"]] == chunks[:1]


async def test_an_unknown_or_only_restrictedly_mentioned_person_finds_nothing(identities, post):
    for person in (UNKNOWN, seed.HIDDEN, seed.FORGOTTEN):
        for path, text in (("search/documents", None), ("search/documents", "smlouva"), ("search/passages", "smlouva")):
            assert (await post(path, text, [person]))["items"] == []
    await post("search/passages", "x", ["Jan Novák"], status=422)


async def test_a_store_without_the_lists_says_so_and_refuses_the_filter(legacy_documents, post, api_client):
    assert (await api_client.get("/api/search/filters")).json()["entities"] is False
    assert [d["entity_count"] for d in (await post("search/documents", None, []))["items"]][:1] == [None]
    for text in (None, "x"):
        assert "entityIds" in (await post("search/documents", text, [seed.ANNA], status=422))["detail"]


async def test_lists_declared_while_the_application_runs_are_noticed(
        legacy_documents, post, api_client, collection_names):
    assert (await api_client.get("/api/search/filters")).json()["entities"] is False
    await legacy_documents.collections.get(collection_names.document_collection_name).config.add_property(
        Property(name="entityIds", data_type=DataType.UUID_ARRAY))
    # Without asking for the offered filters first: a passage search looks for itself.
    await post("search/passages", "povodeň", [seed.ANNA])
    assert (await api_client.get("/api/search/filters")).json()["entities"] is True


async def test_a_store_with_the_lists_offers_the_filter(identities, api_client):
    body = (await api_client.get("/api/search/filters")).json()
    assert body["entities"] is True and body["filters"]


def names(refs) -> list[str]:
    return [r["name"] for r in refs]


async def test_a_passage_names_the_people_it_mentions_the_filtered_first(identities, post):
    unfiltered = (await post("search/passages", "Seznam obyvatel", []))["items"][0]["entities"]
    assert len(unfiltered) == 2 + len(seed.RESIDENTS)
    assert names(unfiltered)[:3] == ["Alois Dvořák", "Anna Králová", "Antonín Černý"]
    # By name, ignoring diacritics: "Štěpán" is among the S, not after the Z.
    assert names(unfiltered).index("Štěpán Pokorný") < names(unfiltered).index("Terezie Horáková")

    body = await post("search/passages", "Seznam obyvatel", [seed.KAREL])
    page = await post("search/passages/read", "Seznam obyvatel", [seed.KAREL], ids=body["ranked_ids"])
    for items in (body["items"], page["items"]):
        assert names(items[0]["entities"])[:2] == ["Karel Havlíček", "Alois Dvořák"]
        assert items[0]["entities"][0]["id"] == str(seed.KAREL)
        assert "entity_ids" not in items[0] and "_entity_ids" not in items[0]


async def test_a_document_names_the_filtered_people_and_counts_all(identities, post):
    everyone = 2 + len(seed.RESIDENTS)
    browsed = {i["document"]["id"]: i for i in (await post("search/documents", None, [seed.KAREL]))["items"]}
    book = browsed[str(seed.TOWN_BOOK)]
    assert (names(book["entities"]), book["entity_count"], book["chunk"]) == (["Karel Havlíček"], everyone, None)

    # The best passage mentions nobody, the document does.
    body = await post("search/documents", "povodeň", [seed.KAREL])
    read = await post("search/documents/read", "povodeň", [seed.KAREL], ranked=body["ranked"])
    for items in (body["items"], read["items"]):
        assert (names(items[0]["entities"]), items[0]["entity_count"]) == (["Karel Havlíček"], everyone)
        assert items[0]["chunk"]["entities"] == []


async def test_identities_that_no_longer_exist_are_not_named(identities, post, seeded_store, collection_names):
    await seeded_store.collections.get(collection_names.entity_collection_name).data.delete_by_id(seed.ANNA)
    found = (await post("search/passages", "Seznam obyvatel", []))["items"][0]["entities"]
    assert len(found) == 1 + len(seed.RESIDENTS) and "Anna Králová" not in names(found)


async def test_results_stand_when_their_people_cannot_be_read(identities, post, api_app):
    async def fail(ids):
        raise RuntimeError("no answer")
    entities = api_app.state.resources.weaviate.entities
    entities.read_entities = fail
    try:
        assert (await post("search/passages", "Seznam obyvatel", []))["items"][0]["entities"] == []
        assert documents(await post("search/documents", "povodeň", [seed.KAREL])) >= {str(seed.TOWN_BOOK)}
    finally:
        del entities.read_entities
