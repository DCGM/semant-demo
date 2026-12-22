"""Search service (features/search/service.py) called directly, with fake stores and providers.

Covers embedding choice, search vector selection, filter normalization into neutral conditions, authorization of
the collection before retrieval, the refusal of removed tag filters, and optional summaries.
"""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from semant_demo.config import MAX_PASSAGES_LIMIT, MAX_QUERY_RESULTS
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.user_collections.access import AuthenticationRequired
from semant_demo.features.search import service
from semant_demo.features.documents.criteria import (
    AnyOf, CategoryIn, ChunkFilters, ContainsWords, DocumentFilters, NumberRange, SearchCriteria)
from semant_demo.features.search.filters import TASK_CLASSES, InvalidSearchFilterError, generate_default_filters
from semant_demo.features.search.schemas import (
    ChunkQuery, FieldCondition, Op, PassageReadRequest, PassageSearchRequest, SearchFilterInput, SearchRequest,
    SearchType,
    SearchResultChunk,
)
from semant_demo.features.search.scoped import Narrowing, PublicCorpusRetriever
from semant_demo.features.search.service import SearchBackends
from semant_demo.features.search.vectors import SearchVector, SearchVectors
from semant_demo.features.documents.schemas import Document
from semant_demo.features.summarization.templated import ModelOptions, TemplatedSearchResultsSummarizer
from tests.fakes import FakeLlm

OWNER, SHARED, OTHER = (SimpleNamespace(id=uuid4(), name=n, is_superuser=False) for n in ("Owner", "Shared", "Other"))
COLLECTION, SECOND, FOREIGN = uuid4(), uuid4(), uuid4()
"""COLLECTION (shared with SHARED) and SECOND belong to OWNER; FOREIGN belongs to OTHER."""
TAG = uuid4()
DEFINITIONS = generate_default_filters(min_year=1800, max_year=1950, languages=["ces", "deu"])


class FakeCollections:
    def __init__(self):
        self.records = {COLLECTION: (OWNER.id, {SHARED.id}), SECOND: (OWNER.id, set()), FOREIGN: (OTHER.id, set())}

    async def read_access_record(self, cid):
        return self.records.get(cid)


class FakeChunks:
    def __init__(self, hits=None):
        self.queries: list[ChunkQuery] = []
        self.read: list[tuple[list, ChunkQuery]] = []
        self.out_of_scope: set = set()
        self.hits = hits if hits is not None else [hit("Roz-\ndělené\nřádky")]

    async def search(self, query):
        self.queries.append(query)
        return [h.model_copy() for h in self.hits]

    async def ranked_ids(self, query):
        """The ranking of the passage search: ids only, as many as the query's limit."""
        self.queries.append(query)
        return [h.id for h in self.hits[:query.limit]]

    async def read_hits(self, ids, scope):
        """The stored hits among ``ids`` in that order; those in ``out_of_scope`` are left
        out, as the store leaves out the chunks that do not match ``scope``."""
        self.read.append((list(ids), scope))
        by_id = {h.id: h for h in self.hits}
        return [by_id[i].model_copy() for i in ids if i in by_id and i not in self.out_of_scope]

    async def document_values(self, ids, scope, properties):
        """(chunk id, document id, {}) of the stored hits among ``ids``, as ``read_hits`` reads them."""
        self.read.append((list(ids), scope))
        by_id = {h.id: h for h in self.hits}
        return [(i, by_id[i].document, {}) for i in ids if i in by_id and i not in self.out_of_scope]


class FakeEmbeddings:
    def __init__(self, offset=0.0):
        self.calls = []
        self.offset = offset

    async def embed_query(self, text):
        self.calls.append(("query", text))
        return [0.1 + self.offset, 0.2]

    async def embed_document(self, text):
        self.calls.append(("document", text))
        return [0.3 + self.offset, 0.4]


class FailingSummarizer:
    def __init__(self, titles_done=1):
        self.titles_done = titles_done

    async def __call__(self, request, response, budget=None):
        for r in response.results[:self.titles_done]:
            r.query_title = "title"
        raise RuntimeError("summary provider down")


class RecordingSummarizer:
    def __init__(self, failures=()):
        self.calls = 0
        self.failures = list(failures)

    async def __call__(self, request, response, budget=None):
        self.calls += 1
        response.results_summary = "summary"
        return self.failures


