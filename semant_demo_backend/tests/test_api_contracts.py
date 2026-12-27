"""API models (#208): one OpenAPI component per concept and representative serialization.

The OpenAPI document is built without connecting to any service. Response serialization
goes through the real routes with stand-in repositories, so ``response_model`` and
``response_model_exclude_none`` are applied as in production.
"""
from datetime import datetime, timezone
from uuid import UUID

from asgi_lifespan import LifespanManager
import pytest
from httpx import ASGITransport, AsyncClient

from semant_demo.config import MAX_PASSAGES_LIMIT, MAX_QUERY_RESULTS
from semant_demo.features.documents.criteria import NumberRange
from semant_demo.features.search.schemas import SearchRequest, SearchResponse, SearchResultChunk
from semant_demo.features.summarization.schemas import QuestionRequest
from semant_demo.main import create_app
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.search.vectors import SearchVector, SearchVectors
from semant_demo.routes.dependencies import get_documents, get_search_backends
from semant_demo.features.documents.schemas import DocumentChunk, Document, DocumentBrowse
from tests.app_support import make_test_config, offline_weaviate

DOC = UUID("5e3a0000-0000-4000-8000-00000000d002")
CHUNK = UUID("5e3a0000-0000-4000-8000-0000000d2c01")
PAGE = UUID("5e3a0000-0000-4000-8000-0000000d2f01")

# Properties as the store returns them: author is text[], url a uuid, dateIssued a datetime.
STORED = {
    "title": "Dopisy z Prahy", "author": ["Karel Pisatel", "Marie Pisatelová"], "yearIssued": 1902,
    "dateIssued": datetime(1902, 5, 1, tzinfo=timezone.utc), "url": PAGE, "partNumber": "2",
    "public": True, "editors": [],
}


def _ref(schema: dict) -> str:
    return schema["$ref"].rsplit("/", 1)[1]


def test_each_api_model_is_one_component(openapi_schema):
    components = openapi_schema["components"]["schemas"]

    # Name clashes give module-path names; differing request/response variants -Input/-Output.
    assert [name for name in components if "__" in name or name.endswith(("-Input", "-Output"))] == []


def test_every_document_read_uses_the_document_component(openapi_schema):
    schema = openapi_schema
    components = schema["components"]["schemas"]

    assert _ref(components["DocumentBrowse"]["properties"]["items"]["items"]) == "Document"
    assert _ref(components["DocumentDetail"]["properties"]["document"]) == "Document"
    assert _ref(components["SearchResultChunk"]["properties"]["document_object"]) == "Document"
    response = schema["paths"]["/api/document/{document_id}"]["get"]["responses"]["200"]
    assert _ref(response["content"]["application/json"]["schema"]) == "Document"
    assert components["Document"]["properties"]["author"]["anyOf"][0] == {"type": "array", "items": {"type": "string"}}


def test_chunk_projections_keep_their_names_and_wire_properties(openapi_schema):
    """#284: each chunk read has its own owner-named component; renaming kept the wire fields.
    #541 added the optional ``layoutStart`` to the corpus and collection chunks."""
    schema = openapi_schema
    components = schema["components"]["schemas"]
    stored = {"id", "text", "start_page_id", "from_page", "to_page", "document", "title", "end_paragraph",
              "language", "order", "layoutStart", "ner_P", "ner_T", "ner_A", "ner_G", "ner_I", "ner_M", "ner_O"}

    assert {"TextChunk", "Chunk", "TextChunkWithDocument", "DocumentDetailTextChunkWithUserCollectionInfo"}.isdisjoint(components)
    assert set(components["DocumentChunk"]["properties"]) == stored
    assert set(components["DocumentViewChunk"]["properties"]) == stored | {"in_user_collection"}
    assert set(components["SearchResultChunk"]["properties"]) == stored | {
        "query_title", "query_summary", "summary", "document_object", "metadata", "origin", "text_joins", "entities"}
    assert set(components["CollectionChunk"]["properties"]) == {
        "id", "text", "start_page_id", "from_page", "to_page", "end_paragraph", "title", "language", "order",
        "in_collection", "layoutStart"}
    assert _ref(components["DocumentDetail"]["properties"]["chunks"]["items"]) == "DocumentViewChunk"
    assert _ref(components["DocumentChunkWindow"]["properties"]["chunks"]["items"]) == "DocumentChunk"
    assert _ref(components["SearchResponse"]["properties"]["results"]["items"]) == "SearchResultChunk"
    collection_chunks = schema["paths"]["/api/user_collections/{collection_id}/documents/{document_id}/chunks"]["get"]
    assert _ref(collection_chunks["responses"]["200"]["content"]["application/json"]["schema"]["items"]) == "CollectionChunk"


class _Documents:
    async def is_public(self, document_id):
        return document_id == DOC  # the stored document is public; any other is not readable

    async def read(self, document_id):
        return Document(id=document_id, **STORED)

    async def browse(self, **kwargs):
        return DocumentBrowse(items=[Document(id=DOC, **STORED)], has_more=False, total_count=1)

    async def count_chunks(self, document_id):
        return 3 if document_id == DOC else 0

    async def read_chunk(self, chunk_id):
        return _hit_chunk() if chunk_id == CHUNK else None

    async def read_adjacent_chunks(self, document_id, order, direction, limit):
        return []


