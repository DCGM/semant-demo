"""The PeopleGator entity import against the real store (#945).

Documents added to the fixture corpus: ``GAZETTE`` (public, 1900: the real excerpt and the synthetic
page, three chunks, the last cut inside a mention), ``LETTER`` (private: one mention of the same
person as the gazette, with another description), ``BLANK`` (a page without mentions), ``ABSENT``
(covered by the manifest but not by the snapshot) and ``UNPLACED`` (chunks without positions).
"""
import json
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from semant_demo.adapters.filesystem.page_assets import ManifestPage, PageAssetStore, PageManifest
from semant_demo.adapters.weaviate.layout_anchors import declare_layout_start
from semant_demo.maintenance.entity_import import run as importer
from semant_demo.maintenance.entity_import.source import ImportManifest
from tests.entity_import_support import (
    CHANGED, DROPPED, REAL_PAGE, SYNTHETIC_PAGE, build_chunks, document_text, layout_of, mention, page_xml,
    real_page, synthetic_page, wrapper,
)
from tests.fakes import fake_embedding

pytestmark = pytest.mark.integration

GAZETTE, LETTER, BLANK, ABSENT, UNPLACED = (UUID(f"5e3a0000-0000-4000-8000-0000000f945{i}") for i in range(1, 6))
LETTER_PAGE, BLANK_PAGE, UNPLACED_PAGE = (f"5e3a0000-0000-4000-8000-00000000f94{i}" for i in (6, 7, 8))
SOURCE = "peoplegator:test"
NOVAK, KAREL, HEIN = (importer.entity_uuid(SOURCE, i) for i in ("pg-novak", "pg-karel",
                                                                  "76463725-1adf-428a-b2b8-e40dc3a9e088"))


def quiet(line: str) -> None:
    pass


def letter_page(text: str = "Psal Jan Novák.") -> bytes:
    return page_xml(LETTER_PAGE, [("r1", [("r1-l1", text, [
        mention("m001", 5, 14, "Jan Novák", wrapper("pg-novak", "Jan Novák", description="Archivář."))])])])


PAGES = {  # document -> its pages (page id, PAGE file), in order
    GAZETTE: [(REAL_PAGE, real_page()), (SYNTHETIC_PAGE, synthetic_page())],
    LETTER: [(LETTER_PAGE, letter_page())],
    BLANK: [(BLANK_PAGE, page_xml(BLANK_PAGE, [("r1", [("r1-l1", "Prázdná strana.", [])])]))],
    UNPLACED: [(UNPLACED_PAGE, page_xml(UNPLACED_PAGE, [("r1", [("r1-l1", "Jan.", [])])]))],
}


def layouts_of(document: UUID, pages=None) -> dict[str, dict]:
    return {page_id: layout_of(data, page_id, **({"drop": DROPPED, "change": CHANGED}
                                                  if page_id == SYNTHETIC_PAGE else {}))
            for page_id, data in (pages or PAGES[document])}


def gazette_cuts(layouts) -> list[int]:
    """A cut in the real excerpt and one inside "líček" (Karel Havlíček across two chunks)."""
    _, lines = document_text(layouts, [REAL_PAGE, SYNTHETIC_PAGE])
    return [150, next(start for _, line_id, start, _ in lines if line_id == "r1-l3") + 2]


