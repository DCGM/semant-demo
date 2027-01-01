"""Queries without diacritics derived from the dataset's queries (#1069): the derivation, the
runner switch, the run contract and the report slice, on the synthetic fixture."""
import asyncio
import csv
import json

import pytest

from semant_demo.benchmarks.search_relevance import runner
from semant_demo.benchmarks.search_relevance.analysis import SCORED, score, score_variant
from semant_demo.benchmarks.search_relevance.contracts import (
    MANIFEST, ContractError, Query, RunResult, load_run, sha256_file, write_run)
from semant_demo.benchmarks.search_relevance.query_variants import (
    NO_DIACRITICS, derive, derive_queries, remove_diacritics)
from semant_demo.benchmarks.search_relevance.report import NO_DIACRITICS_SECTION, build_report
from semant_demo.benchmarks.search_relevance.runner_config import ConfigError
from tests import search_benchmark_fixture as fixture
from tests.test_search_benchmark_runner import FakeStore, base_config, opener, plan_for

COPIES = {"fire-lhota.ces:no-diacritics": "Kdy vyhorela stodola v Lhote?",
          "railway-vienna.ces:no-diacritics": "zeleznice Praha Viden otevreni",
          "railway-vienna.deu:no-diacritics": "Eisenbahn Prag Wien Eroffnung",
          "school-council.ces:no-diacritics": "obecni rada nova skola"}
"""The fixture's queries with diacritics, without them; English and two German queries have none."""


@pytest.fixture
def dataset(tmp_path):
    return fixture.build_dataset(tmp_path / "dataset")


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("FAKE_EMBEDDING_KEY", "not-a-real-key")


# ---- derivation ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("žena", "zena"), ("Příliš žluťoučký kůň úpěl ďábelské ódy", "Prilis zlutoucky kun upel dabelske ody"),
    ("ŽLUŤOUČKÝ KŮŇ", "ZLUTOUCKY KUN"), ("Řeka Ústí", "Reka Usti"),
    ("Müller", "Muller"), ("Größe Ärger Öl Übel", "Grosse Arger Ol Ubel"),
    ("Straße", "Strasse"), ("GROẞE STRAẞE", "GROSSE STRASSE"),
    ("Łódź, Øresund, Æsir, Œuvre, Đakovo, Þór", "Lodz, Oresund, AEsir, OEuvre, Dakovo, THor"),
    ("council new school", "council new school"), ("12. března 1890 – „noviny“", "12. brezna 1890 – „noviny“"),
])
def test_diacritics_are_removed_as_weaviates_ascii_fold_removes_them(text, expected):
    assert remove_diacritics(text) == expected
    assert remove_diacritics(expected) == expected  # idempotent: a copy has no copy


def test_a_decomposed_text_loses_its_marks_too():
    assert remove_diacritics("žena") == "zena"  # ž as z + combining caron


def test_a_copy_keeps_the_originals_intent_and_language():
    query = Query(query_id="fire-lhota.ces", intent_id="fire-lhota", language="ces", text="Kdy vyhořela stodola?")
    copy = derive(query, NO_DIACRITICS)
    assert copy == Query(query_id="fire-lhota.ces:no-diacritics", intent_id="fire-lhota", language="ces",
                         text="Kdy vyhorela stodola?")
    assert derive(query.model_copy(update={"text": "When did it burn?"}), NO_DIACRITICS) is None


def test_only_queries_with_diacritics_get_a_copy(dataset):
    copies = derive_queries(dataset.queries.values(), (NO_DIACRITICS,))
    assert {i: copy.text for i, (copy, _, _) in copies.items()} == COPIES
    assert all(original == i.removesuffix(":no-diacritics") and variant == NO_DIACRITICS
               for i, (_, original, variant) in copies.items())
    assert derive_queries(dataset.queries.values(), (NO_DIACRITICS,)) == copies  # deterministic


# ---- runner -------------------------------------------------------------------------------

def run(plan, tmp_path, store, run_id):
    return asyncio.run(runner.execute(plan, tmp_path / "runs" / run_id, run_id, opener(store), log=lambda line: None))


