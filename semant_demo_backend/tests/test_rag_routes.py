"""RAG and app feedback HTTP routes (features/rag, features/feedback): configuration
loading, unknown configurations, answer feedback persistence and content-free error logs.
Pipelines answering through the LLM gateway are covered in test_llm/test_features.py."""
import json
import logging
import shutil
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from semant_demo.adapters.llm.gateway import LlmGateway, ProviderSettings
from semant_demo.adapters.llm.models import ModelCatalog
from semant_demo.config import Config
from semant_demo.features.rag import service as rag_service
from semant_demo.features.rag.registry import rag_factory
from semant_demo.main import create_app
from tests.app_support import make_test_config, offline_weaviate, write_offline_llm_catalog

FIXTURES = Path(__file__).parent / "fixtures" / "rag_configs"
SECRET_TEXT = "Kdo byl tajný kronikář?"


def test_factory_loads_valid_configurations_and_skips_broken_or_duplicate_ones(tmp_path):
    llm = LlmGateway(ModelCatalog.load(write_offline_llm_catalog(tmp_path / "llm_models.yaml")), ProviderSettings())
    registry = rag_factory(Config(environ={}), str(FIXTURES), llm)

    # Missing name, unknown class and a repeated id are skipped; both remaining load.
    assert set(registry.instances) == {"xandry12_TestRag", "xandry12_RagGenerator_min_params"}
    assert [c.id for c in registry.get_all_configurations()] == list(registry.instances)


