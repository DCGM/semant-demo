"""Write the fixture corpus into a test-owned Weaviate store and a test SQL database."""
from __future__ import annotations

from datetime import datetime, timezone
from functools import cache
from uuid import UUID

from fastapi_users.password import PasswordHelper
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from weaviate import WeaviateAsyncClient
from weaviate.classes.data import DataObject
from weaviate.classes.tenants import Tenant

from semant_demo.adapters.sql.tables import create_tables
from semant_demo.adapters.weaviate.documents import POSITION_PROPERTIES, WORD_COUNT
from semant_demo.adapters.weaviate.names import CollectionNames
from semant_demo.features.documents.positions import ChunkPosition, chunk_positions, word_count
from semant_demo.users.models import User
from tests.corpus import Corpus
from tests.fakes import SECOND_VECTOR, fake_embedding, second_embedding
from tests.fixture_profile import phase
from tests.weaviate_store import claim_store

FIXTURE_TIMESTAMP = datetime(2026, 1, 1, tzinfo=timezone.utc)


def position_properties(position: ChunkPosition) -> dict:
    """The ``Chunks`` properties of a chunk's position (#463)."""
    return {name: getattr(position, field) for name, field in POSITION_PROPERTIES.items()}


def corpus_positions(chunks: dict[str, dict]) -> dict[str, ChunkPosition]:
    """The position of every corpus chunk, computed per document in ``order`` by the shared
    calculator, as an import inserts them."""
    by_document: dict[str, list[str]] = {}
    for key, chunk in sorted(chunks.items(), key=lambda item: item[1]["order"]):
        by_document.setdefault(chunk["document"], []).append(key)
    return {key: position for keys in by_document.values()
            for key, position in zip(keys, chunk_positions(chunks[k]["text"] for k in keys))}


async def _insert(client: WeaviateAsyncClient, collection: str, objects: list[DataObject]) -> None:
    with phase(f"seed.insert.{collection}"):
        result = await client.collections.get(collection).data.insert_many(objects)
    if result.has_errors:
        raise RuntimeError(f"Seeding {collection} failed: {result.errors}")


async def seed_weaviate(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus, token: str) -> None:
    """Insert the corpus into the (already created, empty) application collections of a
    test-owned store (``token``, verified first)."""
    with phase("seed.claim"):
        await claim_store(client, token)
    await insert_corpus(client, names, corpus)


async def insert_documents(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus) -> None:
    """Insert the corpus documents into the (already created) documents collection."""
    await _insert(client, names.document_collection_name, [
        DataObject(
            uuid=doc["id"],
            properties=doc["properties"],
            references={"collection": [corpus.collections[c]["id"] for c in doc["collections"]]},
        )
        for doc in corpus.documents.values()
    ])


async def insert_corpus(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus) -> None:
    """Insert the corpus into the (already created, empty) application collections. The
    spans go to the annotation tenants; the legacy ``Span`` collection stays empty. The
    caller has verified that it owns the store (tests: ``seed_weaviate``; the persistent
    local development store: ``tests.local_dev``)."""
    users, collections, tags, chunks = corpus.users, corpus.collections, corpus.tags, corpus.chunks

    await _insert(client, names.user_collection_name, [
        DataObject(uuid=col["id"], properties={
            "name": col["name"],
            "description": col["description"],
            "color": col["color"],
            "owner": users[col["owner"]]["name"],
            "user_id": users[col["owner"]]["id"],
            "shared_with": [users[u]["id"] for u in col["shared_with"]],
            "created_at": FIXTURE_TIMESTAMP,
            "updated_at": FIXTURE_TIMESTAMP,
        })
        for col in collections.values()
    ])
    await _insert(client, names.tag_collection_name, [
        DataObject(
            uuid=tag["id"],
            properties={
                "tag_name": tag["name"],
                "tag_shorthand": tag["shorthand"],
                "tag_color": tag["color"],
                "tag_pictogram": tag["pictogram"],
                "tag_definition": tag["definition"],
                "tag_examples": tag["examples"],
            },
            references={"userCollection": collections[tag["collection"]]["id"]},
        )
        for tag in tags.values()
    ])
    await insert_documents(client, names, corpus)

    positions = corpus_positions(chunks)
    chunk_objects = []
    for key, chunk in chunks.items():
        year = corpus.documents[chunk["document"]]["properties"].get("yearIssued")
        references = {
            "document": corpus.documents[chunk["document"]]["id"],
            names.user_collection_link_name: [collections[c]["id"] for c in chunk["collections"]],
        }
        chunk_objects.append(DataObject(
            uuid=chunk["id"],
            properties={
                "text": chunk["text"],
                "title": chunk["title"],
                "order": chunk["order"],
                "language": "ces",
                "start_page_id": chunk["start_page_id"],
                "from_page": chunk["from_page"],
                "to_page": chunk["to_page"],
                "end_paragraph": True,
                **position_properties(positions[key]),
                WORD_COUNT: word_count(positions[key], chunk["text"]),
                **({"yearIssued": year} if year is not None else {}),
                # derived from the document's public, failing closed (#793)
                "documentPublic": corpus.documents[chunk["document"]]["properties"].get("public") is True,
                **corpus.chunk_classifications.get(key, {}),
                # the vectors inserted below, listed as on the deployed stores since #805
                "haveVector": ["default", SECOND_VECTOR],
            },
            references=references,
            vector={"default": fake_embedding(chunk["text"]), SECOND_VECTOR: second_embedding(chunk["text"])},
        ))
    await _insert(client, names.chunks_collection_name, chunk_objects)

    await seed_annotations(client, names, corpus)


