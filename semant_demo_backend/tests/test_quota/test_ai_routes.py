"""Every backend-owned AI route admits its operation against the caller's daily allowance
(#398), through the application with fake providers and fake stores.

AI-only routes answer a refusal with the structured 429 before any provider request,
also for nested (agentic) RAG; Search keeps its results and skips only the optional
titles and summaries, with a quota warning. Admitted operations are settled with all
their calls, also streamed span chat.
"""
import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
import yaml
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from semant_demo.adapters.topicer.client import TopicerError
from semant_demo.features.documents.schemas import DocumentStats
from semant_demo.features.quota import service
from semant_demo.features.quota.principal import GUEST_COOKIE, guest_principal
from semant_demo.features.quota.schemas import QuotaExhaustedResponse
from semant_demo.features.quota.service import QuotaPrincipal
from semant_demo.features.search.service import SUMMARY_QUOTA_WARNING, SearchBackends
from semant_demo.features.user_collections.schemas import Collection, CollectionStats
from semant_demo.main import create_app
from semant_demo.opentelemetry import UnhandledRequestError
from semant_demo.routes.dependencies import get_annotation_store, get_document_summarizer_loader, get_documents, \
    get_search_backends, get_summarizer_loader, get_topicer, get_user_collections
from tests.app_support import make_test_config, offline_weaviate
from tests.auth_support import auth_headers, register
from tests.corpus import load_corpus
from tests.fake_providers import create_fake_provider_app
from tests.test_llm.test_features import AGENT_PARAMS, hit
from tests.test_llm.test_gateway import CountingTransport
from tests.test_quota.test_ledger import call
from tests.test_search_service import FakeChunks, backends as search_backends
from tests.test_span_chat import COLLECTION as SPAN_COLLECTION, FakeStore, span
from tests.test_summarization import test_document_service as documents
from tests import test_suggestions as suggestion_fakes

PASSWORD = "StrongPassw0rd!"
SEARCH_RESPONSE = {"results": [], "search_request": {"query": "Novák", }, "time_spent": 0.1, "search_log": []}
STORED = hit("Jan Novák byl kronikář.")
"""The public chunk the store holds (``ai``'s search backends): what the Chat assistant finds and
reads again by id."""
GUEST_ROUTES = {
    "rag": ("/api/rag/chat", {"rag_id": "agent", "question": "Kdo byl Novák?"}),
    "explain": ("/api/rag/explain", {"rag_id": "adaptive", "selected_text": "Novák", "answer": "Novák [doc1]",
                                     "chunk_ids": [str(STORED.id)]}),
    "question": ("/api/question", {"question_text": "Kdo byl Novák?", "search_response": SEARCH_RESPONSE}),
}


class Ai:
    def __init__(self, app, provider: CountingTransport, db):
        self.app = app
        self.provider = provider
        self.db = db
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    @property
    def resources(self):
        return self.app.state.resources

    async def guest(self) -> QuotaPrincipal:
        response = await self.client.get("/api/quota")
        return guest_principal(response.cookies[GUEST_COOKIE])

    async def account(self, email: str = "a@example.com") -> tuple[QuotaPrincipal, dict]:
        assert (await register(self.client, email=email, password=PASSWORD)).status_code == 201
        headers = await auth_headers(self.client, email, PASSWORD)
        user_id = (await self.client.get("/api/users/me", headers=headers)).json()["id"]
        return QuotaPrincipal(kind="account", id=user_id), headers

    async def exhaust(self, principal: QuotaPrincipal) -> None:
        ledger, policy = self.resources.quota_ledger, self.resources.quota_policy
        operation = await service.admit(ledger, policy, principal, "test", 0)
        await service.settle(ledger, operation, [call(policy.daily_limit(principal) / 1e6)])

    async def status(self, headers=None) -> dict:
        return (await self.client.get("/api/quota", headers=headers)).json()

    def rows(self, sql: str) -> list[tuple]:
        with sqlite3.connect(self.db) as connection:
            return connection.execute(sql).fetchall()


@pytest.fixture
async def ai(tmp_path):
    provider = CountingTransport(ASGITransport(app=create_fake_provider_app(load_corpus())))
    config = make_test_config(tmp_path, OPENAI_API_KEY="test-key", OPENAI_API_URL="http://fake/openai/v1")
    (tmp_path / "rag_configs" / "agent.yaml").write_text(yaml.safe_dump({
        "id": "agent", "name": "Agent", "description": "test", "class_name": "xmartiAgentRag",
        "params": {"search_type": "hybrid", **AGENT_PARAMS}}))
    # Explains selections; the agent does not.
    (tmp_path / "rag_configs" / "adaptive.yaml").write_text(yaml.safe_dump({
        "id": "adaptive", "name": "Adaptive", "description": "test", "class_name": "IncrementalAdaptiveRagGenerator",
        "params": {"search_type": "hybrid", "tier": "medium", "web_search_enabled": False}}))
    app = create_app(config, weaviate_connector=offline_weaviate, llm_transport=provider)
    app.dependency_overrides[get_search_backends] = lambda: search_backends(FakeChunks([STORED]))
    async with LifespanManager(app):
        ai = Ai(app, provider, tmp_path / "test.db")
        async with ai.client:
            yield ai


def assert_refused(response, principal: str) -> None:
    assert response.status_code == 429, response.text
    body = QuotaExhaustedResponse.model_validate(response.json())
    assert (body.code, body.principal) == ("llm_quota_exhausted", principal)
    assert int(response.headers["retry-after"]) > 0