def hit(text) -> SearchResultChunk:
    doc = uuid4()
    return SearchResultChunk(id=uuid4(), title="t", text=text, start_page_id=uuid4(), from_page=1, to_page=1,
                                 order=0, language="ces", document=doc,
                                 document_object=Document(id=doc, library="mzk"))


def search_vectors(embeddings=None, second=None) -> SearchVectors:
    """``main`` (the default, stored as ``default``) and ``second`` (stored as ``second_target``)."""
    return SearchVectors([SearchVector("main", "Main", "", "default", embeddings or FakeEmbeddings()),
                          SearchVector("second", "Second", "", "second_target", second or FakeEmbeddings(10.0))],
                         default="main")


def backends(chunks=None, embeddings=None, second=None) -> SearchBackends:
    return SearchBackends(chunks=chunks or FakeChunks(), collections=FakeCollections(),
                          vectors=search_vectors(embeddings, second))


def request(**kwargs) -> SearchRequest:
    return SearchRequest(**{"query": "Novák", "type": "text", **kwargs})


async def run(req, user=OWNER, definitions=None, chunks=None, embeddings=None) -> ChunkQuery:
    chunks = chunks or FakeChunks()
    await service.retrieve(backends(chunks, embeddings), user, req, definitions)
    [query] = chunks.queries
    return query


#############
# Embedding #
#############

@pytest.mark.parametrize("search_type, is_hyde, expected", [
    ("text", False, []),
    ("text", True, []),
    ("vector", False, [("query", "Novák")]),
    ("hybrid", False, [("query", "Novák")]),
    ("vector", True, [("document", "Novák")]),
    ("hybrid", True, [("document", "Novák")]),
])
async def test_embedding_is_requested_only_for_vector_modes(search_type, is_hyde, expected):
    embeddings = FakeEmbeddings()
    query = await run(request(type=search_type, is_hyde=is_hyde, hybrid_search_alpha=0.7), embeddings=embeddings)

    assert embeddings.calls == expected
    assert query.mode == SearchType(search_type)
    assert query.vector == ({"query": [0.1, 0.2], "document": [0.3, 0.4]}[expected[0][0]] if expected else None)
    assert query.alpha == 0.7 and query.limit == 10 and query.text == "Novák"
    assert query.target_vector == (None if search_type == "text" else "default")


async def test_embedding_failure_propagates_without_retrieval():
    class Down(FakeEmbeddings):
        async def embed_query(self, text):
            raise RuntimeError("embedding service down")
    chunks = FakeChunks()

    with pytest.raises(RuntimeError):
        await service.retrieve(backends(chunks, Down()), OWNER, request(type="hybrid"))
    assert chunks.queries == []


##################
# Search vectors #
##################

@pytest.mark.parametrize("search_type", ["vector", "hybrid"])
async def test_a_request_without_a_vector_uses_the_default(search_type):
    main, second, chunks = FakeEmbeddings(), FakeEmbeddings(10.0), FakeChunks()

    response = await service.retrieve(backends(chunks, main, second), OWNER, request(type=search_type))

    [query] = chunks.queries
    assert (query.target_vector, query.vector) == ("default", [0.1, 0.2])
    assert main.calls == [("query", "Novák")] and second.calls == []
    assert response.vector == "main" and response.search_request.vector is None


@pytest.mark.parametrize("search_type", ["vector", "hybrid"])
@pytest.mark.parametrize("is_hyde", [False, True])
@pytest.mark.parametrize("selected, target, vector_offset", [("main", "default", 0.0), ("second", "second_target", 10.0)])
async def test_a_selected_vector_embeds_with_its_model_and_queries_its_target(search_type, is_hyde, selected, target,
                                                                              vector_offset):
    embedders = {"main": FakeEmbeddings(), "second": FakeEmbeddings(10.0)}
    chunks = FakeChunks()

    response = await service.retrieve(backends(chunks, embedders["main"], embedders["second"]), OWNER,
                                      request(type=search_type, is_hyde=is_hyde, vector=selected))

    [query] = chunks.queries
    kind = "document" if is_hyde else "query"
    assert query.target_vector == target and query.mode == SearchType(search_type)
    assert query.vector == [(0.3 if is_hyde else 0.1) + vector_offset, 0.4 if is_hyde else 0.2]
    assert {name: e.calls for name, e in embedders.items()} == {
        name: [(kind, "Novák")] if name == selected else [] for name in embedders}
    assert response.vector == selected


