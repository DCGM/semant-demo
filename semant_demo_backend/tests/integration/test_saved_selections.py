"""Fixed selections against live filters, side by side, against real Weaviate (#825).

Both are saved before the annotations change: a new annotation, a retag, an edit of the
boundaries and a deletion. The live filter is evaluated again and follows every change; the fixed
selection keeps exactly its annotations, lists the remaining ones as they are now (also those the
filter no longer matches) and reports which were changed or deleted. Its pages keep the exact
members and count. Collection access is the real collection record: another user is refused.
"""
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from semant_demo.adapters.sql.base import Base
from semant_demo.adapters.sql.saved_selections import SavedSelectionRepository
from semant_demo.adapters.weaviate.spans import SpanRepository
from semant_demo.adapters.weaviate.tags import TagRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.features.annotations import service as annotations
from semant_demo.features.annotations.enrichment import Enrichment
from semant_demo.features.annotations.schemas import (
    AnnotationFilters, AnnotationIdsRequest, AnnotationReviewRequest, PatchSpan, PostSpan, ReviewAction, SpanType,
)
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.saved_selections import service
from semant_demo.features.saved_selections.schemas import FixedMember, LiveQuery, MemberState, PostSavedSelection
from semant_demo.features.saved_selections.service import SavedSelectionStore
from semant_demo.features.user_collections.access import ResourceNotFound

pytestmark = pytest.mark.integration


@pytest.fixture
def store(seeded_store, collection_names, documents) -> AnnotationStore:
    # Provenance keeps the edit versions that tell a changed annotation (#460).
    spans = SpanRepository(seeded_store, collection_names, provenance=True)
    return AnnotationStore(collections=UserCollectionRepository(seeded_store, collection_names, spans),
                           tags=TagRepository(seeded_store, collection_names, spans), spans=spans,
                           documents=documents, enrichment=Enrichment(derived=True))


@pytest.fixture
async def selections(tmp_path, store):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'selections.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield SavedSelectionStore(collections=store.collections,
                              selections=SavedSelectionRepository(async_sessionmaker(engine, expire_on_commit=False)))
    await engine.dispose()


def user(ids, name):
    return SimpleNamespace(id=UUID(ids.user[name]), is_superuser=False)


async def create(store, owner, ids, chunk, start, end, tag="person") -> UUID:
    result = await annotations.create_span(store, owner, PostSpan(chunkId=ids.chunk[chunk], tagId=ids.tag[tag],
                                                                  start=start, end=end, type=SpanType.pos))
    assert result.outcome == "complete"
    return UUID(result.id)


async def test_a_fixed_selection_keeps_its_annotations_while_a_live_filter_follows_the_changes(
        store, selections, ids):
    owner, annotator = user(ids, "owner"), user(ids, "annotator")
    collection = ids.col["chronicles"]
    kept, retagged, edited, deleted = [await create(store, owner, ids, "chronicle_1", s, s + 4) for s in (0, 10, 20, 30)]
    person = AnnotationFilters(tag_ids=[UUID(ids.tag["person"])])
    members = [kept, retagged, edited, deleted]
    resolved = await annotations.resolve_annotation_ids(store, owner, collection, AnnotationIdsRequest(within=members))
    assert sorted(resolved.ids) == sorted(members)
    live = await service.create_saved_selection(selections, owner, collection,
                                                PostSavedSelection(name="People", query=LiveQuery(filters=person)))
    fixed = await service.create_saved_selection(selections, annotator, collection, PostSavedSelection(
        name="Evidence", members=[FixedMember(id=i, edit_version=resolved.versions[i],
                                              attribute_version=resolved.attribute_versions.get(i, 0))
                                  for i in members]))

    added = await create(store, owner, ids, "chronicle_1", 40, 44)
    review = await annotations.review_annotations(store, owner, collection, AnnotationReviewRequest(
        action=ReviewAction.retag, annotation_ids=[retagged], expected_versions={retagged: resolved.versions[retagged]},
        tag_id=UUID(ids.tag["place"])))
    assert review.outcome == "complete"
    assert (await annotations.update_span(store, owner, collection, edited, PatchSpan(start=21, end=24))).outcome == \
        "complete"
    await annotations.delete_span(store, owner, collection, deleted)

    # The live filter is evaluated again: the new annotation, without the retagged and deleted ones.
    [opened] = [s for s in await service.list_saved_selections(selections, owner, collection) if s.id == live.id]
    now = await annotations.query_annotations(store, owner, collection, opened.query.filters, limit=200)
    now_ids = {r.id for r in now.rows}
    assert {kept, edited, added} <= now_ids and not {retagged, deleted} & now_ids

    # The fixed selection keeps its members: the retagged one too, never the new one.
    status = await service.fixed_members(selections, store, owner, collection, fixed.id)
    assert [(m.id, m.state) for m in status.members] == [
        (kept, MemberState.unchanged), (retagged, MemberState.changed), (edited, MemberState.changed),
        (deleted, MemberState.deleted)]
    first = await service.fixed_annotations(selections, store, annotator, collection, fixed.id, limit=2)
    second = await service.fixed_annotations(selections, store, annotator, collection, fixed.id, limit=2, offset=2)
    assert first.total == second.total == 3 and not second.rows[1:]
    listed = [r.id for r in first.rows + second.rows]
    assert sorted(listed) == sorted([kept, retagged, edited])
    row = next(r for r in first.rows + second.rows if r.id == retagged)
    assert row.tagId == UUID(ids.tag["place"])  # as it is now, not as it was saved

    with pytest.raises(ResourceNotFound):
        await service.fixed_annotations(selections, store, user(ids, "outsider"), collection, fixed.id)
