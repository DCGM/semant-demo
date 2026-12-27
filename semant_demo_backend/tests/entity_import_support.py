"""Building blocks of the entity import tests (#945): PeopleGator PAGE files, semANT page
layouts and chunks anchored exactly on them.

``fixtures/entity_import/{final,older}/<REAL_PAGE>.xml`` are region ``r010`` (six lines) of one
page of a public document of the shared test store, from the final PeopleGator snapshot and an
older one (see the README there); everything else is synthetic.
"""
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from semant_demo.features.documents.positions import chunk_positions, text_length

FIXTURES = Path(__file__).parent / "fixtures" / "entity_import"
REAL_PAGE = "b4c5a32c-58dd-11eb-b62d-001b63bd97ba"
NAMESPACE = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"

Line = tuple[str, str, list[dict[str, Any]]]
"""A line of a synthetic PAGE file: id, text and its ``text_entities``."""


def real_page(snapshot: str = "final") -> bytes:
    return (FIXTURES / snapshot / f"{REAL_PAGE}.xml").read_bytes()


def wrapper(peoplegator_id: str | None, name: str, **identity: Any) -> dict[str, Any]:
    """A ``page_identity`` wrapper as PeopleGator writes it."""
    return {"tag_id": "person_text_001", "mods_id": "MODS_PERSON_TEXT_0001", "used_ai_models": {}, "confidence": None,
            "identity": {"name": name, "peoplegator_id": peoplegator_id, "other_ids": None, **identity}}


def mention(mention_id: str, start: int, end: int, name: str, page_identity: dict[str, Any] | None,
            part: int | None = None, part_count: int | None = None) -> dict[str, Any]:
    """A ``text_entities`` item (``page_identity`` None: the key is left out)."""
    item: dict[str, Any] = {"mention_id": mention_id, "type": "person", "name": name, "start": start, "end": end}
    if page_identity is not None:
        item["page_identity"] = page_identity
    if part is not None:
        item |= {"part": part, "part_count": part_count}
    return item


def page_xml(page_id: str, regions: list[tuple[str, list[Line]]]) -> bytes:
    """A PeopleGator PAGE file with these regions of lines."""
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}PcGts")
    page = ET.SubElement(root, f"{{{NAMESPACE}}}Page", imageFilename=page_id)
    for region_id, lines in regions:
        region = ET.SubElement(page, f"{{{NAMESPACE}}}TextRegion", id=region_id)
        for line_id, text, entities in lines:
            line = ET.SubElement(region, f"{{{NAMESPACE}}}TextLine", id=line_id)
            if entities:
                line.set("custom", json.dumps({"heights": [20.0, 6.0], "text_entities": entities}))
            ET.SubElement(ET.SubElement(line, f"{{{NAMESPACE}}}TextEquiv"), f"{{{NAMESPACE}}}Unicode").text = text
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def layout_of(data: bytes, page_id: str, *, drop: tuple[str, ...] = (), change: dict[str, str] | None = None
              ) -> dict[str, Any]:
    """semANT's page file for a PAGE file: its regions and lines, without the lines ``drop``
    names and with the texts ``change`` gives."""
    root = ET.fromstring(data)
    regions = []
    for region in root.iter(f"{{{NAMESPACE}}}TextRegion"):
        lines = [{"id": line.get("id"), "text": (change or {}).get(line.get("id"))
                  or line.find(f"{{{NAMESPACE}}}TextEquiv/{{{NAMESPACE}}}Unicode").text or ""}
                 for line in region.iter(f"{{{NAMESPACE}}}TextLine") if line.get("id") not in drop]
        regions.append({"id": region.get("id"), "lines": lines})
    return {"schema": "semant.page-layout", "version": 1, "pageId": page_id, "regions": regions}


@dataclass(frozen=True)
class BuiltChunk:
    id: UUID
    order: int
    text: str
    start_char: int
    start_word: int
    word_open_at_start: bool
    layout_start: dict[str, Any] | None