USER_COLLECTION_ROUTES = {
    ("get", "/api/user_collections"),
    ("post", "/api/user_collections"),
    ("get", "/api/user_collections/{collection_id}"),
    ("patch", "/api/user_collections/{collection_id}"),
    ("delete", "/api/user_collections/{collection_id}"),
    ("patch", "/api/user_collections/{collection_id}/owner"),
    ("post", "/api/user_collections/{collection_id}/share"),
    ("delete", "/api/user_collections/{collection_id}/share/{user_id}"),
    ("get", "/api/user_collections/{collection_id}/members"),
    ("get", "/api/user_collections/{collection_id}/people"),
    ("get", "/api/user_collections/{collection_id}/stats"),
    ("get", "/api/user_collections/{collection_id}/tags"),
    ("get", "/api/user_collections/{collection_id}/annotations"),
    ("get", "/api/user_collections/{collection_id}/annotations/documents"),
    ("get", "/api/user_collections/{collection_id}/annotations/counts"),
    ("post", "/api/user_collections/{collection_id}/annotations/facets"),
    ("post", "/api/user_collections/{collection_id}/annotations/crosstab"),
    ("post", "/api/user_collections/{collection_id}/annotations/compare"),
    ("post", "/api/user_collections/{collection_id}/annotations/compare/ids"),
    ("post", "/api/user_collections/{collection_id}/annotations/query"),
    ("post", "/api/user_collections/{collection_id}/annotations/ids"),
    ("post", "/api/user_collections/{collection_id}/annotations/export"),
    ("post", "/api/user_collections/{collection_id}/annotations/review"),
    ("post", "/api/user_collections/{collection_id}/annotations/restore"),
    ("get", "/api/user_collections/{collection_id}/attributes"),
    ("post", "/api/user_collections/{collection_id}/attributes"),
    ("patch", "/api/user_collections/{collection_id}/attributes/{attribute_id}"),
    ("delete", "/api/user_collections/{collection_id}/attributes/{attribute_id}"),
    ("post", "/api/user_collections/{collection_id}/attributes/{attribute_id}/values"),
    ("patch", "/api/user_collections/{collection_id}/attributes/{attribute_id}/values/{value_id}"),
    ("delete", "/api/user_collections/{collection_id}/attributes/{attribute_id}/values/{value_id}"),
    ("post", "/api/user_collections/{collection_id}/annotations/attributes/assign"),
    ("get", "/api/user_collections/{collection_id}/annotations/{annotation_id}/attribute-changes"),
    ("get", "/api/user_collections/{collection_id}/saved-selections"),
    ("post", "/api/user_collections/{collection_id}/saved-selections"),
    ("patch", "/api/user_collections/{collection_id}/saved-selections/{selection_id}"),
    ("delete", "/api/user_collections/{collection_id}/saved-selections/{selection_id}"),
    ("get", "/api/user_collections/{collection_id}/saved-selections/{selection_id}/members"),
    ("get", "/api/user_collections/{collection_id}/saved-selections/{selection_id}/annotations"),
    ("post", "/api/user_collections/{collection_id}/chunks/{chunk_id}"),
    ("delete", "/api/user_collections/{collection_id}/chunks/{chunk_id}"),
    ("get", "/api/user_collections/{collection_id}/documents"),
    ("post", "/api/user_collections/{collection_id}/text_documents"),
    ("get", "/api/user_collections/{collection_id}/documents/{document_id}"),
    ("post", "/api/user_collections/{collection_id}/documents/{document_id}"),
    ("delete", "/api/user_collections/{collection_id}/documents/{document_id}"),
    ("post", "/api/user_collections/{collection_id}/chat"),
    ("post", "/api/user_collections/{collection_id}/documents/{document_id}/chat"),
    ("get", "/api/user_collections/{collection_id}/documents/{document_id}/stats"),
    ("get", "/api/user_collections/{collection_id}/documents/{document_id}/chunks"),
    ("get", "/api/user_collections/{collection_id}/documents/{document_id}/chunks/range"),
    ("get", "/api/user_collections/{collection_id}/documents/{document_id}/chunks/neighbour"),
}


def test_a_chunk_stored_without_end_paragraph_reads_as_ending_a_paragraph():
    """#798: ``chunk_ingest`` takes ``end_paragraph`` as optional, so the store returns None for
    a chunk imported without it; every corpus chunk read (search, window, page) must still answer."""
    stored = {"id": CHUNK, "text": "Text", "document": DOC, "order": 0, "end_paragraph": None}

    assert DocumentChunk(**stored).end_paragraph is True
    assert SearchResultChunk(**stored, document_object=Document(id=DOC)).end_paragraph is True
    assert DocumentChunk(**{**stored, "end_paragraph": False}).end_paragraph is False


def test_collection_routes_are_one_route_family(openapi_schema):
    """#287: collection-scoped routes live under /api/user_collections only; old aliases are gone."""
    paths = openapi_schema["paths"]
    routes = {(method, path) for path, operations in paths.items() for method in operations}

    assert {r for r in routes if r[1].startswith("/api/user_collections")} == USER_COLLECTION_ROUTES
    assert [path for path in paths if "{collection_id}" in path and not path.startswith("/api/user_collections/")] == []
    assert [path for path in paths if path.startswith(("/api/collections", "/api/user_collection/"))] == []


