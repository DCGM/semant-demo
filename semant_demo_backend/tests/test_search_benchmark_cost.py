"""Cost per configuration (#1068): index sizes on disk, extra normalized fields and their
preprocessing time, in the runner (fake store) and the report. No Weaviate, Docker or network."""
import asyncio
import csv
import json
from pathlib import Path

import pytest

from semant_demo.benchmarks.search_relevance import container, runner
from semant_demo.benchmarks.search_relevance.contracts import RunConfiguration, write_run
from semant_demo.benchmarks.search_relevance.analysis import latency, score
from semant_demo.benchmarks.search_relevance.cost import MISSING, cost, cost_markdown
from semant_demo.benchmarks.search_relevance.normalizers import NORMALIZERS, Normalizer, get_normalizer, register
from semant_demo.benchmarks.search_relevance.report import build_report, load, table
from semant_demo.benchmarks.search_relevance.runner_config import ConfigError, expand, load_config
from semant_demo.benchmarks.search_relevance.sizes import (
    CollectionLayout, parse_listing, property_of_bucket, summarize)
from semant_demo.benchmarks.search_relevance.store_api import StoreSpec
from tests import search_benchmark_fixture as fixture
from tests.test_search_benchmark_runner import FakeStore, base_config, opener, write_config

BACKEND_CONFIGS = Path(__file__).resolve().parents[1] / "semant_demo/configs/search_benchmark"
CHUNKS = CollectionLayout(properties=["text", "title", "text_lower", "order", "language"],
                          searchable_text=["text", "title", "text_lower", "language"])

# A listing as ``container.listing_arguments`` prints it, in Weaviate 1.40's layout.
LISTING = """\
4096 /var/lib/weaviate/schema.db
1000 /var/lib/weaviate/chunks/AbC123/lsm/objects/segment-1.db
300 /var/lib/weaviate/chunks/AbC123/lsm/objects/segment-1.bloom
200 /var/lib/weaviate/chunks/AbC123/lsm/property_text/segment-1.db
800 /var/lib/weaviate/chunks/AbC123/lsm/property_text_searchable/segment-1.db
40 /var/lib/weaviate/chunks/AbC123/lsm/property_text__meta_count/segment-1.db
180 /var/lib/weaviate/chunks/AbC123/lsm/property_text_lower/segment-1.db
700 /var/lib/weaviate/chunks/AbC123/lsm/property_text_lower_searchable/segment-1.wal
50 /var/lib/weaviate/chunks/AbC123/lsm/property_order/segment-1.db
60 /var/lib/weaviate/chunks/AbC123/lsm/property_order_rangeable/segment-1.db
2000 /var/lib/weaviate/chunks/AbC123/lsm/vectors_fake_small/segment-1.db
1500 /var/lib/weaviate/chunks/AbC123/vectors_fake_small.hnsw.commitlog.d/1700000000
10 /var/lib/weaviate/chunks/AbC123/indexcount
20 /var/lib/weaviate/chunks/AbC123/proplengths
500 /var/lib/weaviate/documents/Xy9/lsm/objects/segment-1.db
"""


@pytest.fixture(autouse=True)
def registry_untouched(monkeypatch):
    """A test registers a normalizer only through ``monkeypatch``: the registry is process-wide,
    so one left behind leaks into other tests (and a second registration of the name fails)."""
    before = dict(NORMALIZERS)
    yield
    monkeypatch.undo()  # what a test set through monkeypatch is restored; a direct register() is not
    assert NORMALIZERS == before, "a test left a normalizer registered"


@pytest.fixture
def dataset(tmp_path):
    return fixture.build_dataset(tmp_path / "dataset")


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("FAKE_EMBEDDING_KEY", "not-a-real-key")



# ---- sizes --------------------------------------------------------------------------------

def test_a_listing_is_parsed_relative_to_the_data_directory():
    files = parse_listing(LISTING)
    assert files["schema.db"] == 4096
    assert files["chunks/AbC123/lsm/property_text_lower_searchable/segment-1.wal"] == 700
    assert len(files) == LISTING.count("\n")


@pytest.mark.parametrize("bad", ["12 /elsewhere/file", "twelve /var/lib/weaviate/x", "/var/lib/weaviate/x"])
def test_a_listing_of_another_format_is_refused(bad):
    with pytest.raises(ValueError, match="line 2"):
        parse_listing(f"1 /var/lib/weaviate/ok\n{bad}\n")


