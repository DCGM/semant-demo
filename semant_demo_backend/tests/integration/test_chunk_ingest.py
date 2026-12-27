"""The append-only chunk import against the real test store (#313).

Collections as in production: chunks and documents served through aliases, the chunk
vector named ``Qwen3_Embedding_0_6B``, the #463 position properties and a legacy tag
reference (inert since ADR 0013, but still present in existing stores and preserved).
The import creates missing empty documents and positioned chunks, appends after a
stored tail, replays without writing and refuses anything that would change, skip or
interleave stored chunks; a failed write blocks only its document and a rerun finishes
it. Existing objects (properties, references, vectors, update times) never change.
"""
import asyncio
import hashlib
import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from weaviate.classes.backup import BackupStorage
from weaviate.classes.config import Configure, DataType, Property, ReferenceProperty, Tokenization
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, MetadataQuery, QueryReference

from semant_demo.adapters.weaviate import chunk_ingest as store
from semant_demo.adapters.weaviate import chunk_positions as position_store
from semant_demo.adapters.weaviate import chunk_visibility as visibility
from semant_demo.adapters.weaviate.classification_provenance import PROPERTY as PROVENANCE, UNPROCESSED
from semant_demo.features.documents.positions import ChunkPosition, chunk_positions, word_count
from semant_demo.maintenance import chunk_ingest, chunk_positions as backfill, metadata_sync, page_order
from tests.weaviate_store import claim_store, connect, delete_all_objects

pytestmark = pytest.mark.integration

DOCS, CHUNKS, TAGS = "IngestDocuments", "IngestChunks", "IngestTags"
DOCS_ALIAS, CHUNKS_ALIAS = "IngestDocumentsAlias", "IngestChunksAlias"
BARE_CHUNKS = "IngestBareChunks"
"""A chunk collection without the position or classification properties, made by a test."""
VECTOR = "Qwen3_Embedding_0_6B"
EXISTING, NEW, OTHER = UUID(int=1), UUID(int=2), UUID(int=3)
TAG = UUID(int=9)
TEXTS = ["hel", "lo world", "", ", ſtará 18", "48­", "konec."]
STORED = 3
"""Chunks 0..2 of EXISTING are stored before each test."""


def cid(document: UUID, i: int) -> UUID:
    return UUID(int=document.int * 1000 + i)


def line(document: UUID, i: int, **extra) -> dict:
    return {"id": str(cid(document, i)), "document": str(document), "order": i, "text": TEXTS[i],
            "language": "ces", **extra}


def quiet(_line: str) -> None:
    pass


async def drop_ingest_collections(client, token: str) -> None:
    """Delete the ingest collections and aliases, after verifying the store is this run's."""
    await claim_store(client, token)
    for alias in (CHUNKS_ALIAS, DOCS_ALIAS):
        if await client.alias.get(alias_name=alias):
            await client.alias.delete(alias_name=alias)
    for name in (CHUNKS, TAGS, DOCS, BARE_CHUNKS):
        await client.collections.delete(name)


async def ingest_schema(client) -> dict:
    """The configuration of the collections and aliases the import is run against."""
    configs = await client.collections.list_all(simple=False)
    aliases = {alias: await client.alias.get(alias_name=alias) for alias in (DOCS_ALIAS, CHUNKS_ALIAS)}
    return {"collections": {name: configs.get(name) for name in (DOCS, TAGS, CHUNKS)},
            "aliases": {alias: target and target.collection for alias, target in aliases.items()}}


@pytest.fixture(scope="module")
def created_ingest_schema():
    """The ingest schema as last created in this module (see ``ingest_store``), with the
    endpoint (and its ownership token) it was created in. The collections are dropped once
    after the module, in that same store, so later tests see only the application's."""
    created = SimpleNamespace(schema={}, endpoint=None)
    yield created
    if created.endpoint is not None:
        asyncio.run(_drop_after_module(created.endpoint))


async def _drop_after_module(endpoint) -> None:
    client = await connect(endpoint)
    try:
        await drop_ingest_collections(client, endpoint.token)
    finally:
        await client.close()


@pytest.fixture
async def ingest_store(weaviate_client, store_endpoint, collection_names, created_ingest_schema):
    """The ingest collections holding only the three stored chunks of EXISTING.

    Emptied before each test, or recreated when their configuration changed (a test added
    a property) or this is the module's first test: creating the three collections per test
    was most of this module's runtime. Nothing is deleted before ``claim_store`` verifies
    that the store belongs to this run."""
    client = weaviate_client
    token = store_endpoint.token
    names = collection_names.model_copy(update={"document_collection_name": DOCS_ALIAS,
                                                 "chunks_collection_name": CHUNKS_ALIAS})
    await claim_store(client, token)
    if created_ingest_schema.endpoint not in (None, store_endpoint):
        raise RuntimeError(f"The test store changed within the module: {created_ingest_schema.endpoint} "
                           f"to {store_endpoint}.")
    created_ingest_schema.endpoint = store_endpoint
    await client.collections.delete(BARE_CHUNKS)
    schema = created_ingest_schema.schema
    if schema and await ingest_schema(client) == schema:
        for name in (CHUNKS, TAGS, DOCS):
            await delete_all_objects(client.collections.get(name))
    else:
        await drop_ingest_collections(client, token)
        await create_ingest_collections(client)
        schema.clear()
        schema.update(await ingest_schema(client))
    await client.collections.get(DOCS).data.insert(uuid=EXISTING, properties={"title": "Kronika"})
    await client.collections.get(TAGS).data.insert(uuid=TAG, properties={"tag_name": "t"})
    positions = list(chunk_positions(TEXTS[:STORED]))
    result = await client.collections.get(CHUNKS).data.insert_many([
        DataObject(uuid=cid(EXISTING, i),
                   properties={"text": TEXTS[i], "order": i, "language": "ces", "title": f"chunk {i}", "yearIssued": 1920,
                               "startChar": positions[i].start_char, "startWord": positions[i].start_word,
                               "wordOpenAtStart": positions[i].word_open_at_start},
                   references={"document": EXISTING, "positiveTag": TAG}, vector={VECTOR: [0.1 * (i + 1), 0.2, 0.3]})
        for i in range(STORED)])
    assert not result.errors
    return SimpleNamespace(client=client, names=names)


