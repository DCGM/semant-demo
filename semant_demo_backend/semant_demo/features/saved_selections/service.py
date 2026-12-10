"""Saved research selections (parent #335): named live filters (#824) and fixed selections (#825)
of a collection's annotation workspace, kept on the server.

Access reuses the collection's rights (ADR 0007); no other access list exists and a link to a
saved selection grants nothing. Every reader of the collection (owner and shared users) lists,
opens and creates saved selections; renaming, replacing the query and deleting are for the
selection's creator and the collection owner. Losing access to the collection loses access to
its saved selections at once, since every request checks the collection first; a creator who
lost access keeps no rights over the selections they created, which stay with the collection.

A live filter stores the annotation query (``AnnotationFilters``, #663) and how the workspace
lists it; it is evaluated again whenever it is opened, so its result follows later annotation
changes. Its tags, attributes and documents are not checked against the collection here: a
query naming deleted ones matches as the annotation query does (no annotation of a deleted tag),
and the workspace warns about such references.

A fixed selection keeps annotation identities instead: the ids and the versions they had when
selected (a change between selecting and saving shows as changed), no field values. Opening it (``fixed_annotations``) lists exactly those of them that still
exist, as they are now, whatever any filter matches; ``fixed_members`` tells which were changed
since (another ``editVersion`` or ``attributeVersion``) or deleted. Its members are never replaced:
a different set is saved as another fixed selection.
"""
from dataclasses import dataclass
from uuid import UUID

from semant_demo.adapters.sql.saved_selections import SavedSelectionRepository, StoredSelection
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.annotations import service as annotations
from semant_demo.features.annotations.schemas import (
    AnnotationFilters, AnnotationIdsRequest, AnnotationPage, AnnotationSort, SpanType,
)
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.saved_selections.schemas import (
    MAX_SAVED_SELECTIONS, FixedMembers, FixedMemberStatus, FixedSelectionMembers, MemberState, PatchSavedSelection,
    PostSavedSelection, SavedSelection, SavedSelectionKind,
)
from semant_demo.features.user_collections import access
from semant_demo.features.user_collections.access import AccessDenied, CollectionGrant, Principal

Id = str | UUID

NOT_EDITABLE = "Only the creator of a saved selection and the collection owner can change or delete it"
NOT_FIXED = "This saved selection is a live filter, not a fixed selection"
FIXED_MEMBERS_KEPT = "The annotations of a fixed selection cannot be replaced; save the new ones as another fixed selection"
UNREADABLE = "This saved selection cannot be opened by this version"
ALL_TYPES = [SpanType.pos, SpanType.auto, SpanType.neg]
"""A fixed selection lists its annotations whatever their status (one rejected since is still one of them)."""


@dataclass
class SavedSelectionStore:
    collections: UserCollectionRepository
    selections: SavedSelectionRepository


def _may_edit(grant: CollectionGrant, user: Principal, selection: StoredSelection) -> bool:
    return grant.is_owner or selection.created_by == user.id


def _public(grant: CollectionGrant, user: Principal, selection: StoredSelection) -> SavedSelection:
    return SavedSelection(id=selection.id, collection_id=selection.collection_id, kind=selection.kind,
                          name=selection.name, query=selection.query,
                          member_count=len(selection.members) if selection.members is not None else None,
                          unreadable=selection.unreadable,
                          created_by=selection.created_by, created_at=selection.created_at,
                          updated_by=selection.updated_by, updated_at=selection.updated_at,
                          can_edit=_may_edit(grant, user, selection))


async def _editable(store: SavedSelectionStore, user: Principal | None, collection_id: Id,
                    selection_id: Id) -> tuple[CollectionGrant, StoredSelection]:
    grant = await access.require_collection_read(store.collections, user, collection_id)
    selection = await store.selections.read(grant.collection_id, access.parse_id(selection_id, "Saved selection"))
    if selection is None:
        raise NotFoundError("Saved selection not found")
    if not _may_edit(grant, user, selection):
        raise AccessDenied(NOT_EDITABLE)
    return grant, selection


async def list_saved_selections(store: SavedSelectionStore, user: Principal | None,
                                collection_id: Id) -> list[SavedSelection]:
    """The collection's saved selections, by name."""
    grant = await access.require_collection_read(store.collections, user, collection_id)
    return [_public(grant, user, s) for s in await store.selections.read_all(grant.collection_id)]


