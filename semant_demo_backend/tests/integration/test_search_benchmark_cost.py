"""Extra normalized fields and index sizes of the search benchmark store (#1068) against the run's
throwaway Weaviate (see ``test_search_benchmark_store.py`` for how the instance is shared).

The instance is a given one (``StoreSpec.host``), whose disk the store never reads: sizes are
summarized here from a listing in the layout of the store's own container."""
import httpx
import pytest
import yaml

from semant_demo.benchmarks.search_relevance import container, runner
from semant_demo.benchmarks.search_relevance.contracts import RunConfiguration
from semant_demo.benchmarks.search_relevance.normalizers import NORMALIZERS, Normalizer
from semant_demo.benchmarks.search_relevance.report import build_report, load
from semant_demo.benchmarks.search_relevance.runner_config import load_config
from semant_demo.benchmarks.search_relevance.store import StoreFieldMismatch, open_store
from semant_demo.benchmarks.search_relevance.store_api import FieldSpec, StoreSpec
from tests import search_benchmark_fixture as fixture
from tests.corpus import load_corpus
from tests.fake_providers import create_fake_provider_app
from tests.test_search_benchmark_cost import BACKEND_CONFIGS
from tests.weaviate_store import MARKER_COLLECTION, claim_store

pytestmark = pytest.mark.integration

MARKED = Normalizer("test-marker", "1", lambda texts: [f"zqmarker {t}" for t in texts],
                    "prefixes a word no chunk text contains (tests only)")
LOWER = FieldSpec(name="text_lower", source="text", normalizer="lowercase")


async def _drop_all_but_the_tests_marker(client, token):
    await claim_store(client, token)
    for name in await client.collections.list_all(simple=True):
        if name != MARKER_COLLECTION:
            await client.collections.delete(name)


@pytest.fixture
async def instance(weaviate_client, store_token):
    await _drop_all_but_the_tests_marker(weaviate_client, store_token)
    yield weaviate_client
    await _drop_all_but_the_tests_marker(weaviate_client, store_token)


@pytest.fixture(autouse=True)
def marker_normalizer(monkeypatch):
    """``test-marker`` is registered for each test only; the registry is process-wide."""
    before = dict(NORMALIZERS)
    monkeypatch.setitem(NORMALIZERS, MARKED.name, MARKED)
    yield
    monkeypatch.undo()
    assert NORMALIZERS == before


@pytest.fixture
def spec(store_endpoint, tmp_path):
    return StoreSpec(host=store_endpoint.host, rest_port=store_endpoint.rest_port,
                     grpc_port=store_endpoint.grpc_port, token_file=tmp_path / "token")


@pytest.fixture
def dataset(tmp_path):
    return fixture.build_dataset(tmp_path / "dataset")


@pytest.fixture
def providers():
    return httpx.ASGITransport(app=create_fake_provider_app(load_corpus()))


async def _open(spec, providers=None):
    return await open_store(spec, embedding_transport=providers, tolerated_collections={MARKER_COLLECTION})


def text_configuration(configuration_id, properties=None, query_normalizer=None):
    return RunConfiguration(configuration_id=configuration_id, mode="text", properties=properties, depth=10,
                            query_normalizer=query_normalizer)


async def test_an_extra_field_is_written_normalized_and_timed_once(instance, spec, dataset):
    store = await _open(spec)
    try:
        await store.load(dataset)
        report = await store.ensure_field(LOWER)
        assert (report.chunks, report.written_now, report.normalizer_version) == (9, True, "1")
        assert report.normalize_ms > 0

        chunks = instance.collections.get("Chunks")
        for chunk in dataset.corpus.values():
            stored = await chunks.query.fetch_object_by_id(chunk.chunk_id, return_properties=["text", "text_lower"])
            assert stored.properties["text_lower"] == chunk.text.lower()
        properties = {p.name: p for p in (await chunks.config.get()).properties}
        assert properties["text_lower"].tokenization == properties["text"].tokenization
        assert properties["text_lower"].index_searchable

        again = await store.ensure_field(LOWER)  # recorded: the time measured when it was written
        assert (again.chunks, again.normalize_ms, again.written_now) == (9, report.normalize_ms, False)
        described = (await store.describe())["fields"]["text_lower"]
        assert (described["state"], described["normalizer"], described["chunks"]) == ("ready", "lowercase", 9)

        with pytest.raises(StoreFieldMismatch, match="normalized by lowercase"):
            await store.ensure_field(FieldSpec(name="text_lower", source="text", normalizer="test-marker"))
        with pytest.raises(StoreFieldMismatch, match="not added by ensure_field"):
            await store.ensure_field(FieldSpec(name="title", source="text", normalizer="lowercase"))
    finally:
        await store.close()