def test_a_bucket_belongs_to_the_longest_property_that_fits():
    names = ["text", "text_lower", "order"]
    assert property_of_bucket("property_text", names) == "text"
    assert property_of_bucket("property_text_searchable", names) == "text"
    assert property_of_bucket("property_text__meta_count", names) == "text"
    assert property_of_bucket("property_text_lower_searchable", names) == "text_lower"
    assert property_of_bucket("property_order_rangeable", names) == "order"
    assert property_of_bucket("property_textual", names) is None
    assert property_of_bucket("property_text_other", names) is None  # an unknown suffix is no one's
    assert property_of_bucket("objects", names) is None


def test_sizes_are_attributed_to_objects_vectors_and_each_searchable_text_field():
    summary = summarize(parse_listing(LISTING), {"Chunks": CHUNKS, "Documents": CollectionLayout(["title"], ["title"])})
    chunks = summary["collections"]["Chunks"]
    assert summary["store_bytes"] == sum(parse_listing(LISTING).values())
    assert chunks["bytes"] == 1300 + 1040 + 880 + 110 + 3500 + 30
    assert (chunks["objects_bytes"], chunks["vector_bytes"], chunks["other_bytes"]) == (1300, 3500, 30)
    assert chunks["property_bytes"] == 1040 + 880 + 110
    assert chunks["fields"] == {"text": 1040, "text_lower": 880}  # the extra field on its own
    assert chunks["unseparated"] == ["title", "language"]  # no bucket on disk: in the total only
    assert chunks["shards"] == 1
    documents = summary["collections"]["Documents"]
    assert (documents["bytes"], documents["fields"], documents["unseparated"]) == (500, {}, ["title"])


def test_files_of_the_collection_directory_itself_are_no_shard():
    files = {"chunks/index.json": 100, "chunks/shard1/lsm/objects/seg.db": 500}
    chunks = summarize(files, {"Chunks": CollectionLayout(["text"], ["text"])})["collections"]["Chunks"]
    assert (chunks["shards"], chunks["bytes"], chunks["other_bytes"]) == (1, 600, 100)


def test_an_unknown_layout_falls_back_to_the_collection_total():
    files = {"chunks/shard/property_text_searchable.db": 100, "chunks/shard/blob": 5}
    chunks = summarize(files, {"Chunks": CHUNKS})["collections"]["Chunks"]
    assert chunks["bytes"] == 105
    assert chunks["fields"] == {} and chunks["unseparated"] == list(CHUNKS.searchable_text)


def test_the_listing_reads_the_store_volume_only():
    spec = StoreSpec(name="semant-search-benchmark")
    arguments = container.listing_arguments(spec)
    assert arguments[:4] == ["docker", "exec", "semant-search-benchmark", "find"]
    assert arguments[4] == "/var/lib/weaviate" and "-delete" not in arguments
    assert f"target={arguments[4]}" in " ".join(container.run_arguments(spec, 1, 2))


# ---- normalizers and configuration --------------------------------------------------------

def test_the_lowercase_normalizer_and_the_registry():
    lowercase = get_normalizer("lowercase")
    assert lowercase.normalize(["Dne 12. BŘEZNA", ""]) == ["dne 12. března", ""]
    assert lowercase.one("Lhota") == "lhota"
    with pytest.raises(KeyError, match="unknown normalizer"):
        get_normalizer("czech-lemma")
    with pytest.raises(ValueError, match="registered already"):
        register(Normalizer("lowercase", "2", lambda texts: list(texts)))


def field_config(**changes):
    return base_config(fields={"text_lower": {"normalizer": "lowercase"}},
                       bm25_properties={"titles": {"text": 1.0, "title": 2.0}, "lower": {"text_lower": 1.0}},
                       grid={"modes": ["text", "vector", "hybrid"], "alphas": [0.5], "fusions": ["ranked"],
                             "query_prefixes": {"fake": ["instruct"]}, "properties": ["default", "lower"]},
                       **changes)


def test_a_configuration_searching_an_extra_field_normalizes_its_query(tmp_path):
    config, _ = load_config(write_config(tmp_path, field_config()))
    configurations = {c.configuration_id: c for c in expand(config)}
    assert configurations["text.b-lower"].query_normalizer == "lowercase"
    assert configurations["hybrid.fake.a0.5.ranked.p-instruct.b-lower"].query_normalizer == "lowercase"
    assert configurations["text"].query_normalizer is None
    assert configurations["vector.fake.p-instruct"].query_normalizer is None
    assert config.fields["text_lower"].spec("text_lower").source == "text"


