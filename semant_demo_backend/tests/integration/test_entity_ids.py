"""The identity lists ``Documents.entityIds`` / ``Chunks.entityIds`` against the real store (#995).

``LEDGER`` (two chunks; a mention of Karel crosses them) and ``LETTER`` (one chunk) are added to
the fixture corpus, whose own documents have no mentions.
"""
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from weaviate.classes.config import Configure, DataType, Property, ReferenceProperty, Tokenization
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, QueryReference

from semant_demo.adapters.weaviate import criteria
from semant_demo.adapters.weaviate import entity_lists as lists
from semant_demo.features.documents.criteria import CategoryIn
from semant_demo.features.documents.positions import text_length
from semant_demo.maintenance import entity_ids, entity_schema
from tests.fakes import SECOND_VECTOR, fake_embedding, second_embedding

pytestmark = pytest.mark.integration

LEDGER, LETTER = UUID("5e3a0000-0000-4000-8000-0000000f0001"), UUID("5e3a0000-0000-4000-8000-0000000f0002")
ONE, TWO, THREE = (UUID(f"5e3a0000-0000-4000-8000-0000000f1c0{i}") for i in range(1, 4))
CHUNKS = {ONE: (LEDGER, 0, "Účet 😀 vyrovnal Jan Novák. Svědek Karel Hav"), TWO: (LEDGER, 1, "líček z Prahy, Jan Novák."),
          THREE: (LETTER, 0, "Jan Novák píše Marii.")}
TEXTS = {document: "".join(text for d, _, text in CHUNKS.values() if d == document) for document in (LEDGER, LETTER)}
NOVAK, NAMESAKE, KAREL = (UUID(int=0xE0 + i) for i in range(3))


def quiet(line: str) -> None:
    pass


def mention(document: UUID, needle: str, entity: UUID | None, occurrence: int = 0) -> DataObject:
    """The ``occurrence``-th ``needle`` in the document."""
    text, index = TEXTS[document], -1
    for _ in range(occurrence + 1):
        index = text.index(needle, index + 1)
    start = text_length(text[:index])
    anchor = [c for c, (d, _, _) in CHUNKS.items() if d == document and start_char(c) <= start][-1]
    return DataObject(uuid=uuid4(), properties={
        **({"entityId": entity} if entity else {}), "documentId": document, "chunkId": anchor, "text": needle,
        "start": start - start_char(anchor), "end": start - start_char(anchor) + text_length(needle),
        "documentStartChar": start, "documentEndChar": start + text_length(needle)})


def start_char(chunk: UUID) -> int:
    document, order, _ = CHUNKS[chunk]
    return sum(text_length(text) for d, o, text in CHUNKS.values() if d == document and o < order)


@pytest.fixture
def mentions(seeded_store, collection_names):
    return seeded_store.collections.get(collection_names.mention_collection_name)


@pytest.fixture
async def store(seeded_store, collection_names, mentions):
    """The two documents with their chunks and mentions; no lists yet."""
    names = collection_names
    await seeded_store.collections.get(names.document_collection_name).data.insert_many([
        DataObject(uuid=LEDGER, properties={"title": "Účetní kniha", "public": True, "author": ["Anon"]}),
        DataObject(uuid=LETTER, properties={"title": "Dopis", "public": False})])
    result = await seeded_store.collections.get(names.chunks_collection_name).data.insert_many([
        DataObject(uuid=chunk, references={"document": document}, properties={
            "text": text, "order": order, "startChar": start_char(chunk), "startWord": 0, "wordOpenAtStart": False,
            "language": "ces", "documentPublic": document == LEDGER, "haveVector": ["default", SECOND_VECTOR]},
            vector={"default": fake_embedding(text), SECOND_VECTOR: second_embedding(text)})
        for chunk, (document, order, text) in CHUNKS.items()])
    assert not result.errors
    result = await mentions.data.insert_many([
        mention(LEDGER, "Jan Novák", NOVAK), mention(LEDGER, "Jan Novák", NOVAK, 1),
        mention(LEDGER, "Karel Havlíček", KAREL), mention(LEDGER, "Prahy", None), mention(LETTER, "Jan Novák", NAMESAKE)])
    assert not result.errors
    return seeded_store


