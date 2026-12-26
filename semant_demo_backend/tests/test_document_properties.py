"""The document properties every document read requests (#1043)."""
from types import SimpleNamespace

from semant_demo.adapters.weaviate import document_properties
from semant_demo.adapters.weaviate.document_properties import DocumentProperties


class FakeClient:
    """A document collection whose declared properties can change; counts the schema reads."""

    def __init__(self, *declared: str):
        self.declared, self.reads = list(declared), 0
        self.collections = SimpleNamespace(get=lambda name: SimpleNamespace(config=SimpleNamespace(get=self._get)))

    async def _get(self, simple: bool):
        self.reads += 1
        return SimpleNamespace(properties=[SimpleNamespace(name=n) for n in self.declared])


async def test_only_declared_model_properties_in_model_order_and_a_later_one_after_the_refresh(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(document_properties.time, "monotonic", lambda: clock[0])
    client = FakeClient("public", "entityIds", "title", "unknown")
    properties = DocumentProperties(client, "Documents")
    assert await properties() == ["title", "public"]  # never entityIds or what the model lacks
    client.declared.append("library")  # e.g. metadata_sync --add-library-property
    clock[0] += document_properties.REFRESH_SECONDS - 1
    assert (await properties(), client.reads) == (["title", "public"], 1)  # reused
    clock[0] += 1
    assert (await properties(), client.reads) == (["library", "title", "public"], 2)  # no restart needed