@pytest.mark.parametrize("route", GUEST_ROUTES)
async def test_an_exhausted_guest_gets_a_429_without_a_provider_request(ai, route):
    path, body = GUEST_ROUTES[route]
    await ai.exhaust(await ai.guest())

    response = await ai.client.post(path, json=body)

    assert_refused(response, "guest")
    assert ai.provider.paths == []
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(1,)]  # only the exhausting one


async def test_an_agentic_rag_answer_settles_all_its_calls_as_one_operation(ai):
    await ai.guest()
    path, body = GUEST_ROUTES["rag"]

    response = await ai.client.post(path, json=body)

    assert response.status_code == 200, response.text
    calls = len(ai.provider.paths)
    assert calls >= 3  # the agent, its synthesis tool subcall and the final answer
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("rag", "settled")]
    assert ai.rows("SELECT count(*) FROM llm_quota_call") == [(calls,)]
    status = await ai.status()
    assert status["reserved_usd"] == 0 and status["charged_usd"] > 0


@pytest.mark.parametrize("route", ["explain", "question"])
async def test_an_admitted_guest_operation_is_charged(ai, route):
    path, body = GUEST_ROUTES[route]
    await ai.guest()

    response = await ai.client.post(path, json=body)

    assert response.status_code == 200, response.text
    calls = len(ai.provider.paths)
    if route == "explain":
        assert calls == 2
        assert response.json()["explanation"]
    assert calls >= 1  # an explanation detects the answer's language first
    assert ai.rows("SELECT status FROM llm_quota_operation") == [("settled",)]
    assert ai.rows("SELECT count(*) FROM llm_quota_call") == [(calls,)]
    status = await ai.status()
    assert status["reserved_usd"] == 0 and status["charged_usd"] > 0


async def test_a_new_guest_refused_for_a_large_reservation_keeps_its_cookie(tmp_path):
    config = make_test_config(tmp_path, LLM_QUOTA_GUEST_DAILY_USD="0.001")  # below the question's reservation
    app = create_app(config, weaviate_connector=offline_weaviate)
    path, body = GUEST_ROUTES["question"]

    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        refused = await client.post(path, json=body)
        status = await client.get("/api/quota")

    assert_refused(refused, "guest")
    assert GUEST_COOKIE in refused.cookies
    # The client kept the cookie: the same guest, no new cookie.
    assert "set-cookie" not in status.headers and status.json()["used_usd"] == 0


def summaries_request(**fields) -> dict:
    return {"query": "Novák", "type": "text", "search_title_generate": True, "search_summary_generate": True,
            "search_results_summary_generate": True, **fields}


async def test_search_keeps_its_results_and_warns_when_the_allowance_is_exhausted(ai):
    await ai.exhaust(await ai.guest())

    response = await ai.client.post("/api/search", json=summaries_request())

    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1 and body["results"][0]["query_title"] is None
    assert body["results_summary"] is None
    assert body["quota_exhausted"]["code"] == "llm_quota_exhausted"
    [warning] = body["warnings"]
    assert warning.startswith(SUMMARY_QUOTA_WARNING + "Insufficient remaining daily AI allowance")
    assert ai.provider.paths == []


async def test_search_without_generation_neither_admits_nor_warns(ai):
    await ai.exhaust(await ai.guest())

    response = await ai.client.post("/api/search", json=summaries_request(
        search_title_generate=False, search_summary_generate=False, search_results_summary_generate=False))

    assert response.status_code == 200
    assert (response.json()["warnings"], response.json()["quota_exhausted"]) == ([], None)
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(1,)]


async def test_search_summaries_are_one_charged_operation(ai):
    await ai.guest()

    response = await ai.client.post("/api/search", json=summaries_request())

    assert response.status_code == 200 and response.json()["warnings"] == []
    assert len(ai.provider.paths) == 3  # a title, a result summary and the results summary
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("search_summary", "settled")]
    assert ai.rows("SELECT count(*) FROM llm_quota_call") == [(3,)]


def span_store(user_id: str) -> FakeStore:
    store = FakeStore(span(0, 3))

    async def access(collection_id):
        return UUID(user_id), set()

    store.collections = SimpleNamespace(read_access_record=access, chunk_ids_in_collection=store._linked)
    return store


def discuss_body(store: FakeStore) -> dict:
    return {"collection_id": str(SPAN_COLLECTION), "span_id": store.span.id,
            "messages": [{"role": "user", "content": "Fits?"}]}


def set_store(user_id: str):
    """One readable annotation of SPAN_COLLECTION, owned by ``user_id`` (#978)."""
    from tests.test_set_chat import FakeStore as SetStore, row
    store = SetStore([row("Jan Novák")], attributes=False)

    async def access(collection_id):
        return UUID(user_id), set()

    store.collections = SimpleNamespace(read_access_record=access, chunk_ids_in_collection=store._linked)
    return store


def set_body(store) -> dict:
    from tests.test_set_chat import COLLECTION
    return {"collection_id": str(COLLECTION), "scope": "selection", "annotation_ids": [str(i) for i in store.rows],
            "messages": [{"role": "user", "content": "Themes?"}]}


async def test_set_chat_is_refused_before_streaming_and_settled_once_streamed(ai):
    account, headers = await ai.account()
    store = set_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store

    response = await ai.client.post("/api/ai/discuss_annotations", json=set_body(store), headers=headers)

    events = [json.loads(line) for line in response.text.splitlines()]
    assert response.status_code == 200 and events[0]["coverage"]["used"] == 1 and events[-1] == {"done": True}
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("annotation_chat", "settled")]

    await ai.exhaust(account)
    refused = await ai.client.post("/api/ai/discuss_annotations", json=set_body(store), headers=headers)
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 1


