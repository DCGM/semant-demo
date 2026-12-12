"""The semantic-evidence spike (#926): pairs, labels, sentences, the methods with fake models, the
measures and the commands, on the search benchmark's fixture dataset (no model, no corpus)."""
import json
import re
import unicodedata
from pathlib import Path

import pytest

from semant_demo.benchmarks.evidence_spans import __main__ as cli
from semant_demo.benchmarks.evidence_spans.lexical import BM25_STOPWORDS, bm25_lower, search_terms, term_spans
from semant_demo.benchmarks.evidence_spans.methods import (
    PAGE_SIZE, LexicalSentence, LexicalWords, SentenceSimilarity, VerbatimQuotes, mark_pages, parse_quotes,
    standout_sentence)
from semant_demo.benchmarks.evidence_spans.metrics import measure, page_summary
from semant_demo.benchmarks.evidence_spans.pairs import build_pairs, check_labels, display
from semant_demo.benchmarks.evidence_spans.records import Label, Pair, Prediction, locate
from semant_demo.benchmarks.evidence_spans.report import render, with_margin
from semant_demo.benchmarks.evidence_spans.sentences import MAX_CHARS, sentences
from semant_demo.benchmarks.search_relevance.contracts import ContractError, iter_jsonl, write_jsonl
from semant_demo.benchmarks.search_relevance.llm import InvalidReply
from tests.search_benchmark_fixture import build_dataset

QUERY_MATCHES_TS = Path(__file__).parents[2] / "semant_demo_frontend/src/features/search/queryMatches.ts"


def pair(text: str, query: str = "Lhota", pair_id: str = "p1", joins: tuple[int, ...] = (), **extra) -> Pair:
    fields = {"query_id": "q", "query_language": "ces", "chunk_id": "5e3b0000-0000-4000-8000-000000000001",
              "chunk_language": "ces", "grade": 2} | extra
    return Pair(pair_id=pair_id, query=query, text=text, joins=joins, **fields)


@pytest.fixture
def dataset(tmp_path):
    return build_dataset(tmp_path / "dataset")


#########
# Pairs #
#########

def test_pairs_are_relevant_passages_as_search_shows_them(dataset):
    pairs = build_pairs(dataset, limit=100, seed=1)

    # The six chunks graded 2, each with its intent's query in three languages.
    assert len(pairs) == 18 and len({p.pair_id for p in pairs}) == 18
    assert {p.grade for p in pairs} == {2}
    # Relevant chunks in all three languages, queries in all three: every language pair, cross-language too.
    assert {(p.query_language, p.chunk_language) for p in pairs} == {
        (q, c) for q in ("ces", "eng", "deu") for c in ("ces", "eng", "deu")}
    assert build_pairs(dataset, limit=100, seed=1) == pairs  # the seed decides the order
    assert len(build_pairs(dataset, limit=100, seed=1, min_grade=1)) == 21


def test_pairs_are_drawn_round_robin_over_language_pairs(dataset):
    first = build_pairs(dataset, limit=9, seed=7)
    # Every (query language, passage language) the dataset has is drawn before any repeats.
    assert len({(p.query_language, p.chunk_language) for p in first}) == 9


def test_display_text_and_its_joins_in_python_offsets():
    assert display("Mas-\naryk a\nBe-\nneš") == ("Masaryk a Beneš", (3, 12))
    assert display("\U0001D400 ab-\ncd") == ("\U0001D400 abcd", (4,))  # code points, not UTF-16 units
    assert display("no joins") == ("no joins", ())


##########
# Labels #
##########

def test_labels_locate_quotes_verbatim_and_report_every_problem():
    text = "Dne 12. března vyhořela v obci Lhota stodola. Hasiči přijeli pozdě."
    pairs = {"a": pair(text, pair_id="a"), "b": pair(text, pair_id="b"), "c": pair(text, pair_id="c")}
    labels = [Label(pair_id="a", status="evidence", quotes=("vyhořela v obci Lhota stodola",)),
              Label(pair_id="b", status="document_level"), Label(pair_id="c")]

    found = check_labels(pairs, labels)

    assert set(found) == {"a", "b"}  # a todo label is not labelled yet
    assert found["a"][1] == [(15, 44)] and text[15:44] == "vyhořela v obci Lhota stodola"
    assert found["b"][1] == []
    with pytest.raises(ContractError) as error:
        check_labels(pairs, [Label(pair_id="a", status="evidence", quotes=("vyhořel v obci",)),
                             Label(pair_id="b", status="evidence"), Label(pair_id="x", status="document_level")])
    assert "a: quote not found" in str(error.value) and "b: evidence without quotes" in str(error.value)
    assert "x: no such pair" in str(error.value)