@pytest.mark.parametrize("search_type", ["text", "vector", "hybrid"])
async def test_an_unknown_vector_is_refused_before_embedding_or_retrieval(search_type):
    embeddings, chunks = FakeEmbeddings(), FakeChunks()

    with pytest.raises(InvalidRequestError, match="Unknown search vector: missing"):
        await service.retrieve(backends(chunks, embeddings), OWNER, request(type=search_type, vector="missing"))
    assert embeddings.calls == [] and chunks.queries == []


@pytest.mark.parametrize("vector", [None, "second"])
async def test_text_search_uses_no_vector(vector):
    main, second, chunks = FakeEmbeddings(), FakeEmbeddings(10.0), FakeChunks()

    response = await service.retrieve(backends(chunks, main, second), OWNER, request(vector=vector))

    [query] = chunks.queries
    assert (query.mode, query.vector, query.target_vector) == (SearchType.text, None, None)
    assert main.calls == second.calls == [] and response.vector is None


async def test_the_public_corpus_retriever_searches_with_its_vector_every_time():
    second, chunks = FakeEmbeddings(10.0), FakeChunks()
    retrieve = PublicCorpusRetriever.of(backends(chunks, second=second), "second")

    found = await retrieve.search("Novák", limit=5, mode=SearchType.hybrid, alpha=0.3)
    await retrieve.search("Novák", limit=5, mode=SearchType.vector, hyde=True)

    assert [q.target_vector for q in chunks.queries] == ["second_target"] * 2
    assert [(q.limit, q.alpha) for q in chunks.queries][0] == (5, 0.3)
    assert second.calls == [("query", "Novák"), ("document", "Novák")]
    assert [h.text for h in found] == ["Rozdělené řádky"]


###########
# Filters #
###########

async def test_no_filters_means_no_conditions():
    query = await run(request(), definitions=DEFINITIONS)

    assert query.conditions == () and query.collection_id is None


async def test_legacy_fields_become_conditions_when_no_filters_are_requested():
    req = request(min_year=1850, max_year=1900, language="ces")
    expected = (
        FieldCondition("yearIssued", Op.greater_or_equal, 1850),
        FieldCondition("yearIssued", Op.less_or_equal, 1900),
        FieldCondition("language", Op.equal, "ces"),
    )

    assert (await run(req, definitions=DEFINITIONS)).conditions == expected
    # RAG calls without filter definitions.
    assert (await run(req)).conditions == expected


async def test_requested_filters_are_validated_and_replace_legacy_fields():
    req = request(min_year=1000, language="deu", filters=[
        SearchFilterInput(id="year_range", min_value=1850, max_value=1900),
        SearchFilterInput(id="language", values=["Czech", "deu"]),
        SearchFilterInput(id="style", values=["formal"]),
    ])

    assert (await run(req, definitions=DEFINITIONS)).conditions == (
        FieldCondition("yearIssued", Op.greater_or_equal, 1850),
        FieldCondition("yearIssued", Op.less_or_equal, 1900),
        FieldCondition("language", Op.contains_any, ["ces", "deu"]),
        FieldCondition("style", Op.contains_any, ["formal"]),
    )


@pytest.mark.parametrize("filters", [
    [SearchFilterInput(id="unknown", values=["x"])],
    [SearchFilterInput(id="language", values=["Klingon"])],
    [SearchFilterInput(id="year_range", min_value=1900, max_value=1800)],
    [SearchFilterInput(id="year_range")],
    [SearchFilterInput(id="language", values=["ces"]), SearchFilterInput(id="language", values=["deu"])],
])
async def test_invalid_filters_are_a_bad_request_before_retrieval(filters):
    chunks, embeddings = FakeChunks(), FakeEmbeddings()

    with pytest.raises(InvalidSearchFilterError) as error:
        await service.retrieve(backends(chunks, embeddings), OWNER, request(type="hybrid", filters=filters), DEFINITIONS)
    assert isinstance(error.value, InvalidRequestError)
    assert chunks.queries == [] and embeddings.calls == []


# The shared search criteria filters (#526, features/documents/criteria.py).