async def test_set_chat_without_allowance_is_refused_before_the_set_is_read(ai):
    account, headers = await ai.account()
    store = set_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store
    await ai.exhaust(account)

    response = await ai.client.post("/api/ai/discuss_annotations", json=set_body(store), headers=headers)

    assert_refused(response, "account")
    assert store.reads == [] and ai.provider.paths == []
    assert ai.rows("SELECT feature FROM llm_quota_operation") == [("test",)]


async def test_set_chat_access_is_checked_before_the_allowance(ai):
    account, headers = await ai.account()
    store = set_store(str(uuid4()))
    ai.app.dependency_overrides[get_annotation_store] = lambda: store
    await ai.exhaust(account)

    response = await ai.client.post("/api/ai/discuss_annotations", json=set_body(store), headers=headers)

    assert response.status_code == 404 and store.reads == []


def check_body(store) -> dict:
    from tests.test_set_chat import COLLECTION, TAG
    return {"collection_id": str(COLLECTION), "scope": "selection", "annotation_ids": [str(i) for i in store.rows],
            "check": "tag_fit", "tag_id": str(TAG)}


async def test_a_quality_check_is_planned_free_refused_before_streaming_and_settled_per_batch(ai):
    account, headers = await ai.account()
    store = set_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store

    plan = await ai.client.post("/api/ai/check_annotations/plan", json=check_body(store), headers=headers)
    assert plan.status_code == 200 and (plan.json()["to_check"], plan.json()["batches"]) == (1, 1)
    assert plan.json()["estimated_usd"] > 0 and ai.provider.paths == []

    response = await ai.client.post("/api/ai/check_annotations", json=check_body(store), headers=headers)
    events = [json.loads(line) for line in response.text.splitlines()]
    assert response.status_code == 200 and [e["event"] for e in events] == ["start", "batch", "end"]
    assert events[0]["configuration"]["feature"] == "annotation_check" and events[0]["configuration"]["model"]
    assert len(events[1]["findings"]) == 1 and events[-1]["outcome"] == "complete"
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("annotation_check", "settled")]

    await ai.exhaust(account)
    refused = await ai.client.post("/api/ai/check_annotations", json=check_body(store), headers=headers)
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 1


async def test_a_quality_check_without_allowance_is_refused_before_the_set_is_read(ai):
    account, headers = await ai.account()
    store = set_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store
    await ai.exhaust(account)

    response = await ai.client.post("/api/ai/check_annotations", json=check_body(store), headers=headers)

    assert_refused(response, "account")
    assert store.reads == [] and ai.provider.paths == []


async def test_span_chat_is_refused_before_streaming_for_an_exhausted_account(ai):
    account, headers = await ai.account()
    store = span_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store
    await ai.exhaust(account)

    response = await ai.client.post("/api/ai/discuss_span", json=discuss_body(store), headers=headers)

    assert_refused(response, "account")
    assert ai.provider.paths == [] and "span" not in store.reads


async def test_a_streamed_span_chat_reply_is_settled_before_it_ends(ai):
    account, headers = await ai.account()
    store = span_store(account.id)
    ai.app.dependency_overrides[get_annotation_store] = lambda: store

    response = await ai.client.post("/api/ai/discuss_span", json=discuss_body(store), headers=headers)

    events = [json.loads(line) for line in response.text.splitlines()]
    assert response.status_code == 200 and events[-1] == {"done": True} and len(events) > 2
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("span_chat", "settled")]
    assert ai.rows("SELECT outcome, cost_source FROM llm_quota_call") == [("success", "price")]
    status = await ai.status(headers)
    assert (status["principal"], status["reserved_usd"]) == ("account", 0) and status["charged_usd"] > 0


def summary_stores(user_id: str | None, public: bool = False):
    """``user_id``'s collection with a two-chunk document; with ``public`` the document is also public (#1022)."""
    class Collections(documents.FakeCollections):
        async def read_access_record(self, collection_id):
            return (UUID(user_id), set()) if user_id and collection_id == documents.COLLECTION else None

    return Collections(), documents.FakeDocuments([documents.chunk(0), documents.chunk(1)], public=public)


async def test_a_document_summary_streams_as_its_own_operation_admitted_after_authorization(ai):
    # #651: the document chat route makes the summary, as one operation of its own feature.
    account, headers = await ai.account()
    collections, chunks = summary_stores(account.id)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_documents] = lambda: chunks
    base = f"/api/user_collections/{documents.COLLECTION}/documents"
    path, body = f"{base}/{documents.DOCUMENT}/chat", {"summarize": "short"}

    summarized = await ai.client.post(path, json=body, headers=headers)
    other = await ai.client.post(f"{base}/{documents.OUTSIDE_DOCUMENT}/chat", json=body, headers=headers)
    await ai.exhaust(account)
    refused = await ai.client.post(path, json=body, headers=headers)

    assert summarized.status_code == 200, summarized.text
    events = [json.loads(line) for line in summarized.text.splitlines()]
    assert "".join(e["text"] for e in events if e["event"] == "delta") == "Fake summary of 2 passage(s); last [doc2]."
    assert [(s["citation"], s["chunk_id"]) for s in events[-2]["sources"]] == [(2, str(chunks._chunks[1].id))]
    assert events[-1]["event"] == "end" and events[-1]["coverage"] == "all"
    assert other.status_code == 404
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 1
    # The summary and the exhausting operation; the denied request reserved nothing.
    assert ai.rows("SELECT feature, status FROM llm_quota_operation ORDER BY started_at") \
        == [("document_summary", "settled"), ("test", "settled")]