async def stored_lists(client, names) -> dict[UUID, tuple[str, ...]]:
    """Every nonempty list in the store."""
    found = {}
    for name in (names.document_collection_name, names.chunks_collection_name):
        response = await client.collections.get(name).query.fetch_objects(limit=1000, return_properties=["entityIds"])
        found.update((o.uuid, tuple(o.properties["entityIds"])) for o in response.objects
                     if o.properties.get("entityIds"))
    return found


def as_lists(expected: dict[UUID, set[UUID]]) -> dict[UUID, tuple[str, ...]]:
    return {i: tuple(sorted(map(str, ids))) for i, ids in expected.items()}


IMPORTED = {LEDGER: {NOVAK, KAREL}, ONE: {NOVAK, KAREL}, TWO: {NOVAK, KAREL}, LETTER: {NAMESAKE}, THREE: {NAMESAKE}}


async def run(client, names, tmp_path, write=True, document_ids=None) -> dict:
    return await entity_ids.run(client, names, report=tmp_path / f"{uuid4()}.json", endpoint="test", write=write,
                                document_ids=document_ids, progress=quiet)


async def rebuild(client, names, *ids) -> list[entity_ids.Outcome]:
    return await entity_ids.rebuild(client, await entity_ids.open_stores(client, names), ids, write=True)


def reported(result: dict) -> list[dict]:
    """The manifest's lines: the documents that did not end ``consistent``."""
    manifest = Path(result["manifest"])
    return [json.loads(line) for line in manifest.read_text().splitlines()] if manifest.exists() else []


def statuses(result: dict) -> dict[str, str]:
    return {line["document"]: line["status"] for line in reported(result)}


async def test_check_write_and_check_again(store, collection_names, tmp_path):
    check = await run(store, collection_names, tmp_path, write=False)
    assert statuses(check) == {str(LEDGER): "differs", str(LETTER): "differs"}
    assert (check["counts"]["document_lists"], check["counts"]["chunk_lists"]) == (2, 3)
    assert entity_ids.exit_code(check) == 1
    assert await stored_lists(store, collection_names) == {}  # a check writes nothing

    written = await run(store, collection_names, tmp_path)
    assert statuses(written) == {str(LEDGER): "written", str(LETTER): "written"}
    assert entity_ids.exit_code(written) == 0
    assert await stored_lists(store, collection_names) == as_lists(IMPORTED)

    for write in (True, False):  # nothing left to change
        again = await run(store, collection_names, tmp_path, write=write)
        assert (again["counts"]["consistent"], reported(again), entity_ids.exit_code(again)) == (2, [], 0)


async def test_only_the_lists_change(store, collection_names):
    names, link = collection_names, QueryReference(link_on="document", return_properties=[])

    async def everything():
        chunks = await store.collections.get(names.chunks_collection_name).query.fetch_objects(
            limit=1000, include_vector=True, return_references=link)
        documents = await store.collections.get(names.document_collection_name).query.fetch_objects(
            limit=1000, include_vector=True)
        return {o.uuid: ({k: v for k, v in o.properties.items() if k != "entityIds"}, o.vector,
                         [r.uuid for r in o.references["document"].objects] if o.references else None)
                for o in [*chunks.objects, *documents.objects]}

    before = await everything()
    await rebuild(store, names, LEDGER, LETTER)
    assert before[ONE][1].keys() == {"default", SECOND_VECTOR}
    assert await everything() == before


async def test_a_list_already_right_is_not_written_again(store, collection_names, monkeypatch):
    await rebuild(store, collection_names, LEDGER, LETTER)
    written = []

    async def write(client, collection, object_id, ids):
        written.append(object_id)
    monkeypatch.setattr(lists, "write_listed", write)
    outcomes = await rebuild(store, collection_names, LEDGER, LETTER)
    assert ([o.status for o in outcomes], written) == (["consistent", "consistent"], [])


async def change_identity(mentions):
    await mentions.data.delete_many(where=Filter.by_property("entityId").equal(KAREL))
    await mentions.data.insert_many([mention(LEDGER, "Karel Havlíček", NAMESAKE)])