async def test_criteria_filters_become_document_and_same_chunk_predicates():
    req = request(document_filters=DocumentFilters(year_min=1850, libraries=["mzk"], languages=["deu"]),
                  chunk_filters=ChunkFilters(languages=["CES"], classifications={"complexity": ["easy"]}))

    query = await run(req, definitions=DEFINITIONS)

    assert query.conditions == ()
    assert query.document_conditions == (NumberRange("yearIssued", 1850, None), AnyOf("library", ("mzk",)),
                                         AnyOf("language", ("deu",)))
    # Document language and chunk language are separate restrictions.
    others = tuple(v for v in TASK_CLASSES["complexity"] if v != "easy")
    assert query.chunk_conditions == (CategoryIn("language", ("ces",), others=("deu",)),
                                      CategoryIn("complexity", ("easy",), others=others))


async def test_the_response_echoes_the_normalized_criteria_filters():
    req = request(document_filters=DocumentFilters(), chunk_filters=ChunkFilters(languages=["CES", "ces"]))

    response = await service.retrieve(backends(), OWNER, req, DEFINITIONS)

    assert response.search_request.chunk_filters == ChunkFilters(languages=["ces"])
    assert response.search_request.document_filters == DocumentFilters()


async def test_document_filters_alone_need_no_filter_definitions():
    query = await run(request(document_filters=DocumentFilters(title_contains=["Kronika"])))

    assert query.document_conditions == (ContainsWords("title", (("Kronika",),)),)
    assert query.chunk_conditions == ()


@pytest.mark.parametrize("legacy", [
    {"filters": [SearchFilterInput(id="language", values=["ces"])]},
    {"min_year": 1850}, {"max_year": 1900}, {"language": "ces"},
])
async def test_criteria_filters_and_older_filter_fields_cannot_be_mixed(legacy):
    chunks = FakeChunks()

    with pytest.raises(InvalidRequestError, match="not both"):
        await service.retrieve(backends(chunks), OWNER,
                               request(document_filters=DocumentFilters(), **legacy), DEFINITIONS)
    assert chunks.queries == []


@pytest.mark.parametrize("chunk_filters, definitions, message", [
    (ChunkFilters(classifications={"complexity": ["trivial"]}), DEFINITIONS, "'trivial' is not a valid option"),
    (ChunkFilters(classifications={"yearIssued": ["1900"]}), DEFINITIONS, "not a configured classification"),
    (ChunkFilters(languages=["ces"]), None, "not available for this search"),  # nothing to validate against
])
async def test_invalid_chunk_filters_are_a_bad_request_before_retrieval(chunk_filters, definitions, message):
    chunks, embeddings = FakeChunks(), FakeEmbeddings()

    with pytest.raises(InvalidRequestError, match=message):
        await service.retrieve(backends(chunks, embeddings), OWNER,
                               request(type="hybrid", chunk_filters=chunk_filters), definitions)
    assert chunks.queries == [] and embeddings.calls == []


@pytest.mark.parametrize("legacy", [
    {"tag_uuids": [str(TAG)]}, {"tag_uuids": [str(TAG)], "positive": True}, {"positive": True},
    {"automatic": True}, {"tag_uuids": [], "positive": False, "automatic": True},
])
def test_active_legacy_tag_filters_are_refused(legacy):
    # Tag-filtered search was removed (#733): refusing keeps old clients from getting unfiltered results.
    with pytest.raises(ValueError, match="no longer supported"):
        request(**legacy)


def test_former_no_op_tag_fields_are_tolerated_and_dropped():
    req = request(tag_uuids=[], positive=False, automatic=False)

    assert req == request()
    assert not {"tag_uuids", "positive", "automatic"} & set(req.model_dump())


#################
# Authorization #
#################

@pytest.mark.parametrize("user", [None, OWNER])
async def test_unscoped_search_covers_public_documents_only(user):
    """Also for a signed-in user: no collection is made readable without being named (#279)."""
    query = await run(request(), user=user)

    assert (query.collection_id, query.readable_collection_id) == (None, None)


@pytest.mark.parametrize("user", [OWNER, SHARED])
async def test_collection_scope_is_passed_to_retrieval(user):
    query = await run(request(user_collection_id=str(COLLECTION)), user=user)

    # The authorized collection's documents are eligible whatever their rights (#279).
    assert (query.collection_id, query.readable_collection_id) == (COLLECTION, COLLECTION)


@pytest.mark.parametrize("user, collection, error", [
    (None, COLLECTION, AuthenticationRequired),
    (OTHER, COLLECTION, NotFoundError),
    (SHARED, SECOND, NotFoundError),
    (OWNER, uuid4(), NotFoundError),
    (OWNER, "not-a-uuid", NotFoundError),
])
async def test_unreadable_collection_is_refused_before_retrieval(user, collection, error):
    chunks, embeddings = FakeChunks(), FakeEmbeddings()

    with pytest.raises(error):
        await service.retrieve(backends(chunks, embeddings), user, request(type="hybrid", user_collection_id=str(collection)))
    assert chunks.queries == [] and embeddings.calls == []


