"""Czech normalizers and query expansion of the morphology pilot (#880)."""
import unicodedata

import pytest

from semant_demo.benchmarks.search_relevance import morphology
from semant_demo.benchmarks.search_relevance.morphology import (
    NORMALIZERS, ExpansionIndex, czech_stem, expand_query, fold, normalize_text, tokens)


def normalized(variant: str, text: str, language: str = "ces") -> str:
    return normalize_text(text, NORMALIZERS[variant], language)


# ---- tokens ---------------------------------------------------------------------------------

def test_tokens_split_as_weaviates_word_tokenization_and_keep_case():
    assert tokens("Dne 12. března, v obci Lhota-Ves (č. 5)") == [
        "Dne", "12", "března", "v", "obci", "Lhota", "Ves", "č", "5"]
    assert tokens("snake_case") == ["snake", "case"]
    assert tokens(" .,- ") == []


def test_decomposed_text_gives_the_same_tokens_as_composed():
    assert tokens(unicodedata.normalize("NFD", "března")) == ["března"]


# ---- fold -----------------------------------------------------------------------------------

def test_fold_drops_case_and_diacritics_only():
    assert fold("Žluťoučký") == "zlutoucky"
    assert fold("stodoly") == "stodoly"  # not a lemmatizer
    assert fold("1848") == "1848"


# ---- stem: cases of Lucene's TestCzechStemmer -----------------------------------------------

@pytest.mark.parametrize("stem, forms", [
    ("pán", "pán páni pánové pána pánů pánovi pánům pány páne pánech pánem"),
    ("muh", "muž muži muže mužů mužům mužích mužem"),
    ("předsd", "předseda předsedové předsedy předsedů předsedovi předsedům předsedu předsedech předsedou"),
    ("soudk", "soudce soudci soudců soudcům soudcích soudcem"),
    ("kost", "kost kosti kostí kostem kostech kostmi"),
    ("žn", "žena ženy žen ženě ženám ženu ženo ženách ženou ženami"),
    ("měst", "město města měst městu městům městě městech městem městy"),
    ("kuř", "kuře kuřata kuřete kuřat kuřeti kuřatům kuřatech kuřetem kuřaty"),
    ("mlad", "mladý mladí mladého mladých mladému mladým mladé mladém mladými mladá mladou"),
    ("karl", "Karlův"),
    ("česk", "český čeští"),
    ("anglick", "anglický angličtí"),
    ("knih", "kniha knize"),
    ("hezk", "hezký hezčí"),
    ("hol", "hůl hole"),
    ("desk", "deska desek"),
    ("e", "e"),
    ("zi", "zi"),
])
def test_stem_follows_lucenes_czech_stemmer(stem, forms):
    assert {form: czech_stem(form) for form in forms.split()} == {form: stem for form in forms.split()}


# ---- normalized text ------------------------------------------------------------------------

def test_simplemma_joins_inflected_forms():
    assert normalized("simplemma", "stodoly sedláka v obcí") == "stodola sedlák v obec"
    assert normalized("simplemma+fold", "stodoly sedláka") == "stodola sedlak"


def test_simplemma_uses_the_written_case_to_tell_names_from_words():
    assert normalized("simplemma", "Brně") == "brno"
    assert normalized("simplemma", "Prahy") == "praha"
    assert normalized("simplemma", "Nováka") == "novák"


def test_simplemma_reads_all_caps_headings_as_names_or_words():
    assert normalized("simplemma", "PRAZE") == "praha"
    assert normalized("simplemma", "STODOLY") == "stodola"
    assert normalized("simplemma", "XIV ČR") == "xiv čr"


def test_ambiguous_words_get_one_fixed_lemma_whatever_the_context():
    assert normalized("simplemma", "vidím ženu").split()[-1] == normalized("simplemma", "ženu stroj").split()[0]


