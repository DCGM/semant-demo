"""Start a PR preview with a copy of a template account and its collections (#901).

A PR preview (``test-pr-<N>``) keeps its users in its own SQLite database. It shares the
test Weaviate with test-main (deploy/README.md, PR previews), so collections, tags and
annotations are linked to their owner only by ``user_id``.

The maintainers set up a template account on test-main (username ``preview`` by default)
with the collections testers need. A preview cannot simply use a copy of test-main's
database: its account would keep the template's id and open the template's own
collections. So on a preview's first deploy the account is copied with a new id, and its
collections are cloned.

Export runs in **test-main's** image against test-main's database, opened read-only, so the
preview's unreviewed code never reads test-main's user table::

    python -m semant_demo.maintenance.preview_seed export --out /seed/preview_seed.json [--username preview]

It writes:
- the template user: username, email, name, institution and password hash;
- the ids of the collections the template owns (not those shared with it);
- their attributes: definitions and values, without the change history.

Import runs in the preview's image against the preview's new database::

    python -m semant_demo.maintenance.preview_seed import --file /app/sql_data/preview_seed.json

It creates the user with a new id and the same password hash, so a tester signs in with the
template's test-main password. Then it clones every collection into a new one owned by that
user:
- name, description and colour;
- tags;
- exactly the template's chunks and their documents (linked, not copied);
- attributes;
- annotations and AI suggestions as stored, with their vectors and derived fields; nothing
  is recomputed. The copies point to the cloned tags and attribute values, their author is
  the preview user, and the AI run link is cleared.

Nothing is done when the username exists already. The seed file is deleted afterwards,
because it holds the hash.

Remove runs in the preview's image before teardown::

    python -m semant_demo.maintenance.preview_seed remove

It deletes, from the shared Weaviate, every collection owned by a user of the preview's
database (seeded or registered there), with its tags and annotations. Preview user ids are
new UUIDs, never a test-main owner.

Each command prints a JSON summary with counts only, never a hash. The exit code is 0 when
the command is done or has nothing to do (``"skipped"`` says why), and 1 when something
failed. The workflow reports either as a warning and goes on.
"""
import argparse
import asyncio
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from semant_demo.features.annotations import attribute_codec as codec

DEFAULT_USERNAME = "preview"
FORMAT = 1
SPAN_BATCH = 200
"""Annotations per insert request."""
ACTORS = ("createdBy", "reviewedBy", "lastEditedBy")
"""Provenance properties naming a user: test-main's users do not exist in the preview."""
DEFAULT_COLOR = "#1976d2"
"""For a template collection stored without a colour (the API requires one)."""


# ── SQLite (read-only) ──────────────────────────────────────────────────────────