def _hit_chunk() -> DocumentChunk:
    return DocumentChunk(id=CHUNK, text="Milá Marie, píši Ti z Prahy.", start_page_id=PAGE, from_page=1, to_page=1,
                     document=DOC, order=0)


async def test_document_responses_serialize_stored_properties(tmp_path):
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _Documents
    expected = {
        "id": str(DOC), "title": "Dopisy z Prahy", "author": ["Karel Pisatel", "Marie Pisatelová"],
        "yearIssued": 1902, "dateIssued": "1902-05-01T00:00:00Z", "url": str(PAGE), "partNumber": "2",
        "public": True, "editors": [],
    }

    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        document = await client.get(f"/api/document/{DOC}")
        browse = await client.get("/api/documents/browse")

    assert document.status_code == 200, document.text
    assert document.json() == expected  # absent properties stay absent
    assert browse.json()["items"] == [expected]


def test_chunk_count_keeps_its_public_contract(openapi_schema):
    # Moved from the Collections router to the Documents feature in #210.
    operation = openapi_schema["paths"]["/api/documents/{document_id}/chunks/count"]

    assert list(operation) == ["get"]
    assert operation["get"]["operationId"] == "count_document_chunks_api_documents__document_id__chunks_count_get"
    # An optional login and collection (#279): a document that is not public counts through its collection.
    assert [(p["name"], p["required"]) for p in operation["get"]["parameters"]] == [
        ("document_id", True), ("collection_id", False)]
    assert operation["get"]["responses"]["200"]["content"]["application/json"]["schema"] == \
        {"type": "integer", "title": "Response Count Document Chunks Api Documents  Document Id  Chunks Count Get"}


async def test_chunk_count_is_answered_anonymously(tmp_path):
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _Documents

    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        count = await client.get(f"/api/documents/{DOC}/chunks/count")
        malformed = await client.get("/api/documents/not-a-uuid/chunks/count")

    assert (count.status_code, count.json()) == (200, 3)
    assert malformed.status_code == 404


async def test_chunk_window_is_answered_anonymously_and_bounded(tmp_path):
    # #244: the search page shows a hit in its document context without a login.
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _Documents
    path = f"/api/documents/{DOC}/chunks/{CHUNK}/window"

    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        window = await client.get(path, params={"before": 2, "after": 2})
        too_wide = await client.get(path, params={"before": 51})
        unknown = await client.get(f"/api/documents/{DOC}/chunks/{PAGE}/window")

    assert window.status_code == 200, window.text
    body = window.json()
    assert ([c["id"] for c in body["chunks"]], body["anchor_chunk_id"]) == ([str(CHUNK)], str(CHUNK))
    assert (body["has_before"], body["has_after"], body["total_chunks"]) == (False, False, 3)
    assert body["document"]["title"] == "Dopisy z Prahy"
    assert too_wide.status_code == 422
    assert unknown.status_code == 404


async def test_adjacent_chunks_are_answered_anonymously_and_validated(tmp_path):
    # #244: extending a passage reads only the neighbours.
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _Documents
    path = f"/api/documents/{DOC}/chunks/{CHUNK}/adjacent"

    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        adjacent = await client.get(path, params={"direction": "after", "limit": 5})
        sideways = await client.get(path, params={"direction": "sideways"})
        too_many = await client.get(path, params={"direction": "before", "limit": 51})

    assert (adjacent.status_code, adjacent.json()) == (200, {"chunks": [], "has_more": False})
    assert (sideways.status_code, too_many.status_code) == (422, 422)


def test_search_response_is_accepted_back_as_question_input():
    # POST /api/question takes a search response; both directions are one model.
    hit = SearchResultChunk(
        id=CHUNK, text="Milá Marie, píši Ti z Prahy.", start_page_id=PAGE, from_page=1, to_page=1,
        document=DOC, order=0, document_object=Document(id=DOC, library="mzk", **STORED))
    response = SearchResponse(
        results=[hit], search_request=SearchRequest(query="Praha"),
        time_spent=0.1, search_log=[])

    wire = response.model_dump(mode="json")
    again = QuestionRequest.model_validate({"question_text": "?", "search_response": wire}).search_response

    assert wire["results"][0]["document_object"]["author"] == ["Karel Pisatel", "Marie Pisatelová"]
    assert again.model_dump(mode="json") == wire


def test_search_hit_classifications_are_optional_and_round_trip(openapi_schema):
    hit_schema = openapi_schema["components"]["schemas"]["SearchResultChunk"]
    assert "metadata" not in hit_schema.get("required", [])
    assert hit_schema["properties"]["metadata"]["additionalProperties"] == {"type": "array", "items": {"type": "string"}}

    hit = SearchResultChunk(
        id=CHUNK, text="Milá Marie.", start_page_id=PAGE, from_page=1, to_page=1, document=DOC, order=0,
        document_object=Document(id=DOC, **STORED), metadata={"style": ["informal", "literary"]})
    wire = hit.model_dump(mode="json")
    assert SearchResultChunk.model_validate(wire).metadata == {"style": ["informal", "literary"]}

    # A client that does not know the field (e.g. an older search page posting results back).
    del wire["metadata"]
    assert SearchResultChunk.model_validate(wire).metadata == {}


