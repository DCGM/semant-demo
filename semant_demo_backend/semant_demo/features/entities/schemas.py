"""The read API of entities and their located mentions (#944).

Every count and list covers mentions in public documents only. An entity is listed and readable
only while it has such a mention; a merged entity id answers with the entity it was merged into.
Offsets are half-open UTF-16 code units in the anchor chunk's text (``chunk_id``), as for
annotations; ``end`` may exceed the anchor chunk for a mention that continues in the next chunk.
"""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

EntitySort = Literal["mentions", "name"]
"""``mentions``: most mentions first; ``name``: by name (Czech collation)."""

MentionOrder = Literal["year_asc", "year_desc"]
"""By the document's ``yearIssued``, then by position in its document (``docStart``, ``start``);
mentions of different documents of the same year interleave."""


class EntityListItem(BaseModel):
    id: UUID
    type: str | None = None
    name: str | None = None
    aliases: list[str] = []
    wikidata_id: str | None = None
    nkcr_id: str | None = None
    peoplegator_id: str | None = None
    mention_count: int
    """Mentions in public documents, also those of entities merged into this one."""
    document_count: int
    """Public documents with such a mention."""


class EntityList(BaseModel):
    items: list[EntityListItem]
    total: int
    """Entities with a mention in a public document (of the requested type); until the import's
    audit lowers stale flags, an upper bound (a page may be short)."""
    offset: int
    limit: int
    complete: bool
    """False when the store holds more entities with mentions than one listing reads (a lower
    bound then); not expected for the test data."""


class NameVariant(BaseModel):
    text: str
    """A spelling of the entity as it appears in the documents (OCR text)."""
    count: int


class EntitySource(BaseModel):
    """A public document mentioning the entity."""
    document_id: UUID
    title: str | None = None
    library: str | None = None
    year_issued: int | None = None
    mention_count: int


class EntityDetail(BaseModel):
    id: UUID
    """The entity's id; the target's when a merged id was requested."""
    type: str | None = None
    name: str | None = None
    aliases: list[str] = []
    wikidata_id: str | None = None
    nkcr_id: str | None = None
    peoplegator_id: str | None = None
    attributes: dict[str, int] = {}
    """E.g. ``birthYear`` / ``deathYear`` when an external record has them."""
    status: str | None = None
    """``automatic`` / ``verified``: the identity as a whole."""
    merged_ids: list[UUID] = []
    """Ids of entities merged into this one; they answer with this entity."""
    mention_count: int
    document_count: int
    first_year: int | None = None
    """The earliest ``yearIssued`` among the documents of its mentions; None without years."""
    last_year: int | None = None
    name_variants: list[NameVariant]
    """Spellings, most frequent first (at most ``VARIANT_LIMIT``)."""
    top_sources: list[EntitySource]
    """The documents with the most mentions (at most ``SOURCE_LIMIT``)."""
    complete: bool
    """False when the documents or spellings exceeded what one read counts (lower bounds then)."""


class EntityRef(BaseModel):
    id: UUID
    name: str | None = None
    type: str | None = None


class MentionDocument(BaseModel):
    id: UUID
    title: str | None = None
    library: str | None = None
    year_issued: int | None = None


class MentionItem(BaseModel):
    id: UUID
    entity: EntityRef | None = None
    """The linked entity (merges resolved); None for an unresolved mention, a rejected link or an
    entity that no longer exists."""
    entity_type: str | None = None
    """The type from detection, also for unresolved mentions."""
    document_id: UUID
    chunk_id: UUID
    """The anchor chunk: where the mention starts."""
    start: int
    end: int
    doc_start: int | None = None
    """``start`` / ``end`` from the document start, when the writer derived them."""
    doc_end: int | None = None
    text: str
    """The mention as it appears (OCR spelling): exactly what ``start`` / ``end`` select."""
    left_context: str
    right_context: str
    year_issued: int | None = None
    link_state: str | None = None
    """``automatic`` / ``manual`` / ``verified`` / ``rejected``."""
    confidence: float | None = None
    """Only when the source provides one; not a probability."""
    origin: str | None = None
    """``model`` / ``person``."""
    document: MentionDocument | None = None
    """The document's bibliographic data (entity mention lists only)."""


class MentionPage(BaseModel):
    items: list[MentionItem]
    total: int
    """Mentions flagged public. Until the import's audit lowers stale flags (#945) it may include
    mentions of documents that are no longer public, which no page shows (a page may be short),
    and rows that cannot be located (left out)."""
    offset: int
    limit: int