async def test_the_public_corpus_retriever_reads_only_public_documents_and_narrows_by_its_filters():
    chunks = FakeChunks()
    retrieve = PublicCorpusRetriever.of(backends(chunks), "main")

    await retrieve.search("Novák", limit=5, narrowing=Narrowing(min_year=1800, max_year=1900, language="ces"))

    [query] = chunks.queries
    assert query.readable_collection_id is None and query.collection_id is None
    assert {(c.field, c.value) for c in query.conditions} == {("yearIssued", 1800), ("yearIssued", 1900),
                                                             ("language", "ces")}


async def test_the_public_corpus_retriever_reads_by_id_only_public_chunks_in_the_given_order():
    first, second, hidden = hit("A"), hit("B-\nC"), hit("D")
    chunks = FakeChunks([first, second, hidden])
    chunks.out_of_scope = {hidden.id}

    found = await PublicCorpusRetriever.of(backends(chunks), "main").chunks(
        [str(second.id), "not an id", hidden.id, first.id, second.id, uuid4()])

    assert [h.id for h in found] == [second.id, first.id] and found[0].text == "BC"
    [(ids, scope)] = chunks.read
    assert scope.readable_collection_id is None and scope.collection_id is None and scope.chunk_ids is None
    assert len(ids) == 4   # each id once; not a UUID dropped before the store


def test_the_public_corpus_retriever_refuses_an_unknown_vector_and_resolves_the_default():
    with pytest.raises(InvalidRequestError):
        PublicCorpusRetriever.of(backends(), "missing")
    assert PublicCorpusRetriever.of(backends(), None).vector == "main"


async def test_the_public_corpus_retriever_reads_nothing_for_no_ids():
    chunks = FakeChunks()

    assert await PublicCorpusRetriever.of(backends(chunks), "main").chunks(["x"]) == []
    assert chunks.read == []


#####################
# Results, summaries #
#####################

async def test_retrieval_returns_display_text_and_log():
    response = await service.retrieve(backends(), OWNER, request())

    assert [r.text for r in response.results] == ["Rozdělené řádky"]
    assert response.search_log[0].startswith("Top 1 results for “Novák”")
    assert response.warnings == [] and response.results_summary is None


def test_display_text_says_where_it_joined_words():
    # #925: UTF-16 offsets, as the browser counts; a line break becomes a space and keeps them.
    assert service.display_text_joins("Mas-\naryk a\nBe-\nneš") == ("Masaryk a Beneš", [3, 12])
    assert service.display_text_joins("\U0001D400 ab-\ncd") == ("\U0001D400 abcd", [5])  # an astral letter is 2 units
    assert service.display_text_joins("no joins\nhere-") == ("no joins here-", [])
    assert service.display_text_joins("Mas-\naryk")[0] == service.display_text("Mas-\naryk")


async def test_search_adds_requested_summaries():
    summarizer = RecordingSummarizer()

    response = await service.search(backends(), summarizer, OWNER, request())

    assert summarizer.calls == 1 and response.results_summary == "summary" and response.warnings == []


async def test_summary_failure_keeps_the_results_and_warns(caplog):
    chunks = FakeChunks(hits=[hit("a"), hit("b")])

    response = await service.search(backends(chunks), FailingSummarizer(titles_done=1), OWNER, request())

    assert [r.text for r in response.results] == ["a", "b"]
    assert [r.query_title for r in response.results] == ["title", None]
    assert response.warnings == [service.SUMMARY_FAILED_WARNING]
    # Only the error class is logged; provider messages may echo the prompt.
    assert "Search summary generation failed: RuntimeError" in caplog.text and "provider down" not in caplog.text


async def test_reported_summary_failures_keep_the_results_and_warn():
    response = await service.search(backends(), RecordingSummarizer(failures=["title", "results_summary"]), OWNER,
                                    request())

    assert len(response.results) == 1 and response.results_summary == "summary"
    assert response.warnings == [service.SUMMARY_FAILED_WARNING]