class _RecordingDocuments(_Documents):
    calls: list[dict] = []

    async def browse(self, **kwargs):
        self.calls.append(kwargs)
        return await super().browse(**kwargs)


async def _browse(tmp_path, params):
    _RecordingDocuments.calls = []
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _RecordingDocuments
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.get("/api/documents/browse", params=params)


async def test_browse_applies_chunk_filters_per_dimension(tmp_path):
    response = await _browse(tmp_path, [("chunk_languages", "CES"), ("chunk_classifications", "complexity:easy"),
                                        ("chunk_classifications", "complexity:moderate"), ("year_min", "1900")])

    assert response.status_code == 200, response.text
    [call] = _RecordingDocuments.calls
    year, language, complexity = call["conditions"]
    assert year == NumberRange("yearIssued", 1900, None)
    assert (language.prop, language.values) == ("chunk_language", ("ces",))  # the configured spelling
    assert (complexity.prop, complexity.values) == ("chunk_complexity", ("easy", "moderate"))


@pytest.mark.parametrize("params, message", [
    ({"chunk_languages": "Czech"}, "'Czech' is not a valid option for 'languages'"),
    ({"chunk_classifications": "emotion:calm"}, "'emotion' is not a configured classification"),
])
async def test_browse_rejects_unconfigured_chunk_filters(tmp_path, params, message):
    response = await _browse(tmp_path, params)

    assert response.status_code == 400, response.text
    assert message in response.json()["detail"]
    assert _RecordingDocuments.calls == []


@pytest.mark.parametrize("params, field", [
    ({"chunk_classifications": "complexity"}, "chunk_classifications"),
    ({"chunk_classifications": ":easy"}, "chunk_classifications"),
    ({"chunk_languages": " "}, "chunk_languages"),
])
async def test_browse_rejects_malformed_chunk_filters(tmp_path, params, field):
    response = await _browse(tmp_path, params)

    assert response.status_code == 422, response.text
    assert response.json()["detail"][0]["loc"][:2] == ["query", field]
    assert _RecordingDocuments.calls == []


async def test_browse_without_chunk_filters_is_unchanged(tmp_path):
    response = await _browse(tmp_path, {"limit": 5})

    assert response.status_code == 200, response.text
    assert len(_RecordingDocuments.calls) == 1


def test_browse_documents_its_chunk_filter_parameters(openapi_schema):
    operation = openapi_schema["paths"]["/api/documents/browse"]["get"]
    parameters = {p["name"]: p for p in operation["parameters"]}

    assert parameters["chunk_languages"]["schema"]["type"] == "array"
    assert parameters["chunk_classifications"]["schema"]["type"] == "array"
    assert "<classification>:<value>" in operation["description"]


class _PassageChunks:
    """Three ranked hits; records the queries and the scopes of the reads."""
    queries: list = []
    reads: list = []
    hits = [SearchResultChunk(id=UUID(int=i + 1), text=f"Milá Marie {i}.", start_page_id=PAGE, from_page=1, to_page=1,
                              document=DOC, order=i, document_object=Document(id=DOC, **STORED)) for i in range(3)]

    async def ranked_ids(self, query):
        self.queries.append(query)
        return [h.id for h in self.hits[:query.limit]]

    async def read_hits(self, ids, scope):
        self.reads.append(scope)
        return [h for h in self.hits if h.id in ids]


async def _passages(tmp_path, body, path="/api/search/passages", **config):
    _PassageChunks.queries, _PassageChunks.reads = [], []
    app = create_app(make_test_config(tmp_path, **config), weaviate_connector=offline_weaviate)
    vectors = SearchVectors([SearchVector("main", "Main", "", "default", None)], default="main")
    app.dependency_overrides[get_search_backends] = lambda: SearchBackends(
        chunks=_PassageChunks(), collections=None, vectors=vectors)
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post(path, json=body)


async def test_passages_answer_a_page_with_its_coverage_anonymously(tmp_path):
    response = await _passages(tmp_path, {"criteria": {"text_query": "Marie", "chunk_filters": {"languages": ["CES"]}},
                                          "type": "text", "limit": 1}, SEARCH_PASSAGES_LIMIT="2")

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["text"] for item in body["items"]] == ["Milá Marie 0."]
    assert body["items"][0]["document_object"]["title"] == "Dopisy z Prahy"
    # The limit of 2 cut the three matches: bounded; the first page is one of the two ranked.
    assert body["ranked_ids"] == [str(UUID(int=1)), str(UUID(int=2))]
    assert {k: body[k] for k in ("read_count", "retrieval_limit", "bounded", "total_count")} == {
        "read_count": 1, "retrieval_limit": 2, "bounded": True, "total_count": None}
    assert body["criteria"]["chunk_filters"] == {"languages": ["ces"], "classifications": {}, "entities": []}
    assert body["vector"] is None


