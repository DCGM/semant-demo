"""PR previews start with a copy of test-main's template account (#901).

``maintenance/preview_seed.py`` reads the template from a SQLite database, creates the preview
user with a new id and the same password hash, and remaps copied annotations. The cloning in
Weaviate is covered by ``tests/integration/test_preview_seed.py``.
"""
import json
from argparse import Namespace
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.adapters.sql.tables import create_tables
from semant_demo.config import Config
from semant_demo.features.annotations import attribute_codec as codec
from semant_demo.features.annotations.schemas import Tag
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


async def test_a_failed_user_insert_reports_no_password_hash(tmp_path):
    """The database error quotes the inserted values; the summary goes into the public job log."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'preview.db'}")  # parameters not hidden
    await create_tables(engine)
    seed = {"format": 1, "collections": [], "user": {
        "id": str(TEMPLATE_ID), "email": None, "username": "preview", "name": None, "institution": None,
        "hashed_password": "$argon2id$secret-template-hash"}}  # no email: NOT NULL fails
    try:
        summary = await preview_seed.import_seed(seed, async_sessionmaker(engine), repos=None)
    finally:
        await engine.dispose()

    assert summary == {"failures": ["creating the user failed: IntegrityError"]}
    assert "secret-template-hash" not in json.dumps(summary)


class _Tags:
    def __init__(self, template_tags):
        self.template_tags, self.deleted, self.linked = template_tags, [], []

    async def read_by_collection(self, collection_id):
        return self.template_tags

    async def insert(self, tag):
        return uuid4()

    async def link_to_collection(self, tag_id, collection_id):
        if not self.linked:
            self.linked.append(tag_id)
            raise TimeoutError("link timed out")
        self.linked.append(tag_id)

    async def delete_unlinked(self, tag_id):
        self.deleted.append(tag_id)


class _Collections:
    async def read(self, collection_id):
        return SimpleNamespace(name="Kroniky", description=None, color="blue", owner="Preview")

    async def create(self, collection, owner_id, owner_name):
        return SimpleNamespace(id=uuid4())

    async def copy_membership(self, source_id, target_id):
        raise TimeoutError("membership timed out")


class _Spans:
    def __init__(self, stored):
        self.stored, self.inserted = stored, []

    async def iterate_copies(self, collection_id):
        for item in self.stored:
            yield item

    async def insert_copies(self, collection_id, objects):
        self.inserted.extend(objects)
        return 0


async def test_a_failing_step_leaves_the_others_and_no_unlinked_tag(tmp_path):
    first, second = (Tag(id=uuid4(), name=n, shorthand=n[0], color="red", pictogram="", definition="", examples=[])
                     for n in ("person", "place"))
    tags = _Tags([first, second])
    spans = _Spans([(uuid4(), {"tagId": second.id, "chunkId": uuid4(), "type": "pos"}, {}),
                    (uuid4(), {"tagId": first.id, "chunkId": uuid4(), "type": "pos"}, {})])
    repos = SimpleNamespace(user_collections=_Collections(), tags=tags, spans=spans)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'preview.db'}")
    await create_tables(engine)
    summary = preview_seed._summary("preview")
    try:
        await preview_seed.clone_collection(repos, async_sessionmaker(engine), COLLECTION, [], uuid4(), "Preview",
                                            summary)
    finally:
        await engine.dispose()

    # The first tag's link failed: the tag is deleted again, and its annotation is not copied.
    assert tags.deleted == [tags.linked[0]]
    assert summary["tags"] == 1
    # The membership failed, but the annotations of the copied tag still were.
    assert [p["tagId"] for p, _ in spans.inserted] == [UUID(str(tags.linked[1]))]
    assert (summary["annotations"], summary["skipped_annotations"]) == (1, 1)
    assert [f.split(": ")[1] for f in summary["failures"]] == [f"tag {first.id}", "documents"]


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
    schema, pending, image, export, import_, done, up = (script.index(part) for part in (
        "semant_demo.maintenance.attribute_scope_schema", 'if [ -f "$SQL_DB_PATH/seed_pending" ]',
        "images -q app", "preview_seed export", "preview_seed import", '"$SQL_DB_PATH/seed_pending" fi', " up -d"))
    assert schema < pending < image < export < import_ < done < up
    # The export runs in test-main's project (its running image and database), the import in the preview's.
    assert 'MAIN_PROJECT="${{ vars.DEPLOY_SUBDIR }}-test-main"' in script[:export]
    assert '-p "$MAIN_PROJECT"' in script[image:export]
    assert '-p "${{ vars.DEPLOY_SUBDIR }}-test-pr-${PR_NUMBER}"' in script[export:import_]
    # A skipped seed is a warning too, not only a failed one.
    assert "\"skipped\"" in script[import_:done] and script[import_:done].count("::warning") == 2


def test_the_seed_marker_is_set_with_a_new_database_and_kept_until_a_seed_was_attempted():
    """A first run cancelled or failed before "Build and start" seeds on the next run (the marker
    is removed only after the seed block, never when the database is created)."""
    init = _step(_job("deploy-test-pr"), "Initialize SQLite database (first run only)")["run"]
    start = init.index('if [ ! -f "$SQL_DB_PATH/tasks.db" ]')
    new_database = init[start:init.index("else", start)]
    assert 'touch "$SQL_DB_PATH/seed_pending"' in new_database
    assert "seed_pending" not in init.replace('touch "$SQL_DB_PATH/seed_pending"', "")


def test_teardown_removes_the_preview_collections_before_removing_its_image():
    script = _script("teardown-test-pr", "Stop and remove test instance")
    assert script.index("preview_seed remove") < script.index("down --rmi local") < script.index('rm -rf "$SQL_DB_PATH"')