async def create_saved_selection(store: SavedSelectionStore, user: Principal | None, collection_id: Id,
                                 body: PostSavedSelection) -> SavedSelection:
    """Saves a live filter or a fixed selection under a name unique in the collection (400 when taken or when the
    collection already has ``MAX_SAVED_SELECTIONS``). The limit is soft: it is counted before the
    insert, so concurrent creates can pass it by a few."""
    grant = await access.require_collection_read(store.collections, user, collection_id)
    if await store.selections.count(grant.collection_id) >= MAX_SAVED_SELECTIONS:
        raise InvalidRequestError(f"A collection has at most {MAX_SAVED_SELECTIONS} saved selections; delete one first")
    content = body.query if body.query is not None else FixedMembers(members=body.members or [])
    created = await store.selections.create(grant.collection_id, body.name, content, user.id)
    return _public(grant, user, created)


async def update_saved_selection(store: SavedSelectionStore, user: Principal | None, collection_id: Id,
                                 selection_id: Id, patch: PatchSavedSelection) -> SavedSelection:
    """Renames it and/or replaces its query (a live filter's only, 400). Its creator and the collection
    owner only (403)."""
    grant, selection = await _editable(store, user, collection_id, selection_id)
    if patch.query is not None and selection.kind != SavedSelectionKind.live:
        raise InvalidRequestError(FIXED_MEMBERS_KEPT)
    updated = await store.selections.update(grant.collection_id, selection.id, user.id, name=patch.name,
                                            query=patch.query)
    if updated is None:
        raise NotFoundError("Saved selection not found")
    return _public(grant, user, updated)


async def delete_saved_selection(store: SavedSelectionStore, user: Principal | None, collection_id: Id,
                                 selection_id: Id) -> None:
    """Deletes it; no annotation changes. Its creator and the collection owner only (403)."""
    grant, selection = await _editable(store, user, collection_id, selection_id)
    if not await store.selections.delete(grant.collection_id, selection.id):
        raise NotFoundError("Saved selection not found")


async def _fixed(store: SavedSelectionStore, user: Principal | None, collection_id: Id,
                 selection_id: Id) -> tuple[CollectionGrant, StoredSelection, list]:
    grant = await access.require_collection_read(store.collections, user, collection_id)
    selection = await store.selections.read(grant.collection_id, access.parse_id(selection_id, "Saved selection"))
    if selection is None:
        raise NotFoundError("Saved selection not found")
    if selection.kind != SavedSelectionKind.fixed:
        raise InvalidRequestError(NOT_FIXED)
    if selection.members is None:
        raise InvalidRequestError(UNREADABLE)
    return grant, selection, selection.members


async def fixed_members(store: SavedSelectionStore, spans: AnnotationStore, user: Principal | None,
                        collection_id: Id, selection_id: Id) -> FixedSelectionMembers:
    """The annotations of a fixed selection in the order saved and what became of each: unchanged,
    changed (another edit or attribute version now) or deleted. Collection read access."""
    _, _, members = await _fixed(store, user, collection_id, selection_id)
    found = await annotations.resolve_annotation_ids(spans, user, collection_id, AnnotationIdsRequest(
        types=ALL_TYPES, within=[m.id for m in members]))
    existing = set(found.ids)
    listed: list[FixedMemberStatus] = []
    for m in members:
        if m.id not in existing:
            listed.append(FixedMemberStatus(id=m.id, state=MemberState.deleted, saved_edit_version=m.edit_version,
                                            saved_attribute_version=m.attribute_version))
            continue
        edit, attribute = found.versions.get(m.id, 0), found.attribute_versions.get(m.id, 0)
        state = MemberState.unchanged if (edit, attribute) == (m.edit_version, m.attribute_version) \
            else MemberState.changed
        listed.append(FixedMemberStatus(id=m.id, state=state, saved_edit_version=m.edit_version,
                                        saved_attribute_version=m.attribute_version, edit_version=edit,
                                        attribute_version=attribute))
    count = {state: sum(1 for m in listed if m.state == state) for state in MemberState}
    return FixedSelectionMembers(members=listed, unchanged=count[MemberState.unchanged],
                                 changed=count[MemberState.changed], deleted=count[MemberState.deleted])


async def fixed_annotations(store: SavedSelectionStore, spans: AnnotationStore, user: Principal | None,
                            collection_id: Id, selection_id: Id, *, sort: AnnotationSort | None = None,
                            descending: bool = False, sort_attribute: Id | None = None, limit: int = 50,
                            offset: int = 0, attributes=None) -> AnnotationPage:
    """One page of the fixed selection's annotations that still exist, as concordance rows as they
    are now, in the concordance's orders: exactly its members, whatever their status, never another
    annotation. Collection read access."""
    _, _, members = await _fixed(store, user, collection_id, selection_id)
    return await annotations.query_annotations(
        spans, user, collection_id, AnnotationFilters(types=ALL_TYPES), sort=sort, descending=descending,
        limit=limit, offset=offset, annotation_ids=[m.id for m in members], sort_attribute=sort_attribute,
        attributes=attributes)