@pytest.mark.parametrize("body, status", [
    ({"criteria": {"text_query": " "}}, 422),                                       # filter-only is deferred
    ({"criteria": {"document_filters": {"year_min": 1900}}}, 422),
    ({"criteria": {"text_query": "Marie"}, "limit": 101}, 422),                     # page size
    ({"criteria": {"text_query": "Marie"}, "limit": 0}, 422),
    ({"criteria": {"text_query": "Marie"}, "offset": 20}, 422),                     # pages are read by id (#611)
    ({"criteria": {"text_query": "Marie"}, "query": "Marie"}, 422),                 # not the /api/search request
    ({"criteria": {"text_query": "Marie", "chunk_filters": {"languages": ["Czech"]}}}, 400),
])
async def test_invalid_passage_requests_are_refused_before_retrieval(tmp_path, body, status):
    response = await _passages(tmp_path, {"type": "text", **body})

    assert response.status_code == status, response.text
    assert _PassageChunks.queries == []


class _LegacySearchChunks(_PassageChunks):
    async def search(self, query):
        self.queries.append(query)
        return list(self.hits[:query.limit])


async def _legacy_search(tmp_path, body, **config):
    _PassageChunks.queries = []
    app = create_app(make_test_config(tmp_path, **config), weaviate_connector=offline_weaviate)
    vectors = SearchVectors([SearchVector("main", "Main", "", "default", None)], default="main")
    app.dependency_overrides[get_search_backends] = lambda: SearchBackends(
        chunks=_LegacySearchChunks(), collections=None, vectors=vectors)
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/api/search", json={
            "query": "Marie", "type": "text", "search_title_generate": False, "search_summary_generate": False,
            "search_results_summary_generate": False, **body})


@pytest.mark.parametrize("legacy", [
    {"tag_uuids": [str(UUID(int=7))], "positive": True, "automatic": True},
    {"tag_uuids": [str(UUID(int=7))], "positive": False, "automatic": False},
    {"tag_uuids": [], "positive": True, "automatic": False},
    {"tag_uuids": [], "positive": False, "automatic": True},
])
async def test_legacy_search_with_an_active_tag_filter_is_refused(tmp_path, legacy):
    # Tag-filtered search was removed (#733): an old client must not get unfiltered results.
    response = await _legacy_search(tmp_path, legacy)

    assert response.status_code == 422, response.text
    assert "no longer supported" in response.text
    assert _PassageChunks.queries == []


@pytest.mark.parametrize("legacy", [{}, {"tag_uuids": [], "positive": False, "automatic": False}])
async def test_ordinary_search_answers_with_or_without_the_former_no_op_tag_fields(tmp_path, legacy):
    response = await _legacy_search(tmp_path, legacy)

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["results"]) == 3 and len(_PassageChunks.queries) == 1
    assert not {"tag_uuids", "positive", "automatic"} & body["search_request"].keys()


def test_search_request_schema_no_longer_advertises_tag_filters():
    properties = SearchRequest.model_json_schema()["properties"]

    assert not {"tag_uuids", "positive", "automatic"} & properties.keys()
    assert "query" in properties


@pytest.mark.parametrize("value", ["0", "10000", "many"])
def test_the_passage_retrieval_limit_is_validated_at_startup(tmp_path, value):
    # 10000 is Weaviate's QUERY_MAXIMUM_RESULTS; a search ranks limit + 1 passages (#608 review).
    with pytest.raises(ValueError):
        make_test_config(tmp_path, SEARCH_PASSAGES_LIMIT=value)


def test_the_largest_passage_retrieval_limit_ranks_within_the_query_maximum(tmp_path):
    assert make_test_config(tmp_path, SEARCH_PASSAGES_LIMIT=str(MAX_PASSAGES_LIMIT)).SEARCH_PASSAGES_LIMIT == 9999


async def test_a_later_passage_page_is_read_by_id_without_ranking(tmp_path):
    ids = [str(UUID(int=3)), str(UUID(int=1))]
    response = await _passages(tmp_path, {"ids": ids, "criteria": {"text_query": "Marie",
                                                                   "chunk_filters": {"languages": ["CES"]}}},
                               path="/api/search/passages/read")

    assert response.status_code == 200, response.text
    assert [item["text"] for item in response.json()["items"]] == ["Milá Marie 0.", "Milá Marie 2."]
    assert _PassageChunks.queries == []
    [scope] = _PassageChunks.reads
    assert [(c.prop, c.values) for c in scope.chunk_conditions] == [("language", ("ces",))]


@pytest.mark.parametrize("body, status", [
    ({"ids": [], "criteria": {"text_query": "Marie"}}, 422),
    ({"ids": [str(UUID(int=i)) for i in range(101)], "criteria": {"text_query": "Marie"}}, 422),   # page size
    ({"ids": ["not-a-uuid"], "criteria": {"text_query": "Marie"}}, 422),
    ({"ids": [str(UUID(int=1))]}, 422),                                             # the search's criteria
    ({"ids": [str(UUID(int=1))], "criteria": {}, "vector": "main"}, 422),           # nothing is ranked
    ({"ids": [str(UUID(int=1))], "criteria": {"chunk_filters": {"languages": ["Czech"]}}}, 400),
])
async def test_invalid_passage_reads_are_refused_before_reading(tmp_path, body, status):
    response = await _passages(tmp_path, body, path="/api/search/passages/read")

    assert response.status_code == status, response.text
    assert _PassageChunks.reads == []