def test_labels_refuse_repeated_quotes_second_labels_and_quotes_on_document_level():
    text = "Lhota vyhořela. Hasiči z obce Lhota přijeli pozdě."
    pairs = {"a": pair(text, pair_id="a")}
    for labels, problem in [
        ([Label(pair_id="a", status="evidence", quotes=("Lhota",))], "a: quote occurs 2 times, quote more"),
        ([Label(pair_id="a", status="document_level"), Label(pair_id="a")], "a: labelled twice"),
        ([Label(pair_id="a", status="document_level", quotes=("Lhota",))], "a: document_level with quotes"),
    ]:
        with pytest.raises(ContractError, match=problem):
            check_labels(pairs, labels)
    assert check_labels(pairs, [Label(pair_id="a", status="evidence", quotes=("obce Lhota",))])["a"][1] == [(25, 35)]


def test_a_quote_is_found_as_given_or_composed_in_the_unchanged_text():
    text = "Pan Beneš přijel."
    assert locate(text, unicodedata.normalize("NFD", " Beneš ")) == (4, 9)
    decomposed = unicodedata.normalize("NFD", text)  # a passage stored decomposed: copied as stored, or composed
    assert locate(decomposed, decomposed[4:10]) == (4, 10)
    assert locate(decomposed, "Beneš") is None  # composed, it is not in the decomposed text (nor for BM25)
    assert locate(text, "Beneš přijel!") is None
    assert locate(text, "  ") is None
    assert locate("a b a b", "a b") == (0, 3)  # the first occurrence


#############
# Sentences #
#############

def texts(text: str) -> list[str]:
    return [text[s:e] for s, e in sentences(text)]


def test_sentences_end_before_a_capital_letter_not_after_initials_numbers_or_abbreviations():
    text = ("Dne 12. března navštívil T. G. Masaryk obec Lhota. Přivítal ho starosta Novák, viz str. 5. "
            "„Vítejte!“ zvolal. Am 3. Mai kam Dr. Weber nach Brünn. Was it Mr. Smith at the hall? Yes.")
    assert texts(text) == [
        "Dne 12. března navštívil T. G. Masaryk obec Lhota.",
        "Přivítal ho starosta Novák, viz str. 5. „Vítejte!“ zvolal.",  # "5." ends no sentence (a number)
        "Am 3. Mai kam Dr. Weber nach Brünn.",
        "Was it Mr. Smith at the hall? Yes.",  # "Yes." is a fragment: it joins its neighbour
    ]


def test_sentences_cover_the_text_and_long_ones_are_cut_at_clauses():
    clause = "slovo " * 20
    text = f"Začátek. {clause.strip()}; {clause.strip()}, {clause.strip()}: {clause.strip()}. Konec věty zde."
    spans = sentences(text)
    assert all(end - start <= MAX_CHARS for start, end in spans)
    assert all(not text[s].isspace() and not text[e - 1].isspace() for s, e in spans)
    covered = "".join(text[s:e] for s, e in spans)
    assert covered.replace(" ", "") == text.replace(" ", "")
    assert sentences("") == [] and texts("one lowercase run. still the same") == ["one lowercase run. still the same"]


def test_a_sentence_without_clause_marks_stays_whole():
    text = "x" * (MAX_CHARS + 50)
    assert sentences(text) == [(0, len(text))]


###########
# Lexical #
###########

@pytest.mark.skipif(not QUERY_MATCHES_TS.exists(), reason="queryMatches.ts arrives with #925 (PR #927)")
def test_the_stopwords_are_the_browsers():
    source = QUERY_MATCHES_TS.read_text(encoding="utf-8")
    block = re.search(r"BM25_STOPWORDS[^=]*= new Set\(\[(.*?)\]\)", source, re.S)
    assert block is not None
    assert set(re.findall(r"'([^']+)'", block.group(1))) == BM25_STOPWORDS