async def test_provider_errors_in_the_templated_summarizer_are_reported():
    def failing_titles(messages):
        if "nadpis" in messages[0]["content"]:   # the title system prompt
            raise ConnectionError("provider down")
        return "ok"

    summarizer = TemplatedSearchResultsSummarizer(
        gen_title_model_options=ModelOptions(), gen_results_summary_model_options=ModelOptions(),
        gen_query_summary_model_options=ModelOptions())
    summarizer.llm = FakeLlm(failing_titles)
    chunks = FakeChunks(hits=[hit("a"), hit("b")])

    response = await service.search(backends(chunks), summarizer, OWNER, request())

    assert [r.query_title for r in response.results] == ["N/A", "N/A"]   # configured fallback, as before
    assert [r.query_summary for r in response.results] == ["ok", "ok"]
    assert response.results_summary == "ok"
    assert response.warnings == [service.SUMMARY_FAILED_WARNING]


async def test_denied_search_never_summarizes():
    summarizer = RecordingSummarizer()

    with pytest.raises(NotFoundError):
        await service.search(backends(), summarizer, OWNER, request(user_collection_id=str(FOREIGN)))
    assert summarizer.calls == 0


async def test_retrieval_failure_propagates():
    class Broken(FakeChunks):
        async def search(self, query):
            raise RuntimeError("store down")

    with pytest.raises(RuntimeError):
        await service.search(backends(Broken()), RecordingSummarizer(), OWNER, request())



async def test_titles_and_result_summaries_are_generated_for_the_first_results_only():
    llm = FakeLlm("ok")
    summarizer = TemplatedSearchResultsSummarizer(
        gen_title_model_options=ModelOptions(), gen_results_summary_model_options=ModelOptions(),
        gen_query_summary_model_options=ModelOptions(), max_generated_results=2)
    summarizer.llm = llm
    chunks = FakeChunks(hits=[hit(t) for t in "abcd"])

    response = await service.search(backends(chunks), summarizer, OWNER, request())

    assert [r.query_title for r in response.results] == ["ok", "ok", None, None]
    assert [r.query_summary for r in response.results] == ["ok", "ok", None, None]
    assert response.results_summary == "ok"   # one call over all results
    assert len(llm.calls) == 2 + 2 + 1 and llm.operations == ["search_summary"]
    assert response.warnings == [service.SUMMARY_LIMITED_WARNING]


async def test_the_results_limit_is_not_reported_without_per_result_generation():
    summarizer = TemplatedSearchResultsSummarizer(
        gen_title_model_options=ModelOptions(), gen_results_summary_model_options=ModelOptions(),
        gen_query_summary_model_options=ModelOptions(), max_generated_results=1)
    summarizer.llm = FakeLlm("ok")
    chunks = FakeChunks(hits=[hit("a"), hit("b")])

    response = await service.search(backends(chunks), summarizer, OWNER,
                                    request(search_title_generate=False, search_summary_generate=False))

    assert response.warnings == [] and response.results_summary == "ok"


############################
# Passages (#605, #611)    #
############################

class RankedChunks(FakeChunks):
    """``count`` ranked hits."""
    def __init__(self, count):
        super().__init__(hits=[hit(f"passage {i}") for i in range(count)])


def passages_request(text="Novák", **kwargs) -> PassageSearchRequest:
    return PassageSearchRequest(criteria=SearchCriteria(text_query=text, **kwargs.pop("criteria", {})),
                                **{"type": "text", **kwargs})


async def passages(req, retrieval_limit=1000, chunks=None, user=OWNER, definitions=DEFINITIONS):
    return await service.search_passages(backends(chunks), user, req, definitions, retrieval_limit,
                                         default_alpha=0.75)


def read_request(ids, text="Novák", **kwargs) -> PassageReadRequest:
    return PassageReadRequest(ids=ids, criteria=SearchCriteria(text_query=text, **kwargs.pop("criteria", {})), **kwargs)