async def unlink(mentions):
    await mentions.data.delete_many(where=Filter.by_property("entityId").equal(KAREL))
    await mentions.data.insert_many([mention(LEDGER, "Karel Havlíček", None)])


async def remove_one(mentions):
    await mentions.data.delete_many(where=Filter.all_of([
        Filter.by_property("entityId").equal(NOVAK), Filter.by_property("chunkId").equal(TWO)]))


async def remove_all(mentions):
    await mentions.data.delete_many(where=Filter.by_property("documentId").equal(LEDGER))


@pytest.mark.parametrize("change, expected", [
    (change_identity, IMPORTED | {LEDGER: {NOVAK, NAMESAKE}, ONE: {NOVAK, NAMESAKE}, TWO: {NOVAK, NAMESAKE}}),
    (unlink, IMPORTED | {LEDGER: {NOVAK}, ONE: {NOVAK}, TWO: {NOVAK}}),
    (remove_one, IMPORTED | {TWO: {KAREL}}),
    (remove_all, {LETTER: {NAMESAKE}, THREE: {NAMESAKE}}),
])
async def test_a_replaced_document_is_rebuilt_alone_and_ends_as_by_a_full_rebuild(
        store, collection_names, mentions, tmp_path, change, expected):
    await rebuild(store, collection_names, LEDGER, LETTER)
    await change(mentions)
    check = await run(store, collection_names, tmp_path, write=False)
    assert statuses(check) == {str(LEDGER): "differs"}  # also found when it has no mentions left

    outcomes = await rebuild(store, collection_names, LEDGER)
    assert [(o.document_id, o.status, o.complete) for o in outcomes] == [(LEDGER, "written", True)]
    assert await stored_lists(store, collection_names) == as_lists(expected)

    full = await run(store, collection_names, tmp_path)
    assert (reported(full), await stored_lists(store, collection_names)) == ([], as_lists(expected))


async def test_a_list_left_on_a_chunk_alone_is_cleared_through_its_listed_document(store, collection_names, ids,
                                                                                    tmp_path):
    """Written by something else than a rebuild while its document's list is empty: a full run does
    not pass over the chunks, so only ``--document-ids`` finds it."""
    await rebuild(store, collection_names, LEDGER, LETTER)
    stray, letters = UUID(str(ids.chunk["letters_1"])), UUID(str(ids.doc["letters"]))
    await lists.write_listed(store, collection_names.chunks_collection_name, stray, [str(KAREL)])
    full = await run(store, collection_names, tmp_path)
    assert (reported(full), full["total"], entity_ids.exit_code(full)) == ([], 2, 0)
    assert (await stored_lists(store, collection_names))[stray] == (str(KAREL),)

    listed = await run(store, collection_names, tmp_path, document_ids=[letters])
    assert statuses(listed) == {str(letters): "written"}
    assert await stored_lists(store, collection_names) == as_lists(IMPORTED)


async def test_an_interrupted_rebuild_then_a_rollback_of_the_mentions_is_found_by_a_full_run(
        store, collection_names, mentions, monkeypatch, tmp_path):
    """The document's list is written before its chunk lists, so the chunk lists of a rebuild that
    stopped after its first step stay findable after the document's mentions are deleted."""
    real = lists.write_listed

    async def interrupted(client, collection, object_id, ids):
        if object_id == TWO:
            raise ConnectionError("lost")
        await real(client, collection, object_id, ids)

    async def once(call):
        return await call()
    monkeypatch.setattr(entity_ids, "_retrying", once)
    monkeypatch.setattr(lists, "write_listed", interrupted)
    assert [o.status for o in await rebuild(store, collection_names, LEDGER)] == ["failed"]
    assert await stored_lists(store, collection_names) == as_lists({LEDGER: IMPORTED[LEDGER], ONE: IMPORTED[ONE]})

    monkeypatch.setattr(lists, "write_listed", real)
    await remove_all(mentions)  # the documented rollback
    full = await run(store, collection_names, tmp_path)
    assert statuses(full) == {str(LEDGER): "written", str(LETTER): "written"}
    assert await stored_lists(store, collection_names) == as_lists({LETTER: {NAMESAKE}, THREE: {NAMESAKE}})


