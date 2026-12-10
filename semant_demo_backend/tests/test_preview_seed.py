"""PR previews start with a copy of test-main's template account (#901).

``maintenance/preview_seed.py`` reads the template from a SQLite database, creates the preview
user with a new id and the same password hash, and remaps copied annotations. The cloning in
Weaviate is covered by ``tests/integration/test_preview_seed.py``.
"""
import json
from argparse import Namespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.adapters.sql.tables import create_tables
from semant_demo.config import Config
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.attributes.schemas import Cardinality, PostAttribute, PostAttributeValue
from semant_demo.maintenance import preview_seed
from semant_demo.users.models import User
from tests.test_deploy_commit import _job, _step

TEMPLATE_ID = UUID("11111111-1111-4111-8111-111111111111")
OTHER_ID = UUID("22222222-2222-4222-8222-222222222222")
COLLECTION = UUID("33333333-3333-4333-8333-333333333333")
TAG = UUID("44444444-4444-4444-8444-444444444444")


@pytest.fixture
async def database(tmp_path):
    """A SQLite database with the application's tables, two users and one attribute."""
    path = tmp_path / "tasks.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    await create_tables(engine)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        session.add_all([
            User(id=TEMPLATE_ID, email="preview@example.org", username="preview", name="Preview", institution="FIT",
                 hashed_password="$argon2id$template-hash", is_active=True, is_superuser=True, is_verified=True),
            User(id=OTHER_ID, email="other@example.org", username="other", hashed_password="$argon2id$other",
                 is_active=True, is_superuser=False, is_verified=True),
        ])
        await session.commit()
    await AttributeRepository(session_maker).create(COLLECTION, PostAttribute(
        name="Certainty", cardinality=Cardinality.single, tag_ids=[TAG],
        values=[PostAttributeValue(label="sure", examples=["clearly"]), PostAttributeValue(label="doubtful")]),
        actor_id=TEMPLATE_ID)
    await engine.dispose()
    return path


def test_the_template_user_is_read_with_its_hash_and_nothing_else(database):
    assert preview_seed.read_template_user(database, "preview") == {
        "id": str(TEMPLATE_ID), "email": "preview@example.org", "username": "preview", "name": "Preview",
        "institution": "FIT", "hashed_password": "$argon2id$template-hash"}
    assert preview_seed.read_template_user(database, "nobody") is None
    assert set(preview_seed.read_user_ids(database)) == {TEMPLATE_ID, OTHER_ID}


def test_attributes_are_read_with_their_values_in_order(database):
    other = str(uuid4())
    [attribute] = preview_seed.read_attributes(database, [str(COLLECTION), other])[str(COLLECTION)]

    assert preview_seed.read_attributes(database, [other]) == {other: []}
    assert (attribute["name"], attribute["cardinality"], attribute["tag_ids"]) == ("Certainty", "single", [str(TAG)])
    assert [(v["label"], v["examples"], v["kind"]) for v in attribute["values"]] == [
        ("sure", ["clearly"], "value"), ("doubtful", [], "value")]


def test_the_database_is_only_read(database):
    before = database.read_bytes()
    preview_seed.read_template_user(database, "preview")
    preview_seed.read_attributes(database, [str(COLLECTION)])
    assert database.read_bytes() == before


async def test_export_without_the_template_user_writes_no_seed(database):
    summary, seed = await preview_seed.export(database, client=None, names=None, username="nobody")
    assert seed is None and "nobody" in summary["skipped"]


def test_the_seed_file_is_readable_by_its_owner_only(tmp_path):
    path = tmp_path / "seed.json"
    preview_seed.write_seed(path, {"format": 1})
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text()) == {"format": 1}


