"""The identity lists of a document and its chunks, derived from its mentions (#995)."""
from dataclasses import replace
from uuid import UUID

import pytest

from semant_demo.adapters.weaviate import criteria
from semant_demo.features.documents.criteria import CategoryIn
from semant_demo.features.documents.positions import chunk_positions
from semant_demo.features.entities.membership import ChunkText, LocatedMention, StaleMentions, derive
from semant_demo.maintenance import entity_ids

JAN, ANNA = UUID("ABCD0000-0000-4000-8000-000000000001"), UUID(int=1)
A, B, C = (UUID(int=0xC0 + i) for i in range(3))


def chunks(*texts: str) -> list[ChunkText]:
    """Consecutive chunks A, B, ... with these texts."""
    return [ChunkText(UUID(int=0xC0 + i), p.start_char, text)
            for i, (text, p) in enumerate(zip(texts, chunk_positions(texts)))]


def mention(start: int, text: str, entity: UUID | None, anchor: UUID = A, **fields) -> LocatedMention:
    values = {"id": UUID(int=start + 1), "entity_id": entity, "chunk_id": anchor, "start_char": start,
              "end_char": start + len(text.encode("utf-16-le")) // 2, "text": text} | fields
    return LocatedMention(**values)


def test_lists_hold_each_identity_once_sorted_as_lowercase_ids_and_no_unresolved_mention():
    result = derive([mention(0, "Jan", JAN), mention(4, "Jan", JAN), mention(8, "Anna", ANNA),
                     mention(13, "Petr", None), mention(17, "Jan", JAN, B)], chunks("Jan Jan Anna Petr", "Jan"))
    assert result.document == (str(ANNA), "abcd0000-0000-4000-8000-000000000001")
    assert result.chunks == {A: (str(ANNA), str(JAN)), B: (str(JAN),)}


@pytest.mark.parametrize("texts, start, text, anchor, expected", [
    (("Jan No", "vák"), 0, "Jan Novák", A, {A, B}),
    (("J", "a", "n"), 0, "Jan", A, {A, B, C}),
    # An empty chunk holds nothing, also between two parts of a mention or where one starts or ends.
    (("Ja", "", "n"), 0, "Jan", A, {A, C}),
    (("x", "", "Jan"), 1, "Jan", C, {C}),
    # A mention ending or starting exactly at a boundary is not in the neighbour.
    (("Jan", "x"), 0, "Jan", A, {A}),
    (("x", "Jan"), 1, "Jan", B, {B}),
    # UTF-16 units: the emoji is two.
    (("😀 J", "an", "x"), 3, "Jan", A, {A, B}),
])
def test_a_mention_counts_for_every_chunk_its_text_overlaps(texts, start, text, anchor, expected):
    result = derive([mention(start, text, JAN, anchor)], chunks(*texts))
    assert {chunk for chunk, listed in result.chunks.items() if listed} == expected
    assert result.document == (str(JAN),)


def test_the_order_of_chunks_and_mentions_does_not_matter():
    parts, found = chunks("Jan ", "Anna"), [mention(0, "Jan", JAN), mention(4, "Anna", ANNA, B)]
    assert derive(found, parts) == derive(found[::-1], parts[::-1])


def test_without_mentions_every_list_is_empty_also_without_positions():
    result = derive([], [ChunkText(A, None, "Jan"), ChunkText(B, None, "")])
    assert (result.document, result.chunks) == ((), {A: (), B: ()})


@pytest.mark.parametrize("found, parts, reason", [
    (mention(0, "Jan", JAN), chunks("Jen Novák"), "text at 0-3"),
    (mention(0, "Jan", None), chunks("Jen Novák"), "text at 0-3"),  # an unresolved one tells as well
    (mention(0, "Jan", JAN), chunks("Ja"), "text at 0-3"),
    (mention(0, "Jan", JAN), [], "text at 0-3"),
    (mention(0, "", JAN), chunks("Jan"), "text at 0-0"),
    (mention(0, "Jan", JAN, start_char=-3, end_char=0), chunks("Jan"), "text at -3-0"),
    (mention(0, "Jan", JAN, start_char=None), chunks("Jan"), "no position in the document"),
    (mention(0, "Jan", JAN, end_char=None), chunks("Jan"), "no position in the document"),
    (replace(mention(0, "Jan", JAN), text=None), chunks("Jan"), "text at 0-3"),
    # past the end of the text: an empty or missing text would compare equal to the empty slice
    (mention(3, "", JAN, end_char=5), chunks("Jan"), "text at 3-5 is not that of mention"),
    (mention(5, "", JAN, end_char=8), chunks("Jan"), "the text ends at 3"),
    (replace(mention(3, "", JAN, end_char=4), text=None), chunks("Jan"), "the text ends at 3"),
    (mention(0, "", None, start_char=7, end_char=9), chunks("Pan Jan"), "the text ends at 7"),
    # ending past the end: the cut-off slice matches the rest of the text
    (mention(4, "Jan", JAN, end_char=12), chunks("Pan Jan"), "the text at 4-12 is not that of mention"),
    # the same text in other chunks: the anchor is gone
    (mention(0, "Jan", JAN, UUID(int=7)), chunks("Jan"), "starts in chunk"),
    (mention(0, "Jan", JAN), [ChunkText(A, 0, "Jan"), ChunkText(B, None, "x")], "no position (startChar)"),
    (mention(0, "Jan", JAN), [ChunkText(A, 0, "Jan"), ChunkText(B, 5, "x")], "starts at 5"),
    (mention(0, "Jan", JAN), [ChunkText(A, 0, "Jan"), ChunkText(B, 0, "Jan")], "starts at 0"),
])
def test_a_mention_that_does_not_fit_the_current_text_derives_nothing(found, parts, reason):
    with pytest.raises(StaleMentions) as raised:
        derive([found], parts)
    assert reason in str(raised.value)


def test_a_mention_found_elsewhere_in_the_text_is_not_searched_for():
    with pytest.raises(StaleMentions):
        derive([mention(0, "Jan", JAN)], chunks("Pan Jan"))


@pytest.mark.parametrize("records", ["Documents", "Chunks"])
def test_filtering_a_store_without_the_lists_is_an_error_not_zero_results(records):
    with pytest.raises(criteria.UnavailableFilter):
        criteria.parts([CategoryIn("entityIds", (str(JAN),))], {"text": "text"}, records=records)


@pytest.mark.parametrize("ended, code", [
    ({}, 0), ({"consistent": 2, "written": 1}, 0), ({"differs": 1}, 1), ({"needs_import": 1}, 1),
    ({"missing_document": 1}, 1), ({"failed": 1}, 1),
])
def test_exit_code(ended, code):
    counts = dict.fromkeys(entity_ids.STATUSES, 0) | ended
    assert entity_ids.exit_code({"counts": counts}) == code


@pytest.mark.parametrize("confirmed", [[], ["--confirm-endpoint", "elsewhere:8080"]])
async def test_writing_needs_the_configured_endpoint_confirmed(monkeypatch, capsys, tmp_path, confirmed):
    monkeypatch.setenv("WEAVIATE_HOST", "localhost")
    monkeypatch.setenv("WEAVIATE_REST_PORT", "8080")
    assert await entity_ids._main(["--write", str(tmp_path / "report.json"), *confirmed]) == 2
    assert "Refusing to write" in capsys.readouterr().err
    assert not (tmp_path / "report.json").exists()