def test_the_switch_runs_each_query_with_diacritics_also_without_them(tmp_path, dataset):
    with_copies = run(plan_for(tmp_path, dataset, base_config(query_variants=[NO_DIACRITICS])), tmp_path,
                      store := FakeStore(), "with")
    without = run(plan_for(tmp_path, dataset, base_config()), tmp_path, FakeStore(), "without")
    derived = [r for r in with_copies.results if r.variant is not None]
    assert {r.query_id for r in derived} == set(COPIES)
    assert len(derived) == 3 * len(COPIES)  # every configuration
    assert all(r.derived_from == r.query_id.removesuffix(":no-diacritics") and r.variant == NO_DIACRITICS
               and r.error is None and r.hits for r in derived)
    assert {text for _, text in store.calls} >= set(COPIES.values())  # the copy's text is what is searched
    # The dataset queries' results are those of a run without the switch.
    assert [r for r in with_copies.results if r.variant is None] == list(without.results)
    assert all(r.variant is None for r in without.results)
    environment = with_copies.manifest.environment
    assert environment["query_variants"] == [NO_DIACRITICS] and environment["queries_derived"] == 4
    assert environment["queries_selected"] == 9
    assert "query_variants" not in without.manifest.environment
    assert load_run(with_copies.directory, dataset).results == with_copies.results


def test_copies_are_derived_from_the_queries_the_budget_selected(tmp_path, dataset):
    plan = plan_for(tmp_path, dataset, base_config(query_variants=[NO_DIACRITICS],
                                                   budget={"languages": ["deu", "eng"]}))
    assert plan.derived == {"railway-vienna.deu:no-diacritics": ("railway-vienna.deu", NO_DIACRITICS)}
    assert len(plan.queries) == 7


def test_switching_it_on_later_adds_only_the_copies_to_a_run(tmp_path, dataset):
    run(plan_for(tmp_path, dataset, base_config()), tmp_path, FakeStore(), "r1")
    store = FakeStore()
    extended = run(plan_for(tmp_path, dataset, base_config(query_variants=[NO_DIACRITICS])), tmp_path, store, "r1")
    assert sorted(text for _, text in store.calls) == sorted(list(COPIES.values()) * 3)
    assert len(extended.results) == 3 * (9 + 4)


def test_a_dry_run_counts_the_copies(tmp_path, dataset):
    lines = []
    plan = plan_for(tmp_path, dataset, base_config(query_variants=[NO_DIACRITICS]))
    runner.dry_run(plan, tmp_path / "runs" / "dry", "dry", False, lines.append)
    assert lines[0].startswith("dataset fixture v0: 9 queries selected of 9")
    assert lines[1] == "query variants no-diacritics: 4 derived queries (ces 3, deu 1)"
    assert lines[-1].endswith("39 searches to do (nothing was searched: dry run)")


@pytest.mark.parametrize("variants, message", [(["typos"], "query_variants"),
                                              ([NO_DIACRITICS, NO_DIACRITICS], "each variant once")])
def test_unknown_or_repeated_variants_are_refused(tmp_path, dataset, variants, message):
    with pytest.raises(ConfigError, match=message):
        plan_for(tmp_path, dataset, base_config(query_variants=variants))


# ---- run contract -------------------------------------------------------------------------

def test_a_derived_result_names_its_original_and_variant():
    with pytest.raises(ValueError, match="go together"):
        RunResult(configuration_id="bm25", query_id="a.ces:no-diacritics", variant=NO_DIACRITICS)
    with pytest.raises(ValueError, match="a.ces:no-diacritics"):
        RunResult(configuration_id="bm25", query_id="b.ces", derived_from="a.ces", variant=NO_DIACRITICS)


@pytest.mark.parametrize("derived_from, query_id", [("unknown.ces", "unknown.ces:no-diacritics"),
                                                     ("fire-lhota.ces", "fire-lhota.ces:no-diacritics")])
def test_a_run_refuses_a_copy_of_an_unknown_query_or_one_named_as_a_dataset_query(
        tmp_path, dataset, derived_from, query_id):
    queries = dict(dataset.queries)
    if derived_from == "fire-lhota.ces":  # a dataset that has a query of the derived id
        queries[query_id] = queries[derived_from].model_copy(update={"query_id": query_id})
        dataset = fixture.write_dataset(tmp_path / "other", fixture.MANIFEST, fixture.corpus(), fixture.INTENTS,
                                        queries.values(), fixture.qrels())
    result = RunResult(configuration_id="bm25", query_id=query_id, derived_from=derived_from, variant=NO_DIACRITICS)
    with pytest.raises(ContractError, match="derived from an unknown query"):
        write_run(tmp_path / "run", {"run_id": "r", "dataset": dataset.ref(),
                                     "configurations": fixture.CONFIGURATIONS}, [result], dataset)