async def test_default_bm25_leaves_extra_fields_out_and_a_normalized_query_searches_them(instance, spec, dataset):
    store = await _open(spec)
    try:
        await store.load(dataset)
        assert await store.default_properties() is None  # no extra field: the application's own
        await store.ensure_field(FieldSpec(name="text_marked", source="text", normalizer="test-marker"))
        defaults = await store.default_properties()
        assert "text" in defaults and "title" in defaults and "text_marked" not in defaults

        default = await store.searcher(text_configuration("text"), None)("zqmarker")
        assert default.hits == [] and default.preprocess_ms == 0.0  # the extra field changes no other search
        field = await store.searcher(text_configuration("marked", {"text_marked": 1.0}), None)("zqmarker")
        assert len(field.hits) == 9
        # Normalized, an unrelated query gains the marker word, so it finds every chunk.
        normalized = await store.searcher(
            text_configuration("marked-q", {"text_marked": 1.0}, "test-marker"), None)("unrelatedword")
        assert len(normalized.hits) == 9 and normalized.preprocess_ms >= 0.0
        plain = await store.searcher(text_configuration("marked-p", {"text_marked": 1.0}), None)("unrelatedword")
        assert plain.hits == []
    finally:
        await store.close()


LISTING = """\
4096 /var/lib/weaviate/schema.db
1000 /var/lib/weaviate/chunks/s1/lsm/objects/segment-1.db
800 /var/lib/weaviate/chunks/s1/lsm/property_text_searchable/segment-1.db
700 /var/lib/weaviate/chunks/s1/lsm/property_text_lower_searchable/segment-1.db
300 /var/lib/weaviate/chunks/s1/lsm/property_title_searchable/segment-1.db
2000 /var/lib/weaviate/chunks/s1/main.hnsw.commitlog.d/1
200 /var/lib/weaviate/documents/s2/lsm/objects/segment-1.db
"""


async def test_index_sizes_are_summarized_with_the_stores_schema(instance, spec, dataset, monkeypatch):
    store = await _open(spec)
    try:
        assert (await store.index_sizes())["available"] is False  # a given instance: its disk is not read
        await store.load(dataset)
        await store.ensure_field(LOWER)
        store.container_spec = StoreSpec(name="semant-search-benchmark-test")
        monkeypatch.setattr(container, "list_data_files", lambda spec: LISTING)
        sizes = await store.index_sizes()
        assert (sizes["available"], sizes["chunks_collection"], sizes["store_bytes"]) == (True, "Chunks", 9096)
        assert sizes["volume"] == "semant-search-benchmark-test-data"
        chunks = sizes["collections"]["Chunks"]
        assert chunks["fields"] == {"text": 800, "title": 300, "text_lower": 700}
        assert (chunks["objects_bytes"], chunks["vector_bytes"], chunks["bytes"]) == (1000, 2000, 4800)
        assert "text_lower" not in chunks["unseparated"] and "language" in chunks["unseparated"]
        assert sizes["collections"]["Documents"]["bytes"] == 200

        def no_docker(spec):
            raise container.ContainerError("The Docker CLI is not installed.")
        monkeypatch.setattr(container, "list_data_files", no_docker)
        assert await store.index_sizes() == {"available": False,
                                             "reason": "ContainerError: The Docker CLI is not installed."}
    finally:
        await store.close()


async def test_the_fixture_run_records_the_extra_fields_preprocessing(instance, store_endpoint, providers, tmp_path):
    """``czech_morphology_880.fixture.yaml`` on the synthetic fixture, in the test run's instance."""
    dataset = fixture.build_dataset(tmp_path / "dataset")
    data = yaml.safe_load((BACKEND_CONFIGS / "czech_morphology_880.fixture.yaml").read_text(encoding="utf-8"))
    data.update({"dataset": str(dataset.directory), "runs_dir": str(tmp_path / "runs"),
                 "cache_dir": str(tmp_path / "cache"),
                 "store": {**data["store"], "host": store_endpoint.host, "rest_port": store_endpoint.rest_port,
                           "grpc_port": store_endpoint.grpc_port, "token_file": str(tmp_path / "token")}})
    path = tmp_path / "fixture.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    config, sha = load_config(path)
    plan = runner.make_plan(config, config_path=path, config_sha256=sha)

    async def opener(spec):
        return await _open(spec, providers)
    run = await runner.execute(plan, tmp_path / "runs" / "fixture-880", "fixture-880", opener, log=lambda line: None)

    environment = run.manifest.environment
    field = environment["fields"]["text_lower"]
    assert (field["chunks"], field["normalizer"], field["written_now"]) == (9, "lowercase", True)
    assert field["normalize_ms"] > 0
    assert environment["store"]["fields"]["text_lower"]["state"] == "ready"
    assert environment["index_size"]["available"] is False  # a given instance
    assert run.manifest.counts["failed"] == 0
    by_configuration = {}
    for result in run.results:
        by_configuration.setdefault(result.configuration_id, []).append(result)
    assert all(r.preprocess_ms == 0.0 for r in by_configuration["text"])
    assert all(r.preprocess_ms is not None for r in by_configuration["text.b-lower"])
    assert any(r.hits for r in by_configuration["text.b-lower"])

    loaded, runs = load(dataset.directory, [run.directory])
    doc = build_report(loaded, runs, tmp_path / "report", samples=0)
    entries = {e["configuration"]: e for e in doc["cost"]["configurations"]}
    assert entries["text.b-lower"]["ingest_ms_per_1000_chunks"] > 0
    assert entries["text.b-lower"]["query_preprocess_n"] == len(dataset.queries)
    assert (entries["text"]["ingest_ms_per_1000_chunks"], entries["text"]["query_preprocess_ms_p95"]) == (0.0, 0.0)
    assert "\n## Cost\n" in (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