async def create_ingest_collections(client) -> None:
    await client.collections.create(DOCS, vector_config=Configure.Vectors.self_provided(),
                                    properties=[Property(name="title", data_type=DataType.TEXT)])
    await client.collections.create(TAGS, properties=[Property(name="tag_name", data_type=DataType.TEXT)])
    await client.collections.create(
        CHUNKS, vector_config=[Configure.Vectors.self_provided(name=VECTOR)],
        properties=[Property(name="text", data_type=DataType.TEXT), Property(name="title", data_type=DataType.TEXT),
                    Property(name="order", data_type=DataType.INT),
                    Property(name="language", data_type=DataType.TEXT),
                    Property(name="start_page_id", data_type=DataType.TEXT),
                    Property(name="from_page", data_type=DataType.INT), Property(name="to_page", data_type=DataType.INT),
                    Property(name="end_paragraph", data_type=DataType.BOOL),
                    Property(name="yearIssued", data_type=DataType.INT, index_range_filters=True),
                    Property(name="startChar", data_type=DataType.INT), Property(name="startWord", data_type=DataType.INT),
                    Property(name="wordOpenAtStart", data_type=DataType.BOOL),
                    Property(name="classification_provenance", data_type=DataType.TEXT,
                             tokenization=Tokenization.FIELD, index_filterable=True, index_searchable=False)],
        references=[ReferenceProperty(name="document", target_collection=DOCS),
                    ReferenceProperty(name="positiveTag", target_collection=TAGS)])
    await client.alias.create(alias_name=DOCS_ALIAS, target_collection=DOCS)
    await client.alias.create(alias_name=CHUNKS_ALIAS, target_collection=CHUNKS)


def jsonl(tmp_path, name: str, records: list) -> list:
    path = tmp_path / name
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return [path]


async def run(s, tmp_path, inputs, checkpoint="run.json", write=True, bulk=False, progress=quiet, **kwargs):
    result = await chunk_ingest.run(s.client, s.names, inputs, checkpoint=tmp_path / checkpoint, endpoint="test",
                                    write_=write, backup={"offline_backup": "test copy"} if write else None, bulk=bulk,
                                    progress=progress, **kwargs)
    return result, chunk_ingest.exit_code(result)


async def snapshot(client) -> dict:
    """Every object of the test collections with properties, references, vectors and update time
    (paged by id, so that also a store with a low ``QUERY_MAXIMUM_RESULTS`` is read whole)."""
    objects = {}
    for name in (DOCS, CHUNKS):
        after = None
        while True:
            response = await client.collections.get(name).query.fetch_objects(
                limit=100, after=after, include_vector=True, return_metadata=MetadataQuery(last_update_time=True),
                return_references=[QueryReference(link_on="document", return_properties=[]),
                                   QueryReference(link_on="positiveTag", return_properties=[])]
                if name == CHUNKS else None)
            for o in response.objects:
                refs = {k: sorted(t.uuid for t in v.objects) for k, v in (o.references or {}).items()}
                objects[o.uuid] = (o.properties, refs, o.vector, o.metadata.last_update_time)
            if len(response.objects) < 100:
                break
            after = response.objects[-1].uuid
    return objects


def manifest(tmp_path, checkpoint="run.json") -> list[dict]:
    path = tmp_path / f"{checkpoint}.manifest.jsonl"
    return [json.loads(raw) for raw in path.read_text().splitlines()] if path.exists() else []


def listed(tmp_path, checkpoint="run.json") -> list[str] | None:
    """The lines of the run's document list, or None when it does not exist."""
    path = tmp_path / f"{checkpoint}.documents.txt"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else None


async def stored_chunk(client, document: UUID, i: int):
    return (await store.read_chunks(client, CHUNKS, [cid(document, i)], ("language",))).get(cid(document, i))


