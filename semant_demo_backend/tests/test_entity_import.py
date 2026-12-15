"""The entity import's source parsing and exact location (#945), without a store."""
from collections import Counter
from uuid import UUID

import pytest

from semant_demo.maintenance.entity_import import locate as L
from semant_demo.maintenance.entity_import.run import read_snapshot, text_fingerprint
from semant_demo.maintenance.entity_import.source import (
    INCOMPLETE_FRAGMENTS, INVALID_FRAGMENTS, ImportManifest, identities, parse_page, year_of,
)
from tests.entity_import_support import (
    CHANGED, DROPPED, REAL_PAGE, SYNTHETIC_PAGE, build_chunks, document_text, layout_of, mention, page_xml,
    real_page, synthetic_page, wrapper,
)


def located_texts(data: bytes, page_id: str, cuts=(), *, page_order=None, **layout) -> tuple[dict, dict, L.LineMap]:
    """Locate the mentions of one page in a document of that page alone: located text and skip
    reason by mention id."""
    layouts = {page_id: layout_of(data, page_id, **layout)}
    chunks = build_chunks(layouts, [page_id], list(cuts), 1)
    lines = L.line_map(layouts, page_order or [page_id], chunks)
    document = L.Document(chunks)
    located, skipped = L.locate_all([parse_page(data, page_id)], lines, document)
    return ({x.mention.mention_id: document.text(x.start, x.end) for x in located},
            {s.mention.mention_id: s.reason for s in skipped}, lines)


def test_the_real_page_parses_with_its_multipart_and_unresolved_mentions():
    page = parse_page(real_page(), REAL_PAGE)
    assert len(page.mentions) == 13 and len(page.lines) == 6
    scholz = next(m for m in page.mentions if m.name == "Franz\nScholz")
    assert [(f.line_id, f.start, f.end, f.part) for f in scholz.fragments] == [("r010-l018", 76, 81, 0),
                                                                                ("r010-l021", 0, 6, 1)]
    unresolved = [m.name for m in page.mentions if m.peoplegator_id is None]
    assert unresolved == ["Ed. Weiß", "E. Görtz"]
    assert all(m.wrapper is not None and m.problem is None for m in page.mentions)


def test_every_real_mention_is_located_exactly():
    texts, skipped, lines = located_texts(real_page(), REAL_PAGE, cuts=[200])
    assert (skipped, lines.unplaced_chunks) == ({}, 0)
    assert texts["text_mention_003"] == "Franz\nScholz"
    assert texts["text_mention_008"] == "Hein"
    assert len(texts) == 13


def test_each_synthetic_case_is_located_or_skipped_with_its_reason():
    texts, skipped, _ = located_texts(synthetic_page(), SYNTHETIC_PAGE, drop=DROPPED, change=CHANGED)
    assert texts == {"m001": "Jan Novák", "m003": "Karel Hav-\nlíček", "m004": "Josef"}
    assert skipped == {"m002": L.DUPLICATE_SPAN, "m005": L.LINE_NOT_IN_LAYOUT, "m006": L.FRAGMENT_TEXT_MISMATCH,
                       "m007": L.UNSUPPORTED_SPAN, "m008": INCOMPLETE_FRAGMENTS}


def test_positions_are_utf16_units_after_non_bmp_text():
    layouts = {SYNTHETIC_PAGE: layout_of(synthetic_page(), SYNTHETIC_PAGE)}
    chunks = build_chunks(layouts, [SYNTHETIC_PAGE], [], 1)
    located, _ = L.locate_all([parse_page(synthetic_page(), SYNTHETIC_PAGE)],
                              L.line_map(layouts, [SYNTHETIC_PAGE], chunks), L.Document(chunks))
    novak = next(x for x in located if x.mention.mention_id == "m001")
    assert (novak.start, novak.end) == (10, 19)  # "Svědek 😀 " is 9 code points, 10 units


def test_a_mention_across_chunks_is_located_once():
    data = synthetic_page()
    layouts = {SYNTHETIC_PAGE: layout_of(data, SYNTHETIC_PAGE)}
    full, lines = document_text(layouts, [SYNTHETIC_PAGE])
    cut = next(start for _, line_id, start, _ in lines if line_id == "r1-l3") + 2  # "lí|ček"
    texts, skipped, line_map = located_texts(data, SYNTHETIC_PAGE, cuts=[cut])
    assert texts["m003"] == "Karel Hav-\nlíček" and line_map.unplaced_chunks == 0
    assert full.count("líček") == 1