def document_text(layouts: dict[str, dict[str, Any]], page_order: list[str]) -> tuple[str, list]:
    """The text the frontend's walk gives from the first line, and each line's (page, line, start
    in UTF-16 units, text)."""
    parts, lines, units, first = [], [], 0, True
    for page_id in page_order:
        for region in layouts[page_id]["regions"]:
            for i, line in enumerate(region["lines"]):
                if not first:
                    separator = "\n" if i else "\n\n"
                    parts.append(separator)
                    units += len(separator)
                first = False
                lines.append((page_id, line["id"], units, line["text"]))
                parts.append(line["text"])
                units += text_length(line["text"])
    return "".join(parts), lines


def build_chunks(layouts: dict[str, dict[str, Any]], page_order: list[str], cuts: list[int], first_id: int,
                 anchors: bool = True, joined: bool = False) -> list[BuiltChunk]:
    """The document text cut into chunks at these UTF-16 positions, each anchored exactly where it
    starts (a chunk starting on a separator is anchored at the next line). ``joined``: a cut at the
    start of a line drops the separator before it, as semANT's chunks are joined."""
    text, lines = document_text(layouts, page_order)
    units = text.encode("utf-16-le")
    bounds = [0, *cuts, len(units) // 2]
    texts = [units[2 * a:2 * b].decode("utf-16-le") for a, b in zip(bounds, bounds[1:])]
    if joined:
        texts = [t.rstrip("\n") if i + 1 < len(texts) else t for i, t in enumerate(texts)]
    chunks = []
    for order, (start, chunk_text, position) in enumerate(zip(bounds, texts, chunk_positions(texts))):
        page_id, line_id, line_start, _ = next(line for line in lines if line[2] + text_length(line[3]) > start)
        anchor = {"pageId": page_id, "lineId": line_id, "offset": max(0, start - line_start), "match": "exact"}
        chunks.append(BuiltChunk(UUID(int=first_id + order), order, chunk_text, position.start_char,
                                 position.start_word, position.word_open_at_start, anchor if anchors else None))
    return chunks


SYNTHETIC_PAGE = "5e3a0000-0000-4000-8000-00000000f945"
NOVAK = wrapper("pg-novak", "Jan Novák", description="Kronikář.", birth_date="1850-03-01", death_date="1901",
                other_ids={"wikidata_id": "Q1", "nlcr_authority_id": "jk01"})
KAREL = wrapper("pg-karel", "Karel Havlíček", short_description="Novinář.")


def synthetic_page(novak: dict[str, Any] = NOVAK) -> bytes:
    """One region with a case per line: non-BMP text before a linked mention and a duplicate of
    it (l1), a multipart mention joined by a hyphen (l2-l3), one without ``page_identity`` (l4),
    one on a line semANT drops (l5, ``layout_of(drop=DROPPED)``), one whose text semANT has
    differently (l6, ``change=CHANGED``), a multipart one with other text between its parts
    (l1/l4) and one with a missing part (l7)."""
    return page_xml(SYNTHETIC_PAGE, [("r1", [
        ("r1-l1", "Svědek 😀 Jan Novák a Marie.", [
            mention("m001", 9, 18, "Jan Novák", novak), mention("m002", 9, 18, "Jan Novák", wrapper("pg-x", "X")),
            mention("m007", 0, 6, "Svědek Bez", None, 0, 2)]),
        ("r1-l2", "Karel Hav-", [mention("m003", 0, 9, "Karel Hav-\nlíček", KAREL, 0, 2)]),
        ("r1-l3", "líček psal.", [mention("m003", 0, 5, "Karel Hav-\nlíček", KAREL, 1, 2)]),
        ("r1-l4", "Bez identity Josef.", [mention("m004", 13, 18, "Josef", None), mention("m007", 0, 3, "Svědek Bez",
                                                                                          None, 1, 2)]),
        ("r1-l5", "Ztracený Petr.", [mention("m005", 9, 13, "Petr", wrapper("pg-petr", "Petr"))]),
        ("r1-l6", "Tomáš Kos.", [mention("m006", 0, 9, "Tomáš Kos", wrapper("pg-kos", "Tomáš Kos"))]),
        ("r1-l7", "Neúplný Adam.", [mention("m008", 8, 12, "Adam", None, 0, 2)]),
    ])])


DROPPED = ("r1-l5",)
CHANGED = {"r1-l6": "Tomas Kos."}
