"""The entity import's source parsing and exact location (#945), without a store."""
from collections import Counter
from uuid import UUID

import pytest

from semant_demo.maintenance.entity_import import locate as L
from semant_demo.maintenance.entity_import import run as importer
from semant_demo.maintenance.page_layout.convert import StoredChunk, convert_document
from semant_demo.maintenance.page_layout.parse import NAMESPACE, PageXmlError
from semant_demo.maintenance.page_layout.serialize import Params
from semant_demo.maintenance.entity_import.run import read_snapshot, text_fingerprint
from semant_demo.maintenance.entity_import.source import (
    INCOMPLETE_FRAGMENTS, INVALID_FRAGMENTS, ImportManifest, identities, parse_page, year_of,
)
from tests.entity_import_support import (
    CHANGED, DROPPED, REAL_PAGE, SYNTHETIC_PAGE, BuiltChunk, build_chunks, document_text, layout_of, mention, page_xml,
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
    assert texts["m003"] == "Karel Hav-\nlíček" and line_map.unplaced_chunks == 0 and line_map.ambiguous_chunks == 0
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
                                         ("1901-13", None), ("1900-02-30", None), ("1900-00-00", None),
                                         ("1900-00", None), ("1900-01-00", None), ("ca. 1900", None), ("", None),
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
    snapshot = read_snapshot(tmp_path, manifest, progress=lambda line: None)
    assert len(snapshot.pages(bad).unreadable) == 1 and "LookupError" in snapshot.pages(bad).unreadable[0]
    assert snapshot.pages(good).unreadable == [] and len(snapshot.pages(good).pages[0].mentions) == 13
    assert snapshot.identities == identities(parse_page(real_page(), REAL_PAGE).mentions)  # nothing from the bad one
    assert not snapshot.pages(UUID(int=3)).covered and snapshot.pages(UUID(int=3)).pages is None


def snapshot_folder(tmp_path, documents: dict[UUID, list[tuple[str, bytes]]]) -> ImportManifest:
    """Write these documents' PAGE files under ``tmp_path``; the manifest covering them."""
    for document, pages in documents.items():
        (tmp_path / str(document) / "page_xml").mkdir(parents=True)
        for page_id, data in pages:
            (tmp_path / str(document) / "page_xml" / f"{page_id}.xml").write_bytes(data)
    return ImportManifest.model_validate({
        "schema": "semant.entity-import-manifest", "version": 1, "source": "s", "identityInstance": "i", "runId": "r",
        "producer": {"commit": "c", "model": "m", "configuration": "x", "runTime": "t"},
        "documents": [{"documentId": str(d), "inputFingerprint": "f"} for d in documents]})


def test_the_first_pass_votes_as_one_read_of_the_whole_snapshot_and_keeps_no_pages(tmp_path, monkeypatch):
    """#1043: the identity values are voted over every covered document, as when all pages were held
    at once, but each document's pages are parsed only while it is read and again when it is planned."""
    letter = page_xml("p3", [("r1", [("r1-l1", "Psal Jan Novák.", [
        mention("m001", 5, 14, "Jan Novák", wrapper("pg-novak", "Jan Novák", description="Archivář."))])])])
    documents = {UUID(int=1): [(REAL_PAGE, real_page()), (SYNTHETIC_PAGE, synthetic_page())],
                 UUID(int=2): [("p3", letter)], UUID(int=3): []}
    manifest = snapshot_folder(tmp_path, documents)
    every = [m for pages in documents.values() for page_id, data in pages for m in parse_page(data, page_id).mentions]
    read, progress = [], []
    real = importer.read_pages

    def counted(folder, document_id):
        read.append(document_id)
        return real(folder, document_id)
    monkeypatch.setattr(importer, "read_pages", counted)
    monkeypatch.setattr(importer, "SNAPSHOT_PROGRESS", 2)
    snapshot = importer.read_snapshot(tmp_path, manifest, progress.append)
    assert snapshot.identities == identities(every)
    assert snapshot.identities.values["pg-novak"]["description"] == "Archivář."  # the letter's vote counts
    assert read == list(documents) and progress == ["snapshot: identities of 2 of 3 documents"]
    assert set(vars(snapshot)) == {"folder", "manifest", "identities", "covered"}  # no pages are kept

    twice = manifest.model_copy(update={"documents": [*manifest.documents, manifest.documents[1]]})
    read.clear()
    assert importer.read_snapshot(tmp_path, twice, progress.append).identities == snapshot.identities
    assert read == list(documents)  # a document listed twice is read, and votes, once

    read.clear()
    assert len(snapshot.pages(UUID(int=2)).pages) == 1 and read == [UUID(int=2)]
    assert snapshot.pages(UUID(int=3)) == importer.DocumentPages(True, [], [])


def test_overlapping_exact_anchors_place_nothing_ambiguously():
    """Review of #1041: the anchor generator anchors both ``Jan Jan`` and ``Jan Jan X`` exactly in
    the line ``Jan Jan Jan X`` (at 0 and 4), so the line's units 4-7 would be in the text twice.
    Chunks are disjoint in the text, so one of the two anchors is wrong and nothing tells which:
    neither places anything, also on the next line the second one walks into. A chunk anchored
    elsewhere still places its mentions."""
    page = "00000000-0000-4000-8000-0000000a0001"
    texts = {"l1": "Jan Jan Jan X", "l2": "Novák", "l3": "Konec textu zde"}
    layout_lines = "".join(
        f'<TextLine id="{line_id}" custom="{{&quot;heights&quot;: [18.6, 6.9]}}"><Baseline points="10,{100 * n} '
        f'410,{100 * n}"/><TextEquiv conf="0.9"><Unicode>{text}</Unicode></TextEquiv></TextLine>'
        for n, (line_id, text) in enumerate(texts.items(), 1))
    layout_xml = (f'<?xml version="1.0" encoding="utf-8"?><PcGts xmlns="{NAMESPACE}"><Metadata/>'
                  f'<Page imageFilename="{page}" imageWidth="1378" imageHeight="2000"><TextRegion id="r">'
                  f'{layout_lines}</TextRegion></Page></PcGts>').encode()
    chunk_texts = ["Jan Jan", "Jan Jan X\nNovák\n", "Konec textu zde"]
    stored = [StoredChunk(str(i), i, text) for i, text in enumerate(chunk_texts)]
    converted = convert_document(UUID(int=1), [UUID(page)], {UUID(page): layout_xml}, Params(), stored)
    anchors = [a["layoutStart"] for a in converted.anchors]
    assert [(a["lineId"], a["offset"], a["match"]) for a in anchors] == [
        ("l1", 0, "exact"), ("l1", 4, "exact"), ("l3", 0, "exact")]
    starts = [0, 7, 23]
    chunks = [BuiltChunk(UUID(int=10 + i), i, text, starts[i], 0, False, anchors[i])
              for i, text in enumerate(chunk_texts)]
    lines = L.line_map({page: converted.pages[UUID(page)]}, [page], chunks)
    assert lines.ambiguous_chunks == 2 and lines.unplaced_chunks == 0
    assert dict(lines.ambiguous) == {(page, "l1"): [(0, 7), (4, 13)], (page, "l2"): [(0, 5)]}
    assert dict(lines.segments) == {(page, "l3"): [L.Segment(0, 15, 23)]}

    data = page_xml(page, [("r", [
        ("l1", texts["l1"], [mention("m1", 4, 7, "Jan", None), mention("m2", 0, 3, "Jan", None),
                             mention("m3", 12, 13, "X", None)]),
        ("l2", texts["l2"], [mention("m4", 0, 5, "Novák", None)]),
        ("l3", texts["l3"], [mention("m5", 0, 5, "Konec", None)])])])
    document = L.Document(chunks)
    located, skipped = L.locate_all([parse_page(data, page)], lines, document)
    assert {x.mention.mention_id: document.text(x.start, x.end) for x in located} == {"m5": "Konec"}
    assert {s.mention.mention_id: s.reason for s in skipped} == {m: L.AMBIGUOUS_ANCHOR for m in ("m1", "m2", "m3", "m4")}


def test_a_document_whose_exact_anchors_all_conflict_has_no_segments():
    """Review of #1041: then the import reports ``no_exact_anchors`` (``plan_document`` checks
    ``segments``) instead of an empty replacement of earlier mentions."""
    data = page_xml("p", [("r", [("l1", "Jan Jan Jan X", [mention("m1", 0, 3, "Jan", None)])])])
    layouts = {"p": layout_of(data, "p")}
    chunks = [BuiltChunk(UUID(int=1), 0, "Jan Jan", 0, 0, False, {"pageId": "p", "lineId": "l1", "offset": 0,
                                                                  "match": "exact"}),
              BuiltChunk(UUID(int=2), 1, "Jan Jan X", 7, 2, False, {"pageId": "p", "lineId": "l1", "offset": 4,
                                                                    "match": "exact"})]
    lines = L.line_map(layouts, ["p"], chunks)
    assert not lines.segments and lines.ambiguous_chunks == 2


def test_two_lines_with_the_same_id_do_not_make_their_chunks_ambiguous():
    """Self-review: two different lines with the id ``x``, each walked by another chunk, are no
    overlap; only the mentions on ``x`` are skipped, as before."""
    data = page_xml("p", [("r1", [("a", "Hello", [mention("m1", 0, 5, "Hello", None)]),
                                  ("x", "Karel Novak", [mention("m2", 0, 5, "Karel", None)])]),
                          ("r2", [("m", "Mid", []), ("x", "Other line", []),
                                  ("b", "Jan Svoboda", [mention("m3", 4, 11, "Svoboda", None)])])])
    full, _ = document_text({"p": layout_of(data, "p")}, ["p"])
    texts, skipped, lines = located_texts(data, "p", cuts=[full.index("Mid")])
    assert lines.ambiguous_chunks == 0
    assert (texts, skipped) == ({"m1": "Hello", "m3": "Svoboda"}, {"m2": L.DUPLICATE_LINE_ID})


def test_overlapping_walks_on_a_line_whose_id_repeats_are_ambiguous():
    """Self-review: a walk starts at the first line with its anchor's id, so two chunks anchored in
    a repeated id overlap on that first line and are ambiguous like any other."""
    data = page_xml("p", [("r", [("x", "Jan Jan Jan X", []), ("y", "Next line", [mention("m1", 0, 4, "Next", None)]),
                                 ("x", "Other", [])])])
    layouts = {"p": layout_of(data, "p")}
    chunks = [BuiltChunk(UUID(int=1), 0, "Jan Jan", 0, 0, False, {"pageId": "p", "lineId": "x", "offset": 0,
                                                                  "match": "exact"}),
              BuiltChunk(UUID(int=2), 1, "Jan Jan X\nNext line\nOther", 7, 2, False,
                         {"pageId": "p", "lineId": "x", "offset": 4, "match": "exact"})]
    lines = L.line_map(layouts, ["p"], chunks)
    assert lines.ambiguous_chunks == 2 and not lines.segments
    _, skipped = L.locate_all([parse_page(data, "p")], lines, L.Document(chunks))
    assert [s.reason for s in skipped] == [L.AMBIGUOUS_ANCHOR]


@pytest.mark.parametrize("custom", [
    '{"text_entities": {"mention_id": "m"}}', '{"text_entities": [{"mention_id": "m"}, "m2"]}',
    '{"text_entities": null}', '{"text_entities": [', '["text_entities"]',
])
def test_malformed_text_entities_make_the_page_unreadable(custom):
    """Review of #1041: never read a broken export as a page without mentions (an empty replacement)."""
    data = page_xml("p", [("r", [("l1", "Jan", [])])]).replace(b'<TextLine id="l1"', b'<TextLine id="l1" custom=""')
    data = data.replace(b'custom=""', b'custom="' + custom.replace('"', "&quot;").encode() + b'"')
    with pytest.raises(PageXmlError, match="text_entities"):
        parse_page(data, "p")


@pytest.mark.parametrize("custom", ['{"heights": [20.0, 6.0]}', '{"text_entities": []}', "readingOrder {index:0;}"])
def test_a_line_without_text_entities_has_no_mentions(custom):
    data = page_xml("p", [("r", [("l1", "Jan", [])])]).replace(
        b'<TextLine id="l1"', b'<TextLine id="l1" custom="' + custom.replace('"', "&quot;").encode() + b'"')
    assert parse_page(data, "p").mentions == ()
