"""Search-result highlighting (#925) against the real test store: BM25 matches the words of a
query the way Explore marks them in results (the frontend's ``features/search/queryMatches.ts``
and its unit test ``queryMatches.spec.ts``): whole words of the ``word`` tokenization,
ignoring case, without the ``en`` stopwords of the ``Chunks`` collection (Weaviate's default, as
in production), lowercased letter by letter (Go's simple case mapping), without diacritics
folding or morphology. If this test fails, the browser's rule has to follow the store's.
Explore marks a subset of these matches: not the common Czech function words (#1029), which
BM25 does match, as the store has only the ``en`` stopwords.

The test writes the chunk texts it searches (``update``); the fixture corpus' own words
(tests/fixtures/corpus.json) do not occur in the queries.
"""
import pytest

from semant_demo.adapters.weaviate.search import ChunkSearchRepository
from semant_demo.features.search.schemas import ChunkQuery, SearchType

pytestmark = pytest.mark.integration

TEXTS = {
    "chronicle_1": "Masaryk a Beneš jednali",
    "chronicle_2": "Brno-Královo Pole, v Brně",
    "chronicle_3": "roku 1900. a 19000, das Hauſ, Mas-\naryk, Straße",
    "letters_1": "the end, İstanbul, οδος",
}


@pytest.fixture
async def find(seeded_store, collection_names, corpus):
    """The keys of the chunks a BM25 search for a query returns, the chunks holding ``TEXTS``."""
    chunks = seeded_store.collections.get(collection_names.chunks_collection_name)
    for key, text in TEXTS.items():
        await chunks.data.update(uuid=corpus.chunks[key]["id"], properties={"text": text})
    by_id = {c["id"]: key for key, c in corpus.chunks.items()}
    repository = ChunkSearchRepository(seeded_store, collection_names)

    async def run(query: str) -> set[str]:
        hits = await repository.search(ChunkQuery(text=query, mode=SearchType.text, limit=50))
        return {by_id[str(hit.id)] for hit in hits}
    return run


@pytest.mark.parametrize("query, expected", [
    ("Masaryk a Beneš", {"chronicle_1"}),
    ("a", set()),  # a stopword, matched by nothing
    ("V", {"chronicle_2"}),  # a Czech function word: matched, though Explore does not mark it
    ("THE", set()),  # also in another case
    ("end", {"letters_1"}),
    ("Masa", set()),  # whole words only
    ("Brno", {"chronicle_2"}),  # the hyphen splits words; "Brně" is another word
    ("Pole", {"chronicle_2"}),
    ("Kral", set()),  # no diacritics folding
    ("1900", {"chronicle_3"}),
    ("19", set()),
    ("Haus", set()),  # the OCR long s is another letter
    # Search shows "Mas-\naryk" as "Masaryk" (display text) and reports the join, where the
    # browser splits the word (``SearchResultChunk.text_joins``).
    ("Masaryk", {"chronicle_1"}),  # not the word split by line-end hyphenation
    ("aryk", {"chronicle_3"}),
    ("STRASSE", set()),  # no case folding beyond lowercasing
    ("istanbul", {"letters_1"}),  # "İ" lowercases to "i" (no combining dot, unlike toLowerCase())
    ("İSTANBUL", {"letters_1"}),
    ("οδος", {"letters_1"}),
    ("ΟΔΟΣ", set()),  # a final capital sigma lowercases to "σ", never to the stored "ς"
])
async def test_bm25_matches_the_words_results_mark(find, query, expected):
    assert await find(query) == expected
