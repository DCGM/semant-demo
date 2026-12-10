"""Create, on explicit request, the corpus-wide entity store of #944: ``Entity`` and ``Mention``.

Additive only: creates whichever of the two collections is missing, empty and as
``adapters/weaviate/entities.py`` defines them; never changes, fills or deletes a collection,
and never touches another one. Never runs during a request or at startup: until it has run,
the entity endpoints answer as for a store without entities.

Check (read-only, the default) and apply::

    python -m semant_demo.maintenance.entity_schema
    python -m semant_demo.maintenance.entity_schema --apply --confirm-endpoint HOST:PORT

Repeatable: applying again creates nothing. An existing collection is refused before anything is
created when it lacks one of the properties, declares one differently (type, tokenization,
indexes, text analysis), is multi-tenant or has a vectorizer module: it needs a separate,
reviewed migration. Rollback: delete the two collections (nothing else depends on them), then
restart the application.

Exit code 0 when both collections exist as expected, 1 when a check finds one missing,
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
from semant_demo.adapters.weaviate.names import CollectionNames


class Refused(LookupError):
    """An existing collection differs from the definition; nothing was created."""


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


async def _differences(client: WeaviateAsyncClient, collection: str, properties: tuple[Property, ...]
                       ) -> dict[str, Any]:
    config = await client.collections.get(collection).config.get()
    declared = {p.name: _declared(p) for p in config.properties}
    differences: dict[str, Any] = {}
    for prop in properties:
        expected, actual = _expected(prop), declared.get(prop.name)
        if actual != expected:
            differed = [k for k in expected if actual is None or actual[k] != expected[k]]
            differences[prop.name] = {"expected": {k: expected[k] for k in differed},
                                      "declared": {k: actual[k] for k in differed} if actual else None}
    if config.multi_tenancy_config.enabled:
        differences["multiTenancy"] = {"expected": False, "declared": True}
    vectorizers = {str(getattr(v.vectorizer.vectorizer, "value", v.vectorizer.vectorizer))
                   for v in (config.vector_config or {}).values()}
    legacy = getattr(config.vectorizer, "value", config.vectorizer)
    if vectorizers - {"none"} or legacy not in (None, "none"):
        differences["vectorizer"] = {"expected": "none", "declared": sorted(vectorizers | {str(legacy)})}
    return differences


async def update(client: WeaviateAsyncClient, names: CollectionNames, *, apply: bool) -> dict[str, Any]:
    """The state of the two collections, after creating the missing ones with ``apply``.
    Raises ``Refused`` (nothing created) when an existing one differs from the definition."""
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
    created: list[str] = []
    if apply and missing:
        await create_entity_collections(client, names, only=missing)
        created, missing = missing, [n for n in missing if not await client.collections.exists(n)]
    return {"collections": list(collection_properties(names)), "missing": missing, "created": created}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apply", action="store_true", help="create the missing collections")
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
        return 1 if result["missing"] else 0
    except Refused as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        await client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