def test_lexical_marks_follow_the_browser_rule():
    assert search_terms("The Masaryk a BENEŠ, the masaryk") == ["masaryk", "beneš"]
    assert bm25_lower("İSTANBUL") == "istanbul" and bm25_lower("ΟΔΟΣ") == "οδοσ"
    text = "Masaryk a Masaryk_x Brno-Pole"
    assert term_spans(text, ["masaryk", "brno"]) == [(0, 7), (10, 17), (20, 24)]  # "_" splits words, as \p{L}\p{N}
    # The display text joined "Mas-\naryk": BM25 indexed two words.
    assert term_spans("Masaryk a Masaryk", ["aryk"], [3]) == [(3, 7)]
    assert term_spans("Masaryk a Masaryk", ["masaryk"], [3]) == [(10, 17)]
    assert term_spans("Masaryk", ["mas", "aryk"], [3]) == [(0, 7)]  # touching parts are one mark


###########
# Methods #
###########

TEXT = ("Obecní rada zasedala v pondělí večer. Starosta přednesl zprávu o hospodaření obce. "
        "Bylo rozhodnuto postavit novou školu u kostela. Pak se jednalo o cestách.")


async def test_lexical_methods_mark_words_and_the_sentence_with_most_of_them():
    p = pair(TEXT, query="nová škola u kostela")
    words = await LexicalWords().mark(p)
    assert [TEXT[s:e] for s, e in words.spans] == ["u", "kostela"]  # "nová", "škola" differ by form
    sentence = await LexicalSentence().mark(p)
    assert [TEXT[s:e] for s, e in sentence.spans] == ["Bylo rozhodnuto postavit novou školu u kostela."]
    assert (await LexicalSentence().mark(pair(TEXT, query="železnice"))).spans == ()
    # Two terms in one word split at a join count as two, not as the shown word.
    joined = "V obci Masaryk zde byl. Pan Novák a pan Masaryk přijeli spolu."
    two = await LexicalSentence().mark(pair(joined, query="mas aryk novák", joins=(10,)))
    assert [joined[s:e] for s, e in two.spans] == ["V obci Masaryk zde byl."]


class FakeEmbedder:
    """Vectors chosen per text: the query and the school sentence point the same way."""

    def __init__(self):
        self.document_calls = 0

    async def embed_query(self, query):
        return [1.0, 0.0]

    async def embed_documents(self, texts):
        self.document_calls += 1
        return [[1.0, 0.1] if "školu" in t else [0.2, 1.0] for t in texts]


async def test_sentence_similarity_marks_a_sentence_that_stands_out():
    embedder = FakeEmbedder()
    method = SentenceSimilarity(embedder, margin=0.05, vector={"id": "fake"})

    marked = await method.mark(pair(TEXT, query="kdy se stavěla škola"))

    assert [TEXT[s:e] for s, e in marked.spans] == ["Bylo rozhodnuto postavit novou školu u kostela."]
    assert len(marked.details["scores"]) == len(marked.details["sentences"]) == 4
    # Too small a lead marks nothing; the report recomputes any margin from the stored scores.
    assert with_margin(marked, 0.9).spans == ()
    assert with_margin(marked, 0.0).spans == marked.spans
    assert standout_sentence([[0, 5]], [0.9], 0.0) == ()  # one sentence: marking all of it says nothing


class FailingEmbedder(FakeEmbedder):
    async def embed_documents(self, texts):
        raise TimeoutError


async def test_a_failed_embedding_marks_nothing_and_the_run_goes_on():
    method = SentenceSimilarity(FailingEmbedder(), margin=0.05, vector={"id": "fake"})
    predictions, _ = await mark_pages(method, [pair(TEXT, pair_id="a"), pair(TEXT, pair_id="b")], concurrency=2)
    assert [(p.spans, p.error) for p in predictions] == [((), "embedding_failed: TimeoutError")] * 2
    blank = FakeEmbedder()
    marked = await SentenceSimilarity(blank, margin=0.05, vector={}).mark(pair("   ", pair_id="c"))
    assert marked.spans == () and marked.error is None and blank.document_calls == 0  # no empty request


async def test_a_repeated_quote_marks_every_occurrence_and_is_counted():
    text = "Lhota vyhořela. Hasiči z obce Lhota přijeli pozdě."

    async def ask(messages):
        return ["Lhota"], None

    marked = await VerbatimQuotes(ask, {}).mark(pair(text))
    assert marked.spans == ((0, 5), (30, 35)) and marked.details["repeated"] == 1