async def test_a_check_writes_nothing_and_a_fresh_import_creates_empty_documents_and_positioned_chunks(
        ingest_store, tmp_path):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i, title="Kronika", year=1920, vector_index=i)
                                           for i in range(len(TEXTS))])
    before = await snapshot(s.client)
    result, code = await run(s, tmp_path, inputs, "check.json", write=False)
    assert code == 0 and result["counts"]["new"] == 1 and result["counts"]["chunks_to_insert"] == len(TEXTS)
    assert await snapshot(s.client) == before

    result, code = await run(s, tmp_path, inputs)
    assert code == 0 and result["counts"]["chunks_inserted"] == len(TEXTS)
    assert result["counts"]["documents_created"] == 1
    assert result["ignored_fields"] == {"title": len(TEXTS), "year": len(TEXTS), "vector_index": len(TEXTS)}
    document = await s.client.collections.get(DOCS).query.fetch_object_by_id(NEW)
    assert document.properties == {"title": None}  # metadata comes from metadata_sync
    expected = list(chunk_positions(TEXTS))
    for i in range(len(TEXTS)):
        chunk = await stored_chunk(s.client, NEW, i)
        assert (chunk.document, chunk.order, chunk.text, chunk.fields, chunk.position) == (
            NEW, i, TEXTS[i], {"language": "ces"}, expected[i])
    # The backfill's own check agrees with the positions the import wrote.
    checked = await backfill.run(s.client, s.names, checkpoint=tmp_path / "positions.json", endpoint="test",
                                 write=False, progress=quiet)
    assert checked["counts"]["conflict"] == checked["counts"]["missing"] == 0
    assert checked["counts"]["consistent"] == 2 and checked["missing_properties"] == []


async def test_repeating_a_completed_import_changes_nothing(ingest_store, tmp_path):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(4)] + [line(EXISTING, i) for i in range(STORED)])
    _, code = await run(s, tmp_path, inputs, "first.json")
    assert code == 0
    before = await snapshot(s.client)
    result, code = await run(s, tmp_path, inputs, "second.json")
    assert code == 0 and result["counts"]["chunks_inserted"] == 0 and result["counts"]["replayed"] == 2
    assert result["counts"]["chunks_replayed"] == 4 + STORED
    assert await snapshot(s.client) == before


async def test_a_write_lists_its_stored_documents_for_the_later_stages_and_a_check_lists_none(
        ingest_store, tmp_path):
    s = ingest_store
    _, code = await run(s, tmp_path, jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(4)]), "first.json")
    assert code == 0 and listed(tmp_path, "first.json") == [str(NEW)]

    # NEW replayed, EXISTING appended, OTHER rejected (orders not consecutive).
    inputs = jsonl(tmp_path, "mixed.jsonl", [line(NEW, i) for i in range(4)] + [line(EXISTING, i) for i in range(2, 6)]
                   + [line(OTHER, 0), line(OTHER, 2)])
    result, code = await run(s, tmp_path, inputs, "check.json", write=False)
    assert code == 1 and listed(tmp_path, "check.json") is None and "document_list" not in result
    result, code = await run(s, tmp_path, inputs, "second.json")
    assert code == 1 and {a: result["counts"][a] for a in ("replayed", "append", "rejected")} == {
        "replayed": 1, "append": 1, "rejected": 1}
    assert listed(tmp_path, "second.json") == [str(EXISTING), str(NEW)]  # in document-id order
    assert result["document_list"] == str(tmp_path / "second.json.documents.txt") and result["documents_listed"] == 2
    path = tmp_path / "second.json.documents.txt"
    assert metadata_sync.read_document_ids(path) == page_order.read_document_ids(path) == [EXISTING, NEW]


async def test_a_document_written_before_an_interruption_is_listed_by_the_resumed_run(
        ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(3)])

    class Killed(Exception):
        pass

    def killed(path, ids):  # the run dies after the page's writes, before its list and checkpoint
        raise Killed
    monkeypatch.setattr(chunk_ingest, "_append_ids", killed)
    with pytest.raises(Killed):
        await run(s, tmp_path, inputs)
    assert await stored_chunk(s.client, NEW, 2) is not None
    assert json.loads((tmp_path / "run.json").read_text())["after"] is None
    (tmp_path / "run.json.documents.txt").write_text("00000000-0000-0000-0000-0000000", encoding="utf-8")  # cut off

    monkeypatch.undo()
    result, code = await run(s, tmp_path, inputs)
    assert code == 0 and result["counts"]["replayed"] == 1 and result["counts"]["chunks_inserted"] == 0
    assert listed(tmp_path) == [str(NEW)]


async def test_resuming_a_checkpoint_without_its_list_says_which_documents_are_missing(ingest_store, tmp_path):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, 0), line(OTHER, 0)])

    class Stopped(Exception):
        pass

    def stop(_line: str) -> None:
        raise Stopped
    with pytest.raises(Stopped):
        await run(s, tmp_path, inputs, page=1, progress=stop)
    (tmp_path / "run.json.documents.txt").unlink()  # as for a checkpoint written before the list existed
    messages = []
    _, code = await run(s, tmp_path, inputs, page=1, progress=messages.append)
    assert code == 0 and listed(tmp_path) == [str(OTHER)]
    assert any("documents of the pages before" in m and str(NEW) in m for m in messages)


async def test_an_append_continues_after_the_tail_and_keeps_the_stored_chunks(ingest_store, tmp_path):
    s = ingest_store
    before = await snapshot(s.client)
    # A replayed suffix of the stored chunks (order 2) followed by new ones.
    result, code = await run(s, tmp_path, jsonl(tmp_path, "append.jsonl", [line(EXISTING, i) for i in range(2, 6)]))
    assert code == 0 and result["counts"]["append"] == 1 and result["counts"]["chunks_inserted"] == 3
    after = await snapshot(s.client)
    assert {k: after[k] for k in before} == before  # existing objects untouched, tags and vectors included
    expected = list(chunk_positions(TEXTS))
    for i in range(3, 6):
        assert (await stored_chunk(s.client, EXISTING, i)).position == expected[i]


