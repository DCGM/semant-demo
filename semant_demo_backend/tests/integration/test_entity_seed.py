"""The synthetic identities of the development store and the browser tests (``tests/entity_seed.py``,
#948) in a real store, read through the API: every case it promises exists.
"""
import pytest

from tests import entity_seed as seed

pytestmark = pytest.mark.integration


@pytest.fixture
async def read(seeded_store, collection_names, corpus, api_client):
    await seed.seed_entities(seeded_store, collection_names, corpus, memoir=True)

    async def get(path: str, **params) -> dict:
        response = await api_client.get(f"/api/{path}", params=params)
        assert response.status_code == 200, response.text
        return response.json()
    return get


async def test_namesakes_differ_and_repeated_mentions_give_one_document(read, ids):
    found = (await read("entities", q="Jan Novák"))["items"]
    assert {e["id"] for e in found} == {str(seed.NOVAK), str(seed.NAMESAKE)}
    assert len({(e["description"], e["birth_year"]) for e in found}) == 2
    assert (await read(f"entities/{seed.NOVAK}"))["mention_count"] == 3  # also the restricted document
    documents = await read(f"entities/{seed.NOVAK}/documents")
    assert [(d["document_id"], d["mention_count"]) for d in documents["items"]] == [(str(ids.doc["chronicle"]), 2)]


@pytest.mark.parametrize("identity, mentions", [(seed.FORGOTTEN, 0), (seed.HIDDEN, 1)])
async def test_identities_without_public_mentions(read, identity, mentions):
    assert (await read(f"entities/{identity}"))["mention_count"] == mentions
    for listed in ("mentions", "documents"):
        assert (await read(f"entities/{identity}/{listed}"))["total"] == 0


async def test_mentions_over_lines_and_chunks_unresolved_and_paged(read, ids):
    namesake = (await read(f"entities/{seed.NAMESAKE}/mentions"))["items"]
    assert [m["text"] for m in namesake] == ["Jan\nNovák", "Jan Novák"]
    karel = (await read(f"entities/{seed.KAREL}/mentions"))["items"][0]
    assert karel["text"] == "Karel Havlíček" and karel["end"] > len(seed.TEXTS[seed.MEMOIR][0])
    letters = (await read(f"documents/{ids.doc['letters']}/mentions"))["items"]
    assert [m["text"] for m in letters if m["entity"] is None] == ["Karel"]
    assert (await read(f"entities/{seed.ANNA}/mentions", limit=20))["total"] == seed.ACCOUNT_LINES + 1
