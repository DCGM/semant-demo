"""HTTP routes of entities and their located mentions (#944); the rules live in ``service.py``."""
from fastapi import APIRouter, Depends, Query

from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import EntityRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.config import MAX_QUERY_RESULTS
from semant_demo.core.errors import InvalidRequestError
from semant_demo.features.entities import service
from semant_demo.features.entities.schemas import EntityDetail, EntityList, EntitySort, MentionOrder, MentionPage
from semant_demo.routes.dependencies import get_documents, get_entities, get_user_collections

exp_router = APIRouter()


def _within_query_window(offset: int, limit: int) -> None:
    """Weaviate reads at most ``MAX_QUERY_RESULTS`` objects past the start of a sorted list."""
    if offset + limit > MAX_QUERY_RESULTS:
        raise InvalidRequestError(f"offset + limit may be at most {MAX_QUERY_RESULTS}")


@exp_router.get("/api/entities", response_model=EntityList)
async def list_entities(type: str | None = Query(default=None, description="e.g. person; all types without it"),
                        sort: EntitySort = Query(default="mentions"),
                        limit: int = Query(default=50, ge=1, le=200),
                        offset: int = Query(default=0, ge=0),
                        entities: EntityRepository = Depends(get_entities),
                        documents: DocumentRepository = Depends(get_documents)) -> EntityList:
    """
    Entities with their mention and document counts, by mentions (most first) or by name. Lists
    only entities with a mention in a public document; counts cover those mentions only.
    """
    return await service.list_entities(entities, documents, type, sort, offset, limit)


@exp_router.get("/api/entities/{entity_id}", response_model=EntityDetail)
async def read_entity(entity_id: str, entities: EntityRepository = Depends(get_entities),
                      documents: DocumentRepository = Depends(get_documents)) -> EntityDetail:
    """
    The entity, its external ids and a summary of its mentions: counts, first and last year,
    name variants and the documents with most mentions. A merged id answers with the entity it
    was merged into. 404 for an unknown entity or one without a mention in a public document.
    """
    return await service.read_entity(entities, documents, entity_id)


@exp_router.get("/api/entities/{entity_id}/mentions", response_model=MentionPage)
async def entity_mentions(entity_id: str, order: MentionOrder = Query(default="year_asc"),
                          limit: int = Query(default=50, ge=1, le=200),
                          offset: int = Query(default=0, ge=0),
                          entities: EntityRepository = Depends(get_entities),
                          documents: DocumentRepository = Depends(get_documents)) -> MentionPage:
    """
    The entity's mentions with their document, date and context, by the document's year.
    404 as for the entity.
    """
    _within_query_window(offset, limit)
    return await service.entity_mentions(entities, documents, entity_id, order, offset, limit)


@exp_router.get("/api/documents/{document_id}/mentions", response_model=MentionPage)
async def document_mentions(document_id: str, limit: int = Query(default=500, ge=1, le=1000),
                            offset: int = Query(default=0, ge=0),
                            entities: EntityRepository = Depends(get_entities),
                            documents: DocumentRepository = Depends(get_documents),
                            collections: UserCollectionRepository = Depends(get_user_collections)) -> MentionPage:
    """
    The mentions of one public document by position, linked or not, for the reader. 404 for a
    document that is not public or does not exist.
    """
    _within_query_window(offset, limit)
    return await service.document_mentions(entities, documents, collections, document_id, offset, limit)
