"""Annotation-set discussion against real Weaviate (#978): a mixed set is read by id through the
repositories (a cross-chunk annotation with Unicode text, a seeded annotation whose text is not
derived yet, an id that is no annotation), the provider is a deterministic fake (no paid calls)."""
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from semant_demo.adapters.weaviate.spans import SpanRepository
from semant_demo.adapters.weaviate.tags import TagRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.features.annotations import service
from semant_demo.features.annotations.enrichment import Enrichment
from semant_demo.features.annotations.schemas import PostSpan, SpanType
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.routes.dependencies import get_annotation_chat
from tests.fakes import FakeStreamingChat

pytestmark = pytest.mark.integration


@pytest.fixture
def store(seeded_store, collection_names, documents) -> AnnotationStore:
    spans = SpanRepository(seeded_store, collection_names)
    return AnnotationStore(collections=UserCollectionRepository(seeded_store, collection_names, spans),
                           tags=TagRepository(seeded_store, collection_names, spans), spans=spans,
                           documents=documents, enrichment=Enrichment(derived=True))


@pytest.fixture
def chat(api_app):
    provider = FakeStreamingChat(["Both [A1]", " and [A9]."])
    api_app.dependency_overrides[get_annotation_chat] = lambda: provider
    return provider


async def test_a_mixed_set_is_read_reported_and_labeled(store, ids, corpus, api_client, login, chat):
    owner = SimpleNamespace(id=UUID(ids.user["owner"]), is_superuser=False)
    first = corpus.chunks["chronicle_1"]["text"]
    created = await service.create_span(store, owner, PostSpan(
        chunkId=ids.chunk["chronicle_1"], tagId=ids.tag["person"], start=80, end=len(first) + 8, type=SpanType.pos))
    cross = UUID(created.id)
    stored = await store.spans.read_row(UUID(ids.col["chronicles"]), cross)
    assert stored.text and any(ord(c) > 127 for c in stored.text)  # Czech text across two chunks
    seeded = ids.span["novak_manual"]  # stored without derived text
    body = {"collection_id": ids.col["chronicles"], "scope": "selection", "seed": 1,
            "annotation_ids": [str(cross), seeded, str(uuid4())],
            "messages": [{"role": "user", "content": "Co mají společného?"}]}

    response = await api_client.post("/api/ai/discuss_annotations", headers=await login("annotator"), json=body)

    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events[0]["coverage"] == {"requested": 3, "used": 1, "method": "all", "missing": 1, "unavailable": 1,
                                    "clipped": 0}
    assert events[0]["sources"] == [{"label": "A1", "annotation_id": str(cross)}]
    assert events[-2]["citations"] == {"cited": ["A1"], "dropped": 1} and events[-1] == {"done": True}
    # The computed statistics (#979), counted from the rows read, are the facets of the same (readable) ids.
    facts = {f["facet"]: f for f in events[-2]["facts"]}
    counted = await api_client.post(f"/api/user_collections/{ids.col['chronicles']}/annotations/facets",
                                    headers=await login("annotator"),
                                    json={"annotation_ids": [str(cross)], "types": ["pos", "auto", "neg"],
                                          "self_exclusion": False, "facets": list(facts)})
    assert counted.status_code == 200, counted.text
    for facet in counted.json()["facets"]:
        fact = facts[facet["facet"]]
        if facet["facet"].startswith("attribute:"):  # accepted applicable values only (#334)
            assert fact["total"] == facet["eligible"]
            assert {v["value"]: v["count"] for v in fact["values"] if not v["missing"]} == \
                {v["value"]: v["count"] - v["inapplicable"] for v in facet["values"]}
            continue
        assert fact["total"] == facet["total"] == 1
        assert {v["value"]: v["count"] for v in fact["values"] if not v["missing"]} == \
            {v["value"]: v["count"] for v in facet["values"]}
    assert facts["tag"]["values"][0]["count"] == 1 and facts["type"]["values"][0]["label"] == "confirmed"
    instructions, turns = chat.calls[0]
    assert f"<<<{stored.text}>>>" in instructions
    assert 'document: "Kronika obce Lhota"' in instructions
    assert "<counts>\nCOMPUTED STATISTICS (exact, over all 1 readable annotations" in instructions
    assert turns == [{"role": "user", "content": "Co mají společného?"}]


async def test_an_outsider_reads_nothing(ids, api_client, login, chat):
    body = {"collection_id": ids.col["chronicles"], "scope": "selection", "annotation_ids": [ids.span["novak_manual"]],
            "messages": [{"role": "user", "content": "?"}]}
    response = await api_client.post("/api/ai/discuss_annotations", headers=await login("outsider"), json=body)
    assert response.status_code == 404
    assert chat.calls == []