async def test_document_chat_streams_an_answer_admitted_after_authorization_and_settled(ai):
    account, headers = await ai.account()
    collections, chunks = summary_stores(account.id)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_documents] = lambda: chunks

    def broken_summarizer():
        raise RuntimeError("document_summarizer.yaml is broken")

    # A question never loads the document summarizer (#651): a broken summary config cannot fail it.
    ai.app.dependency_overrides[get_document_summarizer_loader] = lambda: broken_summarizer
    base = f"/api/user_collections/{documents.COLLECTION}/documents"
    path, body = f"{base}/{documents.DOCUMENT}/chat", {"question": "Kdo psal kroniku?", "history": []}

    answered = await ai.client.post(path, json=body, headers=headers)
    anonymous = await ai.client.post(path, json=body)
    other = await ai.client.post(f"{base}/{documents.OUTSIDE_DOCUMENT}/chat", json=body, headers=headers)
    await ai.exhaust(account)
    refused = await ai.client.post(path, json=body, headers=headers)

    assert answered.status_code == 200, answered.text
    events = [json.loads(line) for line in answered.text.splitlines()]
    # The fake provider names the passages of the last user message and cites the last one.
    assert "".join(e["text"] for e in events if e["event"] == "delta") == "Fake summary of 2 passage(s); last [doc2]."
    assert events[-2]["event"] == "sources"
    assert [(s["citation"], s["chunk_id"]) for s in events[-2]["sources"]] == [(2, str(chunks._chunks[1].id))]
    assert events[-1] == {"event": "end", "coverage": "all", "used_chunks": 2, "total_chunks": 2, "retrieval": None,
                          "focus": None, "facts": [], "strategy": None}
    assert (anonymous.status_code, other.status_code) == (401, 404)
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 1
    # The answer and the exhausting operation; the denied requests reserved nothing.
    assert ai.rows("SELECT feature FROM llm_quota_operation ORDER BY started_at") == [("context_chat",), ("test",)]
    assert ai.rows("SELECT status FROM llm_quota_operation WHERE feature = 'context_chat'") == [("settled",)]


async def test_public_document_chat_streams_for_a_guest_and_refuses_what_is_not_public(ai):
    """#1022: the public document view's chat; anyone may ask about a public document under the daily
    AI allowance, a document that is not public is 404 before any model call, and there are no
    annotations to ask about."""
    collections, chunks = summary_stores(None, public=True)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_documents] = lambda: chunks
    path, body = f"/api/documents/{documents.DOCUMENT}/chat", {"question": "Kdo psal kroniku?", "history": []}
    guest = await ai.guest()

    answered = await ai.client.post(path, json=body)
    summarized = await ai.client.post(path, json={"summarize": "short"})
    hidden = await ai.client.post(f"/api/documents/{documents.OUTSIDE_DOCUMENT}/chat", json=body)
    annotation = await ai.client.post(path, json={**body, "focus": {"kind": "annotation", "span_id": str(uuid4())}})
    await ai.exhaust(guest)
    refused = await ai.client.post(path, json=body)

    assert answered.status_code == 200, answered.text
    events = [json.loads(line) for line in answered.text.splitlines()]
    assert "".join(e["text"] for e in events if e["event"] == "delta") == "Fake summary of 2 passage(s); last [doc2]."
    assert [(s["citation"], s["chunk_id"]) for s in events[-2]["sources"]] == [(2, str(chunks._chunks[1].id))]
    assert events[-1] == {"event": "end", "coverage": "all", "used_chunks": 2, "total_chunks": 2, "retrieval": None,
                          "focus": None, "facts": [], "strategy": None}
    assert summarized.status_code == 200, summarized.text
    assert (hidden.status_code, annotation.status_code) == (404, 400)
    assert_refused(refused, "guest")
    assert len(ai.provider.paths) == 2
    assert ai.rows("SELECT feature, status FROM llm_quota_operation WHERE feature != 'test' ORDER BY started_at") \
        == [("context_chat", "settled"), ("document_summary", "settled")]


async def test_a_document_that_is_not_public_has_no_public_chat_even_for_a_collection_member(ai):
    # A restricted document is read only through its collection (#279), so the public route is 404 for its members too.
    account, headers = await ai.account()
    collections, chunks = summary_stores(account.id)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_documents] = lambda: chunks

    for body in ({"question": "Kdo psal kroniku?"}, {"summarize": "short"}, {"question": "Kdo?", "strategy": "agent"}):
        response = await ai.client.post(f"/api/documents/{documents.DOCUMENT}/chat", json=body, headers=headers)
        assert response.status_code == 404, response.text

    assert chunks.reads == [] and ai.provider.paths == []
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(0,)]


def collection_stores(user_id: str):
    """Collections readable by ``user_id`` only (``documents.COLLECTION``) with a name and statistics,
    and search backends over them without passages (#247)."""
    class Collections(documents.FakeCollections):
        async def read_access_record(self, collection_id):
            return (UUID(user_id), set()) if collection_id == documents.COLLECTION else None

        async def read(self, collection_id):
            now = datetime.now(UTC)
            return Collection(id=collection_id, name="Kroniky", owner="Owner", created_at=now, updated_at=now,
                              color="#000")

        async def read_collection_stats(self, collection_id):
            return CollectionStats(collection_id=collection_id, documents_count=2, chunks_count=5,
                                   annotations_count=0, tags_count=0)

    collections = Collections()
    found = search_backends(FakeChunks([]))
    return collections, SearchBackends(chunks=found.chunks, collections=collections, vectors=found.vectors)