def _span_object(corpus: Corpus, span: dict, *, legacy: bool) -> DataObject:
    tag, chunk = corpus.tags[span["tag"]], corpus.chunks[span["chunk"]]
    properties = {
        "start": span["start"],
        "end": span["end"],
        "type": span["type"],
        **({"reason": span["reason"]} if "reason" in span else {}),
        **({"confidence": span["confidence"]} if "confidence" in span else {}),
    }
    if legacy:
        return DataObject(uuid=span["id"], properties=properties,
                          references={"tag": tag["id"], "text_chunk": chunk["id"]})
    properties |= {"tagId": tag["id"], "chunkId": chunk["id"], "documentId": corpus.documents[chunk["document"]]["id"]}
    return DataObject(uuid=span["id"], properties=properties, references={"text_chunk": chunk["id"]})


def _spans_by_tenant(corpus: Corpus) -> dict[str, list[DataObject]]:
    by_tenant: dict[str, list[DataObject]] = {}
    for span in corpus.spans.values():
        collection = corpus.collections[corpus.tags[span["tag"]]["collection"]]["id"]
        by_tenant.setdefault(str(UUID(collection)), []).append(_span_object(corpus, span, legacy=False))
    return by_tenant


def annotation_tenants(corpus: Corpus) -> set[str]:
    """The annotation tenants ``seed_annotations`` fills."""
    return set(_spans_by_tenant(corpus))


async def seed_annotations(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus) -> None:
    """The corpus spans in the annotation tenants of their tags' collections (#327).
    Creates the tenants that do not exist; existing ones (kept, emptied, by
    ``reset_app_collections``) are reused."""
    by_tenant = _spans_by_tenant(corpus)
    annotations = client.collections.get(names.annotation_collection_name)
    with phase("seed.annotation_tenants"):
        existing = await annotations.tenants.get()
        missing = [Tenant(name=t) for t in by_tenant if t not in existing]
        if missing:
            await annotations.tenants.create(missing)
    for tenant, objects in by_tenant.items():
        with phase("seed.insert.annotations"):
            result = await annotations.with_tenant(tenant).data.insert_many(objects)
        if result.has_errors:
            raise RuntimeError(f"Seeding the annotations of {tenant} failed: {result.errors}")


async def seed_legacy_spans(client: WeaviateAsyncClient, names: CollectionNames, corpus: Corpus) -> None:
    """The corpus spans in the legacy single-tenant ``Span`` collection (migration tests)."""
    await _insert(client, names.span_collection_name,
                  [_span_object(corpus, span, legacy=True) for span in corpus.spans.values()])


@cache
def _password_hash(password: str) -> str:
    # Hashing is deliberately slow; integration tests seed the same users for every test.
    return PasswordHelper().hash(password)


async def seed_users(engine: AsyncEngine, corpus: Corpus) -> None:
    """Create the SQL tables and the corpus users (fixed ids and passwords)."""
    await create_tables(engine)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        session.add_all([
            User(
                id=UUID(user["id"]),
                email=user["email"],
                username=user["username"],
                name=user["name"],
                hashed_password=_password_hash(user["password"]),
                is_active=True,
                is_superuser=user["is_superuser"],
                is_verified=True,
            )
            for user in corpus.users.values()
        ])
        await session.commit()


async def derive_annotations(client: WeaviateAsyncClient, config, corpus: Corpus) -> None:
    """Store the seeded annotations' derived text, positions and contextual vectors (#328) as
    the backend would, with the fake embedder of ``config`` called in-process."""
    import httpx

    from semant_demo.bootstrap import (
        WeaviateRepositories, detect_chunk_positions, detect_enrichment, load_annotation_vector,
    )
    from semant_demo.features.annotations import backfill
    from semant_demo.features.annotations.service import AnnotationStore
    from tests.fake_providers import create_fake_provider_app

    transport = httpx.ASGITransport(app=create_fake_provider_app(corpus))
    vector = load_annotation_vector(config, transport)
    repos = WeaviateRepositories.create(client, config)
    enrichment = await detect_enrichment(client, config, vector)
    repos.spans.sort_keys = enrichment.sort_keys
    repos.documents.positions = await detect_chunk_positions(client, config)
    store = AnnotationStore(collections=repos.user_collections, tags=repos.tags, spans=repos.spans,
                            documents=repos.documents, enrichment=enrichment)
    collections = sorted(UUID(name) for name in await repos.spans.list_tenants())
    result = await backfill.backfill(store, collections, limit=len(corpus.spans) + 1)
    if result.failed or result.remaining_incomplete:
        raise RuntimeError(f"Deriving the seeded annotations failed: {result.as_dict()}")