@dataclass
class World:
    client: object
    names: object
    assets: PageAssetStore
    tmp: Path

    def manifest(self, instance: str = "instance A", run_id: str = "run-final") -> ImportManifest:
        return ImportManifest.model_validate({
            "schema": "semant.entity-import-manifest", "version": 1, "source": SOURCE, "identityInstance": instance,
            "runId": run_id, "producer": {"commit": "8fe8b7e", "model": "fake", "configuration": "test.ini",
                                         "runTime": "2026-12-12"},
            "documents": [{"documentId": str(d), "inputFingerprint": f"sha256:{d.hex}"}
                          for d in (GAZETTE, LETTER, BLANK, ABSENT, UNPLACED)]})

    def snapshot(self, replace: dict[str, bytes] | None = None) -> Path:
        """A snapshot folder of every covered document but ``ABSENT``; ``replace`` gives other PAGE files."""
        folder = self.tmp / f"snapshot-{uuid4()}"
        for document, pages in PAGES.items():
            directory = folder / str(document) / "page_xml"
            directory.mkdir(parents=True)
            for page_id, data in pages:
                (directory / f"{page_id}.xml").write_bytes((replace or {}).get(page_id, data))
        return folder

    async def run(self, *ids: UUID, write: bool = False, snapshot: Path | None = None, manifest=None,
                  clear: bool = False, audit_only: bool = False, report: Path | None = None) -> dict:
        without = clear or audit_only
        return await importer.run(
            self.client, self.names, self.assets, report=report or self.tmp / f"{uuid4()}.json", endpoint="test",
            source=SOURCE, write=write, snapshot_folder=None if without else (snapshot or self.snapshot()),
            manifest=None if without else (manifest or self.manifest()), document_ids=list(ids) or None,
            clear=clear, progress=quiet)

    def collection(self, name: str):
        return self.client.collections.get(getattr(self.names, name))

    async def mentions(self, document: UUID) -> dict[UUID, dict]:
        response = await self.collection("mention_collection_name").query.fetch_objects(
            filters=Filter.by_property("documentId").equal(document), limit=1000)
        return {o.uuid: o.properties for o in response.objects}

    async def lists(self, document: UUID) -> set[str]:
        obj = await self.collection("document_collection_name").query.fetch_object_by_id(
            document, return_properties=["entityIds"])
        return set(obj.properties.get("entityIds") or ())

    async def records(self) -> dict[str, dict]:
        response = await self.collection("entity_import_collection_name").query.fetch_objects(limit=100)
        return {str(o.properties["documentId"]): o.properties for o in response.objects}

    async def store_chunks(self, document: UUID, chunks, *, positions: bool = True) -> None:
        result = await self.collection("chunks_collection_name").data.insert_many([
            DataObject(uuid=c.id, references={"document": document}, vector={"default": fake_embedding(c.text)},
                       properties={"text": c.text, "order": c.order, "language": "ces", "layoutStart": c.layout_start,
                                   **({"startChar": c.start_char, "startWord": c.start_word,
                                       "wordOpenAtStart": c.word_open_at_start} if positions else {})})
            for c in chunks])
        assert not result.errors

    async def replace_chunks(self, document: UUID, chunks, positions: bool = True) -> None:
        await self.collection("chunks_collection_name").data.delete_many(
            where=Filter.by_ref("document").by_id().equal(document))
        await self.store_chunks(document, chunks, positions=positions)


@pytest.fixture
async def world(seeded_store, collection_names, tmp_path) -> World:
    names = collection_names
    await declare_layout_start(seeded_store, names.chunks_collection_name)
    result = await seeded_store.collections.get(names.document_collection_name).data.insert_many([
        DataObject(uuid=document, properties={"title": title, "public": public, "yearIssued": year})
        for document, title, public, year in ((GAZETTE, "Gablonzer Anzeiger", True, 1900),
                                              (LETTER, "Dopis", False, 1901), (BLANK, "Prázdný", True, 1902),
                                              (UNPLACED, "Bez pozic", True, 1903))])
    assert not result.errors
    world = World(seeded_store, names, PageAssetStore(tmp_path / "assets"), tmp_path)
    for number, (document, pages) in enumerate(PAGES.items()):
        layouts = layouts_of(document)
        world.assets.write_manifest(PageManifest(documentId=document, pages=[
            ManifestPage(pageId=UUID(page_id), order=i, layout=True) for i, (page_id, _) in enumerate(pages)]))
        for page_id, layout in layouts.items():
            world.assets.write_asset(document, UUID(page_id), "layout", json.dumps(layout).encode())
        cuts = gazette_cuts(layouts) if document == GAZETTE else []
        chunks = build_chunks(layouts, [p for p, _ in pages], cuts, 0xC000 + 0x100 * number)
        await world.store_chunks(document, chunks, positions=document != UNPLACED)
    return world


