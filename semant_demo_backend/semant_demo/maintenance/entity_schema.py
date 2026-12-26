"""Create, on explicit request, the corpus-wide entity store: the collections ``Entity`` and
``Mention`` (#944), the import record ``EntityImport`` (#945) and the property ``entityIds`` of
``Documents`` and ``Chunks`` (#995).

Additive only: creates whichever of the three collections is missing, empty and as
``adapters/weaviate/entities.py`` defines them, and declares ``entityIds``
(``adapters/weaviate/entity_lists.py``) where it is missing, without values. Never changes, fills
or deletes anything that exists. Never runs during a request or at startup: until it has run,
the entity endpoints answer as for a store without entities. No restart is needed afterwards:
the application checks for ``Entity`` and ``Mention`` on every entity request until both exist, then
keeps them as present (so deleting them again, the rollback, needs a restart).

Check (read-only, the default) and apply::

    python -m semant_demo.maintenance.entity_schema
    python -m semant_demo.maintenance.entity_schema --apply --confirm-endpoint HOST:PORT

Repeatable: applying again creates nothing. Refused before anything is created: an existing
``Entity``, ``Mention`` or ``EntityImport`` that lacks one of the properties, declares one differently (type,
tokenization, indexes, text analysis), is multi-tenant or has a vectorizer module; ``entityIds``
declared differently (each needs a separate, reviewed migration); and a store without
``Documents`` or ``Chunks``. Rollback: ``docs/DATA_MAINTENANCE.md``.

Exit code 0 when everything exists as expected, 1 when a check finds something missing,
2 when refused.
"""
import argparse
import asyncio
import json
import sys
from typing import Any

from weaviate import WeaviateAsyncClient
from weaviate.classes.config import Property

from semant_demo.adapters.weaviate.document_cleanup import resolve_collection
from semant_demo.adapters.weaviate.entities import collection_properties, create_entity_collections
from semant_demo.adapters.weaviate.entities import entity_ids_property
from semant_demo.adapters.weaviate.entity_lists import add_property
from semant_demo.adapters.weaviate.names import CollectionNames


class Refused(LookupError):
    """What exists differs from the definition; nothing was created."""


def _expected(prop: Property) -> dict[str, Any]:
    """How Weaviate reports ``prop`` once declared, its defaults filled in."""
    text = prop.dataType.value in ("text", "text[]")
    analyzer = prop.textAnalyzer
    stopwords = analyzer.stopwordPreset if analyzer else None
    return {
        "type": prop.dataType.value,
        "tokenization": (prop.tokenization.value if prop.tokenization else "word") if text else None,
        "filterable": prop.indexFilterable is not False,
        "searchable": text and prop.indexSearchable is not False,
        "range": bool(prop.indexRangeFilters),
        "asciiFold": bool(analyzer and analyzer.asciiFold),
        "stopwords": str(getattr(stopwords, "value", stopwords)) if stopwords else None,
    }


def _declared(prop: Any) -> dict[str, Any]:
    """The same of a property of a collection's configuration."""
    analyzer = prop.text_analyzer
    return {
        "type": prop.data_type.value,
        "tokenization": prop.tokenization.value if prop.tokenization else None,
        "filterable": bool(prop.index_filterable),
        "searchable": bool(prop.index_searchable),
        "range": bool(prop.index_range_filters),
        "asciiFold": bool(analyzer and analyzer.ascii_fold),
        "stopwords": analyzer.stopword_preset if analyzer else None,
    }


def _property_differences(config: Any, properties: tuple[Property, ...]) -> dict[str, Any]:
    declared = {p.name: _declared(p) for p in config.properties}
    differences: dict[str, Any] = {}
    for prop in properties:
        expected, actual = _expected(prop), declared.get(prop.name)
        if actual != expected:
            differed = [k for k in expected if actual is None or actual[k] != expected[k]]
            differences[prop.name] = {"expected": {k: expected[k] for k in differed},
                                      "declared": {k: actual[k] for k in differed} if actual else None}
    return differences


