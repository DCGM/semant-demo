"""Request and response of text translation (#349)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TargetLanguage = Literal["ces", "slk", "eng", "deu", "pol", "fra"]
"""Languages a text can be translated into, as the ISO 639-2/B codes of the documents' ``language``."""

TARGET_LANGUAGE_NAMES: dict[str, str] = {
    "ces": "Czech", "slk": "Slovak", "eng": "English", "deu": "German", "pol": "Polish", "fra": "French",
}
"""The name the model is given for each target language."""

MAX_TRANSLATION_CHARS = 4000
"""Longest text one request translates (the frontend counts UTF-16 code units, never fewer)."""


class TranslationRequest(BaseModel):
    """A text to translate, as the calling page shows it to the user: a reader selection, a passage of
    a search result or of the public document view. The page sends only text the user can already
    read; this API reads no document. ``source_language_hint``: an ISO 639 code such as a document's
    catalogue language, weak context only (the passage may be in another language or in several)."""
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TRANSLATION_CHARS)
    target_language: TargetLanguage
    source_language_hint: str | None = Field(default=None, pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")

    @field_validator("text")
    @classmethod
    def _has_text(cls, text: str) -> str:
        if not text.strip():
            raise ValueError("The text holds nothing to translate.")
        return text


class TranslationResponse(BaseModel):
    """The translation, in ``target_language``: generated text, not a replacement of the source."""
    target_language: TargetLanguage
    translation: str