async def test_collection_chat_streams_an_answer_admitted_after_authorization_and_settled(ai):
    account, headers = await ai.account()
    collections, backends = collection_stores(account.id)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_search_backends] = lambda: backends
    path, body = f"/api/user_collections/{documents.COLLECTION}/chat", {"question": "O čem to je?", "history": []}

    answered = await ai.client.post(path, json=body, headers=headers)
    anonymous = await ai.client.post(path, json=body)
    other = await ai.client.post(f"/api/user_collections/{documents.DOCUMENT}/chat", json=body, headers=headers)
    summary = await ai.client.post(path, json={"summarize": "short"}, headers=headers)
    await ai.exhaust(account)
    refused = await ai.client.post(path, json=body, headers=headers)

    assert answered.status_code == 200, answered.text
    events = [json.loads(line) for line in answered.text.splitlines()]
    # The fake provider's planning reply is no plan: the question is searched, which finds nothing.
    assert events[-1] == {"event": "end", "coverage": "retrieved", "used_chunks": 0, "total_chunks": 5,
                          "retrieval": "search", "focus": None, "facts": [], "strategy": None}
    assert (anonymous.status_code, other.status_code, summary.status_code) == (401, 404, 422)
    assert_refused(refused, "account")
    # The planning call and the answer, in one operation; the denied requests reserved nothing.
    assert len(ai.provider.paths) == 2
    assert ai.rows("SELECT feature, status FROM llm_quota_operation ORDER BY started_at") \
        == [("context_chat", "settled"), ("test", "settled")]


async def post_and_leave(app, path: str, body: dict, headers: dict, *, spec_version: str = "2.3",
                         after_first_chunk: bool = False) -> list[dict]:
    """POST ``body`` as a client that disconnects once it sent the request: while the
    response start is being sent, or ``after_first_chunk`` while the first body chunk is,
    so that write never completes. Before ASGI spec 2.4 (uvicorn) Starlette sees the
    disconnect from ``receive`` and cancels the response, which streams in a task of its
    own; from 2.4 on the write fails with ``OSError`` and Starlette raises
    ``ClientDisconnect``. No timing is involved. Returns the messages sent."""
    data = json.dumps(body).encode()
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": spec_version}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "server": ("test", 80), "client": ("127.0.0.1", 1234),
             "root_path": "", "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": [(b"host", b"test"), (b"content-type", b"application/json"),
                         (b"content-length", str(len(data)).encode()),
                         *((name.lower().encode(), value.encode()) for name, value in headers.items())]}
    incoming = iter([{"type": "http.request", "body": data, "more_body": False}])
    left = asyncio.Event()
    sent: list[dict] = []

    async def receive() -> dict:
        if (message := next(incoming, None)) is not None:
            return message
        await left.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.append(message)
        if after_first_chunk and not (message["type"] == "http.response.body" and message.get("body")):
            return
        left.set()
        if spec_version >= "2.4":
            raise OSError("client disconnected")
        await asyncio.Event().wait()  # the client is gone: the write never completes

    try:
        await app(scope, receive, send)
    except UnhandledRequestError as e:
        assert (spec_version, str(e)) == ("2.4", "ClientDisconnect")  # as the request middleware reports it
    await app.state.resources.llm.wait_for_settlements()
    return sent


async def chat_request(ai, route: str) -> tuple[str, dict, dict]:
    """Path, body and headers of a span, document (also public), search or collection chat request of a new account."""
    account, headers = await ai.account()
    if route == "search_chat":
        hits = [hit("Jan Novák byl kronikář."), hit("Obec měla školu.")]
        ai.app.dependency_overrides[get_search_backends] = lambda: search_backends(FakeChunks(hits))
        return ("/api/search/chat", {"question": "Kdo psal kroniku?", "history": [],
                                     "chunk_ids": [str(h.id) for h in hits], "criteria": {"text_query": "kronika"}},
                headers)
    if route == "collection_chat":
        collections, backends = collection_stores(account.id)
        ai.app.dependency_overrides[get_user_collections] = lambda: collections
        ai.app.dependency_overrides[get_search_backends] = lambda: backends
        return f"/api/user_collections/{documents.COLLECTION}/chat", {"question": "O čem to je?"}, headers
    if route == "public_document_chat":
        collections, chunks = summary_stores(account.id, public=True)
        ai.app.dependency_overrides[get_user_collections] = lambda: collections
        ai.app.dependency_overrides[get_documents] = lambda: chunks
        return f"/api/documents/{documents.DOCUMENT}/chat", {"question": "Kdo psal kroniku?", "history": []}, headers
    if route == "span_chat":
        store = span_store(account.id)
        ai.app.dependency_overrides[get_annotation_store] = lambda: store
        return "/api/ai/discuss_span", discuss_body(store), headers
    collections, chunks = summary_stores(account.id)
    ai.app.dependency_overrides[get_user_collections] = lambda: collections
    ai.app.dependency_overrides[get_documents] = lambda: chunks
    return (f"/api/user_collections/{documents.COLLECTION}/documents/{documents.DOCUMENT}/chat",
            {"question": "Kdo psal kroniku?", "history": []}, headers)


ASGI_SPECS = pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
# The route and the feature of its operation.
CHATS = pytest.mark.parametrize(("route", "feature"), [
    ("span_chat", "span_chat"), ("document_chat", "context_chat"), ("public_document_chat", "context_chat"),
    ("search_chat", "context_chat"), ("collection_chat", "context_chat")])


@ASGI_SPECS
@CHATS
async def test_a_chat_left_before_its_stream_starts_releases_its_reservation(ai, route, feature, spec_version):
    path, body, headers = await chat_request(ai, route)

    sent = await post_and_leave(ai.app, path, body, headers, spec_version=spec_version)

    assert not any(m["type"] == "http.response.body" and m.get("body") for m in sent)
    assert ai.provider.paths == []
    assert ai.rows("SELECT feature, status, charged_micro_usd FROM llm_quota_operation") == [(feature, "settled", 0)]
    assert ai.rows("SELECT count(*) FROM llm_quota_call") == [(0,)]
    status = await ai.status(headers)
    assert (status["reserved_usd"], status["charged_usd"]) == (0, 0)