def test_only_exact_anchors_place_lines():
    data = real_page()
    layouts = {REAL_PAGE: layout_of(data, REAL_PAGE)}
    chunks = build_chunks(layouts, [REAL_PAGE], [], 1)
    approximate = [chunks[0].__class__(**{**chunks[0].__dict__, "layout_start": {**chunks[0].layout_start,
                                                                                    "match": "approximate"}})]
    located, skipped = L.locate_all([parse_page(data, REAL_PAGE)], L.line_map(layouts, [REAL_PAGE], approximate),
                                    L.Document(approximate))
    assert located == [] and {s.reason for s in skipped} == {L.NO_EXACT_ANCHOR}

    wrong = [chunks[0].__class__(**{**chunks[0].__dict__, "layout_start": {**chunks[0].layout_start, "offset": 1}})]
    lines = L.line_map(layouts, [REAL_PAGE], wrong)
    assert lines.unplaced_chunks == 1 and not lines.segments  # its walk does not give its text

    for broken in ({"match": "exact", "pageId": REAL_PAGE, "lineId": "r010-l015"},
                   {**chunks[0].layout_start, "offset": None}, {**chunks[0].layout_start, "lineId": 3}):
        malformed = [chunks[0].__class__(**{**chunks[0].__dict__, "layout_start": broken})]
        lines = L.line_map(layouts, [REAL_PAGE], malformed)
        assert lines.unplaced_chunks == 1 and not lines.segments  # skipped, not raised


def test_a_page_outside_the_manifest_places_nothing():
    _, skipped, _ = located_texts(real_page(), REAL_PAGE, page_order=["another-page"])
    assert set(skipped.values()) == {L.PAGE_NOT_IN_MANIFEST}


@pytest.mark.parametrize("entities, problem", [
    ([mention("m", 0, 3, "Jan", None, 0, 2), {**mention("m", 4, 7, "Jan", None, 0, 2), "part": "1"}],
     INVALID_FRAGMENTS),
    ([mention("m", 0, 3, "Jan", None, 0, [2]), mention("m", 4, 7, "Jan", None, 1, [2])], INVALID_FRAGMENTS),
    ([mention("m", 0, 3, "Jan", None, 0, 2), mention("m", 4, 7, "Jan", None, 0, 2)], INCOMPLETE_FRAGMENTS),
    ([mention("m", 0, 3, "Jan", None, 0, 3), mention("m", 4, 7, "Jan", None, 1, 3)], INCOMPLETE_FRAGMENTS),
    ([mention("m", 0, 3, "Jan", None), mention("m", 4, 7, "Jan", None)], INCOMPLETE_FRAGMENTS),
    ([mention("m", 0, 3, "Jan", None, 0, 2), mention("m", 4, 7, "Jana", None, 1, 2)], INVALID_FRAGMENTS),
    ([mention("m", 3, 3, "Jan", None)], INVALID_FRAGMENTS),
    ([mention("m", 0, 99, "Jan", None)], INVALID_FRAGMENTS),
])
def test_fragments_that_are_not_one_occurrence(entities, problem):
    page = parse_page(page_xml("p", [("r", [("l1", "Jan a Jan", entities)])]), "p")
    assert [m.problem for m in page.mentions] == [problem]


@pytest.mark.parametrize("value, year", [("1850-03-01", 1850), ("1901", 1901), ("1901-02", 1901), (" 1901 ", 1901),
                                         ("1901-13", None), ("1900-02-30", None), ("ca. 1900", None), ("", None),
                                         (None, None), (1901, None)])
def test_year_of_a_source_date(value, year):
    assert year_of(value) == year


def test_identity_values_are_the_most_frequent_over_all_occurrences():
    def page(*wrappers):
        return parse_page(page_xml("p", [("r", [(f"l{i}", "Jan Novák", [mention(f"m{i}", 0, 3, "Jan", w)])
                                                for i, w in enumerate(wrappers)])]), "p").mentions

    mentions = page(wrapper("a", "Jan Novák", description="B"), wrapper("a", "Jan Novák", description="A"),
                    wrapper("a", "Jan  Novák", short_description="C", birth_date="1850"),
                    wrapper("b", "Petr", short_description="Krátký."), wrapper(None, "Nikdo", description="Z"))
    result = identities(mentions)
    assert result.values["a"] == {"type": "person", "name": "Jan Novák", "description": "A",
                                  "birthYear": 1850, "deathYear": None, "wikidataId": None, "nkcrId": None}
    assert result.values["b"]["description"] == "Krátký."  # short_description when there is no description
    assert set(result.values) == {"a", "b"}  # an unresolved mention makes no identity
    assert result.conflicts == Counter({"description": 1, "name": 1})