def report_lines(result: dict, kind: str) -> list[dict]:
    """The lines of one kind (``document``, ``audit``) of the report's ``REPORT.manifest.jsonl``."""
    path = Path(result["lines"])
    found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return [{k: v for k, v in line.items() if k != "kind"} for line in found if line["kind"] == kind]


def audit_of(result: dict) -> list[dict]:
    return report_lines(result, "audit")


def statuses(result: dict) -> dict[UUID, str]:
    return {UUID(line["document"]): line["status"] for line in report_lines(result, "document")}


def line_of(result: dict, document: UUID) -> dict:
    return next(line for line in report_lines(result, "document") if line["document"] == str(document))


async def test_a_check_plans_every_document_and_writes_nothing(world):
    result = await world.run()
    assert statuses(result) == {GAZETTE: "planned", LETTER: "planned", BLANK: "planned",
                                ABSENT: "missing_input", UNPLACED: "no_chunk_positions"}
    gazette = line_of(result, GAZETTE)
    assert gazette["skipped"] == {"duplicate_span": 1, "line_not_in_layout": 1, "fragment_text_mismatch": 1,
                                  "unsupported_span": 1, "incomplete_fragments": 1}
    assert gazette["mentions"] == {"imported": 16, "linked": 13, "unresolved": 3, "added": 16, "changed": 0,
                                   "removed": 0}
    assert gazette["identities"] == {"referenced": 13, "added": 13, "changed": 0}
    assert importer.exit_code(result) == 1
    assert await world.mentions(GAZETTE) == {} and await world.records() == {}


async def test_an_import_stores_exact_mentions_identities_lists_and_records(world):
    result = await world.run(GAZETTE, LETTER, BLANK, write=True)
    assert statuses(result) == {GAZETTE: "imported", LETTER: "imported", BLANK: "imported"}
    assert importer.exit_code(result) == 0

    stored = await world.mentions(GAZETTE)
    by_text = {p["text"]: p for p in stored.values()}
    assert len(stored) == 16 and "Petr" not in by_text and "Tomáš Kos" not in by_text
    text, _ = document_text(layouts_of(GAZETTE), [REAL_PAGE, SYNTHETIC_PAGE])
    units = text.encode("utf-16-le")
    for props in stored.values():  # every span selects its stored text in the document
        assert units[2 * props["documentStartChar"]:2 * props["documentEndChar"]].decode("utf-16-le") == props["text"]
        assert props["documentEndChar"] - props["documentStartChar"] == props["end"] - props["start"]
    novak = by_text["Jan Novák"]
    assert (UUID(str(novak["entityId"])), novak["entityType"], novak["documentPublic"], novak["yearIssued"],
            novak["source"], novak["runId"]) == (NOVAK, "person", True, 1900, SOURCE, "run-final")
    assert novak["leftContext"].endswith("Svědek 😀 ") and novak["rightContext"].startswith(" a Marie.")
    karel = by_text["Karel Hav-\nlíček"]  # across the last two chunks: anchored at the first
    assert karel["chunkId"] == UUID(int=0xC000 + 1) and karel["end"] > karel["start"] + 6
    assert by_text["Franz\nScholz"]["entityId"] is not None
    assert {by_text[t].get("entityId") for t in ("Josef", "Ed. Weiß", "E. Görtz")} == {None}
    assert {p["documentPublic"] for p in (await world.mentions(LETTER)).values()} == {False}

    entity = await world.collection("entity_collection_name").query.fetch_object_by_id(NOVAK)
    assert {k: v for k, v in entity.properties.items() if v not in (None, [])} == {
        "type": "person", "name": "Jan Novák", "description": "Archivář.", "birthYear": 1850, "deathYear": 1901,
        "wikidataId": "Q1", "nkcrId": "jk01", "peoplegatorId": "pg-novak", "source": SOURCE, "runId": "run-final"}
    karel_entity = await world.collection("entity_collection_name").query.fetch_object_by_id(KAREL)
    assert karel_entity.properties["description"] == "Novinář."

    assert {str(NOVAK), str(KAREL)} <= await world.lists(GAZETTE)
    assert await world.lists(LETTER) == {str(NOVAK)}
    records = await world.records()
    assert {d: (r["status"], r["mentions"], r["identityInstance"]) for d, r in records.items()} == {
        str(GAZETTE): ("complete", 16, "instance A"), str(LETTER): ("complete", 1, "instance A"),
        str(BLANK): ("complete", 0, "instance A")}  # an empty document is recorded too
    assert records[str(GAZETTE)]["textFingerprint"] == line_of(result, GAZETTE)["fingerprint"]

    again = await world.run(GAZETTE, LETTER, BLANK, write=True)
    assert line_of(again, GAZETTE)["mentions"] == {"imported": 16, "linked": 13, "unresolved": 3, "added": 0,
                                                   "changed": 0, "removed": 0}
    assert line_of(again, GAZETTE)["identities"] == {"referenced": 13, "added": 0, "changed": 0}
    assert await world.mentions(GAZETTE) == stored
    check = await world.run(GAZETTE, LETTER, BLANK)
    assert (audit_of(check), importer.exit_code(check)) == ([], 0)


