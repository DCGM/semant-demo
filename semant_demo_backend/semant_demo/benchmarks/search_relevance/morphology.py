"""Czech normalizers and query expansion of the morphology pilot (#880). Experiment only: the
application does not use this module, and nothing here changes a chunk's canonical text.

A **normalizer** maps a word to a key that its inflected forms share (``stodoly``, ``stodolu`` ->
``stodola``). It is used in one of two ways, because normalizing the query alone cannot match the
inflected words of the index:

* ``normalize_text`` writes the keys of a chunk for a separate BM25 property, and those of a query
  that searches it. Both sides must use the same normalizer.
* ``expand_query`` leaves the index as it is and adds to the query the corpus' own words with the
  same key (``ExpansionIndex``). It needs no word list, so it adds no word the corpus lacks.

Normalizers are for one language; text in another is returned unchanged. No normalizer looks at
context, so an ambiguous word has one key (``ženu`` is always ``žena``, never ``hnát``).
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.metadata import version

CZECH = "ces"

_WORD = re.compile(r"[^\W_]+")
_QUOTED = re.compile(r'"[^"]*"|„[^“”"]*[“”"]|“[^”]*”|»[^«]*«|«[^»]*»')


def tokens(text: str) -> list[str]:
    """The words of a text as Weaviate's ``word`` tokenization splits them (runs of letters and
    digits), but in their written case, which tells ``Brně`` (Brno) from ``brně`` (brnět)."""
    return _WORD.findall(unicodedata.normalize("NFC", text))


# ---- word -> key --------------------------------------------------------------------------

def fold(word: str) -> str:
    """Lower case without diacritics (#511); inflected forms stay different."""
    decomposed = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_CASE_ENDINGS = (  # (the word is longer than, its ending, letters removed), tried in this order
    (7, ("atech",), 5),
    (6, ("ětem", "etem", "atům"), 4),
    (5, ("ech", "ich", "ích", "ého", "ěmi", "emi", "ému", "ěte", "ete", "ěti", "eti", "ího", "iho", "ími", "ímu",
         "imu", "ách", "ata", "aty", "ých", "ama", "ami", "ové", "ovi", "ými"), 3),
    (4, ("em", "es", "ém", "ím", "ům", "at", "ám", "os", "us", "ým", "mi", "ou"), 2),
    (3, tuple("aeiouůyáéíýě"), 1),
)


def czech_stem(word: str) -> str:
    """The Czech light stemmer of Dolamic and Savoy ("Indexing and stemming approaches for the
    Czech language", 2009), ported from Apache Lucene's ``CzechStemmer`` (Apache License 2.0).
    A stem is a key, not a word: ``žena`` -> ``žn``."""
    stem = word.lower()
    for longer_than, endings, cut in _CASE_ENDINGS:
        if len(stem) > longer_than and stem.endswith(endings):
            stem = stem[:-cut]
            break
    if len(stem) > 5 and stem.endswith(("ov", "in", "ův")):
        stem = stem[:-2]
    if stem.endswith("čt"):
        return stem[:-2] + "ck"
    if stem.endswith("št"):
        return stem[:-2] + "sk"
    if stem.endswith(("c", "č")):
        return stem[:-1] + "k"
    if stem.endswith(("z", "ž")):
        return stem[:-1] + "h"
    if len(stem) > 1 and stem[-2] == "e":
        return stem[:-2] + stem[-1]
    if len(stem) > 2 and stem[-2] == "ů":
        return stem[:-2] + "o" + stem[-1]
    return stem


@lru_cache(maxsize=1)
def _simplemma() -> Callable[..., str]:
    import simplemma  # a development dependency: only the experiment needs it

    return simplemma.lemmatize


def simplemma_version() -> str:
    return version("simplemma")


def czech_lemma(word: str) -> str:
    """simplemma's lemma in lower case; a word its dictionary lacks stays as it is. Words in
    capitals (headings) are read as capitalized, since the dictionary has ``Praze``, not
    ``PRAZE``; up to three letters they are left alone, being mostly numerals and abbreviations."""
    if len(word) > 3 and word.isupper():
        word = word.capitalize()
    return _simplemma()(word, lang="cs").lower()


@dataclass(frozen=True)
class Normalizer:
    """A named ``word -> key`` function for one language, with what a report must say about it."""
    name: str
    key: Callable[[str], str]
    license: str
    version: Callable[[], str]
    language: str = CZECH

    def describe(self) -> dict[str, str]:
        return {"name": self.name, "version": self.version(), "license": self.license, "language": self.language}


_OWN = "1"
"""Version of the rules in this module: raise it when a change gives other keys."""

NORMALIZERS: Mapping[str, Normalizer] = {n.name: n for n in (
    Normalizer("fold", fold, "none (own code)", lambda: _OWN),
    Normalizer("stem", czech_stem, "Apache-2.0", lambda: _OWN),
    Normalizer("stem+fold", lambda word: fold(czech_stem(word)), "Apache-2.0", lambda: _OWN),
    Normalizer("simplemma", czech_lemma, "MIT", simplemma_version),
    Normalizer("simplemma+fold", lambda word: fold(czech_lemma(word)), "MIT", simplemma_version),
)}


def normalize_text(text: str, normalizer: Normalizer, language: str) -> str:
    """The keys of the text's words, separated by spaces; the text itself in another language."""
    if language != normalizer.language:
        return text
    return " ".join(normalizer.key(word) for word in tokens(text))


# ---- query expansion ----------------------------------------------------------------------

class ExpansionIndex:
    """The corpus' words by their key, the most frequent first."""

    def __init__(self, normalizer: Normalizer, forms: Mapping[str, list[str]]):
        self.normalizer = normalizer
        self._forms = forms

    @classmethod
    def build(cls, texts: Iterable[tuple[str, str]], normalizer: Normalizer) -> ExpansionIndex:
        """From (text, language) pairs; only texts in the normalizer's language count."""
        words: Counter[str] = Counter()
        for text, language in texts:
            if language == normalizer.language:
                words.update(tokens(text))
        counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for word, count in words.items():
            counts[normalizer.key(word)][word.lower()] += count
        return cls(normalizer, {key: sorted(found, key=lambda form: (-found[form], form))
                                for key, found in counts.items()})

    def forms(self, word: str) -> list[str]:
        """The corpus' words with the key of ``word`` in lower case, as BM25 compares them."""
        return list(self._forms.get(self.normalizer.key(word), ()))


def expand_query(query: str, index: ExpansionIndex, language: str, cap: int) -> str:
    """The query as written, followed by at most ``cap`` other corpus forms of each word. Words in
    quotation marks are meant literally and add nothing."""
    if cap < 0:
        raise ValueError("The expansion cap cannot be negative")
    if language != index.normalizer.language:
        return query
    present = {word.lower() for word in tokens(query)}
    added: list[str] = []
    for word in tokens(_QUOTED.sub(" ", query)):
        new = [form for form in index.forms(word) if form not in present][:cap]
        present.update(new)
        added.extend(new)
    return " ".join([query, *added])