@pytest.fixture
async def app_client(tmp_path):
    rag_dir = tmp_path / "rag_configs"
    rag_dir.mkdir()
    shutil.copy(FIXTURES / "test_config.yaml", rag_dir)
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    async with LifespanManager(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client


def rag_body(rag_id="xandry12_TestRag", **fields):
    return {"rag_id": rag_id, "question": SECRET_TEXT, **fields}


def events(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines()]


async def test_configurations_and_answer_of_a_loaded_pipeline(app_client):
    configurations = await app_client.get("/api/rag/configurations")
    response = await app_client.post("/api/rag/chat", json=rag_body())

    assert configurations.json() == [{"id": "xandry12_TestRag", "name": "Test Rag",
                                      "description": "Rag class and configuration used for purpose of testing",
                                      "history": False, "explain": False, "web_search": False}]
    assert (response.status_code, response.headers["content-type"]) == (200, "application/x-ndjson")
    assert events(response) == [
        {"event": "delta", "text": "Router is working"},
        {"event": "sources", "sources": []},
        {"event": "end", "coverage": "retrieved", "used_chunks": 0, "total_chunks": 0, "retrieval": None,
         "focus": None, "facts": [], "strategy": "xandry12_TestRag"}]


@pytest.mark.parametrize("body", [
    {"rag_id": "xandry12_TestRag", "question": "  "},
    {"rag_id": "xandry12_TestRag", "question": "x" * 4001},
    {"rag_id": "xandry12_TestRag", "question": "x", "rag_request": {}},
    {"rag_id": "xandry12_TestRag", "question": "x", "history": [{"role": "assistant", "text": "a",
                                                                  "chunk_ids": [str(uuid4())] * 201}]},
])
async def test_an_invalid_question_is_refused(app_client, body):
    assert (await app_client.post("/api/rag/chat", json=body)).status_code == 422


async def test_an_unknown_search_vector_is_a_bad_request(app_client):
    response = await app_client.post("/api/rag/chat", json=rag_body(vector="missing"))

    assert (response.status_code, response.json()) == (400, {"detail": "Unknown search vector: missing."})


async def test_the_old_answer_route_is_gone(app_client):
    old = {"rag_id": "xandry12_TestRag", "rag_request": {"question": "x", "rag_search": {}}}

    assert (await app_client.post("/api/rag", json=old)).status_code in (404, 405)


async def test_unknown_configuration_is_a_bad_request(app_client):
    answer = await app_client.post("/api/rag/chat", json=rag_body("missing"))
    explain = await app_client.post("/api/rag/explain", json={
        "rag_id": "missing", "selected_text": "x", "answer": "x"})

    assert (answer.status_code, answer.json()) == (400, {"detail": "Unknown RAG configuration: missing."})
    assert (explain.status_code, explain.json()) == (
        400, {"detail": "Unknown RAG configuration: missing used for explaining."})


async def test_pipelines_without_explanations_say_so(app_client):
    response = await app_client.post("/api/rag/explain", json={
        "rag_id": "xandry12_TestRag", "selected_text": "x", "answer": "x", "chunk_ids": [str(uuid4())]})

    assert response.json() == {"explanation": rag_service.UNSUPPORTED_EXPLANATION, "chunk_ids": []}


async def test_an_explanation_takes_no_source_text(app_client):
    response = await app_client.post("/api/rag/explain", json={
        "rag_id": "xandry12_TestRag", "selected_text": "x", "answer": "x",
        "sources": [{"id": str(uuid4()), "text": "invented"}]})

    assert response.status_code == 422


async def test_rag_request_logs_carry_no_question(app_client, caplog):
    caplog.set_level(logging.DEBUG)

    await app_client.post("/api/rag/chat", json=rag_body())

    assert [r for r in caplog.records if r.name == rag_service.__name__][0].__dict__["rag.id"] == "xandry12_TestRag"
    assert "tajný" not in caplog.text


# ── answer feedback ────────────────────────────────────────────────────────

def feedback(rating, **fields):
    return {"rag_id": "xandry12_TestRag", "response_id": "r-1", "question": SECRET_TEXT, "answer": "Jan Novák.",
            "sources": [], "rating": rating, **fields}


def stored_feedback(tmp_path):
    with sqlite3.connect(tmp_path / "test.db") as conn:
        return conn.execute("SELECT response_id, question, rating, error_types, comment FROM rag_user_feedback"
                            ).fetchall()


def stored_sources(tmp_path):
    with sqlite3.connect(tmp_path / "test.db") as conn:
        return [json.loads(row[0]) for row in conn.execute("SELECT sources FROM rag_user_feedback")]


async def test_rating_an_answer_again_replaces_its_rating(app_client, tmp_path):
    first = await app_client.post("/api/rag/feedback", json=feedback(1, comment="ok"))
    again = await app_client.post("/api/rag/feedback", json=feedback(-1, error_types=["wrong", "slow"]))

    assert first.json() == again.json() == {"status": "success"}
    assert stored_feedback(tmp_path) == [("r-1", SECRET_TEXT, -1, '"wrong,slow"', None)]


async def test_feedback_stores_its_sources_by_id_and_web_address(app_client, tmp_path):
    chunk, page = uuid4(), uuid4()

    await app_client.post("/api/rag/feedback", json=feedback(1, sources=[
        {"chunk_id": str(chunk)}, {"chunk_id": str(page), "origin": "web", "url": "https://example.org"}]))
    with_text = await app_client.post("/api/rag/feedback", json=feedback(1, response_id="r-2", sources=[
        {"chunk_id": str(chunk), "text": "invented"}]))

    # Text sent with a source is never stored.
    assert with_text.status_code == 200
    assert stored_sources(tmp_path) == [[{"chunk_id": str(chunk), "origin": "corpus", "url": None},
                                         {"chunk_id": str(page), "origin": "web", "url": "https://example.org"}],
                                        [{"chunk_id": str(chunk), "origin": "corpus", "url": None}]]


async def test_a_rating_without_an_answer_id_is_refused(app_client, tmp_path):
    response = await app_client.post("/api/rag/feedback", json=feedback(-1, response_id="", comment="Stopped."))

    assert response.status_code == 422 and stored_feedback(tmp_path) == []


async def test_a_rating_with_a_long_web_address_is_kept_with_the_address_cut(app_client, tmp_path):
    response = await app_client.post("/api/rag/feedback", json=feedback(1, sources=[
        {"chunk_id": str(uuid4()), "origin": "web", "url": "https://example.org/" + "a" * 3000}]))

    assert response.status_code == 200
    assert len(stored_sources(tmp_path)[0][0]["url"]) == 2000


async def test_failed_feedback_write_is_a_content_free_server_error(app_client, tmp_path, monkeypatch, caplog):
    async def failing(session, **values):
        raise RuntimeError(f"INSERT failed for {values['question']}")
    monkeypatch.setattr(rag_service.feedback_store, "save_rag_feedback", failing)

    response = await app_client.post("/api/rag/feedback", json=feedback(1))

    assert (response.status_code, response.json()) == (500, {"detail": "Database error."})
    assert "RuntimeError" in caplog.text and "tajný" not in caplog.text
    assert stored_feedback(tmp_path) == []


# ── app feedback ───────────────────────────────────────────────────────────

APP_FEEDBACK = {"type": "bug", "subject": "Search", "message": f"  {SECRET_TEXT}  ", "email": None}


async def test_app_feedback_is_appended_to_the_feedback_log(app_client, tmp_path):
    response = await app_client.post("/api/v1/feedback", json=APP_FEEDBACK)

    [line] = (tmp_path / "feedback.log.jsonl").read_text(encoding="utf-8").splitlines()
    assert response.json() == {"status": "success"}
    assert {k: v for k, v in json.loads(line).items() if k not in ("timestamp", "user_agent")} == {
        "feedback_type": "bug", "subject": "Search", "message": SECRET_TEXT, "email": None, "source_ip": "127.0.0.1"}


async def test_empty_app_feedback_is_rejected(app_client, tmp_path):
    response = await app_client.post("/api/v1/feedback", json={**APP_FEEDBACK, "message": "  "})

    assert (response.status_code, response.json()) == (400, {"detail": "Message cannot be empty."})
    assert not (tmp_path / "feedback.log.jsonl").exists()


async def test_failed_webhook_delivery_does_not_log_the_webhook_url(tmp_path, caplog):
    webhook = "http://feedback.invalid/hooks/secret-token"
    app = create_app(make_test_config(tmp_path, FEEDBACK_WEBHOOK_URL=webhook), weaviate_connector=offline_weaviate)
    async with LifespanManager(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/feedback", json=APP_FEEDBACK)

    assert (response.status_code, response.json()) == (500, {"detail": "Failed to deliver feedback."})
    assert "App feedback delivery error" in caplog.text
    assert "secret-token" not in caplog.text and "tajný" not in caplog.text
