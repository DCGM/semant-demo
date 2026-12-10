"""A PR preview's copy of a template collection, against real Weaviate (#901).

``maintenance/preview_seed.py`` clones the template into a new collection owned by the preview
user: the same tags, exactly the template's chunks and documents, its attributes, and its
annotations with their vectors, pointing to the copies. The template stays unchanged, and
``remove`` deletes only the collections of the preview's users.
"""
from argparse import Namespace
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.adapters.sql.tables import create_tables
from semant_demo.adapters.weaviate.spans import DEFAULT_VECTOR_NAME
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.maintenance import preview_seed
from semant_demo.users.models import User
from tests.app_support import make_test_config

pytestmark = pytest.mark.integration

VECTOR = [0.25, 0.5, 0.75, 1.0]


async def _stored(spans, collection_id) -> dict[UUID, tuple[dict, dict]]:
    return {span_id: (properties, vectors) async for span_id, properties, vectors in spans.iterate_copies(collection_id)}


@pytest.fixture
async def preview_db(tmp_path):
    """The preview's database: tables and a session maker."""
    path = tmp_path / "tasks.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    await create_tables(engine)
    try:
        yield path, async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


async def test_the_clone_copies_tags_chunks_attributes_and_annotations(
        preview_db, seeded_store, collection_names, collections, tags, spans, corpus, ids):
    path, session_maker = preview_db
    template = UUID(ids.col["chronicles"])
    person = ids.tag["person"]
    attribute, sure = uuid4(), uuid4()
    [annotated, *_] = [UUID(s["id"]) for s in corpus.spans.values() if s["tag"] == "person"]
    # One annotation as test-main would hold it: a vector, an author, an AI run and an attribute value.
    await spans._tenant(template).data.update(uuid=annotated, vector={DEFAULT_VECTOR_NAME: VECTOR}, properties={
        "createdBy": uuid4(), "aiRunId": uuid4(), "attributeValues": [codec.encode(attribute, sure)]})
    template_spans = await _stored(spans, template)
    attributes = [{"id": str(attribute), "name": "Certainty", "description": "", "cardinality": "single",
                   "all_tags": False, "tag_ids": [person], "retired": False,
                   "values": [{"id": str(sure), "label": "sure", "description": "", "examples": ["clearly"],
                               "kind": "value", "retired": False}]}]
    owner = uuid4()
    repos = SimpleNamespace(user_collections=collections, tags=tags, spans=spans)
    summary = preview_seed._summary("preview")

    clone = await preview_seed.clone_collection(repos, session_maker, template, attributes, owner, "Preview", summary)

    assert not summary["failures"]
    assert (await collections.read_access_record(clone)) == (owner, set())
    # Tags: the same fields, new ids.
    template_tags, clone_tags = await tags.read_by_collection(template), await tags.read_by_collection(clone)
    assert [t.model_dump(exclude={"id"}) for t in clone_tags] == [t.model_dump(exclude={"id"}) for t in template_tags]
    tag_copy = {str(t.id): c.id for t, c in zip(template_tags, clone_tags)}
    assert not set(tag_copy) & {str(c) for c in tag_copy.values()}
    # Exactly the template's chunks (chronicle_3 of the same document is not in it) and documents.
    every_chunk = [UUID(c) for c in ids.chunk.values()]
    template_chunks = await collections.chunk_ids_in_collection(every_chunk, template)
    assert UUID(ids.chunk["chronicle_3"]) not in template_chunks
    assert await collections.chunk_ids_in_collection(every_chunk, clone) == template_chunks
    assert ({d.id for d in await collections.read_all_documents(clone)}
            == {d.id for d in await collections.read_all_documents(template)})
    assert (summary["chunks"], summary["tags"], summary["attributes"]) == (len(template_chunks), len(template_tags), 1)
    # Attributes in the preview's SQL, scoped to the copied tag.
    [copied_attribute] = await AttributeRepository(session_maker).read_all(clone)
    assert copied_attribute.tag_ids == [tag_copy[person]]
    assert [(v.label, v.examples) for v in copied_attribute.values] == [("sure", ["clearly"])]
    # Annotations: the same ones, pointing to the copies, by the preview user, with their vectors.
    clone_spans = await _stored(spans, clone)
    assert summary["annotations"] == len(clone_spans) == len(template_spans)
    assert not set(clone_spans) & set(template_spans)
    assert (Counter((p["type"], p["start"], p["end"], str(p["chunkId"])) for p, _ in clone_spans.values())
            == Counter((p["type"], p["start"], p["end"], str(p["chunkId"])) for p, _ in template_spans.values()))
    assert {str(p["tagId"]) for p, _ in clone_spans.values()} <= {str(c) for c in tag_copy.values()}
    [(properties, vectors)] = [s for s in clone_spans.values() if s[0].get("attributeValues")]
    assert properties["attributeValues"] == [codec.encode(copied_attribute.id, copied_attribute.values[0].id)]
    assert properties["createdBy"] == owner and properties.get("aiRunId") is None
    assert vectors[DEFAULT_VECTOR_NAME] == pytest.approx(VECTOR)
    # The template is unchanged.
    assert await _stored(spans, template) == template_spans
    assert [t.id for t in await tags.read_by_collection(template)] == [t.id for t in template_tags]

    # Remove: the collections of the preview's users go, the template stays.
    async with session_maker() as session:
        session.add(User(id=owner, email="preview@example.org", username="preview", hashed_password="x",
                         is_active=True, is_superuser=False, is_verified=True))
        await session.commit()
    removed = await preview_seed.remove(path, seeded_store, collection_names, collections)
    assert removed == {"users": 1, "collections_removed": 1, "failures": []}
    assert await collections.read(clone) is None
    assert await collections.read(template) is not None
    assert not await spans.tenant_exists(clone)


