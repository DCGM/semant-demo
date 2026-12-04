"""Saved research selections (features/saved_selections, #824, #825) called directly, with a real
SQLite repository and an in-memory collection access record.

Live filters: create, list, rename, replace the query and delete; names unique per collection;
who may change them (creator and collection owner); collection access checked first, revoked
access and other collections; stored queries that no longer validate; the per-collection limit;
removal with the collection.

Fixed selections (#825): their members and versions are kept and never replaced; their members'
states (unchanged, changed, deleted) and their annotation page against a fake annotation service
(the real queries: tests/integration/test_saved_selections.py).
"""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from semant_demo.adapters.sql.base import Base
from semant_demo.adapters.sql.saved_selections import SavedSelectionRepository, SavedSelectionRow
from semant_demo.core.errors import IncompleteWriteError, InvalidRequestError, NotFoundError
from semant_demo.features.annotations.schemas import AnnotationFilters, AnnotationSort, SpanType
from semant_demo.features.saved_selections import schemas, service
from semant_demo.features.annotations.schemas import AnnotationIds, AnnotationPage
from semant_demo.features.saved_selections.schemas import (
    FixedMember, LiveQuery, MemberState, PatchSavedSelection, PostSavedSelection, SavedSelectionKind,
)
from semant_demo.features.saved_selections.service import SavedSelectionStore
from semant_demo.features.user_collections import service as collection_service
from semant_demo.features.user_collections.access import AccessDenied, AuthenticationRequired, ResourceNotFound

OWNER, SHARED, SECOND_SHARED, OTHER = (SimpleNamespace(id=uuid4(), is_superuser=False) for _ in range(4))
COLLECTION, SECOND_COLLECTION = uuid4(), uuid4()
TAG, ATTRIBUTE = uuid4(), uuid4()


class FakeCollections:
    def __init__(self):
        self.records = {COLLECTION: (OWNER.id, {SHARED.id, SECOND_SHARED.id}), SECOND_COLLECTION: (OWNER.id, set())}
        self.deleted: list = []

    async def read_access_record(self, cid):
        return self.records.get(cid)

    async def delete(self, cid):
        self.deleted.append(cid)
        self.records.pop(cid, None)


class FakeAttributes:
    async def delete_collection(self, cid):
        pass