@pytest.mark.parametrize("fields, message", [
    ({"text_lower": {"normalizer": "czech-lemma"}}, "unknown normalizer"),
    ({"Text_lower": {"normalizer": "lowercase"}}, "field names"),
    ({"title": {"normalizer": "lowercase"}}, "chunk property"),
    ({"text_lower": {"normalizer": "lowercase", "source": "language"}}, "source"),
])
def test_bad_fields_are_refused(tmp_path, fields, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path, base_config(fields=fields)))


def test_one_query_cannot_be_normalized_for_two_normalizers(tmp_path, monkeypatch):
    monkeypatch.setitem(NORMALIZERS, "test-identity", Normalizer("test-identity", "1", lambda texts: list(texts)))
    data = base_config(fields={"text_lower": {"normalizer": "lowercase"}, "text_same": {"normalizer": "test-identity"}},
                       bm25_properties={"both": {"text_lower": 1.0, "text_same": 1.0}},
                       grid={"modes": ["text"], "properties": ["both"]})
    config, _ = load_config(write_config(tmp_path, data))
    with pytest.raises(ConfigError, match="different normalizers"):
        expand(config)


def test_a_vector_configuration_has_no_query_normalizer():
    with pytest.raises(ValueError, match="text and hybrid only"):
        RunConfiguration(configuration_id="v", mode="vector", vector=fixture.VECTOR, query_normalizer="lowercase")


def test_the_fixture_config_has_one_extra_normalized_field():
    config, _ = load_config(BACKEND_CONFIGS / "czech_morphology_880.fixture.yaml")
    assert {n: (f.source, f.normalizer) for n, f in config.fields.items()} == {"text_lower": ("text", "lowercase")}
    assert {c.configuration_id: c.query_normalizer for c in expand(config)} == {"text": None,
                                                                                 "text.b-lower": "lowercase"}


# ---- runner -------------------------------------------------------------------------------

def sizes_record(extra_bytes=880):
    return {"available": True, "measured": "2026-12-30T00:00:00+00:00", "volume": "test-benchmark-store-data",
            "chunks_collection": "Chunks", "store_bytes": 20000,
            "collections": {"Chunks": {"bytes": 10000, "objects_bytes": 3000, "vector_bytes": 4000,
                                       "property_bytes": 2900, "other_bytes": 100, "shards": 1,
                                       "fields": {"text": 1000, "title": 100, "text_lower": extra_bytes},
                                       "unseparated": []}}}


def run_with_fields(tmp_path, dataset, sizes=None, data=None, store=None, run_id="r1"):
    path = write_config(tmp_path, data or field_config())
    config, sha = load_config(path)
    plan = runner.make_plan(config, config_path=path, config_sha256=sha, dataset=dataset)
    store = store or FakeStore()
    if sizes is not None:
        store.sizes = sizes
    run = asyncio.run(runner.execute(plan, tmp_path / "runs" / run_id, run_id, opener(store),
                                     log=lambda line: None))
    return run, store


def test_a_run_records_field_preprocessing_query_preprocessing_and_index_sizes(tmp_path, dataset):
    run, store = run_with_fields(tmp_path, dataset, sizes_record())
    assert [(f.name, f.source, f.normalizer) for f in store.fields] == [("text_lower", "text", "lowercase")]
    environment = run.manifest.environment
    assert environment["fields"]["text_lower"] == {
        "field": "text_lower", "source": "text", "normalizer": "lowercase", "normalizer_version": "1",
        "chunks": 9, "normalize_ms": 13.5, "written_now": True}
    assert environment["index_size"]["collections"]["Chunks"]["fields"]["text_lower"] == 880
    by_configuration = {}
    for result in run.results:
        by_configuration.setdefault(result.configuration_id, set()).add(result.preprocess_ms)
    assert by_configuration["text.b-lower"] == {0.5}  # normalized queries
    assert by_configuration["text"] == {0.0} and by_configuration["vector.fake.p-instruct"] == {0.0}


def test_a_run_without_fields_records_no_field_and_zero_query_preprocessing(tmp_path, dataset):
    run, store = run_with_fields(tmp_path, dataset, data=base_config())
    assert store.fields == [] and run.manifest.environment["fields"] == {}
    assert {r.preprocess_ms for r in run.results} == {0.0}
    assert run.manifest.environment["index_size"] == {"available": False, "reason": "a fake store has no disk"}