@pytest.mark.parametrize("count, limit, retrieval_limit, page, expected", [
    # (stored matches, first page size, retrieval limit, returned texts, (ranked, bounded, total))
    (5, 2, 100, [0, 1], (5, False, 5)),             # the whole ranking is known from the first page
    (2, 5, 100, [0, 1], (2, False, 2)),
    (5, 3, 3, [0, 1, 2], (3, True, None)),          # the limit cut it: bounded
    (5, 5, 4, [0, 1, 2, 3], (4, True, None)),       # a page never reaches past the limit
    (3, 5, 3, [0, 1, 2], (3, False, 3)),            # exactly the limit, nothing beyond
    (0, 5, 100, [], (0, False, 0)),
])
async def test_a_passage_search_ranks_once_and_reads_only_its_first_page(count, limit, retrieval_limit, page, expected):
    chunks = RankedChunks(count)

    response = await passages(passages_request(limit=limit), retrieval_limit, chunks)

    assert [r.text for r in response.items] == [f"passage {i}" for i in page]
    assert response.ranked_ids == [h.id for h in chunks.hits[:expected[0]]]
    assert (len(response.ranked_ids), response.bounded, response.total_count) == expected
    assert (response.read_count, response.retrieval_limit) == (len(page), retrieval_limit)
    # One ranking of one more than the limit (to tell whether it is cut there); only the first
    # page is read in full, under the ranking's own restrictions.
    [query] = chunks.queries
    assert query.limit == retrieval_limit + 1
    assert chunks.read == [([chunks.hits[i].id for i in page], query)]


@pytest.mark.parametrize("count, bounded, total", [(MAX_QUERY_RESULTS, True, None), (MAX_PASSAGES_LIMIT, False, MAX_PASSAGES_LIMIT)])
async def test_the_largest_retrieval_limit_ranks_at_most_the_query_maximum(count, bounded, total):
    # #608 review: the limit + 1 ranked to tell whether the limit cut the ranking must not
    # pass Weaviate's QUERY_MAXIMUM_RESULTS, so the largest limit is one below it.
    chunks = RankedChunks(count)

    response = await passages(passages_request(limit=100), MAX_PASSAGES_LIMIT, chunks)

    assert [query.limit for query in chunks.queries] == [MAX_QUERY_RESULTS]
    assert (response.bounded, response.total_count, len(response.ranked_ids)) == (bounded, total, MAX_PASSAGES_LIMIT)
    assert response.ranked_ids[-1] == chunks.hits[MAX_PASSAGES_LIMIT - 1].id


async def test_a_passage_gone_before_its_page_is_read_is_left_out_of_it():
    chunks = RankedChunks(3)
    chunks.out_of_scope = {chunks.hits[1].id}

    response = await passages(passages_request(limit=3), chunks=chunks)
    assert [r.text for r in response.items] == ["passage 0", "passage 2"]
    assert (response.total_count, response.read_count, len(response.ranked_ids)) == (3, 3, 3)


async def test_a_passage_ranked_twice_is_in_the_ranking_once():
    chunks = RankedChunks(3)
    ranked = [chunks.hits[i].id for i in (0, 1, 0, 2, 1)]

    async def ranked_with_repeats(query):
        return ranked
    chunks.ranked_ids = ranked_with_repeats

    response = await passages(passages_request(limit=2), chunks=chunks)
    assert response.ranked_ids == [h.id for h in chunks.hits]
    assert [r.text for r in response.items] == ["passage 0", "passage 1"]
    assert response.total_count == 3


@pytest.mark.parametrize("text", [None, "", "   "])
def test_passages_need_a_text_query(text):
    with pytest.raises(ValueError, match="Passages need a text query"):
        PassageSearchRequest(criteria=SearchCriteria(text_query=text, document_filters=DocumentFilters(year_min=1850)))


async def test_passage_criteria_are_document_and_same_chunk_predicates_and_echoed_normalized():
    chunks = FakeChunks()
    req = passages_request(" Novák ", criteria={
        "document_filters": DocumentFilters(year_min=1850, libraries=["mzk"]),
        "chunk_filters": ChunkFilters(languages=["CES"], classifications={"complexity": ["EASY"]})})

    response = await passages(req, chunks=chunks)

    [query] = chunks.queries
    assert (query.text, query.collection_id, query.conditions) == ("Novák", None, ())
    assert query.document_conditions == (NumberRange("yearIssued", 1850, None), AnyOf("library", ("mzk",)))
    assert [(c.prop, c.values) for c in query.chunk_conditions] == [("language", ("ces",)), ("complexity", ("easy",))]
    assert response.criteria == SearchCriteria(
        text_query="Novák", document_filters=DocumentFilters(year_min=1850, libraries=["mzk"]),
        chunk_filters=ChunkFilters(languages=["ces"], classifications={"complexity": ["easy"]}))