async def test_import_creates_the_user_once_with_a_new_id_and_the_same_hash(database, tmp_path):
    seed = {"format": 1, "user": preview_seed.read_template_user(database, "preview"), "collections": []}
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'preview.db'}")
    await create_tables(engine)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        first = await preview_seed.import_seed(seed, session_maker, repos=None)
        again = await preview_seed.import_seed(seed, session_maker, repos=None)
        async with session_maker() as session:
            [user] = (await session.execute(select(User))).scalars().all()
    finally:
        await engine.dispose()

    assert first["username"] == "preview" and not first["failures"]
    assert "exists already" in again["skipped"]
    assert user.id != TEMPLATE_ID
    assert (user.email, user.hashed_password, user.institution) == (
        "preview@example.org", "$argon2id$template-hash", "FIT")
    assert (user.is_active, user.is_verified, user.is_superuser) == (True, True, False)
    assert "template-hash" not in json.dumps(first)


async def test_an_unknown_seed_format_is_a_failure():
    assert (await preview_seed.import_seed({"format": 99}, session_maker=None, repos=None))["failures"]


async def test_import_without_a_seed_file_is_skipped_before_connecting(tmp_path):
    config = Config(environ={"SQL_DB_URL": f"sqlite+aiosqlite:///{tmp_path / 'tasks.db'}",
                             "WEAVIATE_HOST": "unreachable.invalid"})
    summary = await preview_seed.run(Namespace(command="import", file=tmp_path / "missing.json"), config)
    assert "no seed file" in summary["skipped"]


def test_a_copied_annotation_points_to_the_copies_and_the_preview_user():
    old_tag, new_tag, actor, run = uuid4(), uuid4(), uuid4(), uuid4()
    attribute, value, other_value = uuid4(), uuid4(), uuid4()
    kept = codec.encode(attribute, value)
    assignments = {kept: codec.encode(uuid4(), uuid4())}
    stored = {"tagId": old_tag, "chunkId": uuid4(), "type": "auto", "start": 1, "end": 5, "reason": None,
              "createdBy": uuid4(), "reviewedBy": uuid4(), "aiRunId": run, "text": "Praha",
              "attributeValues": [kept, codec.encode(attribute, other_value)], "attributeVersion": 2}

    copy = preview_seed.copied_annotation(stored, {str(old_tag): str(new_tag)}, assignments, actor)

    assert copy["tagId"] == new_tag
    assert copy["createdBy"] == copy["reviewedBy"] == actor and "lastEditedBy" not in copy
    assert "aiRunId" not in copy and "reason" not in copy
    assert copy["attributeValues"] == [assignments[kept]]
    assert (copy["type"], copy["text"], copy["attributeVersion"], copy["chunkId"]) == (
        "auto", "Praha", 2, stored["chunkId"])
    assert preview_seed.copied_annotation(stored, {}, assignments, actor) is None


def _script(job: str, step: str) -> str:
    return " ".join(_step(_job(job), step)["run"].replace("\\\n", " ").split())


def test_a_new_preview_is_seeded_after_the_schema_step_and_before_it_starts():
    script = _script("deploy-test-pr", "Build and start")
    schema, export, import_, up = (script.index(part) for part in (
        "semant_demo.maintenance.attribute_scope_schema", "preview_seed export", "preview_seed import", " up -d"))
    assert schema < export < import_ < up
    assert "steps.sqlite.outputs.new_db" in script
    # The export runs in test-main's project (its image and database), the import in the preview's.
    assert '-p "${{ vars.DEPLOY_SUBDIR }}-test-main"' in script[:export]
    assert '-p "${{ vars.DEPLOY_SUBDIR }}-test-pr-${PR_NUMBER}"' in script[export:import_]
    assert 'new_db=true' in _step(_job("deploy-test-pr"), "Initialize SQLite database (first run only)")["run"]


def test_teardown_removes_the_preview_collections_before_removing_its_image():
    script = _script("teardown-test-pr", "Stop and remove test instance")
    assert script.index("preview_seed remove") < script.index("down --rmi local") < script.index('rm -rf "$SQL_DB_PATH"')