@pytest.mark.parametrize("records, reason", [
    ([line(EXISTING, 4)], "gap"),
    ([{**line(EXISTING, 1), "text": "changed"}, line(EXISTING, 2), line(EXISTING, 3)], "conflict"),
    ([{**line(NEW, 0), "id": str(cid(EXISTING, 0))}], "conflict"),
    ([line(EXISTING, 3, language=None, startChar=5)], "invalid_input"),
    ([line(EXISTING, 3, unknown=1)], "invalid_input"),
    ([line(NEW, 0), line(NEW, 2)], "invalid_input"),
])
async def test_input_that_would_change_skip_or_interleave_is_rejected_without_writing(
        ingest_store, tmp_path, records, reason):
    s = ingest_store
    before = await snapshot(s.client)
    result, code = await run(s, tmp_path, jsonl(tmp_path, "bad.jsonl", records))
    assert code == 1 and result["counts"]["rejected"] == 1
    assert [m["reason"].split(":")[0] for m in manifest(tmp_path)] == [reason]
    assert await snapshot(s.client) == before


async def test_an_append_after_a_duplicate_hiding_a_gap_is_rejected_without_writing(ingest_store, tmp_path):
    """Stored orders 0, 1, 1, 2, 4 have the count and range of 0..4; the append at 5 reads only
    the tail, so the orders before it are checked too. Nothing stored is repaired."""
    s = ingest_store
    positions = list(chunk_positions(TEXTS[:5]))
    extra = [(cid(EXISTING, 101), 1), (cid(EXISTING, 4), 4)]
    result = await s.client.collections.get(CHUNKS).data.insert_many([
        DataObject(uuid=chunk_id, references={"document": EXISTING},
                   properties={"text": TEXTS[i], "order": i, "language": "ces", "startChar": positions[i].start_char,
                               "startWord": positions[i].start_word,
                               "wordOpenAtStart": positions[i].word_open_at_start})
        for chunk_id, i in extra])
    assert not result.errors
    before = await snapshot(s.client)
    result, code = await run(s, tmp_path, jsonl(tmp_path, "append.jsonl", [line(EXISTING, 5)]))
    assert code == 1 and result["counts"]["rejected"] == 1 and result["counts"]["chunks_inserted"] == 0
    assert [m["reason"].split(":")[0] for m in manifest(tmp_path)] == ["nonconsecutive_store"]
    assert await snapshot(s.client) == before


LONG = 2 * chunk_ingest.WINDOW + 51
"""A document whose stored orders ``examine`` reads in three windows."""


@pytest.mark.parametrize("missing, duplicate", [
    (None, None), (1, 0), (chunk_ingest.WINDOW, chunk_ingest.WINDOW - 1), (LONG - 2, 3)])
async def test_a_long_document_is_appended_only_after_every_stored_order(ingest_store, tmp_path, missing, duplicate):
    """Orders 0..LONG - 1 of a long document are stored, or one of them is missing and another
    stored twice (in the first window, at the edge of the second, just before the tail). The
    append at LONG is inserted only in the first case."""
    s = ingest_store
    texts = [f"slovo{i} " for i in range(LONG + 1)]
    positions = list(chunk_positions(texts))
    orders = [(cid(OTHER, i), i) for i in range(LONG) if i != missing]
    if duplicate is not None:
        orders.append((UUID(int=10 ** 6 + duplicate), duplicate))
    await s.client.collections.get(DOCS).data.insert(uuid=OTHER, properties={})
    result = await s.client.collections.get(CHUNKS).data.insert_many([
        DataObject(uuid=chunk_id, references={"document": OTHER},
                   properties={"text": texts[i], "order": i, "language": "ces", "startChar": positions[i].start_char,
                               "startWord": positions[i].start_word,
                               "wordOpenAtStart": positions[i].word_open_at_start})
        for chunk_id, i in orders])
    assert not result.errors
    before = await snapshot(s.client)
    append = {"id": str(cid(OTHER, LONG)), "document": str(OTHER), "order": LONG, "text": texts[LONG],
              "language": "ces"}
    result, code = await run(s, tmp_path, jsonl(tmp_path, "append.jsonl", [append]))
    if missing is None:
        assert code == 0 and result["counts"]["append"] == 1 and result["counts"]["chunks_inserted"] == 1
        chunk = await stored_chunk(s.client, OTHER, LONG)
        assert chunk.order == LONG and chunk.position == positions[LONG]
    else:
        assert code == 1 and result["counts"]["rejected"] == 1 and result["counts"]["chunks_inserted"] == 0
        assert [m["reason"].split(":")[0] for m in manifest(tmp_path)] == ["nonconsecutive_store"]
        assert await snapshot(s.client) == before


