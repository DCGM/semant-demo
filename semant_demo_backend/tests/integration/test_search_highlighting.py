"""Search-result highlighting (#925) against the real test store: BM25 matches the words of a
query the way Explore marks them in results (the frontend's ``features/search/queryMatches.ts``
and its unit test ``queryMatches.spec.ts``): whole words of the ``word`` tokenization,
ignoring case, without the ``en`` stopwords of the ``Chunks`` collection (Weaviate's default, as
in production), without diacritics folding or morphology. If this test fails, the browser's rule
has to follow the store's.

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
    "letters_1": "the end",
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
    ("THE", set()),  # also in another case
    ("end", {"letters_1"}),
    ("Masa", set()),  # whole words only
    ("Brno", {"chronicle_2"}),  # the hyphen splits words; "Brně" is another word
    ("Pole", {"chronicle_2"}),
    ("Kral", set()),  # no diacritics folding
    ("1900", {"chronicle_3"}),
    ("19", set()),
    ("Haus", set()),  # the OCR long s is another letter
    ("Masaryk", {"chronicle_1"}),  # not the word split by line-end hyphenation
    ("aryk", {"chronicle_3"}),
    ("STRASSE", set()),  # no case folding beyond lowercasing
])
async def test_bm25_matches_the_words_results_mark(find, query, expected):
    assert await find(query) == expected