@pytest.fixture
async def repository(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'selections.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield SavedSelectionRepository(async_sessionmaker(engine, expire_on_commit=False))
    await engine.dispose()


@pytest.fixture
def collections():
    return FakeCollections()


@pytest.fixture
def store(repository, collections):
    return SavedSelectionStore(collections=collections, selections=repository)


def query(**filters) -> LiveQuery:
    return LiveQuery(filters=AnnotationFilters(**filters))


async def save(store, user=OWNER, name="Speakers", collection=COLLECTION, **filters):
    return await service.create_saved_selection(store, user, collection,
                                                PostSavedSelection(name=name, query=query(**filters)))


async def test_a_live_filter_keeps_its_query_and_view_and_lists_by_name(store):
    stored = LiveQuery(filters=AnnotationFilters(tag_ids=[TAG], types=[SpanType.pos], q="Praha",
                                                 attribute_values=[f"{ATTRIBUTE}:{uuid4()}"]),
                       sort=AnnotationSort.attribute, sort_attribute=ATTRIBUTE, descending=True,
                       shown_attribute_ids=[ATTRIBUTE])
    created = await service.create_saved_selection(store, SHARED, COLLECTION,
                                                   PostSavedSelection(name="  Zebra  ", query=stored))
    await save(store, name="alpha")

    assert created.kind == SavedSelectionKind.live and created.name == "Zebra" and created.query == stored
    assert created.created_by == created.updated_by == SHARED.id and created.can_edit and not created.unreadable
    listed = await service.list_saved_selections(store, OWNER, COLLECTION)
    assert [s.name for s in listed] == ["alpha", "Zebra"]
    assert listed[1].query == stored and listed[1].can_edit  # the owner may edit what a shared user saved


async def test_names_are_unique_per_collection_ignoring_case_and_spaces(store):
    first = await save(store, name="Speakers")
    with pytest.raises(InvalidRequestError):
        await save(store, user=SHARED, name=" speakers ")
    await save(store, name="Speakers", collection=SECOND_COLLECTION)  # another collection may reuse it
    second = await save(store, name="Places")
    with pytest.raises(InvalidRequestError):
        await service.update_saved_selection(store, OWNER, COLLECTION, second.id, PatchSavedSelection(name="SPEAKERS"))
    renamed = await service.update_saved_selection(store, OWNER, COLLECTION, first.id,
                                                   PatchSavedSelection(name="speakers"))  # its own name, other case
    assert renamed.name == "speakers"


async def test_rename_and_replace_keep_identity_and_record_who_changed_it(store):
    created = await save(store, user=SHARED, tag_ids=[TAG])
    renamed = await service.update_saved_selection(store, SHARED, COLLECTION, created.id,
                                                   PatchSavedSelection(name="Renamed"))
    assert renamed.id == created.id and renamed.query == created.query

    replaced = await service.update_saved_selection(store, OWNER, COLLECTION, created.id,
                                                    PatchSavedSelection(query=query(q="Brno")))
    assert replaced.name == "Renamed" and replaced.query == query(q="Brno")
    assert replaced.created_by == SHARED.id and replaced.updated_by == OWNER.id
    assert replaced.updated_at >= created.updated_at and replaced.created_at == created.created_at


async def test_only_the_creator_and_the_owner_change_or_delete_it(store, repository):
    mine = await save(store, user=SHARED)
    listed = await service.list_saved_selections(store, SECOND_SHARED, COLLECTION)
    assert [s.can_edit for s in listed] == [False]  # readable, not editable, by another shared user

    with pytest.raises(AccessDenied):
        await service.update_saved_selection(store, SECOND_SHARED, COLLECTION, mine.id, PatchSavedSelection(name="x"))
    with pytest.raises(AccessDenied):
        await service.delete_saved_selection(store, SECOND_SHARED, COLLECTION, mine.id)
    assert (await repository.read(COLLECTION, mine.id)).name == "Speakers"

    owners = await save(store, user=OWNER, name="Owner's")
    with pytest.raises(AccessDenied):
        await service.delete_saved_selection(store, SHARED, COLLECTION, owners.id)
    await service.delete_saved_selection(store, OWNER, COLLECTION, mine.id)
    await service.delete_saved_selection(store, OWNER, COLLECTION, owners.id)
    assert await service.list_saved_selections(store, SHARED, COLLECTION) == []


async def test_collection_access_comes_first_and_hides_other_collections(store, collections, repository):
    created = await save(store)
    with pytest.raises(ResourceNotFound):
        await service.list_saved_selections(store, OTHER, COLLECTION)
    with pytest.raises(ResourceNotFound):
        await save(store, user=OTHER, name="intruder")
    with pytest.raises(ResourceNotFound):
        await service.delete_saved_selection(store, OTHER, COLLECTION, created.id)
    with pytest.raises(AuthenticationRequired):
        await service.list_saved_selections(store, None, COLLECTION)
    # The id of another collection's selection is not found through this one.
    with pytest.raises(NotFoundError):
        await service.update_saved_selection(store, OWNER, SECOND_COLLECTION, created.id, PatchSavedSelection(name="x"))
    with pytest.raises(ResourceNotFound):
        await service.delete_saved_selection(store, OWNER, COLLECTION, "not-a-uuid")
    assert [s.name for s in await repository.read_all(COLLECTION)] == ["Speakers"]


async def test_revoked_access_denies_the_saved_selections_the_user_created(store, collections):
    created = await save(store, user=SHARED)
    collections.records[COLLECTION] = (OWNER.id, {SECOND_SHARED.id})  # the owner stops sharing with SHARED

    with pytest.raises(ResourceNotFound):
        await service.list_saved_selections(store, SHARED, COLLECTION)
    with pytest.raises(ResourceNotFound):
        await service.update_saved_selection(store, SHARED, COLLECTION, created.id, PatchSavedSelection(name="x"))
    # It stays with the collection: still listed for its remaining readers.
    assert [s.id for s in await service.list_saved_selections(store, OWNER, COLLECTION)] == [created.id]


async def test_a_stored_query_that_no_longer_validates_is_listed_as_unreadable(store, repository):
    broken = await save(store, name="Old")
    await save(store, name="Current")
    async with repository.session_maker() as session:
        await session.execute(update(SavedSelectionRow).where(SavedSelectionRow.id == str(broken.id))
                              .values(query={"filters": {"removed_filter": 1}}))
        await session.commit()

    listed = {s.name: s for s in await service.list_saved_selections(store, OWNER, COLLECTION)}
    assert listed["Old"].unreadable and listed["Old"].query is None
    assert not listed["Current"].unreadable
    fixed = await service.update_saved_selection(store, OWNER, COLLECTION, broken.id,
                                                 PatchSavedSelection(query=query(q="nové")))
    assert not fixed.unreadable and fixed.query == query(q="nové")


async def test_a_collection_holds_a_bounded_number_of_saved_selections(store, monkeypatch):
    monkeypatch.setattr(service, "MAX_SAVED_SELECTIONS", 2)
    await save(store, name="a")
    await save(store, name="b")
    with pytest.raises(InvalidRequestError):
        await save(store, name="c")
    await save(store, name="c", collection=SECOND_COLLECTION)


async def test_deleting_a_collection_deletes_its_saved_selections_last(store, collections, repository):
    await save(store)
    kept = await save(store, collection=SECOND_COLLECTION)
    await collection_service.delete_collection(collections, OWNER, COLLECTION, FakeAttributes(), repository)
    assert collections.deleted == [COLLECTION] and await repository.read_all(COLLECTION) == []
    assert [s.id for s in await repository.read_all(SECOND_COLLECTION)] == [kept.id]

    class Broken:
        async def delete_collection(self, cid):
            raise RuntimeError("database is locked")
    with pytest.raises(IncompleteWriteError) as error:
        await collection_service.delete_collection(collections, OWNER, SECOND_COLLECTION, FakeAttributes(), Broken())
    assert error.value.step == "delete_saved_selections"
    assert error.value.completed == {"delete_collection": 1, "delete_attribute_definitions": 1}


def test_request_models_refuse_blank_names_empty_patches_and_inconsistent_sorts():
    for body in ({"name": "  ", "query": {}}, {"name": "x" * (schemas.MAX_NAME_LENGTH + 1), "query": {}},
                 {"name": "x", "query": {"filters": {"unknown": 1}}},
                 {"name": "x", "query": {"sort": "attribute"}},
                 {"name": "x", "query": {"sort_attribute": str(ATTRIBUTE)}}):
        with pytest.raises(ValidationError):
            PostSavedSelection.model_validate(body)
    with pytest.raises(ValidationError):
        PatchSavedSelection()
    with pytest.raises(ValidationError):
        PatchSavedSelection(name=" ")
    assert PostSavedSelection.model_validate({"name": "x", "query": {}}).query == LiveQuery()


# ── Fixed selections (#825) ──────────────────────────────────────────────

class FakeAnnotations:
    """The annotations of the collection now: id -> (editVersion, attributeVersion)."""

    def __init__(self, monkeypatch, current: dict):
        self.current = current
        self.calls: list = []
        monkeypatch.setattr(service.annotations, "resolve_annotation_ids", self.resolve)
        monkeypatch.setattr(service.annotations, "query_annotations", self.query)

    async def resolve(self, spans, user, collection_id, request):
        self.calls.append(("resolve", user, request))
        found = [i for i in request.within if i in self.current]
        return AnnotationIds(ids=found, versions={i: self.current[i][0] for i in found},
                             attribute_versions={i: self.current[i][1] for i in found})

    async def query(self, spans, user, collection_id, filters, **options):
        self.calls.append(("query", user, filters, options))
        return AnnotationPage(rows=[], total=len([i for i in options["annotation_ids"] if i in self.current]),
                              offset=options["offset"], limit=options["limit"])


async def save_fixed(store, members, user=OWNER, name="Evidence", collection=COLLECTION):
    return await service.create_saved_selection(store, user, collection, PostSavedSelection(
        name=name, members=[FixedMember(id=i, edit_version=e, attribute_version=a) for i, e, a in members]))


async def test_a_fixed_selection_keeps_its_members_and_their_versions_and_lists_with_live_filters(store, repository):
    a, b = uuid4(), uuid4()
    created = await save_fixed(store, [(a, 2, 1), (b, 0, 0)], user=SHARED)
    await save(store, name="Live")

    assert created.kind == SavedSelectionKind.fixed and created.query is None and created.member_count == 2
    assert not created.unreadable and created.can_edit
    listed = await service.list_saved_selections(store, OWNER, COLLECTION)
    assert [(s.name, s.kind, s.member_count) for s in listed] == [
        ("Evidence", SavedSelectionKind.fixed, 2), ("Live", SavedSelectionKind.live, None)]
    stored = await repository.read(COLLECTION, created.id)
    assert [(m.id, m.edit_version, m.attribute_version) for m in stored.members] == [(a, 2, 1), (b, 0, 0)]
    with pytest.raises(InvalidRequestError):  # live filters and fixed selections share the names
        await save(store, name="evidence")


async def test_a_fixed_selection_is_renamed_and_deleted_but_its_members_are_never_replaced(store):
    created = await save_fixed(store, [(uuid4(), 0, 0)], user=SHARED)
    with pytest.raises(InvalidRequestError):
        await service.update_saved_selection(store, SHARED, COLLECTION, created.id, PatchSavedSelection(query=query()))
    with pytest.raises(AccessDenied):
        await service.update_saved_selection(store, SECOND_SHARED, COLLECTION, created.id, PatchSavedSelection(name="x"))
    renamed = await service.update_saved_selection(store, SHARED, COLLECTION, created.id, PatchSavedSelection(name="New"))
    assert renamed.name == "New" and renamed.member_count == 1
    await service.delete_saved_selection(store, OWNER, COLLECTION, created.id)
    assert await service.list_saved_selections(store, OWNER, COLLECTION) == []


async def test_members_report_what_became_of_each_annotation_in_the_saved_order(store, monkeypatch):
    unchanged, edited, assigned, deleted = (uuid4() for _ in range(4))
    created = await save_fixed(store, [(deleted, 0, 0), (edited, 1, 0), (unchanged, 3, 2), (assigned, 0, 0)])
    fake = FakeAnnotations(monkeypatch, {unchanged: (3, 2), edited: (2, 0), assigned: (0, 1), uuid4(): (0, 0)})

    result = await service.fixed_members(store, object(), SHARED, COLLECTION, created.id)

    assert [(m.id, m.state) for m in result.members] == [
        (deleted, MemberState.deleted), (edited, MemberState.changed), (unchanged, MemberState.unchanged),
        (assigned, MemberState.changed)]
    assert (result.unchanged, result.changed, result.deleted) == (1, 2, 1)
    edited_status = result.members[1]
    assert (edited_status.saved_edit_version, edited_status.edit_version) == (1, 2)
    assert result.members[0].edit_version is None
    _, user, request = fake.calls[0]
    assert user is SHARED and request.within == [deleted, edited, unchanged, assigned]
    assert set(request.types) == {SpanType.pos, SpanType.auto, SpanType.neg}  # one rejected since is still a member


async def test_opening_lists_exactly_the_members_whatever_their_status_in_the_chosen_order(store, monkeypatch):
    a, b = uuid4(), uuid4()
    created = await save_fixed(store, [(a, 0, 0), (b, 0, 0)])
    fake = FakeAnnotations(monkeypatch, {a: (0, 0), uuid4(): (0, 0)})

    page = await service.fixed_annotations(store, object(), SHARED, COLLECTION, created.id, sort=AnnotationSort.year,
                                           descending=True, limit=20, offset=40)

    assert page.total == 1
    _, user, filters, options = fake.calls[0]
    assert options["annotation_ids"] == [a, b] and set(filters.types) == {SpanType.pos, SpanType.auto, SpanType.neg}
    assert filters.tag_ids is None and filters.q is None  # no filter narrows a fixed selection
    assert (options["sort"], options["descending"], options["limit"], options["offset"]) == \
        (AnnotationSort.year, True, 20, 40)


async def test_members_and_annotations_are_denied_before_any_annotation_read(store, collections, monkeypatch):
    created = await save_fixed(store, [(uuid4(), 0, 0)], user=SHARED)
    live = await save(store, name="Live")
    fake = FakeAnnotations(monkeypatch, {})
    collections.records[COLLECTION] = (OWNER.id, set())  # access revoked

    for read in (service.fixed_members, service.fixed_annotations):
        with pytest.raises(ResourceNotFound):
            await read(store, object(), SHARED, COLLECTION, created.id)
        with pytest.raises(ResourceNotFound):
            await read(store, object(), OTHER, COLLECTION, created.id)
        with pytest.raises(NotFoundError):  # another collection's id is not found through this one
            await read(store, object(), OWNER, SECOND_COLLECTION, created.id)
        with pytest.raises(InvalidRequestError):  # a live filter has no members
            await read(store, object(), OWNER, COLLECTION, live.id)
    assert fake.calls == []


async def test_stored_members_that_no_longer_validate_are_unreadable_and_cannot_be_opened(store, repository, monkeypatch):
    created = await save_fixed(store, [(uuid4(), 0, 0)])
    async with repository.session_maker() as session:
        await session.execute(update(SavedSelectionRow).where(SavedSelectionRow.id == str(created.id))
                              .values(query={"members": [{"id": "not-a-uuid"}]}))
        await session.commit()
    FakeAnnotations(monkeypatch, {})

    [listed] = await service.list_saved_selections(store, OWNER, COLLECTION)
    assert listed.unreadable and listed.member_count is None
    with pytest.raises(InvalidRequestError):
        await service.fixed_members(store, object(), OWNER, COLLECTION, created.id)


def test_a_new_saved_selection_is_either_a_live_filter_or_a_fixed_selection_of_distinct_annotations():
    member = {"id": str(uuid4()), "edit_version": 1, "attribute_version": 0}
    for body in ({"name": "x"}, {"name": "x", "query": {}, "members": [member]}, {"name": "x", "members": []},
                 {"name": "x", "members": [member, member]},
                 {"name": "x", "members": [{**member, "edit_version": -1}]},
                 {"name": "x", "members": [{**member, "text": "a field value"}]},  # identities only
                 {"name": "x", "members": [{"id": str(uuid4())} for _ in range(schemas.MAX_FIXED_MEMBERS + 1)]}):
        with pytest.raises(ValidationError):
            PostSavedSelection.model_validate(body)
    assert PostSavedSelection.model_validate({"name": "x", "members": [member]}).kind == SavedSelectionKind.fixed


# ── HTTP ──────────────────────────────────────────────────────────────────

async def test_routes_create_list_change_and_delete_with_their_statuses(tmp_path, store, collections):
    from uuid import UUID

    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    from semant_demo.main import create_app
    from semant_demo.routes.dependencies import get_saved_selection_store
    from tests.app_support import make_test_config, offline_weaviate
    from tests.auth_support import auth_headers, register

    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_saved_selection_store] = lambda: store
    path = f"/api/user_collections/{COLLECTION}/saved-selections"
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await register(client, email="saved@example.com", password="StrongPassw0rd!")).status_code == 201
        headers = await auth_headers(client, "saved@example.com", "StrongPassw0rd!")
        me = UUID((await client.get("/api/users/me", headers=headers)).json()["id"])
        collections.records[COLLECTION] = (OWNER.id, {me})
        anonymous = await client.get(path)
        created = await client.post(path, headers=headers, json={
            "name": "Speakers", "query": {"filters": {"tag_ids": [str(TAG)], "q": "Praha"}, "sort": "year"}})
        taken = await client.post(path, headers=headers, json={"name": "speakers", "query": {}})
        blank = await client.post(path, headers=headers, json={"name": " ", "query": {}})
        unknown = await client.post(path, headers=headers, json={"name": "x", "query": {"filters": {"year_from": 1}}})
        selection_id = created.json()["id"]
        renamed = await client.patch(f"{path}/{selection_id}", headers=headers, json={"name": "Mluvčí"})
        empty_patch = await client.patch(f"{path}/{selection_id}", headers=headers, json={})
        listed = await client.get(path, headers=headers)
        owners = await save(store, user=OWNER, name="Owner's")
        forbidden = await client.delete(f"{path}/{owners.id}", headers=headers)
        deleted = await client.delete(f"{path}/{selection_id}", headers=headers)
        missing = await client.delete(f"{path}/{selection_id}", headers=headers)
        other = await client.get(f"/api/user_collections/{uuid4()}/saved-selections", headers=headers)

    assert anonymous.status_code == 401
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["kind"] == "live" and body["name"] == "Speakers" and body["can_edit"] is True
    assert body["query"]["filters"]["q"] == "Praha" and body["query"]["sort"] == "year"
    assert body["created_by"] == str(me) and body["unreadable"] is False
    assert taken.status_code == 400 and blank.status_code == 422 and unknown.status_code == 422
    assert renamed.status_code == 200 and renamed.json()["name"] == "Mluvčí" and empty_patch.status_code == 422
    assert [s["name"] for s in listed.json()] == ["Mluvčí"]
    assert forbidden.status_code == 403 and deleted.status_code == 204 and missing.status_code == 404
    assert other.status_code == 404