async def test_a_newer_snapshot_changes_links_removes_mentions_and_leaves_other_documents(world):
    older = world.snapshot({REAL_PAGE: real_page("older")})
    await world.run(GAZETTE, LETTER, write=True, snapshot=older)
    before = await world.mentions(GAZETTE)
    hein = next(i for i, p in before.items() if p["text"] == "Hein")
    assert before[hein].get("entityId") is None and str(HEIN) not in await world.lists(GAZETTE)
    letter = await world.mentions(LETTER)

    newer = page_xml(SYNTHETIC_PAGE, [])  # the synthetic page without any mention
    result = await world.run(GAZETTE, write=True, manifest=world.manifest(run_id="run-newer"),
                             snapshot=world.snapshot({SYNTHETIC_PAGE: newer}))
    assert line_of(result, GAZETTE)["mentions"]["removed"] == 3
    after = await world.mentions(GAZETTE)
    assert UUID(str(after[hein]["entityId"])) == HEIN  # the same mention, now linked
    assert {p["text"] for p in after.values()} & {"Jan Novák", "Karel Hav-\nlíček", "Josef"} == set()
    lists = await world.lists(GAZETTE)
    assert str(HEIN) in lists and str(KAREL) not in lists and str(NOVAK) not in lists  # stale membership cleared
    assert await world.mentions(LETTER) == letter and await world.lists(LETTER) == {str(NOVAK)}  # untouched
    records = await world.records()
    assert (records[str(GAZETTE)]["runId"], records[str(LETTER)]["runId"]) == ("run-newer", "run-final")
    assert await world.collection("entity_collection_name").query.fetch_object_by_id(KAREL)  # identities stay


async def test_identity_values_come_from_the_whole_snapshot(world):
    await world.run(GAZETTE, write=True)
    entity = await world.collection("entity_collection_name").query.fetch_object_by_id(NOVAK)
    assert entity.properties["description"] == "Archivář."  # the letter's, a tie won by the lower value
    assert await world.mentions(LETTER) == {} and str(LETTER) not in await world.records()