@ASGI_SPECS
@CHATS
async def test_a_chat_left_mid_stream_closes_the_provider_stream_and_settles(ai, route, feature, spec_version):
    path, body, headers = await chat_request(ai, route)

    sent = await post_and_leave(ai.app, path, body, headers, spec_version=spec_version, after_first_chunk=True)

    assert any(m["type"] == "http.response.body" and m.get("body") for m in sent)
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [(feature, "settled")]
    # The provider stream was closed before the settlement, which counts its call as cancelled; the
    # collection chat's planning call (#247) had finished before the answer streamed.
    planned = [("success",)] if route == "collection_chat" else []
    assert sorted(ai.rows("SELECT outcome FROM llm_quota_call")) == sorted([("cancelled",), *planned])
    status = await ai.status(headers)
    assert status["reserved_usd"] == 0 and status["charged_usd"] > 0


SCOPED_CHATS = pytest.mark.parametrize("route", ["document_chat", "public_document_chat", "search_chat",
                                                 "collection_chat"])


@SCOPED_CHATS
async def test_a_chosen_strategy_answers_in_the_chat_as_a_rag_operation(ai, route):
    """#986: a side-panel question with a Chat assistant configuration is answered by its pipeline, in
    one operation of the ``rag`` feature, and the end event names it."""
    path, body, headers = await chat_request(ai, route)

    response = await ai.client.post(path, json={**body, "strategy": "agent"}, headers=headers)

    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    end = events[-1]
    assert (end["event"], end["strategy"], end["coverage"], end["retrieval"]) \
        == ("end", "agent", "retrieved", "search"), events
    # The scope's size: the document's two chunks, the two results, the collection's five chunks.
    assert end["total_chunks"] == {"document_chat": 2, "public_document_chat": 2, "search_chat": 2,
                                   "collection_chat": 5}[route]
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("rag", "settled")]
    assert len(ai.provider.paths) >= 2


@SCOPED_CHATS
async def test_an_unknown_strategy_is_refused_before_admission(ai, route):
    path, body, headers = await chat_request(ai, route)

    response = await ai.client.post(path, json={**body, "strategy": "nonexistent"}, headers=headers)

    assert response.status_code == 400, response.text
    assert ai.provider.paths == []
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(0,)]


async def test_search_results_that_cannot_be_read_are_not_found_before_admission(ai):
    """#986: as with the chat's own strategy, none of the results readable any more is 404, not a
    charged answer from no passages."""
    path, body, headers = await chat_request(ai, "search_chat")

    response = await ai.client.post(path, json={**body, "strategy": "agent", "chunk_ids": [str(UUID(int=1))]},
                                    headers=headers)

    assert response.status_code == 404, response.text
    assert ai.provider.paths == []
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(0,)]


async def test_the_scope_is_checked_before_the_strategy(ai):
    """An outsider gets the scope's 404 whatever strategy it names, so it learns nothing from it."""
    path, body, headers = await chat_request(ai, "collection_chat")
    outside = path.replace(str(documents.COLLECTION), str(documents.DOCUMENT))

    known = await ai.client.post(outside, json={**body, "strategy": "agent"}, headers=headers)
    unknown = await ai.client.post(outside, json={**body, "strategy": "nonexistent"}, headers=headers)

    assert (known.status_code, unknown.status_code) == (404, 404)
    assert ai.provider.paths == []


async def test_a_focused_document_question_uses_the_chat_own_strategy(ai):
    """A question about the user's selection is answered by the document chat itself (#986), which
    reads the selection: the end event names no configuration."""
    path, body, headers = await chat_request(ai, "document_chat")
    chunks = ai.app.dependency_overrides[get_documents]()

    async def read_chunk_orders(document_id, chunk_ids):
        return {chunk.id: chunk.order for chunk in chunks._chunks if chunk.id in chunk_ids}

    chunks.read_chunk_orders = read_chunk_orders
    focus = {"kind": "selection", "chunk_id": str(chunks._chunks[0].id), "start": 0, "end": 3}

    response = await ai.client.post(path, json={**body, "strategy": "agent", "focus": focus}, headers=headers)

    assert response.status_code == 200, response.text
    end = json.loads(response.text.splitlines()[-1])
    assert (end["strategy"], end["focus"]) == (None, "selection")
    assert ai.rows("SELECT feature FROM llm_quota_operation") == [("context_chat",)]