async def test_a_failed_write_blocks_only_its_document_and_a_rerun_finishes_it(ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(5)] + [line(OTHER, i) for i in range(3)])
    real, calls = store.insert_chunk, []

    async def failing(client, collection, chunk_id, document_id, properties):
        calls.append(chunk_id)
        if chunk_id == cid(NEW, 2):
            raise ConnectionError("simulated")
        await real(client, collection, chunk_id, document_id, properties)
    monkeypatch.setattr(store, "insert_chunk", failing)
    result, code = await run(s, tmp_path, inputs)
    assert code == 1 and result["blocked"] == 1
    assert [await stored_chunk(s.client, NEW, i) is not None for i in range(5)] == [True, True, False, False, False]
    assert all([await stored_chunk(s.client, OTHER, i) is not None for i in range(3)])
    assert {m["status"] for m in manifest(tmp_path)} == {"blocked", "incomplete_document"}
    assert listed(tmp_path) == [str(OTHER)]  # the blocked document is not listed yet

    monkeypatch.setattr(store, "insert_chunk", real)
    result, code = await run(s, tmp_path, inputs)  # resumes the same checkpoint: retries the blocked document
    assert code == 0 and result["blocked"] == 0
    assert listed(tmp_path) == [str(OTHER), str(NEW)] and result["documents_listed"] == 2
    expected = list(chunk_positions(TEXTS[:5]))
    assert [(await stored_chunk(s.client, NEW, i)).position for i in range(5)] == expected


async def test_a_failed_document_creation_writes_no_chunk_and_reports_no_incomplete_document(
        ingest_store, tmp_path, monkeypatch):
    s = ingest_store

    async def failing(client, collection, document_id):
        raise ConnectionError("simulated")
    monkeypatch.setattr(store, "insert_document", failing)
    result, code = await run(s, tmp_path, jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(2)]))
    assert code == 1 and result["blocked"] == 1 and result["counts"]["documents_created"] == 0
    assert [m["status"] for m in manifest(tmp_path)] == ["blocked"]
    assert await stored_chunk(s.client, NEW, 0) is None


async def test_an_uncertain_write_that_arrived_is_verified_and_continues(ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    real = store.insert_chunk

    async def timed_out(client, collection, chunk_id, document_id, properties):
        await real(client, collection, chunk_id, document_id, properties)
        if chunk_id == cid(NEW, 1):
            raise TimeoutError("the write arrived, the answer did not")
    monkeypatch.setattr(store, "insert_chunk", timed_out)
    result, code = await run(s, tmp_path, jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(3)]))
    assert code == 0 and result["counts"]["chunks_inserted"] == 3


async def test_every_write_run_records_its_backup_and_a_check_takes_none(ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(2)])
    for kwargs in ({"write_": True}, {"write_": False, "backup": {"offline_backup": "x"}}):
        with pytest.raises(LookupError, match="backup"):
            await chunk_ingest.run(s.client, s.names, inputs, checkpoint=tmp_path / "refused.json", endpoint="test",
                                   progress=quiet, **kwargs)
    assert not (tmp_path / "refused.json").exists()

    real = store.insert_chunk

    async def failing(client, collection, chunk_id, document_id, properties):
        if chunk_id == cid(NEW, 1):
            raise ConnectionError("simulated")
        await real(client, collection, chunk_id, document_id, properties)
    monkeypatch.setattr(store, "insert_chunk", failing)
    await chunk_ingest.run(s.client, s.names, inputs, checkpoint=tmp_path / "run.json", endpoint="test", write_=True,
                           backup={"offline_backup": "/copies/2026-10-27"}, progress=quiet)
    monkeypatch.setattr(store, "insert_chunk", real)
    result = await chunk_ingest.run(s.client, s.names, inputs, checkpoint=tmp_path / "run.json", endpoint="test",
                                    write_=True, backup={"backup_id": "pre-import"}, progress=quiet)
    state = json.loads((tmp_path / "run.json").read_text())
    assert [{k: v for k, v in b.items() if k != "at"} for b in state["runs"]] == [
        {"bulk": False, "page": 100, "offline_backup": "/copies/2026-10-27"},
        {"bulk": False, "page": 100, "backup_id": "pre-import"}]
    assert result["runs"] == state["runs"] and chunk_ingest.exit_code(result) == 0


async def test_an_existing_id_is_never_overwritten(ingest_store):
    s = ingest_store
    before = await snapshot(s.client)
    with pytest.raises(store.AlreadyExists):
        await store.insert_chunk(s.client, CHUNKS_ALIAS, cid(EXISTING, 0), EXISTING, {"text": "x", "order": 0})
    with pytest.raises(store.AlreadyExists):
        await store.insert_document(s.client, DOCS_ALIAS, EXISTING)
    assert await snapshot(s.client) == before


async def test_a_schema_without_positions_is_refused_before_writing(ingest_store, tmp_path):
    s = ingest_store
    await s.client.collections.create(BARE_CHUNKS, properties=[
        Property(name="text", data_type=DataType.TEXT), Property(name="order", data_type=DataType.INT)],
        references=[ReferenceProperty(name="document", target_collection=DOCS)])
    names = s.names.model_copy(update={"chunks_collection_name": BARE_CHUNKS})
    with pytest.raises(LookupError, match="startChar is missing"):
        await chunk_ingest.run(s.client, names, jsonl(tmp_path, "new.jsonl", [line(NEW, 0)]),
                               checkpoint=tmp_path / "run.json", endpoint="test", write_=True,
                               backup={"offline_backup": "test copy"}, progress=quiet)
    assert not await s.client.collections.get(DOCS).query.fetch_object_by_id(NEW)