async def test_a_changed_text_is_reported_stale_then_re_imported_or_cleared(world):
    await world.run(GAZETTE, LETTER, BLANK, write=True)
    layouts = layouts_of(GAZETTE)
    await world.replace_chunks(GAZETTE, build_chunks(layouts, [REAL_PAGE, SYNTHETIC_PAGE], [300], 0xE000))
    letter_layouts = layouts_of(LETTER, [(LETTER_PAGE, letter_page("Psal Jan Nowak."))])
    await world.replace_chunks(LETTER, build_chunks(letter_layouts, [LETTER_PAGE], [], 0xE100))

    check = await world.run(GAZETTE, LETTER, BLANK)
    assert {(a["document"], a["status"]) for a in audit_of(check)} == {(str(GAZETTE), "stale"), (str(LETTER), "stale")}
    assert importer.exit_code(check) == 1

    reimported = await world.run(GAZETTE, write=True)  # same text, new chunks: placed again
    assert statuses(reimported) == {GAZETTE: "imported"}
    assert {UUID(str(p["chunkId"])) for p in (await world.mentions(GAZETTE)).values()} <= {UUID(int=0xE000),
                                                                                         UUID(int=0xE001)}

    cleared = await world.run(LETTER, BLANK, ABSENT, write=True, clear=True)
    assert statuses(cleared) == {LETTER: "cleared", BLANK: "not_stale", ABSENT: "not_imported"}
    assert await world.mentions(LETTER) == {} and await world.lists(LETTER) == set()
    assert (await world.records())[str(LETTER)]["status"] == "stale"
    after = await world.run(audit_only=True)  # the letter's text no longer fits its layout: no new plan
    assert ([(a["document"], a["status"]) for a in audit_of(after)], importer.exit_code(after)) == (
        [(str(LETTER), "cleared")], 0)


async def test_an_interrupted_import_is_reported_incomplete(world):
    await world.run(GAZETTE, write=True)
    await world.collection("entity_import_collection_name").data.delete_by_id(importer.record_uuid(SOURCE, GAZETTE))
    for check in (await world.run(GAZETTE), await world.run(audit_only=True)):  # also found without a list
        assert [(a["document"], a["status"]) for a in audit_of(check)] == [(str(GAZETTE), "incomplete")]
        assert importer.exit_code(check) == 1


async def test_changed_visibility_and_deleted_documents_are_found_and_cleared(world):
    await world.run(LETTER, BLANK, write=True)
    await world.collection("document_collection_name").data.update(uuid=LETTER, properties={"public": True})
    await world.collection("chunks_collection_name").data.delete_many(where=Filter.by_ref("document").by_id().equal(BLANK))
    await world.collection("document_collection_name").data.delete_by_id(BLANK)
    check = await world.run(audit_only=True)
    assert {(a["document"], a["status"]) for a in audit_of(check)} == {(str(LETTER), "outdated_copies"),
                                                                     (str(BLANK), "stale")}
    cleared = await world.run(BLANK, write=True, clear=True)
    assert statuses(cleared) == {BLANK: "cleared"}
    reimported = await world.run(LETTER, write=True)
    assert line_of(reimported, LETTER)["mentions"]["changed"] == 1
    assert {p["documentPublic"] for p in (await world.mentions(LETTER)).values()} == {True}
    after = await world.run(audit_only=True)
    assert ([(a["document"], a["status"]) for a in audit_of(after)], importer.exit_code(after)) == (
        [(str(BLANK), "cleared")], 0)


async def test_one_failing_document_does_not_stop_the_others(world):
    world.assets.write_asset(BLANK, UUID(BLANK_PAGE), "layout", b"{not json")
    result = await world.run(GAZETTE, BLANK, LETTER, write=True)
    assert statuses(result) == {GAZETTE: "imported", BLANK: "failed", LETTER: "imported"}
    assert "JSONDecodeError" in line_of(result, BLANK)["reason"] and result["finished"]


async def test_an_identity_without_any_value_is_imported_as_a_person(world):
    bare = {"mention_id": "m001", "start": 0, "end": 7, "page_identity": {"identity": {"peoplegator_id": "pg-bare"}}}
    snapshot = world.snapshot({BLANK_PAGE: page_xml(BLANK_PAGE, [("r1", [("r1-l1", "Prázdná strana.", [bare])])])})
    result = await world.run(BLANK, write=True, snapshot=snapshot)
    assert statuses(result) == {BLANK: "imported"}
    entity = await world.collection("entity_collection_name").query.fetch_object_by_id(
        importer.entity_uuid(SOURCE, "pg-bare"))
    assert (entity.properties["type"], entity.properties["peoplegatorId"]) == ("person", "pg-bare")


