"""HTTP routes of saved research selections (#824, #825); the rules live in ``service.py``."""
from fastapi import APIRouter, Depends, Query, Response, status

from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.features.annotations.schemas import AnnotationPage, AnnotationSort
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.saved_selections import service
from semant_demo.features.saved_selections.schemas import (
    FixedSelectionMembers, PatchSavedSelection, PostSavedSelection, SavedSelection,
)
from semant_demo.features.saved_selections.service import SavedSelectionStore
from semant_demo.routes.dependencies import get_annotation_store, get_attribute_definitions, get_saved_selection_store
from semant_demo.users.auth import current_active_user
from semant_demo.users.models import User

exp_router = APIRouter()

# Unknown or inaccessible collections and saved selections (also those of another collection)
# are answered with 404, a name already taken with 400, a change by someone who is neither the
# creator nor the collection owner with 403. Asking a live filter for the members of a fixed
# selection is refused with 400.

_BASE = "/api/user_collections/{collection_id}/saved-selections"


@exp_router.get(_BASE, response_model=list[SavedSelection])
async def list_saved_selections(collection_id: str, store: SavedSelectionStore = Depends(get_saved_selection_store),
                                current_user: User = Depends(current_active_user)) -> list[SavedSelection]:
    """The collection's saved selections, by name. Owner and shared users."""
    return await service.list_saved_selections(store, current_user, collection_id)


@exp_router.post(_BASE, response_model=SavedSelection, status_code=status.HTTP_201_CREATED)
async def create_saved_selection(collection_id: str, body: PostSavedSelection,
                                 store: SavedSelectionStore = Depends(get_saved_selection_store),
                                 current_user: User = Depends(current_active_user)) -> SavedSelection:
    """Saves a live filter (``query``: the annotation query and how it is listed, evaluated again on
    every open) or a fixed selection (``members``: annotation ids and their versions, listed as they
    are now on every open; never other annotations)."""
    return await service.create_saved_selection(store, current_user, collection_id, body)


@exp_router.patch(_BASE + "/{selection_id}", response_model=SavedSelection)
async def update_saved_selection(collection_id: str, selection_id: str, patch: PatchSavedSelection,
                                 store: SavedSelectionStore = Depends(get_saved_selection_store),
                                 current_user: User = Depends(current_active_user)) -> SavedSelection:
    """Renames a saved selection and/or replaces a live filter's query. Its creator and the collection owner."""
    return await service.update_saved_selection(store, current_user, collection_id, selection_id, patch)


@exp_router.delete(_BASE + "/{selection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_selection(collection_id: str, selection_id: str,
                                 store: SavedSelectionStore = Depends(get_saved_selection_store),
                                 current_user: User = Depends(current_active_user)) -> Response:
    """Deletes a saved selection. Its creator and the collection owner."""
    await service.delete_saved_selection(store, current_user, collection_id, selection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@exp_router.get(_BASE + "/{selection_id}/members", response_model=FixedSelectionMembers)
async def list_fixed_selection_members(collection_id: str, selection_id: str,
                                       store: SavedSelectionStore = Depends(get_saved_selection_store),
                                       spans: AnnotationStore = Depends(get_annotation_store),
                                       current_user: User = Depends(current_active_user)) -> FixedSelectionMembers:
    """The annotations of a fixed selection in the order saved, each unchanged, changed or deleted since."""
    return await service.fixed_members(store, spans, current_user, collection_id, selection_id)


@exp_router.get(_BASE + "/{selection_id}/annotations", response_model=AnnotationPage)
async def list_fixed_selection_annotations(
    collection_id: str, selection_id: str,
    sort: AnnotationSort | None = Query(default=None, description="The row order, default document"),
    descending: bool = Query(default=False, description="Reverse the sort"),
    sort_attribute: str | None = Query(default=None, description="Sort attribute: the attribute whose values order the rows"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    store: SavedSelectionStore = Depends(get_saved_selection_store),
    spans: AnnotationStore = Depends(get_annotation_store),
    attributes: AttributeRepository = Depends(get_attribute_definitions),
    current_user: User = Depends(current_active_user),
) -> AnnotationPage:
    """One page of a fixed selection's annotations that still exist, as concordance rows as they are
    now (every status), in the concordance's orders: exactly its members, never another annotation."""
    return await service.fixed_annotations(store, spans, current_user, collection_id, selection_id, sort=sort,
                                           descending=descending, sort_attribute=sort_attribute, limit=limit,
                                           offset=offset, attributes=attributes)