async def test_a_failed_first_step_leaves_the_second_undone(store, collection_names, mentions, monkeypatch):
    """A nonempty document list that does not store leaves the chunk lists unwritten; chunk lists
    that do not clear leave the document's list nonempty."""
    real, attempted = lists.write_listed, []

    def failing(on: UUID):
        async def write(client, collection, object_id, ids):
            attempted.append(object_id)
            if object_id == on:
                raise ConnectionError("lost")
            await real(client, collection, object_id, ids)
        return write

    async def once(call):
        return await call()
    monkeypatch.setattr(entity_ids, "_retrying", once)
    monkeypatch.setattr(lists, "write_listed", failing(LEDGER))
    outcome, = await rebuild(store, collection_names, LEDGER)
    assert (outcome.status, attempted, await stored_lists(store, collection_names)) == ("failed", [LEDGER], {})

    monkeypatch.setattr(lists, "write_listed", real)
    await rebuild(store, collection_names, LEDGER)
    await remove_all(mentions)
    attempted.clear()
    monkeypatch.setattr(lists, "write_listed", failing(ONE))
    outcome, = await rebuild(store, collection_names, LEDGER)
    assert (outcome.status, set(attempted)) == ("failed", {ONE, TWO})
    assert await stored_lists(store, collection_names) == as_lists({LEDGER: IMPORTED[LEDGER], ONE: IMPORTED[ONE]})


async def test_a_document_is_read_over_several_pages(store, collection_names, monkeypatch):
    monkeypatch.setattr(lists, "DOCUMENT_CHUNK_PAGE", 1)  # LEDGER: two chunks and four mentions, one per query
    read = await entity_ids.open_stores(store, collection_names)
    assert len(await lists.read_chunks(store, read.chunks, LEDGER)) == 2
    assert len(await lists.read_mentions(store, read.mentions, LEDGER)) == 4
    await rebuild(store, collection_names, LEDGER, LETTER)
    assert await stored_lists(store, collection_names) == as_lists(IMPORTED)


async def test_a_document_whose_text_changed_is_reported_and_left_as_it_is(store, collection_names, tmp_path):
    await rebuild(store, collection_names, LEDGER, LETTER)
    await store.collections.get(collection_names.chunks_collection_name).data.update(
        uuid=TWO, properties={"text": "líčková z Prahy, Jan Novák."})
    for write in (False, True):
        result = await run(store, collection_names, tmp_path, write=write)
        assert statuses(result) == {str(LEDGER): "needs_import"}
        assert "is not that of mention" in reported(result)[0]["reason"]
        assert entity_ids.exit_code(result) == 1
    assert await stored_lists(store, collection_names) == as_lists(IMPORTED)


async def test_a_mentioned_document_that_does_not_exist_is_reported(store, collection_names, mentions, tmp_path):
    gone = uuid4()
    await mentions.data.insert({"documentId": gone, "chunkId": ONE, "entityId": NOVAK, "text": "Jan"})
    result = await run(store, collection_names, tmp_path)
    assert statuses(result) == {str(LEDGER): "written", str(LETTER): "written", str(gone): "missing_document"}
    assert entity_ids.exit_code(result) == 1


async def test_a_chunk_without_a_document_is_neither_reported_nor_changed(store, collection_names, tmp_path):
    orphan = uuid4()
    await store.collections.get(collection_names.chunks_collection_name).data.insert(
        uuid=orphan, properties={"text": "x", "entityIds": [str(KAREL)]},
        vector={"default": fake_embedding("x"), SECOND_VECTOR: second_embedding("x")})
    result = await run(store, collection_names, tmp_path)
    assert "chunks_without_document" not in result["counts"]
    assert str(orphan) not in json.dumps(reported(result))
    assert entity_ids.exit_code(result) == 0
    assert (await stored_lists(store, collection_names))[orphan] == (str(KAREL),)