def test_folding_after_stemming_joins_spellings_without_diacritics():
    assert normalized("stem", "sedláka") != normalized("stem", "sedlaka")
    assert normalized("stem+fold", "sedláka") == normalized("stem+fold", "sedlaka") == "sedlak"


@pytest.mark.parametrize("variant", sorted(NORMALIZERS))
def test_numbers_and_ocr_noise_survive_every_normalizer(variant):
    assert normalized(variant, "1848 12 §§ st0dola8") == "1848 12 st0dola8"


@pytest.mark.parametrize("variant", sorted(NORMALIZERS))
@pytest.mark.parametrize("language", ["deu", "eng", "slk"])
def test_other_languages_are_returned_unchanged(variant, language):
    text = "Die Bauern von Brünn, 1848."
    assert normalized(variant, text, language) is text


@pytest.mark.parametrize("variant", sorted(NORMALIZERS))
def test_corpus_and_query_meet_on_the_same_key(variant):
    """The same word gives the same key in a chunk and in a query, whatever surrounds it."""
    assert normalized(variant, "„Stodola“, vyhořela!").split()[0] == normalized(variant, "Stodola")


def test_every_normalizer_records_its_version_and_license():
    assert set(NORMALIZERS) == {"fold", "stem", "stem+fold", "simplemma", "simplemma+fold"}
    for name, normalizer in NORMALIZERS.items():
        described = normalizer.describe()
        assert described["name"] == name and described["version"] and described["license"]
    assert NORMALIZERS["simplemma"].describe()["version"] == morphology.simplemma_version()


# ---- query expansion ------------------------------------------------------------------------

@pytest.fixture
def index():
    texts = [("stodoly stodoly stodolu", "ces"), ("Stodola stodoly stodolou", "ces"), ("stodolu Nováka", "ces"),
             ("Novák Novákovi", "ces"), ("stodolami", "deu")]
    return ExpansionIndex.build(texts, NORMALIZERS["simplemma"])


def test_expansion_adds_corpus_forms_most_frequent_first(index):
    assert index.forms("stodola") == ["stodoly", "stodolu", "stodola", "stodolou"]
    assert expand_query("stodola", index, "ces", cap=2) == "stodola stodoly stodolu"


def test_expansion_keeps_the_original_query_first_and_never_repeats_a_word(index):
    assert expand_query("vyhořela stodoly, Nováka", index, "ces", cap=10) == (
        "vyhořela stodoly, Nováka stodolu stodola stodolou novák novákovi")
    assert expand_query("stodola stodoly", index, "ces", cap=10) == "stodola stodoly stodolu stodolou"


def test_expansion_uses_only_chunks_of_the_normalizers_language(index):
    assert "stodolami" not in index.forms("stodola")


def test_quoted_words_are_not_expanded(index):
    assert expand_query('"Josef Novák" stodola', index, "ces", cap=1) == '"Josef Novák" stodola stodoly'
    assert expand_query("„Novák“", index, "ces", cap=5) == "„Novák“"


def test_unknown_words_numbers_and_other_languages_are_not_expanded(index):
    assert expand_query("st0dola 1848", index, "ces", cap=5) == "st0dola 1848"
    assert expand_query("stodola", index, "deu", cap=5) == "stodola"


def test_a_cap_of_zero_changes_nothing_and_a_negative_one_is_refused(index):
    assert expand_query("stodola", index, "ces", cap=0) == "stodola"
    with pytest.raises(ValueError):
        expand_query("stodola", index, "ces", cap=-1)


def test_equally_frequent_forms_have_a_stable_order():
    texts = [("stodolu stodoly", "ces")]
    assert ExpansionIndex.build(texts, NORMALIZERS["stem"]).forms("stodola") == ["stodolu", "stodoly"]
    assert ExpansionIndex.build([("stodoly stodolu", "ces")], NORMALIZERS["stem"]).forms("stodola") == [
        "stodolu", "stodoly"]