async def provenance(client, document: UUID, orders) -> list:
    """The stored classification status of the document's chunks (None when absent)."""
    chunks = client.collections.get(CHUNKS)
    return [(await chunks.query.fetch_object_by_id(cid(document, i))).properties.get(PROVENANCE) for i in orders]


async def test_inserted_chunks_await_classification_and_stored_ones_keep_their_status(ingest_store, tmp_path):
    s = ingest_store
    before = await snapshot(s.client)
    inputs = jsonl(tmp_path, "mixed.jsonl", [line(NEW, i) for i in range(3)] + [line(EXISTING, i) for i in range(2, 5)])
    _, code = await run(s, tmp_path, inputs)
    assert code == 0
    assert await provenance(s.client, NEW, range(3)) == [UNPROCESSED] * 3
    assert await provenance(s.client, EXISTING, range(5)) == [None] * STORED + [UNPROCESSED] * 2
    after = await snapshot(s.client)
    assert {k: after[k] for k in before} == before


async def test_bulk_inserted_chunks_await_classification(ingest_store, tmp_path):
    s = ingest_store
    await empty_chunks(s.client)
    _, code = await run(s, tmp_path, jsonl(tmp_path, "all.jsonl", [line(NEW, i) for i in range(3)]), bulk=True)
    assert code == 0 and await provenance(s.client, NEW, range(3)) == [UNPROCESSED] * 3


async def test_a_chunk_classified_since_its_import_still_replays(ingest_store, tmp_path):
    s = ingest_store
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(3)])
    _, code = await run(s, tmp_path, inputs, "first.json")
    assert code == 0
    await s.client.collections.get(CHUNKS).data.update(uuid=cid(NEW, 1), properties={PROVENANCE: "classifier-v1"})
    before = await snapshot(s.client)
    result, code = await run(s, tmp_path, inputs, "second.json")
    assert code == 0 and result["counts"]["replayed"] == 1 and result["counts"]["chunks_inserted"] == 0
    assert await snapshot(s.client) == before
    assert await provenance(s.client, NEW, range(3)) == [UNPROCESSED, "classifier-v1", UNPROCESSED]


@pytest.mark.parametrize("declared, state", [
    (None, "missing"),
    (Property(name=PROVENANCE, data_type=DataType.TEXT, tokenization=Tokenization.WORD), "different")])
@pytest.mark.parametrize("write", [False, True])
async def test_a_store_without_the_classification_status_is_refused_before_writing(
        ingest_store, tmp_path, declared, state, write):
    s = ingest_store
    await s.client.collections.create(BARE_CHUNKS, properties=[
        Property(name="text", data_type=DataType.TEXT), Property(name="order", data_type=DataType.INT),
        Property(name="startChar", data_type=DataType.INT), Property(name="startWord", data_type=DataType.INT),
        Property(name="wordOpenAtStart", data_type=DataType.BOOL), *([declared] if declared else [])],
        references=[ReferenceProperty(name="document", target_collection=DOCS)])
    names = s.names.model_copy(update={"chunks_collection_name": BARE_CHUNKS})
    with pytest.raises(LookupError, match=f"classification_provenance is {state}.*classification_provenance_schema"):
        await chunk_ingest.run(s.client, names, jsonl(tmp_path, "new.jsonl", [line(NEW, 0)]),
                               checkpoint=tmp_path / "run.json", endpoint="test", write_=write,
                               backup={"offline_backup": "test copy"} if write else None, progress=quiet)
    assert not await s.client.collections.get(DOCS).query.fetch_object_by_id(NEW)
    assert not (await s.client.collections.get(BARE_CHUNKS).aggregate.over_all(total_count=True)).total_count
    assert not (tmp_path / "run.json").exists()


async def test_the_backup_must_hold_the_chunks_and_documents(ingest_store):
    s = ingest_store
    target = await chunk_ingest.preflight(s.client, s.names)
    with pytest.raises(LookupError, match="No successful"):
        await chunk_ingest.check_backup(s.client, target, "missing-backup")
    await s.client.backup.create(backup_id="ingest-documents", backend=BackupStorage.FILESYSTEM,
                                 include_collections=[DOCS], wait_for_completion=True)
    with pytest.raises(LookupError, match="does not hold"):
        await chunk_ingest.check_backup(s.client, target, "ingest-documents")
    await s.client.backup.create(backup_id="ingest-both", backend=BackupStorage.FILESYSTEM,
                                 include_collections=[DOCS, CHUNKS], wait_for_completion=True)
    await chunk_ingest.check_backup(s.client, target, "ingest-both")


async def test_inserted_chunks_have_no_vector_until_the_embedder_runs(ingest_store, tmp_path):
    s = ingest_store
    _, code = await run(s, tmp_path, jsonl(tmp_path, "new.jsonl", [line(NEW, 0)]))
    assert code == 0
    chunk = await s.client.collections.get(CHUNKS).query.fetch_object_by_id(cid(NEW, 0), include_vector=True)
    assert chunk.vector == {}
    assert ChunkPosition(0, 0, False) == (await stored_chunk(s.client, NEW, 0)).position


async def empty_chunks(client) -> None:
    """Remove the stored chunks of the fixture, leaving the chunk collection empty."""
    await client.collections.get(CHUNKS).data.delete_many(
        where=Filter.by_ref("document").by_id().equal(EXISTING))
    assert not (await client.collections.get(CHUNKS).aggregate.over_all(total_count=True)).total_count


