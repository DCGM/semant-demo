"""The ``Documents`` properties a document read returns (#1043).

Every read that builds a ``Document`` names its properties: the fields of the model that the
store's document collection declares. Reading all stored properties would also transfer those the
model drops, such as ``entityIds`` (#995), which holds hundreds of identities for a volume. Weaviate
1.40 refuses a query naming a property the schema lacks (1.34 ignored it), and stores differ
(#312), so the declared ones are read from the schema.
"""
import time

from weaviate import WeaviateAsyncClient

from semant_demo.features.documents.schemas import Document

DOCUMENT_PROPERTIES = [name for name in Document.model_fields if name != "id"]

REFRESH_SECONDS = 60.0
"""How long the declared properties are reused before the schema is read again: a property declared
while the application runs (e.g. ``metadata_sync --add-library-property``) is returned within this
time, without a restart."""


class DocumentProperties:
    """``DOCUMENT_PROPERTIES`` that the document collection declares, in model order; read from the
    schema at most once per ``REFRESH_SECONDS``."""

    def __init__(self, client: WeaviateAsyncClient, collection: str):
        self._client = client
        self._collection = collection
        self._declared: list[str] | None = None
        self._read_at = 0.0

    async def __call__(self) -> list[str]:
        now = time.monotonic()
        if self._declared is None or now - self._read_at >= REFRESH_SECONDS:
            config = await self._client.collections.get(self._collection).config.get(simple=True)
            stored = {p.name for p in config.properties}
            self._declared, self._read_at = [name for name in DOCUMENT_PROPERTIES if name in stored], now
        return self._declared