async def test_passages_reject_unconfigured_chunk_filters_before_retrieval():
    chunks = FakeChunks()

    with pytest.raises(InvalidRequestError, match="'trivial' is not a valid option"):
        await passages(passages_request(criteria={"chunk_filters": ChunkFilters(classifications={"complexity": ["trivial"]})}),
                       chunks=chunks)
    assert chunks.queries == []


async def test_passages_use_the_selected_vector_and_report_it():
    chunks, second = FakeChunks(), FakeEmbeddings(10.0)

    response = await service.search_passages(backends(chunks, second=second), None,
                                             passages_request(type="hybrid", vector="second"), DEFINITIONS, 100,
                                             default_alpha=0.75)

    [query] = chunks.queries
    assert (query.mode, query.target_vector, response.vector) == (SearchType.hybrid, "second_target", "second")
    assert second.calls == [("query", "Novák")]
    assert [r.text for r in response.items] == ["Rozdělené řádky"]  # display text, as Search shows it
    assert [r.text_joins for r in response.items] == [[3]]  # "Roz|dělené": two words for BM25 (#925)


@pytest.mark.parametrize("user, collection, error", [
    (None, COLLECTION, AuthenticationRequired),
    (OTHER, COLLECTION, NotFoundError),
])
async def test_passages_of_an_unreadable_collection_are_refused_before_retrieval(user, collection, error):
    chunks = FakeChunks()

    with pytest.raises(error):
        await passages(passages_request(user_collection_id=str(collection)), chunks=chunks, user=user)
    assert chunks.queries == []


async def test_passages_of_a_readable_collection_are_searched_in_it():
    chunks = FakeChunks()

    await passages(passages_request(user_collection_id=str(COLLECTION)), chunks=chunks, user=SHARED)

    [query] = chunks.queries
    assert query.collection_id == COLLECTION


async def test_later_pages_read_ranked_ids_under_the_search_restrictions_without_ranking_again():
    # #611: Load more reads the next ranked ids; it never ranks or embeds.
    chunks, embeddings = RankedChunks(5), FakeEmbeddings()
    ids = [chunks.hits[i].id for i in (3, 1, 4)]
    criteria = {"document_filters": DocumentFilters(year_min=1850),
                "chunk_filters": ChunkFilters(languages=["CES"])}

    response = await service.read_passages(
        backends(chunks, embeddings), SHARED,
        read_request(ids, criteria=criteria, user_collection_id=str(COLLECTION)), DEFINITIONS)

    assert [r.text for r in response.items] == ["passage 3", "passage 1", "passage 4"]  # the requested order
    assert chunks.queries == [] and embeddings.calls == []
    [(read, scope)] = chunks.read
    assert read == ids
    # The restrictions of the search's ranking: its collection and every criteria predicate.
    assert scope.collection_id == COLLECTION and scope.conditions == ()
    assert scope.document_conditions == (NumberRange("yearIssued", 1850, None),)
    assert [(c.prop, c.values) for c in scope.chunk_conditions] == [("language", ("ces",))]


async def test_a_later_page_leaves_out_ids_outside_the_search_and_repeats():
    chunks = RankedChunks(4)
    a, b, c, d = (h.id for h in chunks.hits)
    chunks.out_of_scope = {b}  # another collection, a deleted chunk or one no longer matching
    unknown = uuid4()

    response = await service.read_passages(backends(chunks), None, read_request([a, b, unknown, a, d]), DEFINITIONS)

    assert [r.text for r in response.items] == ["passage 0", "passage 3"]
    assert chunks.read[0][0] == [a, b, unknown, d]


@pytest.mark.parametrize("user, error", [(None, AuthenticationRequired), (OTHER, NotFoundError)])
async def test_a_later_page_of_an_unreadable_collection_is_refused_before_reading(user, error):
    # Access is checked again: a collection shared earlier may be unshared since the search.
    chunks = RankedChunks(2)

    with pytest.raises(error):
        await service.read_passages(backends(chunks), user,
                                    read_request([chunks.hits[0].id], user_collection_id=str(COLLECTION)), DEFINITIONS)
    assert chunks.read == []


async def test_a_later_page_rejects_unconfigured_chunk_filters_before_reading():
    chunks = RankedChunks(2)

    with pytest.raises(InvalidRequestError, match="'trivial' is not a valid option"):
        await service.read_passages(backends(chunks), OWNER, read_request(
            [chunks.hits[0].id], criteria={"chunk_filters": ChunkFilters(classifications={"complexity": ["trivial"]})}),
            DEFINITIONS)
    assert chunks.read == []