async def test_bulk_into_an_empty_chunk_collection_writes_what_the_single_inserts_write(ingest_store, tmp_path):
    s = ingest_store
    await empty_chunks(s.client)
    records = [line(d, i) for d in (NEW, OTHER, EXISTING) for i in range(len(TEXTS))]
    result, code = await run(s, tmp_path, jsonl(tmp_path, "all.jsonl", records), bulk=True)
    assert code == 0 and result["counts"]["chunks_inserted"] == 3 * len(TEXTS)
    assert result["counts"]["documents_created"] == 2  # EXISTING was there; NEW and OTHER created
    assert listed(tmp_path) == [str(EXISTING), str(NEW), str(OTHER)]
    assert [{k: v for k, v in r.items() if k in ("bulk", "page", "batch")} for r in result["runs"]] == [
        {"bulk": True, "page": 2000, "batch": 800}]
    expected = list(chunk_positions(TEXTS))
    for d in (NEW, OTHER, EXISTING):
        assert [(await stored_chunk(s.client, d, i)).position for i in range(len(TEXTS))] == expected
    checked = await backfill.run(s.client, s.names, checkpoint=tmp_path / "positions.json", endpoint="test",
                                 write=False, progress=quiet)
    assert checked["counts"]["consistent"] == 3 and checked["counts"]["conflict"] == checked["counts"]["missing"] == 0


async def test_bulk_is_refused_when_any_chunk_is_stored(ingest_store, tmp_path):
    s = ingest_store
    before = await snapshot(s.client)
    with pytest.raises(LookupError, match="--bulk needs an empty"):
        await run(s, tmp_path, jsonl(tmp_path, "new.jsonl", [line(NEW, 0)]), bulk=True)
    assert await snapshot(s.client) == before and not (tmp_path / "run.json").exists()


async def test_a_refused_bulk_chunk_blocks_only_its_document_and_a_run_without_bulk_finishes_it(
        ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    await empty_chunks(s.client)
    inputs = jsonl(tmp_path, "new.jsonl", [line(d, i) for d in (NEW, OTHER) for i in range(4)])
    real, rounds = store.insert_chunks, []

    async def refusing(client, collection, chunks):
        rounds.append([c[0] for c in chunks])
        assert len({c[1] for c in chunks}) == len(chunks)  # at most one chunk per document per batch
        kept = [c for c in chunks if c[0] != cid(NEW, 1)]
        errors = await real(client, collection, kept)
        return errors | ({cid(NEW, 1): "simulated"} if len(kept) < len(chunks) else {})
    monkeypatch.setattr(store, "insert_chunks", refusing)
    result, code = await run(s, tmp_path, inputs, bulk=True)
    assert code == 1 and result["blocked"] == 1 and len(rounds) == 4
    assert [await stored_chunk(s.client, NEW, i) is not None for i in range(4)] == [True, False, False, False]
    assert all([await stored_chunk(s.client, OTHER, i) is not None for i in range(4)])

    monkeypatch.setattr(store, "insert_chunks", real)
    with pytest.raises(LookupError, match="--bulk needs an empty"):
        await run(s, tmp_path, inputs, bulk=True)
    result, code = await run(s, tmp_path, inputs)  # resumes the checkpoint with single inserts
    assert code == 0 and [r["bulk"] for r in result["runs"]] == [True, False]
    assert [(await stored_chunk(s.client, NEW, i)).position for i in range(4)] == list(chunk_positions(TEXTS[:4]))


async def test_a_resumed_run_may_use_another_page(ingest_store, tmp_path):
    s = ingest_store
    inputs = jsonl(tmp_path, "all.jsonl", [line(EXISTING, i) for i in range(STORED, len(TEXTS))]
                   + [line(d, i) for d in (NEW, OTHER) for i in range(3)])

    class Stopped(Exception):
        pass

    def stop(_line: str) -> None:  # after the first page is checkpointed, like a killed run
        raise Stopped
    with pytest.raises(Stopped):
        await run(s, tmp_path, inputs, page=1, progress=stop)
    assert json.loads((tmp_path / "run.json").read_text())["after"] == str(EXISTING)
    result, code = await run(s, tmp_path, inputs, page=2)
    assert code == 0 and [r["page"] for r in result["runs"]] == [1, 2]
    assert result["counts"]["documents"] == 3 and result["counts"]["chunks_inserted"] == 3 + 3 + 3
    assert [(await stored_chunk(s.client, EXISTING, i)).position for i in range(len(TEXTS))] == list(
        chunk_positions(TEXTS))


async def test_a_bulk_batch_refills_from_the_next_documents_of_the_page(ingest_store, tmp_path, monkeypatch):
    s = ingest_store
    await empty_chunks(s.client)
    lengths = {EXISTING: 1, NEW: 4, OTHER: 3}
    inputs = jsonl(tmp_path, "all.jsonl", [line(d, i) for d, n in lengths.items() for i in range(n)])
    real, rounds = store.insert_chunks, []

    async def recording(client, collection, chunks):
        rounds.append([c[0] for c in chunks])
        return await real(client, collection, chunks)
    monkeypatch.setattr(store, "insert_chunks", recording)
    result, code = await run(s, tmp_path, inputs, bulk=True, batch=2)
    assert code == 0 and result["counts"]["chunks_inserted"] == 8
    assert rounds == [[cid(EXISTING, 0), cid(NEW, 0)], [cid(NEW, 1), cid(OTHER, 0)],
                      [cid(NEW, 2), cid(OTHER, 1)], [cid(NEW, 3), cid(OTHER, 2)]]


async def test_the_input_listing_is_kept_beside_the_checkpoint(ingest_store, tmp_path):
    inputs = (jsonl(tmp_path, "a.jsonl", [line(NEW, i) for i in range(2)])
              + jsonl(tmp_path, "b.jsonl", [line(OTHER, i) for i in range(2)]))
    await run(ingest_store, tmp_path, inputs, "check.json", write=False)
    listing = (tmp_path / "check.json.inputs.jsonl").read_bytes()
    assert [json.loads(raw) for raw in listing.splitlines()] == chunk_ingest.index_input(inputs).fingerprints
    assert json.loads((tmp_path / "check.json").read_text())["inputs"] == {
        "files": 2, "sha256": hashlib.sha256(listing).hexdigest()}


async def test_an_input_file_changed_during_the_run_stops_it_before_its_documents(ingest_store, tmp_path):
    s = ingest_store
    first = jsonl(tmp_path, "a.jsonl", [line(NEW, i) for i in range(2)])
    second = jsonl(tmp_path, "b.jsonl", [line(OTHER, i) for i in range(2)])

    def change(_line: str) -> None:  # after the first page (NEW) is written and checkpointed
        second[0].write_text(second[0].read_text().replace(f'"{TEXTS[0]}"', '"HEL"'), encoding="utf-8")
    with pytest.raises(chunk_ingest.InputChanged, match="b.jsonl changed"):
        await run(s, tmp_path, first + second, page=1, progress=change)
    assert [await stored_chunk(s.client, NEW, i) is not None for i in range(2)] == [True, True]
    assert await stored_chunk(s.client, OTHER, 0) is None
    assert json.loads((tmp_path / "run.json").read_text())["after"] == str(NEW)
    with pytest.raises(LookupError, match=r"different inputs \(1 files added, removed or changed: \S*b\.jsonl\)"):
        await run(s, tmp_path, first + second)


async def test_new_chunks_are_not_public_where_the_collection_declares_the_flag(ingest_store, tmp_path):
    """#793: a new chunk is never public before its document's rights are copied to it."""
    s = ingest_store
    await visibility.add_property(s.client, CHUNKS)
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(2)] + [line(EXISTING, i) for i in range(4)])

    result, code = await run(s, tmp_path, inputs)

    assert code == 0 and result["counts"]["chunks_inserted"] == 3
    stored = await visibility.read_chunks(s.client, CHUNKS, [cid(NEW, 0), cid(NEW, 1), cid(EXISTING, 3),
                                                             cid(EXISTING, 0)])
    assert {i: c.public for i, c in stored.items()} == {cid(NEW, 0): False, cid(NEW, 1): False,
                                                        cid(EXISTING, 3): False, cid(EXISTING, 0): None}