# ---- report -------------------------------------------------------------------------------

def read_csv(path):
    with path.open(encoding="utf-8") as f:
        return {row["configuration"]: row for row in csv.DictReader(f)}


def test_the_report_has_a_cost_section_with_the_numbers_in_json_and_csv(tmp_path, dataset):
    run, _ = run_with_fields(tmp_path, dataset, sizes_record())
    loaded, runs = load(dataset.directory, [run.directory])
    doc = build_report(loaded, runs, tmp_path / "report", samples=0)
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    cost_section = text.split("\n## Cost\n", 1)[1].split("\n## ", 1)[0]
    assert "do not predict production size exactly" in cost_section
    assert "| BM25, fields text_lower×1 | 9.8 KiB | text_lower | 880 B | +88 % | 1.500 | 0.50 / 0.50 |" \
        in cost_section
    assert "| BM25 | 9.8 KiB | none | 0 B | 0 % | 0.000 | 0.00 / 0.00 |" in cost_section  # zero, not missing
    assert "searchable text fields: `text` 1000 B, `text_lower` 880 B, `title` 100 B" in cost_section
    entries = {e["configuration"]: e for e in doc["cost"]["configurations"]}
    lower = entries["text.b-lower"]
    assert (lower["extra_field_bytes"], lower["extra_share_of_text"], lower["ingest_ms_per_1000_chunks"]) == \
        (880, 0.88, 1500.0)
    assert lower["field_details"][0]["normalizer"] == "lowercase"
    assert json.loads((tmp_path / "report" / "report.json").read_text())["cost"]["configurations"][0]["status"] \
        == "measured"
    rows = read_csv(tmp_path / "report" / "cost.csv")
    assert rows["text.b-lower"]["extra_field_bytes"] == "880" and rows["text.b-lower"]["chunks_bytes"] == "10000"
    assert rows["text"]["ingest_ms_per_1000_chunks"] == "0.0" and rows["text"]["query_preprocess_ms_p50"] == "0.0"
    assert "`cost.csv`" in text


def test_unavailable_sizes_are_explained_and_times_still_shown(tmp_path, dataset):
    run, _ = run_with_fields(tmp_path, dataset)
    loaded, runs = load(dataset.directory, [run.directory])
    doc = build_report(loaded, runs, tmp_path / "report", samples=0)
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    assert "sizes not measured (a fake store has no disk)" in text
    lower = {e["configuration"]: e for e in doc["cost"]["configurations"]}["text.b-lower"]
    assert lower["extra_field_bytes"] is None and lower["ingest_ms_per_1000_chunks"] == 1500.0


def test_a_run_saved_before_cost_recording_still_reports_and_says_the_numbers_are_missing(tmp_path, dataset):
    old = fixture.build_run(tmp_path / "runs" / "fixture-run", dataset)  # no fields, sizes or preprocess_ms
    assert all(r.preprocess_ms is None for r in old.results) and "index_size" not in old.manifest.environment
    loaded, runs = load(dataset.directory, [old.directory])
    doc = build_report(loaded, runs, tmp_path / "report", samples=0)
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    cost_section = text.split("\n## Cost\n", 1)[1].split("\n## ", 1)[0]
    assert "| BM25 | not recorded | – | not recorded | not recorded | not recorded | not recorded |" in cost_section
    assert f"- Run `fixture-run`: sizes {MISSING}." in cost_section
    assert "run them again to measure them" in cost_section
    assert {e["status"] for e in doc["cost"]["configurations"]} == {MISSING}
    rows = read_csv(tmp_path / "report" / "cost.csv")
    assert rows["bm25"]["query_preprocess_ms_p50"] == "" and rows["bm25"]["ingest_ms"] == ""


def test_old_and_new_runs_report_together(tmp_path, dataset):
    old = fixture.build_run(tmp_path / "runs" / "fixture-run", dataset)
    new, _ = run_with_fields(tmp_path, dataset, sizes_record())
    loaded, runs = load(dataset.directory, [old.directory, new.directory])
    doc = build_report(loaded, runs, tmp_path / "report", samples=0)
    statuses = {e["configuration"]: e["status"] for e in doc["cost"]["configurations"]}
    assert statuses["bm25"] == MISSING and statuses["text.b-lower"] == "measured"