def _as_saved_before_the_change(run) -> None:
    """Rewrite a run's results without the fields #1069 added, as a run saved before it."""
    results = run.directory / "results.jsonl"
    lines = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines()]
    assert all(line.pop("variant") is None and line.pop("derived_from") is None for line in lines)
    results.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    manifest = json.loads((run.directory / MANIFEST).read_text(encoding="utf-8"))
    manifest["files"]["results.jsonl"]["sha256"] = sha256_file(results)
    (run.directory / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")


# ---- report -------------------------------------------------------------------------------

def test_copies_are_scored_with_their_intents_qrels_and_paired_with_their_original(tmp_path, dataset):
    run = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    configs, rows = score_variant(dataset, [run], NO_DIACRITICS)
    assert [c.label for c in configs] == ["bm25", "vector"]
    assert {(r.configuration, r.query_id) for r in rows} == {(c, q) for c in ("bm25", "vector") for q in COPIES}
    originals = {(r.configuration, r.query_id): r for r in score(dataset, [run])[1]}
    for row in rows:
        original = originals[row.configuration, row.derived_from]
        assert (row.intent_id, row.query_language, row.slices) == (original.intent_id, original.query_language,
                                                                   original.slices)
        if row.configuration == "vector":  # ranked as its original: the same scores
            assert row.status == SCORED and row.metrics == original.metrics
        else:  # BM25 found nothing for the copy
            assert row.metrics["ndcg@10"] == 0 and row.metrics["hit@10"] == 0


def test_the_report_shows_the_slice_and_the_paired_loss(tmp_path, dataset):
    run = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    doc = build_report(dataset, [run], tmp_path / "report", samples=200)
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    assert f"\n## {NO_DIACRITICS_SECTION}\n" in text
    assert "- Queries with a copy: 4 of 9 (ces 3 of 3, deu 1 of 3, eng 0 of 3)." in text
    slice_ = doc["no_diacritics"]
    assert slice_["configurations"] == ["bm25", "vector"] and slice_["queries_with_copy"] == 4
    rows = {(r.configuration, r.query_id): r for r in score(dataset, [run])[1]}

    def paired(configuration, language, metric="ndcg@10"):
        return next(e for e in slice_["paired"] if (e["configuration"], e["query_language"], e["metric"])
                    == (configuration, language, metric))
    originals = [rows["bm25", q.removesuffix(":no-diacritics")].metrics["ndcg@10"] for q in COPIES]
    bm25 = paired("bm25", "all")
    assert bm25["n"] == 4 and bm25["clusters"] == 3 and bm25["b"] == 0
    assert bm25["a"] == pytest.approx(sum(originals) / 4) and bm25["delta"] == pytest.approx(-sum(originals) / 4)
    assert paired("bm25", "deu")["n"] == 1 and paired("bm25", "ces")["n"] == 3
    assert {e["query_language"] for e in slice_["paired"]} == {"all", "ces", "deu"}
    vector = paired("vector", "all")
    assert vector["delta"] == 0 and vector["low"] == vector["high"] == 0
    summaries = {(e["configuration"], e["group"]): e for e in slice_["summaries"]}
    assert summaries["bm25", "original queries"]["scored"] == 9
    assert summaries["bm25", "originals with a copy"]["scored"] == 4
    assert summaries["bm25", "without diacritics"]["metrics"]["ndcg@10"]["mean"] == 0
    with (tmp_path / "report" / "no_diacritics_queries.csv").open(encoding="utf-8") as f:
        queries = list(csv.DictReader(f))
    assert {(q["configuration"], q["query_id"], q["derived_from"]) for q in queries} == {
        (c, q, q.removesuffix(":no-diacritics")) for c in ("bm25", "vector") for q in COPIES}
    assert (tmp_path / "report" / "no_diacritics.csv").read_text(encoding="utf-8").count("\nbm25,paired,") == 3 * 13


def test_overall_results_are_those_of_a_run_without_the_switch(tmp_path, dataset):
    with_copies = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    without = fixture.build_run(tmp_path / "runs" / "plain", dataset)
    a = build_report(dataset, [with_copies], tmp_path / "a", samples=200)
    b = build_report(dataset, [without], tmp_path / "b", samples=200)
    assert a["aggregates"] == b["aggregates"] and a["queries"] == b["queries"] and a["latency"] == b["latency"]
    for name in ("summary.csv", "queries.csv", "latency.csv", "examples.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert "no_diacritics" not in b and not (tmp_path / "b" / "no_diacritics.csv").exists()
    assert NO_DIACRITICS_SECTION not in (tmp_path / "b" / "report.md").read_text(encoding="utf-8")


def test_a_run_saved_before_the_change_still_produces_a_report(tmp_path, dataset):
    run = fixture.build_run(tmp_path / "runs" / "old", dataset)
    expected = build_report(dataset, [run], tmp_path / "expected", samples=200)
    _as_saved_before_the_change(run)
    old = load_run(run.directory, dataset)
    doc = build_report(dataset, [old], tmp_path / "report", samples=200)
    assert doc["aggregates"] == expected["aggregates"] and "no_diacritics" not in doc


def test_a_configuration_run_without_the_switch_is_named_and_left_out_of_the_slice(tmp_path, dataset):
    copies = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True, run_id="copies")
    plain = fixture.build_run(tmp_path / "runs" / "plain", dataset, run_id="plain")
    doc = build_report(dataset, [copies, plain], tmp_path / "report", samples=0)
    assert doc["no_diacritics"]["configurations"] == ["copies/bm25", "copies/vector"]
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    assert "- Run without copies, so not in this section:" in text


# ---- review findings ----------------------------------------------------------------------

def test_the_copy_counts_are_of_the_queries_left_after_excluding_inconsistent_intents(tmp_path, dataset):
    """fire-lhota has an inconsistent qrel: excluded, it leaves 6 queries, 3 of them with a copy."""
    run = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    build_report(dataset, [run], tmp_path / "report", exclude_inconsistent=True, samples=50)
    text = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    assert "- Queries with a copy: 3 of 6 (ces 2 of 2, deu 1 of 2, eng 0 of 2)." in text


def test_no_section_when_every_intent_with_a_copy_is_excluded(tmp_path):
    """Every intent with diacritics has an inconsistent qrel; one consistent intent has none."""
    intents = [*fixture.INTENTS, fixture.Intent(intent_id="plain", style="keywords", need="Plain words.",
                                                source_chunk_ids=(fixture.chunk_id(5),), source_language="eng")]
    queries = [*fixture.queries(), Query(query_id="plain.eng", intent_id="plain", language="eng", text="grain prices")]
    qrels = [q.model_copy(update={"language_grades": {"ces": 2, "eng": 1}, "consistent": False})
             if q.grade and q.language_grades is None else q for q in fixture.qrels()]
    qrels.append(fixture.Qrel(intent_id="plain", chunk_id=fixture.chunk_id(5), grade=2, judge=fixture.JUDGE,
                              pooled_by=("source",)))
    dataset = fixture.write_dataset(tmp_path / "dataset", fixture.MANIFEST, fixture.corpus(), intents, queries, qrels)
    run = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    doc = build_report(dataset, [run], tmp_path / "report", exclude_inconsistent=True, samples=50)
    assert [q["query_id"] for q in doc["queries"]] == ["plain.eng", "plain.eng"]  # bm25 and vector
    assert "no_diacritics" not in doc and not (tmp_path / "report" / "no_diacritics.csv").exists()
    assert NO_DIACRITICS_SECTION not in (tmp_path / "report" / "report.md").read_text(encoding="utf-8")


def test_a_dataset_query_with_a_derived_querys_id_is_never_scored_as_a_copy(tmp_path):
    """A dataset query ``fire-lhota.ces:no-diacritics`` (a valid id) and its own, non-derived result."""
    original = next(q for q in fixture.queries() if q.query_id == "fire-lhota.ces")
    clash = original.model_copy(update={"query_id": "fire-lhota.ces:no-diacritics", "text": "stodola Lhota"})
    dataset = fixture.write_dataset(tmp_path / "dataset", fixture.MANIFEST, fixture.corpus(), fixture.INTENTS,
                                    [*fixture.queries(), clash], fixture.qrels())
    hits = tuple(fixture.Hit(chunk_id=fixture.chunk_id(n)) for n in (1, 4))
    results = [RunResult(configuration_id="bm25", query_id=q, hits=hits) for q in dataset.queries]
    results.append(RunResult(configuration_id="bm25", query_id="school-council.ces:no-diacritics", hits=hits,
                             derived_from="school-council.ces", variant=NO_DIACRITICS))
    run = write_run(tmp_path / "run", {"run_id": "r", "dataset": dataset.ref(),
                                       "configurations": fixture.CONFIGURATIONS[:1]}, results, dataset)
    _, rows = score_variant(dataset, [run], NO_DIACRITICS)
    assert "fire-lhota.ces:no-diacritics" not in {r.query_id for r in rows}
    assert {r.query_id: r.status for r in rows}["school-council.ces:no-diacritics"] == SCORED
    assert "fire-lhota.ces:no-diacritics" in {r.query_id for r in score(dataset, [run])[1]}  # as a dataset query


def test_report_json_pairs_each_copy_with_its_original(tmp_path, dataset):
    run = fixture.build_run(tmp_path / "runs" / "copies", dataset, no_diacritics=True)
    doc = build_report(dataset, [run], tmp_path / "report", samples=50)
    with (tmp_path / "report" / "no_diacritics_queries.csv").open(encoding="utf-8") as f:
        head = next(csv.reader(f))
    for record in doc["no_diacritics"]["queries"]:
        assert set(record) == set(head)
        assert record["derived_from"] == record["query_id"].removesuffix(":no-diacritics")
        assert record["variant"] == NO_DIACRITICS
