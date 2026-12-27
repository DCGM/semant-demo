"""HTTP routes of identities and their located mentions (#944); the rules live in ``service.py``."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from semant_demo.adapters.weaviate.criteria import UnavailableFilter
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.entities import EntityFilter, EntityRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.features.documents.criteria import MAX_FILTER_VALUES
from semant_demo.features.entities import service
from semant_demo.features.entities.schemas import (
    EntityDetail, EntityDocumentPage, EntityList, MentionOrder, MentionPage)
from semant_demo.routes.dependencies import get_documents, get_entities, get_user_collections

exp_router = APIRouter()


@exp_router.get("/api/entities", response_model=EntityList)
async def list_entities(q: str = Query(default="", max_length=200,
                                       description="words of the name, an alias or the description"),
                        type: str | None = Query(default=None, description="e.g. person; all types without it"),
                        prefix: bool = Query(default=False, description="search while typing: the last word of q may "
                                                                        "be the beginning of a word"),
                        ids: list[UUID] = Query(default=[], max_length=MAX_FILTER_VALUES,
                                                description="only these identities; all without it"),
                        figures: bool = Query(default=False, description="with the number and years of the mentions"),
                        birth_year_min: int | None = None, birth_year_max: int | None = None,
                        death_year_min: int | None = None, death_year_max: int | None = None,
                        limit: int = Query(default=50, ge=1, le=200),
                        offset: int = Query(default=0, ge=0),
                        entities: EntityRepository = Depends(get_entities)) -> EntityList:
    """
    Identities, also those without mentions, by name. With ``q``, those with every word of it in
    the name, an alias or the description (whole words, ignoring case and diacritics), most
    relevant first; its first 1,000 results can be paged through. The year ranges are inclusive;
    an identity whose year is not known matches none.

    With ``prefix`` the last word of ``q`` (a single one from two letters) also finds names and
    aliases (not descriptions) with a word that begins with it; they follow the whole-word matches, by name.
    ``ids`` reads the given identities, e.g. to name those of a saved filter; an id that does not
    exist is left out. ``figures`` adds ``mention_count``, ``first_year`` and ``last_year``, over
    all documents of the corpus.
    """
    words = service.search_words(q)
    selected = EntityFilter(
        type=type, words=words, prefix=prefix and service.begins(words), ids=tuple(ids), birth_year_min=birth_year_min, birth_year_max=birth_year_max,
        death_year_min=death_year_min, death_year_max=death_year_max)
    return await service.list_entities(entities, selected, offset, limit, figures=figures)


@exp_router.get("/api/entities/{entity_id}", response_model=EntityDetail)
async def read_entity(entity_id: str, entities: EntityRepository = Depends(get_entities),
                      documents: DocumentRepository = Depends(get_documents)) -> EntityDetail:
    """
    The identity and a summary of its mentions: counts, first and last year and name variants
    over all documents, and the public documents with most mentions. 404 for an unknown identity.
    """
    return await service.read_entity(entities, documents, entity_id)


@exp_router.get("/api/entities/{entity_id}/mentions", response_model=MentionPage)
async def entity_mentions(entity_id: str, order: MentionOrder = Query(default="year_asc"),
                          limit: int = Query(default=50, ge=1, le=200),
                          offset: int = Query(default=0, ge=0),
                          entities: EntityRepository = Depends(get_entities),
                          documents: DocumentRepository = Depends(get_documents)) -> MentionPage:
    """
    The identity's mentions in public documents with their document, date and context, by the
    document's year; empty when there are none. 404 for an unknown identity.
    """
    return await service.entity_mentions(entities, documents, entity_id, order, offset, limit)


@exp_router.get("/api/entities/{entity_id}/documents", response_model=EntityDocumentPage)
async def entity_documents(entity_id: str, limit: int = Query(default=50, ge=1, le=200),
                           offset: int = Query(default=0, ge=0),
                           entities: EntityRepository = Depends(get_entities),
                           documents: DocumentRepository = Depends(get_documents)) -> EntityDocumentPage:
    """
    The public documents mentioning the identity, each once, with the number of its mentions and
    the place of the first, by year (documents without one first) and title; empty when there are
    none. 404 for an unknown identity, 422 when this corpus database has no identity lists.
    """
    try:
        return await service.entity_documents(entities, documents, entity_id, offset, limit)
    except UnavailableFilter as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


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
    return await service.document_mentions(entities, documents, collections, document_id, offset, limit)