def test_a_written_run_keeps_preprocess_times(tmp_path, dataset):
    results = [r.model_copy(update={"preprocess_ms": 0.25}) for r in fixture.build_run(
        tmp_path / "old", dataset).results if r.error is None]
    run = write_run(tmp_path / "new", {"run_id": "new", "created": fixture.CREATED, "dataset": dataset.ref(),
                                       "configurations": fixture.CONFIGURATIONS}, results, dataset)
    assert {r.preprocess_ms for r in run.results} == {0.25}


# ---- cost across sessions and of the scored queries ---------------------------------------

def cost_entries(dataset, run, exclude_inconsistent=False):
    """The report's cost (as ``build_report`` computes it, without rendering plots)."""
    loaded, runs = load(dataset.directory, [run.directory])
    configs, rows = score(loaded, runs, exclude_inconsistent)
    costs = cost(configs, runs, rows)
    return {e["configuration"]: e for e in costs["configurations"]}, costs, latency(configs, rows)


def test_an_extended_run_keeps_the_cost_of_its_earlier_sessions(tmp_path, dataset):
    """Session 1 writes the extra field and measures the store; session 2 extends the run with a
    configuration of a config that declares no field, on a store whose disk it cannot read."""
    run_with_fields(tmp_path, dataset, sizes_record())
    second = base_config(grid={"modes": ["vector"], "query_prefixes": {"fake": ["none"]}})
    run, _ = run_with_fields(tmp_path, dataset, data=second)
    environment = run.manifest.environment
    assert environment["fields"] == {} and environment["index_size"]["available"] is False
    assert "text_lower" in environment["sessions"][0]["fields"]
    entries, costs, _ = cost_entries(dataset, run)
    lower = entries["text.b-lower"]
    assert lower["status"] == "measured" and lower["extra_fields"] == "text_lower"
    assert (lower["extra_field_bytes"], lower["extra_share_of_text"], lower["ingest_ms"]) == (880, 0.88, 13.5)
    assert lower["query_preprocess_ms_p50"] == 0.5
    assert entries["vector.fake.p-none"]["chunks_bytes"] == 10000  # the store measured in session 1


def test_a_run_finished_by_a_session_without_searches_keeps_its_cost(tmp_path, dataset, monkeypatch):
    """Every search is logged, then the session is interrupted before the run is written; the
    next session has nothing to search and only writes the run."""
    finish = runner.finish

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt()
    monkeypatch.setattr(runner, "finish", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run_with_fields(tmp_path, dataset, sizes_record())
    monkeypatch.setattr(runner, "finish", finish)
    store = FakeStore()
    run, _ = run_with_fields(tmp_path, dataset, store=store)
    assert store.calls == []  # nothing searched again
    assert "fields" not in run.manifest.environment and "index_size" not in run.manifest.environment
    entries, costs, _ = cost_entries(dataset, run)
    assert {e["status"] for e in entries.values()} == {"measured"}
    assert (entries["text.b-lower"]["extra_field_bytes"], entries["text.b-lower"]["ingest_ms"]) == (880, 13.5)
    assert (entries["text"]["extra_field_bytes"], entries["text"]["ingest_ms"]) == (0, 0.0)


def test_query_preprocessing_covers_the_queries_the_report_scores(tmp_path, dataset):
    run, _ = run_with_fields(tmp_path, dataset, sizes_record())
    entries, _, times = cost_entries(dataset, run, exclude_inconsistent=True)
    searches = {t["configuration"]: t["searches"] for t in times}
    assert searches["text.b-lower"] == 6  # the inconsistent intent's three queries are left out
    assert {c: e["query_preprocess_n"] for c, e in entries.items()} == searches


def test_a_measured_configuration_without_successful_searches_is_not_called_unrecorded(tmp_path, dataset):
    store = FakeStore(fail=lambda configuration_id, text: configuration_id == "text.b-lower")
    run, _ = run_with_fields(tmp_path, dataset, sizes_record(), store=store)
    entries, costs, _ = cost_entries(dataset, run)
    lower = entries["text.b-lower"]
    assert (lower["status"], lower["query_preprocess_n"], lower["query_preprocess_ms_p50"]) == ("measured", 0, None)
    lines = cost_markdown(costs, {"text.b-lower": "BM25, fields text_lower×1"}, table)
    assert "| BM25, fields text_lower×1 | 9.8 KiB | text_lower | 880 B | +88 % | 1.500 | – |" in lines