async def test_without_exact_anchors_or_with_stale_mentions_of_another_source_nothing_is_written(world, monkeypatch):
    await world.run(LETTER, write=True)
    before = await world.mentions(LETTER)
    layouts = layouts_of(LETTER)
    await world.replace_chunks(LETTER, build_chunks(layouts, [LETTER_PAGE], [], 0xC100, anchors=False))
    assert statuses(await world.run(LETTER, write=True)) == {LETTER: "no_exact_anchors"}
    assert await world.mentions(LETTER) == before  # not an empty replacement
    # nor when a chunk is anchored exactly but none of the mentions is in one (review of #1041)
    first, rest = build_chunks(layouts, [LETTER_PAGE], [5], 0xC180)  # "Psal " | "Jan Novák."
    await world.replace_chunks(LETTER, [first, replace(rest, layout_start=None)])
    result = await world.run(LETTER, write=True)
    assert statuses(result) == {LETTER: "no_exact_anchors"} and "1 of 1 are in no chunk" in line_of(result, LETTER)["reason"]
    assert await world.mentions(LETTER) == before
    mixed = world.snapshot({LETTER_PAGE: page_xml(LETTER_PAGE, [("r1", [("r1-l1", "Psal Jan Novák.", [
        mention("m001", 5, 14, "Jan Novák", wrapper("pg-novak", "Jan Novák", description="Archivář.")),
        mention("m002", 3, 3, "Psal", None)])])])})  # m002 is skipped for its own reason
    result = await world.run(LETTER, write=True, snapshot=mixed)
    assert statuses(result) == {LETTER: "no_exact_anchors"} and "1 of 2 are in no chunk" in line_of(result, LETTER)["reason"]
    assert await world.mentions(LETTER) == before

    await world.collection("mention_collection_name").data.insert({
        "documentId": GAZETTE, "chunkId": UUID(int=0xC000), "start": 0, "end": 4, "documentStartChar": 0,
        "documentEndChar": 4, "text": "Nope", "source": "peoplegator:other"})
    result = await world.run(GAZETTE, write=True)
    assert statuses(result) == {GAZETTE: "blocked"} and "another source" in line_of(result, GAZETTE)["reason"]
    assert [p["source"] for p in (await world.mentions(GAZETTE)).values()] == ["peoplegator:other"]

    await world.run(BLANK, write=True)  # --clear-stale is blocked too, also without chunk positions
    await world.collection("mention_collection_name").data.insert({
        "documentId": BLANK, "chunkId": UUID(int=0xC200), "start": 0, "end": 4, "documentStartChar": 0,
        "documentEndChar": 4, "text": "Nope", "source": "peoplegator:other"})
    await world.replace_chunks(BLANK, build_chunks(layouts_of(BLANK), [BLANK_PAGE], [], 0xC280), positions=False)
    assert statuses(await world.run(BLANK, write=True, clear=True)) == {BLANK: "blocked"}
    assert (await world.records())[str(BLANK)]["status"] == "complete"

    async def undeclared(client, collection):
        return "missing"
    monkeypatch.setattr(importer, "layout_start_state", undeclared)
    with pytest.raises(importer.Refused, match="layoutStart"):
        await world.run(GAZETTE, write=True)


async def test_refusals_write_nothing(world):
    await world.run(BLANK, write=True)
    with pytest.raises(importer.Refused, match="instance A"):
        await world.run(GAZETTE, write=True, manifest=world.manifest(instance="instance B"))
    with pytest.raises(importer.Refused, match="--document-ids"):
        await world.run(write=True)
    other = world.manifest().model_copy(update={"source": "peoplegator:other"})
    with pytest.raises(importer.Refused, match="source"):
        await world.run(GAZETTE, write=True, manifest=other)
    assert await world.mentions(GAZETTE) == {} and set(await world.records()) == {str(BLANK)}


