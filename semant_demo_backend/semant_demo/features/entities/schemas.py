"""The read API of identities and their located mentions (#944).

Identities are public, also without any mention; individual mentions and source documents are
those of public documents. Offsets are half-open UTF-16 code units in the anchor chunk's text
(``chunk_id``), as for annotations; ``end`` may exceed the anchor chunk for a mention that
continues in the next chunk.
"""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

MentionOrder = Literal["year_asc", "year_desc"]
"""By the document's ``yearIssued`` (mentions without a year first ascending, last descending), then
by position in its document; mentions of different documents of the same year interleave."""


class EntityItem(BaseModel):
    """An identity: what its source says about it. Any field but ``id`` may be missing."""
    id: UUID
    type: str | None = None
    """E.g. ``person``."""
    name: str | None = None
    aliases: list[str] = []
    description: str | None = None
    birth_year: int | None = None
    death_year: int | None = None
    wikidata_id: str | None = None
    nkcr_id: str | None = None
    peoplegator_id: str | None = None
    mention_count: int | None = None
    """This and the years are of its mentions in all documents, also restricted ones; null in a list
    that was not asked for them."""
    first_year: int | None = None
    """The earliest ``yearIssued`` among the documents of its mentions; null without years."""
    last_year: int | None = None


class EntityList(BaseModel):
    items: list[EntityItem]
    total: int
    """Identities matching the search and filters."""
    offset: int
    limit: int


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


class EntityDocument(EntitySource):
    """A public document mentioning the entity, with the place of its first mention there."""
    chunk_id: UUID
    """The first mention's anchor chunk; ``start`` / ``end`` as in ``MentionItem``."""
    start: int
    end: int


class EntityDocumentPage(BaseModel):
    items: list[EntityDocument]
    total: int
    """Public documents whose identity list has the entity. A document of which no public mention
    is found (a list or flag not updated yet, #994) is counted, but no page shows it (a page may be
    short)."""
    offset: int
    limit: int


class EntityDetail(EntityItem):
    """An identity with statistics of its mentions. ``mention_count`` to ``name_variants`` cover
    all documents, also restricted ones, so they may exceed what the mention list shows."""
    mention_count: int
    document_count: int
    name_variants: list[NameVariant]
    """Spellings, most frequent first (at most ``VARIANT_LIMIT``)."""
    top_sources: list[EntitySource]
    """The public documents with the most mentions (at most ``SOURCE_LIMIT``)."""
    complete: bool
    """False when the documents or spellings exceeded what one read counts (lower bounds then), or
    ``top_sources`` may lack public documents."""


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
    """The linked identity; None for an unresolved mention or an identity that no longer exists."""
    entity_type: str | None = None
    """The type from detection, also for unresolved mentions."""
    document_id: UUID
    chunk_id: UUID
    """The anchor chunk: where the mention starts."""
    start: int
    end: int
    document_start_char: int | None = None
    """``start`` / ``end`` from the document start (UTF-16, half-open), as for annotations."""
    document_end_char: int | None = None
    document_start_word: int | None = None
    """The words the mention overlaps, from the document start (half-open), as for annotations."""
    document_end_word: int | None = None
    text: str
    """The mention as it appears (OCR spelling): exactly what ``start`` / ``end`` select."""
    left_context: str
    right_context: str
    year_issued: int | None = None
    confidence: float | None = None
    """Only when the source provides one; not a probability."""
    document: MentionDocument | None = None
    """The document's bibliographic data (entity mention lists only)."""


class MentionPage(BaseModel):
    items: list[MentionItem]
    total: int
    """Mentions flagged as in public documents. Until the flags follow visibility changes (#994) it
    may include mentions of documents that are no longer public, and rows that cannot be located,
    which no page shows (a page may be short)."""
    offset: int
    limit: int