async def test_verbatim_quotes_keep_only_quotes_found_in_the_passage():
    replies = {"p1": (["Bylo rozhodnuto postavit novou školu", "postavit školu", "Bylo rozhodnuto postavit novou školu"],
                      None),
               "p2": (None, "model_failed: ReadTimeout")}
    asked = []

    async def ask(messages):
        asked.append(messages)
        return replies["p1" if "kostel" in messages[1]["content"] else "p2"]

    method = VerbatimQuotes(ask, {"model": "fake"})
    marked = await method.mark(pair(TEXT, query="škola"))
    assert [TEXT[s:e] for s, e in marked.spans] == ["Bylo rozhodnuto postavit novou školu"]
    assert marked.details == {"returned": 3, "rejected": ["postavit školu"], "repeated": 0}
    failed = await method.mark(pair("Jiný text bez toho slova.", query="škola", pair_id="p2"))
    assert failed.spans == () and failed.error == "model_failed: ReadTimeout"
    assert "Copy every quote exactly" in asked[0][0]["content"] and "Passage:\n" + TEXT in asked[0][1]["content"]
    assert method.provenance()["prompt_version"] == "evidence-quotes/1"


def test_quote_replies_are_parsed_or_refused_without_text():
    assert parse_quotes('```json\n{"quotes": ["a", "b"]}\n```') == ["a", "b"]
    assert parse_quotes('{"quotes": ["1", "2", "3", "4"]}') == ["1", "2", "3"]
    assert parse_quotes('Here they are:\n```JSON\n{"quotes": ["a"]}\n```') == ["a"]
    for reply in ("Sure! Here", '{"quotes": "a"}', '["a"]', '{"quotes": [1]}'):
        with pytest.raises(InvalidReply):
            parse_quotes(reply)


async def test_pages_are_timed_and_costed_one_at_a_time():
    pairs = [pair(TEXT, pair_id=f"p{i}") for i in range(PAGE_SIZE + 5)]
    spent = iter([0.0, 0.25, 0.25, 0.3])

    predictions, pages = await mark_pages(LexicalWords(), pairs, concurrency=3, cost=lambda: next(spent))

    assert [p.pair_id for p in predictions] == [p.pair_id for p in pairs]
    assert [page.pairs for page in pages] == [PAGE_SIZE, 5]
    assert [page.cost_usd for page in pages] == [0.25, 0.05]
    assert page_summary([{"pairs": 20, "seconds": 1.0, "cost_usd": 0.2}, {"pairs": 20, "seconds": 3.0, "cost_usd": 0.4},
                         {"pairs": 5, "seconds": 9.0, "cost_usd": None}]) == {
        "pages": 2, "page_size": 20, "page_seconds_p50": 2.0, "page_seconds_p95": 2.9, "page_cost_usd_mean": 0.3}


############
# Measures #
############

def test_measures_count_hits_misses_unmarked_and_misleading_marks():
    labelled = {"hit": (Label(pair_id="hit", status="evidence"), [(10, 20)]),
                "miss": (Label(pair_id="miss", status="evidence"), [(10, 20)]),
                "none": (Label(pair_id="none", status="evidence"), [(10, 20)]),
                "doc": (Label(pair_id="doc", status="document_level"), []),
                "clean": (Label(pair_id="clean", status="document_level"), []),
                "absent": (Label(pair_id="absent", status="evidence"), [(0, 1)])}
    predictions = {
        "hit": Prediction(pair_id="hit", method="m", spans=((0, 5), (15, 30))),  # one mark misleads
        "miss": Prediction(pair_id="miss", method="m", spans=((20, 25),)),  # touches, does not overlap
        "none": Prediction(pair_id="none", method="m", error="model_failed: X"),
        "doc": Prediction(pair_id="doc", method="m", spans=((0, 4),)),
        "clean": Prediction(pair_id="clean", method="m"),
    }

    summary = measure("m", labelled, predictions).summary()

    assert summary["pairs"] == 5 and summary["unpredicted_pairs"] == 1
    assert (summary["hit_rate"], summary["miss_rate"], summary["evidence_unmarked_rate"]) == (0.333, 0.333, 0.333)
    assert summary["document_level_marked_rate"] == 0.5 and summary["nothing_rate"] == 0.4
    assert summary["misleading_mark_share"] == 0.75  # 3 of 4 marks overlap no evidence
    assert summary["failed_pairs"] == 1 and summary["rejected_quote_share"] is None


############
# Commands #
############