async def test_search_chat_streams_for_a_guest_about_the_chosen_results_and_is_settled(ai):
    hits = [hit("Jan Novák byl kronikář."), hit("Obec měla školu."), hit("Jiný odstavec.")]
    ai.app.dependency_overrides[get_search_backends] = lambda: search_backends(FakeChunks(hits))

    def broken_summarizer():
        raise RuntimeError("search_summarizer.yaml is broken")

    # A question never loads the search summarizer (#651): a broken summary config cannot fail it.
    ai.app.dependency_overrides[get_summarizer_loader] = lambda: broken_summarizer
    body = {"question": "Kdo psal kroniku?", "history": [], "chunk_ids": [str(hits[2].id), str(hits[0].id)],
            "criteria": {"text_query": "kronika"}}
    guest = await ai.guest()

    answered = await ai.client.post("/api/search/chat", json=body)
    gone = await ai.client.post("/api/search/chat", json={**body, "chunk_ids": [str(UUID(int=1))]})
    private = await ai.client.post("/api/search/chat", json={**body, "user_collection_id": str(SPAN_COLLECTION)})
    await ai.exhaust(guest)
    refused = await ai.client.post("/api/search/chat", json=body)

    assert answered.status_code == 200, answered.text
    events = [json.loads(line) for line in answered.text.splitlines()]
    assert "".join(e["text"] for e in events if e["event"] == "delta") == "Fake summary of 2 passage(s); last [doc2]."
    assert [(s["citation"], s["chunk_id"]) for s in events[-2]["sources"]] == [(2, str(hits[0].id))]
    assert events[-1] == {"event": "end", "coverage": "all", "used_chunks": 2, "total_chunks": 2, "retrieval": None,
                          "focus": None, "facts": [], "strategy": None}
    assert (gone.status_code, private.status_code) == (404, 401)
    assert_refused(refused, "guest")
    assert len(ai.provider.paths) == 1
    assert ai.rows("SELECT status FROM llm_quota_operation WHERE feature = 'context_chat'") == [("settled",)]


async def test_a_search_summary_streams_for_a_guest_as_its_own_operation(ai):
    # #651: the Search chat route makes the results summary of the chosen results.
    hits = [hit("Jan Novák byl kronikář."), hit("Obec měla školu."), hit("Jiný odstavec.")]
    ai.app.dependency_overrides[get_search_backends] = lambda: search_backends(FakeChunks(hits))
    body = {"summarize": "detailed", "chunk_ids": [str(hits[2].id), str(hits[0].id)],
            "criteria": {"text_query": "kronika"}}
    guest = await ai.guest()

    summarized = await ai.client.post("/api/search/chat", json=body)
    await ai.exhaust(guest)
    refused = await ai.client.post("/api/search/chat", json=body)

    assert summarized.status_code == 200, summarized.text
    events = [json.loads(line) for line in summarized.text.splitlines()]
    assert "".join(e["text"] for e in events if e["event"] == "delta") == "Fake summary of 2 passage(s); last [doc2]."
    assert [(s["citation"], s["chunk_id"]) for s in events[-2]["sources"]] == [(2, str(hits[0].id))]
    assert_refused(refused, "guest")
    assert len(ai.provider.paths) == 1
    assert ai.rows("SELECT feature, status FROM llm_quota_operation WHERE feature != 'test'") \
        == [("search_summary", "settled")]


def test_ai_routes_declare_the_429_and_search_does_not(openapi_schema):
    paths = openapi_schema["paths"]

    for path in ("/api/rag/chat", "/api/rag/explain", "/api/question",
                 "/api/ai/discuss_span", "/api/ai/discuss_annotations", "/api/ai/check_annotations",
                 "/api/ai/suggest_spans/thorough", "/api/ai/suggest_spans/optimized",
                 "/api/ai/suggest_spans/selection",
                 "/api/user_collections/{collection_id}/documents/{document_id}/chat",
                 "/api/documents/{document_id}/chat", "/api/search/chat"):
        refused = paths[path]["post"]["responses"]["429"]
        assert refused["content"]["application/json"]["schema"]["$ref"].endswith("/QuotaExhaustedResponse")
        assert "Retry-After" in refused["headers"]
    assert "429" not in paths["/api/search"]["post"]["responses"]


def suggestion_world(user_id: str) -> suggestion_fakes.World:
    """One-chunk document in a collection owned by ``user_id``."""
    world = suggestion_fakes.World("Jan Novák")

    async def read_access_record(collection_id):
        return (UUID(user_id), set()) if collection_id == suggestion_fakes.COLLECTION else None

    world.read_access_record = read_access_record
    return world


def suggestion_bodies(world) -> dict[str, dict]:
    document = {"collection_id": str(suggestion_fakes.COLLECTION), "document_id": str(suggestion_fakes.DOCUMENT),
                "tag_ids": [str(suggestion_fakes.PERSON)]}
    selection = {**document, "chunk_ids": [str(world.chunks[0].id)], "selection_start": 0, "selection_end": 3}
    return {"thorough": document, "optimized": document, "selection": selection}


def use_suggestion_fakes(ai, world, provider) -> None:
    ai.app.dependency_overrides[get_annotation_store] = lambda: world.store()
    ai.app.dependency_overrides[get_topicer] = lambda: provider


@pytest.mark.parametrize("mode", ["thorough", "optimized", "selection"])
async def test_suggestions_are_refused_before_streaming_for_an_exhausted_account(ai, mode):
    account, headers = await ai.account()
    world = suggestion_world(account.id)
    provider = suggestion_fakes.FakeProvider(world)
    use_suggestion_fakes(ai, world, provider)
    await ai.exhaust(account)

    response = await ai.client.post(f"/api/ai/suggest_spans/{mode}", json=suggestion_bodies(world)[mode],
                                    headers=headers)

    assert_refused(response, "account")
    assert provider.calls == [] and world.log == []


@ASGI_SPECS
@pytest.mark.parametrize("mode", ["thorough", "optimized", "selection"])
async def test_a_suggestion_run_left_before_its_stream_starts_releases_its_reservation(ai, mode, spec_version):
    account, headers = await ai.account()
    world = suggestion_world(account.id)
    provider = suggestion_fakes.FakeProvider(world)
    use_suggestion_fakes(ai, world, provider)

    sent = await post_and_leave(ai.app, f"/api/ai/suggest_spans/{mode}", suggestion_bodies(world)[mode], headers,
                                spec_version=spec_version)

    assert not any(m["type"] == "http.response.body" and m.get("body") for m in sent)
    assert provider.calls == [] and world.log == []
    assert ai.rows("SELECT feature, status, charged_micro_usd FROM llm_quota_operation") \
        == [(f"topicer_{mode}", "settled", 0)]
    status = await ai.status(headers)
    assert (status["reserved_usd"], status["charged_usd"]) == (0, 0)