async def test_an_unfinished_import_keeps_its_provisional_record(world, monkeypatch):
    async def failing(client, stores, document_id):
        return "identity lists failed: test"
    monkeypatch.setattr(importer, "_rebuild", failing)
    assert statuses(await world.run(GAZETTE, write=True)) == {GAZETTE: "failed"}
    assert (await world.records())[str(GAZETTE)]["status"] == "importing"
    check = await world.run(audit_only=True)
    assert [(a["document"], a["status"]) for a in audit_of(check)] == [(str(GAZETTE), "incomplete")]
    with pytest.raises(importer.Refused, match="instance A"):  # already known: the record names it
        await world.run(GAZETTE, write=True, manifest=world.manifest(instance="instance B"))
    monkeypatch.undo()
    cleared = await world.run(GAZETTE, write=True, clear=True)  # its mentions fit the text: nothing to clear
    assert statuses(cleared) == {GAZETTE: "not_stale"} and "write again" in line_of(cleared, GAZETTE)["reason"]
    assert statuses(await world.run(GAZETTE, write=True)) == {GAZETTE: "imported"}


async def test_an_unfinished_re_import_on_a_changed_text_can_be_cleared(world):
    await world.run(LETTER, write=True)
    chunks = build_chunks(layouts_of(LETTER, [(LETTER_PAGE, letter_page("Psal Jan Nowak."))]), [LETTER_PAGE], [], 0xE100)
    await world.replace_chunks(LETTER, chunks)
    # A re-import that wrote its provisional record and stopped: the old mentions are still there.
    await world.collection("entity_import_collection_name").data.update(
        uuid=importer.record_uuid(SOURCE, LETTER),
        properties={"status": "importing", "textFingerprint": importer.text_fingerprint(chunks)})
    cleared = await world.run(LETTER, write=True, clear=True)
    assert statuses(cleared) == {LETTER: "cleared"} and await world.mentions(LETTER) == {}


async def test_a_missing_layout_file_keeps_the_earlier_mentions(world):
    await world.run(GAZETTE, write=True)
    before = await world.mentions(GAZETTE)
    world.assets.asset_path(GAZETTE, UUID(SYNTHETIC_PAGE), "layout").unlink()
    result = await world.run(GAZETTE, write=True)
    assert statuses(result) == {GAZETTE: "incomplete_input"} and "no layout file" in line_of(result, GAZETTE)["reason"]
    assert await world.mentions(GAZETTE) == before


async def test_an_audit_reports_a_failing_document_and_goes_on(world, monkeypatch):
    await world.run(GAZETTE, LETTER, write=True)
    read = importer.store.read_chunks

    async def failing(client, collection, document_id, with_anchor):
        if document_id == LETTER:
            raise RuntimeError("timeout")
        return await read(client, collection, document_id, with_anchor)
    monkeypatch.setattr(importer.store, "read_chunks", failing)
    monkeypatch.setattr(importer, "_retrying", lambda call: call())
    check = await world.run(audit_only=True)
    assert [(a["document"], a["status"]) for a in audit_of(check)] == [(str(LETTER), "failed")]
    assert check["finished"] and importer.exit_code(check) == 1


async def test_an_unfinished_clear_is_finished_by_clearing_again(world):
    await world.run(LETTER, write=True)
    # A clear that deleted the mentions and stopped before its record: still "importing", lists not rebuilt.
    await world.collection("entity_import_collection_name").data.update(
        uuid=importer.record_uuid(SOURCE, LETTER), properties={"status": "importing"})
    await world.collection("mention_collection_name").data.delete_many(
        where=Filter.by_property("documentId").equal(LETTER))
    cleared = await world.run(LETTER, write=True, clear=True)
    assert statuses(cleared) == {LETTER: "cleared"} and await world.lists(LETTER) == set()
    assert (await world.records())[str(LETTER)]["status"] == "stale"