def test_the_text_fingerprint_changes_with_text_and_chunking():
    layouts = {REAL_PAGE: layout_of(real_page(), REAL_PAGE)}
    one = build_chunks(layouts, [REAL_PAGE], [100], 1)
    assert text_fingerprint(one) == text_fingerprint(build_chunks(layouts, [REAL_PAGE], [100], 1))
    assert text_fingerprint(one) != text_fingerprint(build_chunks(layouts, [REAL_PAGE], [100], 50))  # new ids
    assert text_fingerprint(one) != text_fingerprint(build_chunks(layouts, [REAL_PAGE], [120], 1))  # new cuts
    assert isinstance(one[0].id, UUID)


def test_a_line_whose_text_differs_from_semants_places_nothing():
    data = page_xml("p", [("r", [("l1", "Jan a Jan", [mention("m1", 6, 9, "Jan", None)])])])
    texts, skipped, _ = located_texts(data, "p", change={"l1": "Jan a Jan x"})
    assert (texts, skipped) == ({}, {"m1": L.FRAGMENT_TEXT_MISMATCH})  # "Jan" is there, but in another line


def test_a_line_break_at_a_chunk_boundary_joins_without_a_separator():
    data = synthetic_page()
    layouts = {SYNTHETIC_PAGE: layout_of(data, SYNTHETIC_PAGE)}
    _, lines = document_text(layouts, [SYNTHETIC_PAGE])
    cut = next(start for _, line_id, start, _ in lines if line_id == "r1-l3")
    chunks = build_chunks(layouts, [SYNTHETIC_PAGE], [cut], 1, joined=True)
    assert chunks[0].text.endswith("Hav-") and chunks[1].text.startswith("líček")
    document = L.Document(chunks)
    located, _ = L.locate_all([parse_page(data, SYNTHETIC_PAGE)], L.line_map(layouts, [SYNTHETIC_PAGE], chunks),
                              document)
    karel = next(x for x in located if x.mention.mention_id == "m003")
    assert document.text(karel.start, karel.end) == "Karel Hav-líček"

    other = page_xml("p", [("r", [("l1", "Ein Mann namens", []), ("l2", "Anton - Huber", [
        mention("m1", 0, 5, "Anton Huber", None, 0, 2), mention("m1", 8, 13, "Anton Huber", None, 1, 2)])])])
    _, skipped, _ = located_texts(other, "p")
    assert skipped == {"m1": L.UNSUPPORTED_SPAN}  # " - " inside a line is no hyphenation join
    start = document_text({"p": layout_of(other, "p")}, ["p"])[0].index("Huber")
    _, skipped, _ = located_texts(other, "p", cuts=[start])
    assert skipped == {"m1": L.UNSUPPORTED_SPAN}  # not even where a chunk starts inside the line


def test_a_name_that_is_not_text_is_ignored():
    page = parse_page(page_xml("p", [("r", [("l1", "Jan", [{**mention("m", 0, 3, "x", wrapper("a", None)), "name": 42,
                                                            "type": ["person"]}])])]), "p")
    assert (page.mentions[0].name, page.mentions[0].entity_type) == (None, None)
    assert "a" not in identities(page.mentions).values  # no value to take; imported as a bare person


def test_lines_with_a_duplicate_id_place_nothing():
    data = page_xml("p", [("r", [("l1", "Jan Novák", [mention("m1", 4, 9, "Novák", None)]),
                                 ("l1", "Josef Novák a syn", [])])])
    texts, skipped, _ = located_texts(data, "p")
    assert (texts, skipped) == ({}, {"m1": L.DUPLICATE_LINE_ID})


def test_an_unreadable_page_file_marks_only_its_document(tmp_path):
    good, bad = UUID(int=1), UUID(int=2)
    for document, data in ((good, real_page()), (bad, b'<?xml version="1.0" encoding="bogus"?><PcGts/>')):
        (tmp_path / str(document) / "page_xml").mkdir(parents=True)
        (tmp_path / str(document) / "page_xml" / f"{REAL_PAGE}.xml").write_bytes(data)
    manifest = ImportManifest.model_validate({
        "schema": "semant.entity-import-manifest", "version": 1, "source": "s", "identityInstance": "i", "runId": "r",
        "producer": {"commit": "c", "model": "m", "configuration": "x", "runTime": "t"},
        "documents": [{"documentId": str(d), "inputFingerprint": "f"} for d in (good, bad)]})
    snapshot = read_snapshot(tmp_path, manifest)
    assert list(snapshot.unreadable) == [bad] and "LookupError" in snapshot.unreadable[bad][0]
    assert len(snapshot.pages[good][0].mentions) == 13