class _YearOrderedDocuments(_Documents):
    """``total`` matching documents in year order; records the browse calls."""
    calls: list[dict] = []
    total = 3

    async def browse_by_year(self, **kwargs):
        self.calls.append(kwargs)
        return DocumentBrowse(items=[Document(id=DOC, **STORED)], has_more=True, next_offset=1, total_count=self.total)

    # A text query (#607): d2 and d1 match by metadata; d5 is not eligible.
    async def count(self, collection_id=None, conditions=()):
        self.calls.append({"count": conditions})
        return 7

    async def metadata_ranked_ids(self, text, limit, collection_id=None, conditions=()):
        self.calls.append({"metadata": text, "limit": limit, "conditions": conditions})
        return [_doc(2), _doc(1)][:limit]

    async def read_eligible(self, document_ids, collection_id=None, conditions=(), include_restricted=False):
        self.calls.append({"read": list(document_ids), "conditions": conditions})
        return {d: Document(id=d, title=f"Document {d.int - 0xD0C0}") for d in document_ids if d != _doc(5)}


async def _documents(tmp_path, body, total=3, path="/api/search/documents", **config):
    _YearOrderedDocuments.calls, _YearOrderedDocuments.total = [], total
    _RankedChunks.queries, _RankedChunks.reads = [], []
    app = create_app(make_test_config(tmp_path, **config), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_documents] = _YearOrderedDocuments
    vectors = SearchVectors([SearchVector("main", "Main", "", "default", None)], default="main")
    app.dependency_overrides[get_search_backends] = lambda: SearchBackends(
        chunks=_RankedChunks(), collections=None, vectors=vectors)
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post(path, json=body)


def _doc(n: int) -> UUID:
    return UUID(int=0xD0C0 + n)


def _chunk(n: int) -> UUID:
    return UUID(int=0xC0C0 + n)


class _RankedChunks:
    """Chunk ranking of a text query (#607): (chunk, document) pairs, best first; records the
    queries and the scopes of the evidence reads."""
    queries: list = []
    reads: list = []
    # d1 ranks by c1 (c4 is its second chunk), d3 by c3, d4 by c5; c9 belongs to d1.
    pairs = [(_chunk(1), _doc(1)), (_chunk(3), _doc(3)), (_chunk(4), _doc(1)), (_chunk(5), _doc(4)),
             (_chunk(9), _doc(1))]

    async def ranked_documents(self, query):
        self.queries.append(query)
        return self.pairs[:query.limit]

    async def read_hits(self, ids, scope):
        self.reads.append((ids, scope))
        documents = {chunk: document for chunk, document in self.pairs}
        return [SearchResultChunk(id=i, text=f"Text\nof {i}", start_page_id=PAGE, from_page=1, to_page=1,
                                  document=documents[i], order=0, document_object=Document(id=documents[i]))
                for i in ids if i in documents]


async def test_documents_answer_a_page_of_the_whole_matching_population_anonymously(tmp_path):
    response = await _documents(tmp_path, {"criteria": {"document_filters": {"year_min": 1900},
                                                        "chunk_filters": {"languages": ["CES"]}}, "limit": 1})

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["document"]["title"] for item in body["items"]] == ["Dopisy z Prahy"]
    assert (body["items"][0]["match"], body["items"][0]["chunk"]) == (None, None)
    assert {k: body[k] for k in ("offset", "next_offset", "total_count", "eligible_count", "retrieval_limit",
                                 "bounded", "order", "ranked", "retrieval")} == {
        "offset": 0, "next_offset": 1, "total_count": 3, "eligible_count": 3, "retrieval_limit": MAX_QUERY_RESULTS,
        "bounded": False, "order": "year_asc", "ranked": None, "retrieval": None}
    assert body["criteria"]["chunk_filters"] == {"languages": ["ces"], "classifications": {}, "entities": []}  # configured spelling
    [call] = _YearOrderedDocuments.calls
    assert (call["limit"], call["offset"], call["collection_id"]) == (1, 0, None)
    year, language = call["conditions"]
    assert year == NumberRange("yearIssued", 1900, None)
    assert (language.prop, language.values) == ("chunk_language", ("ces",))  # per dimension, from the summaries


@pytest.mark.parametrize("body, status", [
    ({"criteria": {"text_query": "Marie"}, "offset": 20}, 422),        # a ranking is read by id (#607)
    ({"criteria": {}, "limit": 101}, 422),                               # page size
    ({"criteria": {}, "limit": 0}, 422),
    ({"criteria": {}, "offset": -1}, 422),
    ({"criteria": {}, "offset": MAX_QUERY_RESULTS - 10, "limit": 20}, 400),  # past the engine cap
    ({"criteria": {}, "type": "keyword"}, 422),                          # not a search type
    ({"criteria": {"text_query": "Marie"}, "vector": "other"}, 400),     # not a configured vector
    ({"criteria": {"chunk_filters": {"languages": ["Czech"]}}}, 400),    # not configured
    ({"criteria": {"chunk_filters": {"classifications": {"emotion": ["calm"]}}}}, 400),
])
async def test_invalid_document_requests_are_refused_before_browsing(tmp_path, body, status):
    response = await _documents(tmp_path, body)

    assert response.status_code == status, response.text
    assert _YearOrderedDocuments.calls == []
    assert _RankedChunks.queries == []