async def property_differences(client: WeaviateAsyncClient, collection: str, properties: tuple[Property, ...]
                               ) -> dict[str, Any]:
    """Those of ``properties`` that the collection lacks (``declared`` None) or declares differently."""
    return _property_differences(await client.collections.get(collection).config.get(), properties)


async def _differences(client: WeaviateAsyncClient, collection: str, properties: tuple[Property, ...]
                       ) -> dict[str, Any]:
    config = await client.collections.get(collection).config.get()
    differences = _property_differences(config, properties)
    if config.multi_tenancy_config.enabled:
        differences["multiTenancy"] = {"expected": False, "declared": True}
    vectorizers = {str(getattr(v.vectorizer.vectorizer, "value", v.vectorizer.vectorizer))
                   for v in (config.vector_config or {}).values()}
    legacy = getattr(config.vectorizer, "value", config.vectorizer)
    if vectorizers - {"none"} or legacy not in (None, "none"):
        differences["vectorizer"] = {"expected": "none", "declared": sorted(vectorizers | {str(legacy)})}
    return differences


async def _undeclared(client: WeaviateAsyncClient, names: CollectionNames) -> list[str]:
    """Which of ``Documents`` and ``Chunks`` (aliases resolved) do not declare ``entityIds``."""
    undeclared = []
    for name in (names.document_collection_name, names.chunks_collection_name):
        collection = await resolve_collection(client, name)
        if not await client.collections.exists(collection):
            raise Refused(f"Collection {collection} does not exist. Nothing was created")
        prop = entity_ids_property()
        difference = (await property_differences(client, collection, (prop,))).get(prop.name)
        if difference and difference["declared"] is not None:
            raise Refused(f"{collection}.{prop.name} is declared differently ({json.dumps(difference)}); "
                          "this needs a separate, reviewed migration. Nothing was created")
        if difference:
            undeclared.append(collection)
    return undeclared


async def update(client: WeaviateAsyncClient, names: CollectionNames, *, apply: bool) -> dict[str, Any]:
    """The state of the entity collections and of ``entityIds``, after creating what is missing with
    ``apply``. Raises ``Refused`` (nothing created) when something existing differs from the
    definition."""
    missing: list[str] = []
    for name, properties in collection_properties(names).items():
        collection = await resolve_collection(client, name)
        if not await client.collections.exists(collection):
            missing.append(name)
            continue
        differences = await _differences(client, collection, properties)
        if differences:
            raise Refused(f"{collection} exists but differs from the entity store of #944 "
                          f"({json.dumps(differences)}); this needs a separate, reviewed migration. "
                          "Nothing was created")
    undeclared = await _undeclared(client, names)
    created: list[str] = []
    added: list[str] = []
    if apply and missing:
        await create_entity_collections(client, names, only=missing)
        created, missing = missing, [n for n in missing if not await client.collections.exists(n)]
    if apply and undeclared:
        for collection in undeclared:
            await add_property(client, collection)
        left = await _undeclared(client, names)
        added, undeclared = [c for c in undeclared if c not in left], left
    return {"collections": list(collection_properties(names)), "missing": missing, "created": created,
            "entity_ids_missing": undeclared, "entity_ids_added": added}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apply", action="store_true", help="create the missing collections and properties")
    p.add_argument("--confirm-endpoint", metavar="HOST:PORT", help="with --apply: the configured Weaviate endpoint")
    return p


async def _main(argv: list[str]) -> int:
    from semant_demo.adapters.weaviate.client import connect_weaviate
    from semant_demo.config import Config

    args = _parser().parse_args(argv)
    config = Config()
    endpoint = f"{config.WEAVIATE_HOST}:{config.WEAVIATE_REST_PORT}"
    if args.apply and args.confirm_endpoint != endpoint:
        print(f"Refusing to apply: configured endpoint {endpoint}, --confirm-endpoint {args.confirm_endpoint}",
              file=sys.stderr)
        return 2
    print(f"Weaviate endpoint: {endpoint}", file=sys.stderr)
    client = await connect_weaviate(config)
    try:
        result = await update(client, config.collectionNames, apply=args.apply)
        print(json.dumps(result, indent=2))
        return 1 if result["missing"] or result["entity_ids_missing"] else 0
    except Refused as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        await client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