async def test_only_owned_collections_are_copied_not_shared_ones(seeded_store, collection_names, ids):
    owned = await preview_seed.owned_collection_ids(seeded_store, collection_names, [UUID(ids.user["owner"])])
    shared = await preview_seed.owned_collection_ids(seeded_store, collection_names, [UUID(ids.user["annotator"])])

    assert set(owned) == {UUID(ids.col["chronicles"]), UUID(ids.col["newspapers"])}
    assert shared == []  # chronicles is only shared with the annotator


async def test_the_commands_seed_a_new_preview_once_and_remove_its_collections(
        seeded_store, store_endpoint, collection_names, collections, ids, tmp_path):
    """As the workflow runs them: export with test-main's settings, import and remove with the preview's."""
    (tmp_path / "main").mkdir()
    (tmp_path / "preview").mkdir()
    main = make_test_config(tmp_path / "main", **store_endpoint.app_environ())
    preview = make_test_config(tmp_path / "preview", **store_endpoint.app_environ())
    engine = create_async_engine(main.SQL_DB_URL)
    try:
        await create_tables(engine)
        async with async_sessionmaker(engine)() as session:
            session.add(User(id=UUID(ids.user["owner"]), email="preview@example.org", username="preview",
                             hashed_password="$argon2id$template", is_active=True, is_superuser=False, is_verified=True))
            await session.commit()
    finally:
        await engine.dispose()
    seed = tmp_path / "preview" / "preview_seed.json"

    exported = await preview_seed.run(Namespace(command="export", out=seed, username="preview"), main)
    imported = await preview_seed.run(Namespace(command="import", file=seed), preview)

    assert exported == {"username": "preview", "collections": 2, "attributes": 0}
    assert (imported["collections"], imported["failures"]) == (2, []), imported["failures"]
    assert not seed.exists()  # it held the hash
    [user_id] = preview_seed.read_user_ids(Path(make_url(preview.SQL_DB_URL).database))
    assert user_id != UUID(ids.user["owner"])
    assert len(await preview_seed.owned_collection_ids(seeded_store, collection_names, [user_id])) == 2

    # A later deploy finds the user and copies nothing more.
    await preview_seed.run(Namespace(command="export", out=seed, username="preview"), main)
    assert "exists already" in (await preview_seed.run(Namespace(command="import", file=seed), preview))["skipped"]

    removed = await preview_seed.run(Namespace(command="remove"), preview)
    assert removed == {"users": 1, "collections_removed": 2, "failures": []}
    assert await preview_seed.owned_collection_ids(seeded_store, collection_names, [user_id]) == []
    assert await collections.read(UUID(ids.col["chronicles"])) is not None