async def test_a_failed_document_is_named_and_a_rerun_repairs_it(store, collection_names, monkeypatch, tmp_path):
    real = lists.write_listed

    async def failing(client, collection, object_id, ids):
        if object_id == TWO:
            raise ConnectionError("lost")
        await real(client, collection, object_id, ids)

    async def once(call):
        return await call()
    monkeypatch.setattr(entity_ids, "_retrying", once)
    monkeypatch.setattr(lists, "write_listed", failing)
    failed = await run(store, collection_names, tmp_path)
    assert statuses(failed) == {str(LEDGER): "failed", str(LETTER): "written"}
    assert "lost" in next(line["reason"] for line in reported(failed) if line["status"] == "failed")
    assert entity_ids.exit_code(failed) == 1

    monkeypatch.setattr(lists, "write_listed", real)
    outcomes = await rebuild(store, collection_names, LEDGER)
    assert [(o.status, o.document, o.chunks) for o in outcomes] == [("written", False, 1)]  # only what was missing
    assert await stored_lists(store, collection_names) == as_lists(IMPORTED)


@pytest.mark.parametrize("concurrency, most", [(1, 1), (2, 2)])
async def test_the_concurrency_bounds_the_writes_of_all_documents(store, collection_names, monkeypatch, concurrency,
                                                                  most):
    real, running, seen = lists.write_listed, 0, []

    async def counted(*args):
        nonlocal running
        running += 1
        seen.append(running)
        await real(*args)
        running -= 1
    monkeypatch.setattr(lists, "write_listed", counted)
    await entity_ids.rebuild(store, await entity_ids.open_stores(store, collection_names), [LEDGER, LETTER],
                             write=True, concurrency=concurrency)
    assert (len(seen), max(seen)) == (5, most)


async def test_native_filters_select_by_identity_not_by_name(store, collection_names):
    names = collection_names
    await rebuild(store, names, LEDGER, LETTER)

    async def found(collection, *entities, query=None):
        target = store.collections.get(collection)
        types, tokenizations = await criteria.declared(store, collection)
        where = criteria.where([CategoryIn("entityIds", tuple(map(str, entities)))], types, tokenizations)
        response = await (target.query.fetch_objects(filters=where, limit=100) if query is None
                          else target.query.bm25(query=query, filters=where, limit=100))
        return {o.uuid for o in response.objects}

    documents, chunks = names.document_collection_name, names.chunks_collection_name
    assert await found(documents, NOVAK) == {LEDGER}  # not the namesake's LETTER
    assert await found(documents, NAMESAKE) == {LETTER}
    assert await found(documents, NAMESAKE, KAREL) == {LEDGER, LETTER}  # any of them
    assert await found(chunks, KAREL) == {ONE, TWO}  # both chunks of the one mention
    assert await found(chunks, NOVAK, query="Prahy") == {TWO}
    assert await found(chunks, NAMESAKE, query="Prahy") == set()
    assert await found(chunks, UUID(int=0xE9)) == set()


async def test_the_report_names_the_run_and_is_never_overwritten(store, collection_names, tmp_path):
    report = tmp_path / "report.json"
    result = await entity_ids.run(store, collection_names, report=report, endpoint="host:1", write=True,
                                  document_ids=[LETTER, LETTER], progress=quiet)
    saved = json.loads(report.read_text())
    assert saved == result
    assert (saved["endpoint"], saved["mode"], saved["scope"], saved["total"]) == ("host:1", "write", "listed", 1)
    assert saved["finished"]
    assert saved["manifest"] == str(tmp_path / "report.json.manifest.jsonl")
    assert reported(saved) == [{"document": str(LETTER), "status": "written", "reason": None, "document_list": True,
                                "chunk_lists": 1}]
    assert await stored_lists(store, collection_names) == as_lists({LETTER: {NAMESAKE}, THREE: {NAMESAKE}})
    with pytest.raises(LookupError, match="already exists"):
        await entity_ids.run(store, collection_names, report=report, endpoint="host:1", write=True, progress=quiet)
    assert json.loads(report.read_text()) == saved

    report.unlink()  # a manifest left behind is refused as well
    with pytest.raises(LookupError, match="manifest.jsonl already exists"):
        await entity_ids.run(store, collection_names, report=report, endpoint="host:1", write=True, progress=quiet)
    assert not report.exists()


