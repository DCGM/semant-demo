"""Read aloud API (#350): capabilities, one synthesized segment at a time, the text of one segment
(for the browser's own speech, which needs no provider) and the length of a source (for the
estimate shown before a long playback).

A segment request names its source in one of two exclusive modes:

* ``document`` (canonical source): a range of a document the caller may read (to its end when the
  range has none), optionally in a collection scope. The server reads the text itself under the caller's access,
  checked again for every segment, and answers with the exact range spoken.
* ``text``: a text the page shows (a translation), at most ``MAX_TEXT_CHARS``. The server
  speaks it as given; it reads no document and the text is no claim about one.

Offsets are UTF-16 code units, as in the reader. The answer carries the audio (base64), the
range spoken and where the next segment starts (``next_position``/``next_offset``; both None:
the source is read to its end).
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LANGUAGE_PATTERN = r"^[a-z]{2,3}$"
MAX_TEXT_CHARS = 4000
"""Longest supplied text: the longest translation (#349)."""


class DocumentPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: UUID
    offset: int = Field(ge=0)
    """UTF-16 offset in the chunk's text."""


class DocumentSource(BaseModel):
    """A range of a document, as the reader gives ranges: from ``start`` in the chunk ``chunk_id`` to
    ``end`` (None: the end of the scope), both UTF-16 offsets from that chunk's start; ``end`` may run
    on into the following chunks while their orders are consecutive in the scope. ``position`` is
    where this segment starts (None: ``start``); a playback sends back each answer's
    ``next_position``. With ``collection_id`` only the collection's chunks are read."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["document"] = "document"
    document_id: UUID
    collection_id: UUID | None = None
    chunk_id: UUID | None = None
    """None: the whole document (or the collection's part of it) from its first chunk."""
    start: int = Field(0, ge=0)
    end: int | None = Field(None, ge=0)
    position: DocumentPosition | None = None

    @model_validator(mode="after")
    def _forward(self) -> DocumentSource:
        if self.end is not None and self.end < self.start:
            raise ValueError("The end of the text to read aloud lies before its start")
        if self.chunk_id is None and (self.start or self.end is not None):
            raise ValueError("A whole document is read from its beginning to its end")
        return self


class TextSource(BaseModel):
    """Speak ``text`` from the UTF-16 offset ``offset``."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["text"] = "text"
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    offset: int = Field(0, ge=0)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, text: str) -> str:
        if not text.strip():
            raise ValueError("The text to read aloud is blank")
        return text


SpeechSource = Annotated[DocumentSource | TextSource, Field(discriminator="kind")]


class SpeechSegmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: SpeechSource
    model: str = Field(min_length=1, max_length=200)
    language: str = Field(pattern=LANGUAGE_PATTERN)
    """The spoken language: the player's choice (the document's language or a translation's
    target by default)."""
    voice: str | None = Field(None, min_length=1, max_length=100)
    """None: the language's default voice of the model."""
    source_language: str | None = Field(None, max_length=16)
    """The source's language metadata, when the player had one (telemetry only)."""
    playback_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    """The player's id of this playback; with ``segment_index`` it groups the segments."""
    segment_index: int = Field(0, ge=0, le=100_000)
    """0 for the first segment of a playback, which is shorter for a quick start."""
    playback_rate: float | None = Field(None, gt=0, le=4)
    """The browser's playback speed (telemetry only; never sent to the provider)."""


class SpeechTextRequest(BaseModel):
    """The next segment of a source, as text: what the browser's own speech reads. Nothing is
    synthesized or charged; a document is read under the caller's access, as for audio."""
    model_config = ConfigDict(extra="forbid")
    source: SpeechSource
    segment_index: int = Field(0, ge=0, le=100_000)
    """0 for the first segment of a playback, which is shorter for a quick start."""


class SpeechLengthRequest(BaseModel):
    """A source whose speakable length is asked for, before it is read aloud."""
    model_config = ConfigDict(extra="forbid")
    source: SpeechSource


class SpeechLengthResponse(BaseModel):
    characters: int
    """Characters that would be spoken (as sent to a provider) from the source's position on."""
    complete: bool
    """False: the source is longer than was counted (``characters`` is a lower bound)."""


class DocumentRange(BaseModel):
    """The spoken part of a document, as the reader's ranges: from ``start`` to ``end`` (UTF-16, from
    the start of ``chunk_id``; ``end`` may run on into the following chunks), and the orders of the
    chunks it starts and ends in, so the reader can load them to mark it."""
    chunk_id: UUID
    order: int | None
    start: int
    end: int
    end_order: int | None


class TextRange(BaseModel):
    start: int
    end: int


class SpeechSegmentResponse(BaseModel):
    audio: str | None
    """Base64 audio; None when nothing speakable was left (then ``next`` is None)."""
    media_type: str | None
    model: str
    voice: str
    language: str
    document_range: DocumentRange | None = None
    text_range: TextRange | None = None
    next_position: DocumentPosition | None = None
    """Where the next segment of a document starts; None at the end (or for a text)."""
    next_offset: int | None = None
    """Where the next segment of a text starts (UTF-16); None at the end (or for a document)."""
    characters: int
    """Characters synthesized."""


class SpeechTextResponse(BaseModel):
    text: str
    """The segment as spoken (hyphenation joined, whitespace collapsed); empty at the end."""
    document_range: DocumentRange | None = None
    text_range: TextRange | None = None
    next_position: DocumentPosition | None = None
    next_offset: int | None = None


class SpeechVoice(BaseModel):
    id: str
    label: str


class SpeechLanguage(BaseModel):
    code: str
    voices: list[SpeechVoice]


class SpeechModelInfo(BaseModel):
    id: str
    label: str
    provider: str
    languages: list[SpeechLanguage]
    estimated_usd_per_character: float
    """A typical cost of one spoken character (an estimate from the listed price, not a bill)."""


class SpeechCapabilities(BaseModel):
    default_model: str
    models: list[SpeechModelInfo]
    max_text_chars: int
    available: bool
    """Whether this server can synthesize at all (a provider key is configured)."""