async def test_suggestion_access_is_checked_before_admission(ai):
    account, headers = await ai.account()
    world = suggestion_world(str(suggestion_fakes.OTHER.id))  # someone else's collection
    provider = suggestion_fakes.FakeProvider(world)
    use_suggestion_fakes(ai, world, provider)

    response = await ai.client.post("/api/ai/suggest_spans/thorough", json=suggestion_bodies(world)["thorough"],
                                    headers=headers)

    assert response.status_code == 404
    assert ai.rows("SELECT count(*) FROM llm_quota_operation") == [(0,)]


async def test_a_suggestion_run_settles_each_chunk_on_the_account(ai):
    account, headers = await ai.account()
    world = suggestion_world(account.id)
    provider = suggestion_fakes.FakeProvider(world, {"Jan Novák": [suggestion_fakes.proposal(
        suggestion_fakes.PERSON, 0, 3)]})  # no reported usage: charged the reservation
    use_suggestion_fakes(ai, world, provider)

    response = await ai.client.post("/api/ai/suggest_spans/thorough", json=suggestion_bodies(world)["thorough"],
                                    headers=headers)

    end = json.loads(response.text.splitlines()[-1])
    assert (end["event"], end["outcome"], end["units_processed"], end["stop_reason"]) == ("end", "complete", 1, None)
    assert ai.rows("SELECT feature, status FROM llm_quota_operation") == [("topicer_thorough", "settled")]
    status = await ai.status(headers)
    assert (status["reserved_usd"], status["charged_usd"]) == (0, 0.005)


async def test_document_stats_carry_the_optimized_chunk_limit(ai):
    account, headers = await ai.account()
    collections, _ = summary_stores(account.id)

    async def read_document_stats(collection_id, document_id):
        return DocumentStats(document_id=str(document_id), collection_id=str(collection_id), chunks_in_collection=2,
                             total_chunks=3, annotations_count=0, distinct_tags_count=0)

    collections.read_document_stats = read_document_stats
    ai.app.dependency_overrides[get_user_collections] = lambda: collections

    response = await ai.client.get(f"/api/user_collections/{documents.COLLECTION}/documents/{documents.DOCUMENT}"
                                   "/stats", headers=headers)

    assert response.status_code == 200, response.text
    assert (response.json()["chunks_in_collection"], response.json()["ai_max_chunks_per_tag"]) == (2, 40)


# ── Topicer configurations (#189) ──────────────────────────────────────────


async def test_topicer_configs_are_listed_with_the_default_for_accounts_only(ai):
    _, headers = await ai.account()
    ai.app.dependency_overrides[get_topicer] = lambda: suggestion_fakes.FakeProvider(suggestion_fakes.World())

    listed = await ai.client.get("/api/ai/topicer_configs", headers=headers)
    anonymous = await ai.client.get("/api/ai/topicer_configs")

    assert listed.status_code == 200
    assert listed.json() == {"configs": ["fake-config", "fake-other"], "default_config": "fake-config"}
    assert anonymous.status_code == 401


async def test_unavailable_topicer_configs_are_503(ai):
    _, headers = await ai.account()
    provider = suggestion_fakes.FakeProvider(suggestion_fakes.World(), configs=TopicerError("ConnectError"))
    ai.app.dependency_overrides[get_topicer] = lambda: provider

    response = await ai.client.get("/api/ai/topicer_configs", headers=headers)

    assert response.status_code == 503


@pytest.mark.parametrize("mode", ["thorough", "optimized", "selection"])
async def test_a_suggestion_request_naming_an_unknown_configuration_is_400(ai, mode):
    account, headers = await ai.account()
    world = suggestion_world(account.id)
    provider = suggestion_fakes.FakeProvider(world)
    use_suggestion_fakes(ai, world, provider)

    response = await ai.client.post(f"/api/ai/suggest_spans/{mode}", headers=headers,
                                    json={**suggestion_bodies(world)[mode], "config_name": "unknown"})

    assert response.status_code == 400
    assert provider.calls == []


@pytest.mark.parametrize("quota_exhausted", [False, True],
                         ids=["available-quota", "exhausted-quota"])
@pytest.mark.parametrize(("field", "empty", "expected"), [
    ("chunk_ids", [], "Cannot explain this selection because no sources are available."),
    ("selected_text", "", "Cannot explain because no text was selected."),
    ("answer", "", "Cannot explain this selection because the answer is empty."),
])
async def test_empty_adaptive_explanation_succeeds_without_using_daily_allowance(
        ai, quota_exhausted, field, empty, expected):

    principal = await ai.guest()
    if quota_exhausted:
        await ai.exhaust(principal)

    status_before = await ai.status()
    operations_before = ai.rows(
        "SELECT feature, status FROM llm_quota_operation"
    )
    calls_before = ai.rows("SELECT count(*) FROM llm_quota_call")

    path, request = GUEST_ROUTES["explain"]
    response = await ai.client.post(path, json={**request, field: empty})

    assert (response.status_code, response.json()["explanation"]) == (200, expected)
    assert ai.provider.paths == []
    assert ai.rows(
        "SELECT feature, status FROM llm_quota_operation"
    ) == operations_before
    assert ai.rows("SELECT count(*) FROM llm_quota_call") == calls_before

    status_after = await ai.status()
    for amount in ("used_usd", "charged_usd", "reserved_usd"):
        assert status_after[amount] == status_before[amount]
