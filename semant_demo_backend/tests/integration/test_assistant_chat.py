"""The Chat assistant's Standard strategy through its route (#991) on the real test store, with the
fake providers (no paid calls): ``rag_id: "standard"`` answers from the public documents only, also
for a signed-in user whose collections hold a restricted document, as one ``context_chat`` operation.

Fixture: see tests/integration/test_results_scope.py.
"""
import json

import httpx
import pytest
import yaml

from semant_demo.bootstrap import load_search_vectors
from semant_demo.config import Config
from semant_demo.routes.dependencies import get_llm
from tests.fake_providers import create_fake_provider_app
from tests.integration.test_results_scope import update  # noqa: F401 (fixture)

pytestmark = pytest.mark.integration

CHRONICLE = ("chronicle_1", "chronicle_2", "chronicle_3")


@pytest.fixture
def assistant(api_app, fake_llm, tmp_path, corpus):
    """The app with the fake model and query embeddings."""
    path = tmp_path / "search_vectors.yaml"
    path.write_text(yaml.safe_dump({"default": "gemma", "vectors": [
        {"id": "gemma", "name": "Gemma", "target_vector": "default",
         "embedding": {"provider": "embedding_service", "base_url": "http://fake"}}]}))
    api_app.state.resources.search_vectors = load_search_vectors(
        Config(environ={"SEARCH_VECTORS_CONFIG": str(path)}), httpx.ASGITransport(app=create_fake_provider_app(corpus)))
    api_app.dependency_overrides[get_llm] = lambda: fake_llm
    return fake_llm


async def ask(api_client, headers, **fields):
    return await api_client.post("/api/rag/chat", headers=headers, json={
        "rag_id": "standard", "question": "hejtman Jan Novák", **fields})


async def test_standard_answers_from_public_passages_only_also_for_a_signed_in_user(
        api_client, login, ids, assistant, update):  # noqa: F811
    await update("chronicle", public=False)
    for key in CHRONICLE:
        await update(key, documentPublic=False)

    # The owner's collections hold the chronicle; the Chat assistant still reads only public documents.
    response = await ask(api_client, await login("owner"))

    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    sources = next(event for event in events if event["event"] == "sources")["sources"]
    end = events[-1]
    assert end["event"] == "end", events
    assert (end["coverage"], end["retrieval"], end["used_chunks"] == end["total_chunks"]) == (
        "retrieved", "search", True)
    assert end["used_chunks"] > 0 and sources
    restricted = {ids.chunk[key] for key in CHRONICLE}
    assert all(source["chunk_id"] not in restricted and source["passage"]["text"] for source in sources)
    # The plan and the answer: one context_chat operation, as in the side chats.
    calls = assistant.recorder.metrics.calls
    assert len(calls) == 2 and {call["attributes"]["feature"] for call in calls} == {"context_chat"}


async def test_an_unknown_search_vector_is_refused_before_any_call(api_client, assistant):
    response = await ask(api_client, {}, vector="missing")

    assert (response.status_code, response.json()) == (400, {"detail": "Unknown search vector: missing."})
    assert assistant.recorder.metrics.calls == []