async def test_new_chunks_store_their_word_count_where_the_collection_declares_it(ingest_store, tmp_path):
    """#756: the import computes ``wordCount`` with the position, from the stored tail on an append."""
    s = ingest_store
    await position_store.add_position_properties(s.client, CHUNKS, ["wordCount"])
    inputs = jsonl(tmp_path, "new.jsonl", [line(NEW, i) for i in range(len(TEXTS))]
                   + [line(EXISTING, i) for i in range(len(TEXTS))])

    result, code = await run(s, tmp_path, inputs)

    assert code == 0 and result["counts"]["chunks_inserted"] == 2 * len(TEXTS) - STORED
    expected = [word_count(p, t) for p, t in zip(chunk_positions(TEXTS), TEXTS)]
    assert expected == [1, 1, 0, 2, 0, 0]  # "hel"+"lo", "18"+"48­"+"konec" (a soft hyphen joins): one word each
    new = await position_store.read_values(s.client, CHUNKS, [cid(NEW, i) for i in range(len(TEXTS))], ["wordCount"])
    appended = await position_store.read_values(s.client, CHUNKS, [cid(EXISTING, i) for i in range(len(TEXTS))],
                                                ["wordCount"])
    assert [new[cid(NEW, i)].get("wordCount") for i in range(len(TEXTS))] == expected
    assert [appended[cid(EXISTING, i)].get("wordCount") for i in range(len(TEXTS))] == [None] * STORED + expected[STORED:]
    checked = await backfill.run(s.client, s.names, checkpoint=tmp_path / "words.json", endpoint="test",
                                 write=False, word_counts=True, progress=quiet)
    assert (checked["counts"]["conflict"], checked["counts"]["word_counts_missing"]) == (0, STORED)


async def test_a_word_count_of_another_type_is_refused_before_writing(ingest_store, tmp_path):
    s = ingest_store
    await s.client.collections.get(CHUNKS).config.add_property(Property(name="wordCount", data_type=DataType.TEXT))
    before = await snapshot(s.client)

    with pytest.raises(LookupError, match="wordCount is text, expected int"):
        await chunk_ingest.preflight(s.client, s.names)
    assert await snapshot(s.client) == before