async def test_more_matching_documents_than_the_engine_cap_are_counted_but_not_paged_past_it(tmp_path):
    response = await _documents(tmp_path, {"criteria": {}, "offset": MAX_QUERY_RESULTS - 20, "limit": 20}, total=25_000)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["total_count"], body["bounded"], body["next_offset"]) == (25_000, True, None)


async def test_a_text_query_ranks_metadata_matches_first_then_documents_by_their_best_chunk(tmp_path):
    response = await _documents(tmp_path, {"criteria": {"text_query": "Marie", "chunk_filters": {"languages": ["CES"]}},
                                           "type": "text", "limit": 2})

    assert response.status_code == 200, response.text
    body = response.json()
    # Metadata first (d2, d1), then by best chunk (d3, d4); d1 once, with its best chunk c1 as evidence.
    assert body["ranked"] == [
        {"id": str(_doc(2)), "match": "metadata", "chunk_id": None},
        {"id": str(_doc(1)), "match": "metadata", "chunk_id": str(_chunk(1))},
        {"id": str(_doc(3)), "match": "text", "chunk_id": str(_chunk(3))},
        {"id": str(_doc(4)), "match": "text", "chunk_id": str(_chunk(5))}]
    assert [(i["document"]["title"], i["match"], i["chunk"] and i["chunk"]["id"]) for i in body["items"]] == [
        ("Document 2", "metadata", None), ("Document 1", "metadata", str(_chunk(1)))]
    assert body["items"][1]["chunk"]["text"] == f"Text of {_chunk(1)}"  # display text
    assert {k: body[k] for k in ("read_count", "total_count", "eligible_count", "bounded", "order", "next_offset",
                                 "retrieval_limit")} == {
        "read_count": 2, "total_count": 4, "eligible_count": 7, "bounded": False, "order": "metadata_then_text",
        "next_offset": None, "retrieval_limit": 3000}
    assert body["retrieval"] == {"metadata_limit": 1000, "metadata_bounded": False, "chunk_limit": 2000,
                                 "chunk_bounded": False, "ranked_chunks": 5, "type": "text", "vector": None}

    # Eligibility restricts the chunk ranking itself, before its limit; the chunk filter applies per
    # dimension to the document's summary, never to the ranked chunk.
    [query] = _RankedChunks.queries
    assert (query.text, query.limit, query.chunk_conditions) == ("Marie", 2001, ())
    assert [(c.prop, c.values) for c in query.document_conditions] == [("chunk_language", ("ces",))]
    metadata = next(c for c in _YearOrderedDocuments.calls if "metadata" in c)
    assert (metadata["limit"], [c.prop for c in metadata["conditions"]]) == (1001, ["chunk_language"])
    [(read_ids, scope)] = _RankedChunks.reads
    assert read_ids == [_chunk(1)] and [c.prop for c in scope.document_conditions] == ["chunk_language"]


async def test_a_text_query_cut_by_a_retrieval_limit_reports_no_total(tmp_path):
    response = await _documents(tmp_path, {"criteria": {"text_query": "Marie"}, "type": "text"},
                                SEARCH_DOCUMENTS_CHUNK_LIMIT="2", SEARCH_DOCUMENTS_METADATA_LIMIT="1")

    assert response.status_code == 200, response.text
    body = response.json()
    # Metadata: d2 of two matches; chunks: c1 (d1), c3 (d3) of five.
    assert [(r["id"], r["match"]) for r in body["ranked"]] == [
        (str(_doc(2)), "metadata"), (str(_doc(1)), "text"), (str(_doc(3)), "text")]
    assert (body["bounded"], body["total_count"], body["retrieval_limit"]) == (True, None, 3)
    assert {k: body["retrieval"][k] for k in ("metadata_bounded", "chunk_bounded", "ranked_chunks")} == {
        "metadata_bounded": True, "chunk_bounded": True, "ranked_chunks": 2}


async def test_a_chunk_without_a_document_still_counts_towards_the_chunk_limit(tmp_path, monkeypatch):
    # Review of #617: the limit is judged by the raw hits. Three hits for a limit of 2, the second
    # without a document reference: one document links, but the limit cut the ranking.
    monkeypatch.setattr(_RankedChunks, "pairs", [(_chunk(1), _doc(1)), (_chunk(2), None), (_chunk(3), _doc(3))])
    response = await _documents(tmp_path, {"criteria": {"text_query": "Marie"}, "type": "text"},
                                SEARCH_DOCUMENTS_CHUNK_LIMIT="2")

    assert response.status_code == 200, response.text
    body = response.json()
    # Metadata d2, d1 (evidence c1); d3's c3 is the hit past the limit, so no document ranks by text.
    assert [(r["id"], r["match"], r["chunk_id"]) for r in body["ranked"]] == [
        (str(_doc(2)), "metadata", None), (str(_doc(1)), "metadata", str(_chunk(1)))]
    assert (body["bounded"], body["total_count"]) == (True, None)
    assert {k: body["retrieval"][k] for k in ("chunk_bounded", "ranked_chunks")} == {
        "chunk_bounded": True, "ranked_chunks": 2}