async def test_the_report_does_not_grow_with_the_documents(store, collection_names, tmp_path):
    """Consistent documents add nothing to either file; reported ones only a manifest line each."""
    await rebuild(store, collection_names, LEDGER, LETTER)
    many = [LEDGER, LETTER, *(uuid4() for _ in range(5))]
    result = await run(store, collection_names, tmp_path, write=False, document_ids=many)
    assert (result["counts"]["consistent"], result["counts"]["missing_document"]) == (2, 5)
    assert sorted(statuses(result).values()) == ["missing_document"] * 5
    assert set(result) == {"endpoint", "documents", "chunks", "mentions", "mode", "scope", "started", "finished",
                           "total", "counts", "manifest"}


@pytest.fixture
async def undeclared(seeded_store, collection_names):
    """Documents and Chunks as before #995, with one object each; the next ``seeded_store``
    recreates them (the schema differs). Returns a function that declares ``entityIds`` otherwise."""
    names = collection_names
    for name in (names.chunks_collection_name, names.document_collection_name):
        await seeded_store.collections.delete(name)
    vectors = Configure.Vectors.self_provided()
    await seeded_store.collections.create(names.document_collection_name, vector_config=vectors,
                                          properties=[Property(name="title", data_type=DataType.TEXT)])
    await seeded_store.collections.create(
        names.chunks_collection_name, vector_config=vectors,
        properties=[Property(name="text", data_type=DataType.TEXT), Property(name="startChar", data_type=DataType.INT)],
        references=[ReferenceProperty(name="document", target_collection=names.document_collection_name)])
    await seeded_store.collections.get(names.document_collection_name).data.insert({"title": "Kniha"}, uuid=LETTER)
    await seeded_store.collections.get(names.chunks_collection_name).data.insert(
        {"text": CHUNKS[THREE][2], "startChar": 0}, uuid=THREE, references={"document": LETTER}, vector=[0.1, 0.2])
    return seeded_store


async def test_the_schema_command_adds_the_lists_to_a_filled_store(undeclared, collection_names, mentions, tmp_path):
    client, names = undeclared, collection_names
    await mentions.data.insert_many([mention(LETTER, "Jan Novák", NOVAK)])
    with pytest.raises(LookupError, match="entity_schema --apply"):  # the rebuild never changes the schema
        await run(client, names, tmp_path)
    assert list(tmp_path.iterdir()) == []

    both = [names.document_collection_name, names.chunks_collection_name]
    checked = await entity_schema.update(client, names, apply=False)
    assert (checked["entity_ids_missing"], checked["entity_ids_added"]) == (both, [])
    applied = await entity_schema.update(client, names, apply=True)
    assert (applied["entity_ids_missing"], applied["entity_ids_added"]) == ([], both)
    again = await entity_schema.update(client, names, apply=True)
    assert (again["entity_ids_missing"], again["entity_ids_added"]) == ([], [])

    result = await run(client, names, tmp_path)
    assert statuses(result) == {str(LETTER): "written"}
    for name, expected in ((both[0], LETTER), (both[1], THREE)):
        response = await client.collections.get(name).query.fetch_objects(
            filters=Filter.by_property("entityIds").contains_any([str(NOVAK)]))
        assert [o.uuid for o in response.objects] == [expected]


async def test_lists_declared_differently_are_refused(undeclared, collection_names, tmp_path):
    client, names = undeclared, collection_names
    await client.collections.get(names.chunks_collection_name).config.add_property(Property(
        name="entityIds", data_type=DataType.TEXT_ARRAY, tokenization=Tokenization.WORD))
    await client.collections.delete(names.entity_collection_name)
    with pytest.raises(entity_schema.Refused, match="declared differently"):
        await entity_schema.update(client, names, apply=True)
    assert not await client.collections.exists(names.entity_collection_name)  # nothing created
    documents = await client.collections.get(names.document_collection_name).config.get()
    assert "entityIds" not in {p.name for p in documents.properties}
    with pytest.raises(LookupError):
        await run(client, names, tmp_path)