async def test_fixed_selection_routes_create_and_report_members_with_their_statuses(tmp_path, store, collections,
                                                                                   monkeypatch):
    from uuid import UUID

    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    from semant_demo.main import create_app
    from semant_demo.routes.dependencies import get_annotation_store, get_saved_selection_store
    from tests.app_support import make_test_config, offline_weaviate
    from tests.auth_support import auth_headers, register

    kept, gone = uuid4(), uuid4()
    FakeAnnotations(monkeypatch, {kept: (1, 0)})
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    app.dependency_overrides[get_saved_selection_store] = lambda: store
    app.dependency_overrides[get_annotation_store] = lambda: object()
    path = f"/api/user_collections/{COLLECTION}/saved-selections"
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await register(client, email="fixed@example.com", password="StrongPassw0rd!")).status_code == 201
        headers = await auth_headers(client, "fixed@example.com", "StrongPassw0rd!")
        me = UUID((await client.get("/api/users/me", headers=headers)).json()["id"])
        collections.records[COLLECTION] = (OWNER.id, {me})
        created = await client.post(path, headers=headers, json={"name": "Evidence", "members": [
            {"id": str(kept), "edit_version": 0}, {"id": str(gone)}]})
        both = await client.post(path, headers=headers, json={"name": "x", "query": {}, "members": [{"id": str(kept)}]})
        selection_id = created.json()["id"]
        replaced = await client.patch(f"{path}/{selection_id}", headers=headers, json={"query": {}})
        members = await client.get(f"{path}/{selection_id}/members", headers=headers)
        page = await client.get(f"{path}/{selection_id}/annotations", headers=headers, params={"sort": "year"})
        live = await client.post(path, headers=headers, json={"name": "Live", "query": {}})
        not_fixed = await client.get(f"{path}/{live.json()['id']}/members", headers=headers)
        anonymous = await client.get(f"{path}/{selection_id}/members")
        collections.records[COLLECTION] = (OWNER.id, set())
        revoked = await client.get(f"{path}/{selection_id}/annotations", headers=headers)

    assert created.status_code == 201, created.text
    assert created.json()["kind"] == "fixed" and created.json()["member_count"] == 2 and created.json()["query"] is None
    assert both.status_code == 422 and replaced.status_code == 400
    assert members.status_code == 200, members.text
    body = members.json()
    assert [(m["id"], m["state"]) for m in body["members"]] == [(str(kept), "changed"), (str(gone), "deleted")]
    assert (body["unchanged"], body["changed"], body["deleted"]) == (0, 1, 1)
    assert page.status_code == 200 and page.json()["total"] == 1
    assert not_fixed.status_code == 400 and anonymous.status_code == 401 and revoked.status_code == 404
