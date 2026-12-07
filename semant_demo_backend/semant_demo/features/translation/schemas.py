"""Request and response of contextual translation (#349)."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TargetLanguage = Literal["ces", "slk", "eng", "deu", "pol", "fra"]
"""Languages a text can be translated into, as the ISO 639-2/B codes of the documents' ``language``."""

TARGET_LANGUAGE_NAMES: dict[str, str] = {
    "ces": "Czech", "slk": "Slovak", "eng": "English", "deu": "German", "pol": "Polish", "fra": "French",
}
"""The name the model is given for each target language."""

MAX_TRANSLATION_CHARS = 4000
"""Longest text one request translates, in UTF-16 code units (the reader's selection length)."""


class TranslationRequest(BaseModel):
    """A text of a document to translate, named only by where it is: from ``start`` in chunk
    ``chunk_id`` to ``end``, half-open, in UTF-16 code units of that chunk's text; ``end`` may run on
    into the following chunks (ADR 0006, ``documents/selection.py``). ``collection_id``: the
    collection the document is read through, which limits the text to the chunks linked to it;
    without one, the document must be public. The server reads the text itself."""
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    collection_id: UUID | None = None
    chunk_id: UUID
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    target_language: TargetLanguage = "ces"

    @model_validator(mode="after")
    def _not_empty(self) -> "TranslationRequest":
        if self.end <= self.start:
            raise ValueError("The text must end after it starts.")
        return self


class TranslationResponse(BaseModel):
    """The translation of the requested range. The range is echoed (``document_id`` …
    ``end``) so a client can tell which source a late answer belongs to; ``chunk_ids`` are the
    chunks it covers, in document order. ``source_text`` is the text the server read and
    translated; ``source_language`` the document's language from its metadata (None: unknown,
    left to the model). A translation is generated text, not a replacement of the source."""
    document_id: UUID
    collection_id: UUID | None = None
    chunk_id: UUID
    start: int
    end: int
    chunk_ids: list[UUID]
    source_text: str
    source_language: str | None = None
    target_language: TargetLanguage
    translation: str
