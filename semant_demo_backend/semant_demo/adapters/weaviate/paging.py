"""Reading every object matching a filter, page by page."""
from typing import Any

from weaviate.classes.query import Filter

PAGE_SIZE = 100


async def fetch_all(collection, *, filters=None, page_size: int = PAGE_SIZE, **fetch_kwargs: Any) -> list:
    """All objects of ``collection`` matching ``filters``, read with offset paging.

    The full list is read before returning, so callers that write to the returned objects
    afterwards cannot change the pages being read. ``fetch_kwargs`` (``sort``,
    ``return_properties``, ``return_references``, ...) are passed to ``fetch_objects``.
    Weaviate limits ``offset + limit`` to ``QUERY_MAXIMUM_RESULTS`` (10 000 by default);
    a larger result fails instead of being truncated silently.
    """
    objects: list = []
    while True:
        response = await collection.query.fetch_objects(
            filters=filters, limit=page_size, offset=len(objects), **fetch_kwargs)
        objects.extend(response.objects)
        if len(response.objects) < page_size:
            return objects


async def fetch_all_excluding(collection, *, filters, page_size: int, **fetch_kwargs: Any) -> list:
    """All objects of ``collection`` matching ``filters``, any number of them, in no particular order.

    Reads the first ``page_size`` matches again and again, leaving out by id
    (``by_id().contains_none``) the objects already read, so no query passes
    ``QUERY_MAXIMUM_RESULTS`` (the selection of the embedder, #816). Meant for filters
    matching a bounded set, such as one document's chunks: every query carries the ids read
    so far. Offset paging (``fetch_all``) stops at ``QUERY_MAXIMUM_RESULTS``, and keyset
    paging sorted by ``_id`` took 13 s for the 23,009 chunks of one document on a copy of
    production, against 2.2 s for this (#909). An object written to match meanwhile may be
    included; ``fetch_kwargs`` are passed to ``fetch_objects``. ``page_size`` is at most
    ``config.MAX_QUERY_RESULTS``; it is a parameter so that this module does not import the
    process-wide config (``tests/e2e_server.py`` imports this module before setting the environment
    the config reads).
    """
    objects: list = []
    seen: set = set()
    while True:
        query = filters & Filter.by_id().contains_none(list(seen)) if seen else filters
        response = await collection.query.fetch_objects(filters=query, limit=page_size, **fetch_kwargs)
        new = [obj for obj in response.objects if obj.uuid not in seen]
        objects.extend(new)
        seen.update(obj.uuid for obj in new)
        if len(response.objects) < page_size or not new:
            return objects