async def test_the_report_keeps_counts_and_lines_and_is_never_overwritten(world):
    """#1043: the JSON holds the counts, not the documents; each document and each audit finding is
    a line of ``REPORT.manifest.jsonl``. An existing report or lines file is refused."""
    await world.run(LETTER, write=True)
    await world.collection("document_collection_name").data.update(uuid=LETTER, properties={"public": True})
    report = world.tmp / "report.json"
    result = await world.run(report=report)
    saved = json.loads(report.read_text())
    assert saved == result and saved["lines"] == str(world.tmp / "report.json.manifest.jsonl")
    assert set(saved) == {"endpoint", "mode", "source", "snapshot", "manifest", "missing_collections",
                          "identity_lists", "started", "finished", "counts", "audit_counts", "lines",
                          "identity_value_conflicts"}
    assert {k: saved["counts"][k] for k in ("planned", "missing_input", "no_chunk_positions", "mentions_imported",
                                            "skipped")} == {"planned": 3, "missing_input": 1, "no_chunk_positions": 1,
                                                            "mentions_imported": 17, "skipped": 5}
    assert saved["audit_counts"] == {"outdated_copies": 1}
    assert len(report_lines(saved, "document")) == 5
    assert [(a["document"], a["status"]) for a in audit_of(saved)] == [(str(LETTER), "outdated_copies")]
    assert importer.exit_code(saved) == 1

    with pytest.raises(importer.Refused, match="already exists"):
        await world.run(report=report)
    report.unlink()  # a lines file left behind is refused as well
    with pytest.raises(importer.Refused, match="manifest.jsonl already exists"):
        await world.run(report=report)
    assert not report.exists()


async def test_an_audit_without_a_list_finds_its_documents_over_several_pages(world, monkeypatch):
    """#1043: the recorded documents and those with the source's mentions come from cursor passes,
    not from a grouped aggregate with a limit; records are read by id, a page of documents at a time."""
    await world.run(GAZETTE, LETTER, BLANK, write=True)
    await world.collection("entity_import_collection_name").data.insert(
        {"source": "peoplegator:other", "documentId": UNPLACED, "identityInstance": "instance B"})
    monkeypatch.setattr(importer.store, "SCAN_PAGE", 1)
    monkeypatch.setattr(importer, "DOCUMENT_PAGE", 1)
    names, pages = world.names, []

    def counted(read):
        async def page(*args):
            pages.append(found := await read(*args))
            return found
        return page
    monkeypatch.setattr(importer.store, "recorded_documents", counted(importer.store.recorded_documents))
    assert await importer._scan(lambda after: importer.store.recorded_documents(
        world.client, names.entity_import_collection_name, SOURCE, after, 1)) == {GAZETTE, LETTER, BLANK}
    assert len(pages) == 5  # four records, one per page, and the empty last page
    assert await importer._scan(lambda after: importer.store.source_documents(
        world.client, names.mention_collection_name, SOURCE, after, 1)) == {GAZETTE, LETTER}
    for document in (GAZETTE, LETTER, BLANK):
        await world.collection("document_collection_name").data.update(uuid=document, properties={"yearIssued": 1950})
    await world.collection("entity_import_collection_name").data.update(
        uuid=importer.record_uuid(SOURCE, BLANK), properties={"status": "importing"})
    check = await world.run(audit_only=True)
    assert {(a["document"], a["status"]) for a in audit_of(check)} == {
        (str(GAZETTE), "outdated_copies"), (str(LETTER), "outdated_copies"), (str(BLANK), "incomplete")}


async def test_a_document_is_read_over_several_pages(world, monkeypatch):
    await world.run(GAZETTE, write=True)
    monkeypatch.setattr(importer.store, "DOCUMENT_CHUNK_PAGE", 1)  # three chunks and 16 mentions, one per query
    check = await world.run(GAZETTE)
    assert statuses(check) == {GAZETTE: "planned"}
    assert line_of(check, GAZETTE)["mentions"] == {"imported": 16, "linked": 13, "unresolved": 3, "added": 0,
                                                   "changed": 0, "removed": 0}