def _read_only(db: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def read_template_user(db: Path, username: str) -> dict | None:
    """The user's account fields, password hash included; None if there is no such user."""
    with closing(_read_only(db)) as connection:
        if "user" not in _tables(connection):
            return None
        row = connection.execute(
            'SELECT id, email, username, name, institution, hashed_password FROM "user" WHERE username = ?',
            (username,)).fetchone()
    return dict(row) if row is not None else None


def read_user_ids(db: Path) -> list[UUID]:
    """Every user id of the database (none without a user table)."""
    with closing(_read_only(db)) as connection:
        if "user" not in _tables(connection):
            return []
        return [UUID(row[0]) for row in connection.execute('SELECT id FROM "user"')]


def read_attributes(db: Path, collection_ids: list[str]) -> dict[str, list[dict]]:
    """The attributes of these collections with their values, as stored (no change history)."""
    attributes: dict[str, list[dict]] = {cid: [] for cid in collection_ids}
    if not collection_ids:
        return attributes
    marks = ",".join("?" * len(collection_ids))
    with closing(_read_only(db)) as connection:
        if "annotation_attribute" not in _tables(connection):
            return attributes
        rows = connection.execute(
            "SELECT id, collection_id, name, description, cardinality, all_tags, tag_ids, retired "
            f"FROM annotation_attribute WHERE collection_id IN ({marks}) ORDER BY name_key", collection_ids).fetchall()
        values = connection.execute(
            "SELECT v.id, v.attribute_id, v.label, v.description, v.examples, v.kind, v.retired "
            "FROM annotation_attribute_value v JOIN annotation_attribute a ON a.id = v.attribute_id "
            f"WHERE a.collection_id IN ({marks}) ORDER BY v.position", collection_ids).fetchall()
    by_attribute: dict[str, list[dict]] = {}
    for value in values:
        by_attribute.setdefault(value["attribute_id"], []).append({
            "id": value["id"], "label": value["label"], "description": value["description"] or "",
            "examples": json.loads(value["examples"] or "[]"), "kind": value["kind"],
            "retired": bool(value["retired"])})
    for row in rows:
        attributes[row["collection_id"]].append({
            "id": row["id"], "name": row["name"], "description": row["description"] or "",
            "cardinality": row["cardinality"], "all_tags": bool(row["all_tags"]),
            "tag_ids": json.loads(row["tag_ids"] or "[]"), "retired": bool(row["retired"]),
            "values": by_attribute.get(row["id"], [])})
    return attributes


# ── Weaviate ─────────────────────────────────────────────────────────────────────

async def owned_collection_ids(client, names, user_ids: list[UUID]) -> list[UUID]:
    """The collections these users own (not those shared with them)."""
    from weaviate.classes.query import Filter

    from semant_demo.adapters.weaviate.paging import fetch_all

    collections = client.collections.get(names.user_collection_name)
    owned: list[UUID] = []
    for user_id in user_ids:
        objects = await fetch_all(collections, filters=Filter.by_property("user_id").equal(user_id),
                                  return_properties=[])
        owned.extend(UUID(str(obj.uuid)) for obj in objects)
    return owned


# ── Export ───────────────────────────────────────────────────────────────────────

async def export(db: Path, client, names, username: str) -> tuple[dict, dict | None]:
    """The summary and the seed (None when there is nothing to seed)."""
    if not db.exists():
        return {"skipped": f"no database at {db}"}, None
    user = read_template_user(db, username)
    if user is None:
        return {"skipped": f"no user {username!r} on this instance"}, None
    collection_ids = [str(cid) for cid in await owned_collection_ids(client, names, [UUID(user["id"])])]
    attributes = read_attributes(db, collection_ids)
    seed = {"format": FORMAT, "user": user,
            "collections": [{"id": cid, "attributes": attributes[cid]} for cid in collection_ids]}
    return {"username": username, "collections": len(collection_ids),
            "attributes": sum(len(a) for a in attributes.values())}, seed


def write_seed(path: Path, seed: dict) -> None:
    """Written readable by its owner only: it holds a password hash."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(seed, file)


# ── Import ───────────────────────────────────────────────────────────────────────

def _summary(username: str) -> dict:
    return {"username": username, "collections": 0, "tags": 0, "documents": 0, "chunks": 0, "attributes": 0,
            "annotations": 0, "skipped_annotations": 0, "failures": []}


async def import_seed(seed: dict, session_maker, repos) -> dict:
    """Creates the user and clones the collections (see the module docstring)."""
    from sqlalchemy import select

    from semant_demo.users.models import User

    if seed.get("format") != FORMAT:
        return {"failures": [f"unknown seed format {seed.get('format')!r}"]}
    template = seed["user"]
    async with session_maker() as session:
        if (await session.execute(select(User.id).where(User.username == template["username"]))).first():
            return {"skipped": f"user {template['username']!r} exists already"}
        user_id = uuid4()
        session.add(User(id=user_id, email=template["email"], username=template["username"], name=template["name"],
                         institution=template["institution"], hashed_password=template["hashed_password"],
                         is_active=True, is_superuser=False, is_verified=True))
        try:
            await session.commit()
        except Exception as e:
            # Only the type: a database error quotes the inserted values, the password hash among
            # them, and the summary goes into the public job log.
            return {"failures": [f"creating the user failed: {type(e).__name__}"]}
    summary = _summary(template["username"])
    for collection in seed["collections"]:
        try:
            await clone_collection(repos, session_maker, UUID(collection["id"]), collection["attributes"],
                                   user_id, template["name"] or template["username"], summary)
        except Exception as e:  # one collection failing leaves the others
            summary["failures"].append(f"collection {collection['id']}: {type(e).__name__}: {e}")
    return summary


async def clone_collection(repos, session_maker, template_id: UUID, attributes: list[dict], owner_id: UUID,
                           owner_name: str | None, summary: dict) -> UUID | None:
    """A new collection owned by ``owner_id`` holding a copy of the template's tags, chunks,
    attributes and annotations; its id, or None when the template no longer exists. The owner's
    display name stays the template's (``owner_name`` when it has none)."""
    from semant_demo.features.annotations.schemas import PostTag
    from semant_demo.features.user_collections.schemas import PostCollection

    template = await repos.user_collections.read(template_id)
    if template is None:
        summary["failures"].append(f"collection {template_id}: not found")
        return None
    clone = await repos.user_collections.create(
        PostCollection(name=template.name, description=template.description, color=template.color or DEFAULT_COLOR),
        owner_id=owner_id, owner_name=template.owner or owner_name)
    summary["collections"] += 1

    def failed(step: str, e: Exception) -> None:
        # Each step is recorded on its own, so the steps after it still run.
        summary["failures"].append(f"collection {template_id}: {step}: {type(e).__name__}: {e}")

    tags: dict[str, str] = {}
    try:
        template_tags = await repos.tags.read_by_collection(template_id)
    except Exception as e:
        failed("reading the tags", e)
        template_tags = []
    for tag in template_tags:
        try:
            new_id = await repos.tags.insert(PostTag(**tag.model_dump(exclude={"id"})))
        except Exception as e:
            failed(f"tag {tag.id}", e)
            continue
        try:
            await repos.tags.link_to_collection(new_id, clone.id)
        except Exception as e:
            # An unlinked tag would stay in the shared store, out of reach of the teardown.
            await repos.tags.delete_unlinked(new_id)
            failed(f"tag {tag.id}", e)
            continue
        tags[str(tag.id)] = str(new_id)
    summary["tags"] += len(tags)

    try:
        documents, chunks, refused = await repos.user_collections.copy_membership(template_id, clone.id)
        summary["documents"] += documents
        summary["chunks"] += chunks
        if refused:
            summary["failures"].append(f"collection {template_id}: {refused} chunk links refused")
    except Exception as e:
        failed("documents", e)

    values: dict[str, str] = {}
    try:
        values = await copy_attributes(session_maker, clone.id, attributes, tags, owner_id)
        summary["attributes"] += len(attributes)
    except Exception as e:
        failed("attributes", e)  # the annotations are still copied, without attribute values

    try:
        copied, skipped, refused = await copy_annotations(repos.spans, template_id, clone.id, tags, values, owner_id)
        summary["annotations"] += copied
        summary["skipped_annotations"] += skipped
        if refused:
            summary["failures"].append(f"collection {template_id}: {refused} annotations refused")
    except Exception as e:
        failed("annotations", e)
    return clone.id


async def copy_attributes(session_maker, collection_id: UUID, attributes: list[dict], tags: dict[str, str],
                          actor_id: UUID) -> dict[str, str]:
    """Stores copies of the attributes and their values (retired ones too) in the collection;
    returns the stored assignment of each template ``<attribute id>:<value id>`` -> the copy's."""
    from semant_demo.adapters.sql.attributes import AttributeRow, AttributeValueRow

    assignments: dict[str, str] = {}
    now = datetime.now(timezone.utc)
    async with session_maker() as session:
        for attribute in attributes:
            attribute_id = uuid4()
            row = AttributeRow(
                id=str(attribute_id), collection_id=str(collection_id), name=attribute["name"],
                name_key=attribute["name"].strip().casefold(), description=attribute["description"],
                cardinality=attribute["cardinality"], all_tags=attribute["all_tags"],
                tag_ids=[tags[t] for t in attribute["tag_ids"] if t in tags], retired=attribute["retired"],
                revision=1, created_by=str(actor_id), created_at=now)
            row.values = []
            for position, value in enumerate(attribute["values"]):
                value_id = uuid4()
                row.values.append(AttributeValueRow(
                    id=str(value_id), attribute_id=str(attribute_id), label=value["label"],
                    label_key=value["label"].strip().casefold(), description=value["description"],
                    examples=value["examples"], kind=value["kind"], retired=value["retired"], position=position))
                assignments[codec.encode(UUID(attribute["id"]), UUID(value["id"]))] = codec.encode(attribute_id, value_id)
            session.add(row)
        await session.commit()
    return assignments


def copied_annotation(properties: dict, tags: dict[str, str], assignments: dict[str, str],
                      actor_id: UUID) -> dict | None:
    """The stored properties of the annotation's copy, or None when its tag was not copied."""
    tag = tags.get(str(properties.get("tagId")))
    if tag is None or properties.get("chunkId") is None:
        return None
    copy = {name: value for name, value in properties.items() if value is not None}
    copy["tagId"] = UUID(tag)
    copy.pop("aiRunId", None)
    for actor in ACTORS:
        if actor in copy:
            copy[actor] = actor_id
    if "attributeValues" in copy:
        copy["attributeValues"] = [assignments[v] for v in copy["attributeValues"] if v in assignments]
    return copy


async def copy_annotations(spans, template_id: UUID, collection_id: UUID, tags: dict[str, str],
                           assignments: dict[str, str], actor_id: UUID) -> tuple[int, int, int]:
    """Copies every annotation of the template's tenant with its vectors; returns (copied,
    skipped for a missing tag, refused by Weaviate)."""
    copied = skipped = refused = 0
    batch: list[tuple[dict, dict]] = []

    async def flush():
        nonlocal copied, refused, batch
        failed = await spans.insert_copies(collection_id, batch)
        copied += len(batch) - failed
        refused += failed
        batch = []

    async for _, properties, vectors in spans.iterate_copies(template_id):
        copy = copied_annotation(properties, tags, assignments, actor_id)
        if copy is None:
            skipped += 1
            continue
        batch.append((copy, vectors))
        if len(batch) >= SPAN_BATCH:
            await flush()
    if batch:
        await flush()
    return copied, skipped, refused


# ── Remove ───────────────────────────────────────────────────────────────────────

async def remove(db: Path, client, names, collections) -> dict:
    """Deletes the collections owned by the database's users from the shared Weaviate."""
    if not db.exists():
        return {"skipped": f"no database at {db}"}
    user_ids = read_user_ids(db)
    removed, failures = 0, []
    for collection_id in await owned_collection_ids(client, names, user_ids):
        try:
            await collections.delete(collection_id)
            removed += 1
        except Exception as e:
            failures.append(f"collection {collection_id}: {type(e).__name__}: {e}")
    return {"users": len(user_ids), "collections_removed": removed, "failures": failures}


# ── Command ──────────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    export_command = commands.add_parser("export", help="write the template account and collections to a seed file")
    export_command.add_argument("--out", type=Path, required=True)
    export_command.add_argument("--username", default=DEFAULT_USERNAME)
    import_command = commands.add_parser("import", help="create the account and clone its collections")
    import_command.add_argument("--file", type=Path, required=True)
    commands.add_parser("remove", help="delete the collections of this database's users from Weaviate")
    return parser


async def run(args, config) -> dict:
    from semant_demo.adapters.weaviate.client import connect_weaviate
    from semant_demo.bootstrap import WeaviateRepositories
    from semant_demo.maintenance.attribute_scope_schema import sqlite_path

    db = sqlite_path(config.SQL_DB_URL)
    if db is None:
        return {"failures": ["SQL_DB_URL is not a SQLite file database"]}
    if args.command == "import" and not args.file.exists():
        return {"skipped": f"no seed file at {args.file}"}
    names = config.collectionNames
    client = await connect_weaviate(config)
    try:
        if args.command == "export":
            summary, seed = await export(db, client, names, args.username)
            if seed is not None:
                write_seed(args.out, seed)
            return summary
        repos = WeaviateRepositories.create(client, config)
        if args.command == "remove":
            return await remove(db, client, names, repos.user_collections)
        return await _import_file(args.file, config, repos)
    finally:
        await client.close()


async def _import_file(path: Path, config, repos) -> dict:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from semant_demo.adapters.sql.tables import create_tables

    seed = json.loads(path.read_text(encoding="utf-8"))
    # Errors never quote statement parameters (the password hash); the summary is printed to the job log.
    engine = create_async_engine(config.SQL_DB_URL, hide_parameters=True)
    try:
        await create_tables(engine)
        return await import_seed(seed, async_sessionmaker(engine, expire_on_commit=False), repos)
    finally:
        await engine.dispose()
        path.unlink(missing_ok=True)


async def _main(argv: list[str]) -> int:
    from semant_demo.config import Config

    args = _parser().parse_args(argv)
    try:
        summary = await run(args, Config())
    except Exception as e:
        summary = {"failures": [f"{type(e).__name__}: {e}"]}
    print(json.dumps(summary))
    return 1 if summary.get("failures") else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