async def test_a_later_document_page_is_read_by_its_ranking_entries_without_ranking(tmp_path):
    ranked = [{"id": str(_doc(4)), "match": "text", "chunk_id": str(_chunk(5))},
              {"id": str(_doc(5)), "match": "text", "chunk_id": str(_chunk(3))},       # no longer eligible
              {"id": str(_doc(3)), "match": "text", "chunk_id": str(_chunk(9))},       # c9 is d1's chunk
              {"id": str(_doc(4)), "match": "metadata", "chunk_id": None}]            # repeated
    response = await _documents(tmp_path, {"ranked": ranked, "criteria": {"text_query": "Marie",
                                                                          "chunk_filters": {"languages": ["CES"]}}},
                                path="/api/search/documents/read")

    assert response.status_code == 200, response.text
    assert [(i["document"]["id"], i["match"], i["chunk"] and i["chunk"]["id"]) for i in response.json()["items"]] == [
        (str(_doc(4)), "text", str(_chunk(5))), (str(_doc(3)), "text", None)]
    assert _RankedChunks.queries == []
    read = next(c for c in _YearOrderedDocuments.calls if "read" in c)
    assert [c.prop for c in read["conditions"]] == ["chunk_language"]


@pytest.mark.parametrize("body, status", [
    ({"ranked": [], "criteria": {"text_query": "Marie"}}, 422),
    ({"ranked": [{"id": str(_doc(i)), "match": "text"} for i in range(101)], "criteria": {}}, 422),  # page size
    ({"ranked": [{"id": str(_doc(1)), "match": "title"}], "criteria": {}}, 422),
    ({"ranked": [{"id": str(_doc(1)), "match": "text"}]}, 422),                     # the search's criteria
    ({"ranked": [{"id": str(_doc(1)), "match": "text"}], "criteria": {}, "type": "text"}, 422),  # nothing is ranked
    ({"ranked": [{"id": str(_doc(1)), "match": "text"}], "criteria": {"chunk_filters": {"languages": ["Czech"]}}},
     400),
])
async def test_invalid_document_reads_are_refused_before_reading(tmp_path, body, status):
    response = await _documents(tmp_path, body, path="/api/search/documents/read")

    assert response.status_code == status, response.text
    assert _YearOrderedDocuments.calls == [] and _RankedChunks.reads == []


@pytest.mark.parametrize("name", ["SEARCH_DOCUMENTS_METADATA_LIMIT", "SEARCH_DOCUMENTS_CHUNK_LIMIT"])
@pytest.mark.parametrize("value", ["0", "10000", "many"])
def test_the_document_retrieval_limits_are_validated_at_startup(tmp_path, name, value):
    # A search reads limit + 1, within Weaviate's QUERY_MAXIMUM_RESULTS of 10000.
    with pytest.raises(ValueError):
        make_test_config(tmp_path, **{name: value})


# Hybrid weighting (#892): an omitted or null alpha is the configured SEARCH_HYBRID_ALPHA; an
# explicit one, 0 and 1 included, is used as given.
ALPHAS = [({}, 0.4), ({"hybrid_search_alpha": None}, 0.4), ({"hybrid_search_alpha": 0}, 0.0),
          ({"hybrid_search_alpha": 1}, 1.0), ({"hybrid_search_alpha": 0.6}, 0.6)]


@pytest.mark.parametrize("alpha, ranked_with", ALPHAS)
async def test_passages_rank_with_the_configured_or_the_requested_alpha(tmp_path, alpha, ranked_with):
    response = await _passages(tmp_path, {"criteria": {"text_query": "Marie"}, "type": "text", **alpha},
                               SEARCH_HYBRID_ALPHA="0.4")

    assert response.status_code == 200, response.text
    [query] = _PassageChunks.queries
    assert query.alpha == ranked_with


@pytest.mark.parametrize("alpha, ranked_with", ALPHAS)
async def test_document_chunks_rank_with_the_configured_or_the_requested_alpha(tmp_path, alpha, ranked_with):
    response = await _documents(tmp_path, {"criteria": {"text_query": "Marie"}, "type": "text", **alpha},
                                SEARCH_HYBRID_ALPHA="0.4")

    assert response.status_code == 200, response.text
    [query] = _RankedChunks.queries
    assert query.alpha == ranked_with


@pytest.mark.parametrize("alpha", [-0.1, 1.5])
@pytest.mark.parametrize("search", [_passages, _documents])
async def test_an_alpha_outside_0_to_1_is_refused(tmp_path, search, alpha):
    response = await search(tmp_path, {"criteria": {"text_query": "Marie"}, "type": "text",
                                       "hybrid_search_alpha": alpha})

    assert response.status_code == 422, response.text


async def test_legacy_search_keeps_its_own_alpha(tmp_path):
    # POST /api/search is out of #892's scope: it still defaults to 0.5.
    response = await _legacy_search(tmp_path, {}, SEARCH_HYBRID_ALPHA="0.4")

    assert response.status_code == 200, response.text
    [query] = _PassageChunks.queries
    assert query.alpha == 0.5


def test_the_alpha_default_is_not_published_in_the_schema(tmp_path):
    # The configured value is the server's; the static schema only says that it may be omitted.
    schemas = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate).openapi()["components"]["schemas"]
    for model in ("PassageSearchRequest", "DocumentSearchRequest"):
        alpha = schemas[model]["properties"]["hybrid_search_alpha"]
        assert alpha.get("default") is None and "hybrid_search_alpha" not in schemas[model].get("required", [])
        assert "configured default" in alpha["description"]