def test_outputs_inside_a_git_working_tree_are_refused(tmp_path):
    with pytest.raises(ContractError, match="inside a git working tree"):
        cli.outside_repository(Path(__file__).parent / "pairs.jsonl")
    other = tmp_path / "other-checkout"
    (other / ".git").mkdir(parents=True)  # another checkout, or a worktree (whose .git is a file)
    with pytest.raises(ContractError, match="inside a git working tree"):
        cli.outside_repository(other / "evidence/pairs.jsonl")
    assert cli.outside_repository(tmp_path / "pairs.jsonl") == (tmp_path / "pairs.jsonl").resolve()


def test_model_methods_need_the_explicit_flag(dataset, tmp_path, capsys):
    pairs = tmp_path / "work/pairs.jsonl"
    assert cli.main(["pairs", str(dataset.directory), "--out", str(pairs)]) == 0
    for method in ("sentence-similarity", "verbatim-quotes"):
        assert cli.main(["predict", str(pairs), "--method", method, "--out", str(tmp_path / "work/predictions")]) == 2
        assert "--allow-model-calls" in capsys.readouterr().err
    assert not (tmp_path / "work/predictions").exists()


def test_the_commands_from_a_dataset_to_a_report(dataset, tmp_path, capsys):
    work = tmp_path / "work"
    assert cli.main(["pairs", str(dataset.directory), "--out", str(work / "pairs.jsonl"), "--limit", "6"]) == 0
    assert cli.main(["pairs", str(dataset.directory), "--out", str(work / "pairs.jsonl")]) == 2  # never overwritten
    assert cli.main(["label-template", str(work / "pairs.jsonl"), "--out", str(work / "labels.jsonl")]) == 0
    pairs = list(iter_jsonl(work / "pairs.jsonl", Pair))
    labels = [Label(pair_id=p.pair_id, status="evidence", quotes=(p.text.split()[-1],), labeller="test") for p in pairs[:4]]
    labels += [Label(pair_id=pairs[4].pair_id, status="document_level"), Label(pair_id=pairs[5].pair_id)]
    (work / "labels.jsonl").unlink()
    write_jsonl(work / "labels.jsonl", labels)
    for method in ("lexical-words", "lexical-sentence"):
        assert cli.main(["predict", str(work / "pairs.jsonl"), "--method", method, "--out", str(work / "predictions")]) == 0
    about = json.loads((work / "predictions/lexical-words.json").read_text())
    assert about["method"]["method"] == "lexical-words" and about["pages"][0]["pairs"] == 6
    capsys.readouterr()

    assert cli.main(["report", str(work / "pairs.jsonl"), str(work / "labels.jsonl"), str(work / "predictions"),
                     "--out", str(work / "report.md"), "--examples", "1"]) == 0
    report = (work / "report.md").read_text()
    assert "Pairs: 6; labelled: 5 (4 with evidence, 1 document-level)." in report
    assert "| lexical-words | 5 |" in report and "| lexical-sentence | 5 |" in report
    assert "## Examples" in report and "{{" in report
    assert json.loads(capsys.readouterr().out)["methods"] == ["lexical-sentence", "lexical-words"]


def test_slices_by_ocr_quality_of_any_scalar_type(dataset):
    pairs = {p.pair_id: p.model_copy(update={"attributes": {"ocr_quality": i % 2}})
             for i, p in enumerate(build_pairs(dataset, limit=4, seed=1))}
    labels = [Label(pair_id=k, status="evidence", quotes=(p.text,)) for k, p in pairs.items()]
    labelled = check_labels(pairs, labels)
    runs = {"lexical-words": ({"pages": []}, {k: Prediction(pair_id=k, method="lexical-words", spans=((0, 1),))
                                              for k in pairs})}
    report = render(pairs, labelled, runs, {})
    assert "| method | same language | cross-language | OCR 0 | OCR 1 |" in report
    assert report.count("100% of 2") == 2  # each OCR value holds two pairs, all hits


def test_a_report_without_examples_quotes_no_passage(dataset, tmp_path):
    pairs = {p.pair_id: p for p in build_pairs(dataset, limit=3, seed=1)}
    labelled = check_labels(pairs, [Label(pair_id=k, status="document_level") for k in pairs])
    runs = {"lexical-words": ({"pages": []}, {k: Prediction(pair_id=k, method="lexical-words") for k in pairs})}
    report = render(pairs, labelled, runs, {"pairs_sha256": "x"})
    assert not any(p.text in report for p in pairs.values())
