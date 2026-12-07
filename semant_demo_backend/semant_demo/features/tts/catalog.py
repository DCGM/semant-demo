"""The speech models, voices and languages the server allows (#350, ``configs/tts_models.yaml``).

The catalog is authoritative: a request names a model, a language and optionally a voice, and
anything not listed together here is refused (:class:`UnsupportedSpeech`, HTTP 422), never
replaced by another model or voice. Which model to fall back to when the chosen one cannot speak
a language is the player's visible choice, made from :meth:`TtsCatalog.capabilities`.

Costs are estimates from the listed prices (OpenRouter reports no cost for a raw-audio
response): a bounded reservation before a segment is synthesized, and the charge after it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, model_validator

ResponseFormat = Literal["mp3", "wav"]
WAV_BYTES_PER_SECOND = 24_000 * 2
"""Gemini's wav: 24 kHz mono 16-bit PCM."""
MP3_BYTES_PER_SECOND = 128_000 / 8
"""Speech mp3 is at most 128 kbit/s: a lower bound of the duration, so an upper one of cost."""
RESERVE_SECONDS_PER_CHARACTER = 0.12
"""A generous upper estimate of speech duration per character (about 8 characters a second)."""


class UnsupportedSpeech(ValueError):
    """The model, language or voice is not an allowed combination (HTTP 422)."""


class TokenPrice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input: PositiveFloat
    output: PositiveFloat
    output_tokens_per_second: PositiveFloat
    input_chars_per_token: PositiveFloat = 4.0


class SpeechPrice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    per_character: PositiveFloat | None = None
    per_token: TokenPrice | None = None

    @model_validator(mode="after")
    def _one_basis(self) -> SpeechPrice:
        if (self.per_character is None) == (self.per_token is None):
            raise ValueError("A speech price has exactly one of per_character and per_token")
        return self

    @property
    def basis(self) -> str:
        return "per_character" if self.per_character is not None else "per_token"

    def cost(self, characters: int, audio_seconds: float) -> float:
        """USD of synthesizing ``characters`` into ``audio_seconds`` of audio."""
        if self.per_character is not None:
            return characters * self.per_character
        token = self.per_token
        assert token is not None
        return (characters / token.input_chars_per_token * token.input
                + audio_seconds * token.output_tokens_per_second * token.output)

    def reservation(self, characters: int) -> float:
        """An upper estimate of the cost of ``characters``, reserved before the call."""
        return self.cost(characters, characters * RESERVE_SECONDS_PER_CHARACTER)


class SpeechModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    provider: str
    response_format: ResponseFormat
    language_option: str | None = None
    """``<provider slug>.<option>`` of OpenRouter's ``provider.options`` naming the language."""
    price: SpeechPrice
    languages: dict[str, list[str]] = Field(min_length=1)

    @model_validator(mode="after")
    def _voices(self) -> SpeechModel:
        if any(not voices for voices in self.languages.values()):
            raise ValueError("Every language of a speech model lists at least one voice")
        if self.language_option is not None and self.language_option.count(".") != 1:
            raise ValueError("language_option is '<provider slug>.<option>'")
        return self

    def audio_seconds(self, audio_bytes: int) -> float:
        per_second = WAV_BYTES_PER_SECOND if self.response_format == "wav" else MP3_BYTES_PER_SECOND
        return audio_bytes / per_second

    def provider_options(self, language: str) -> dict | None:
        """OpenRouter's ``provider`` request field naming ``language``, when the provider takes one."""
        if self.language_option is None:
            return None
        slug, option = self.language_option.split(".")
        return {"options": {slug: {option: language}}}


class Selection(BaseModel):
    """An allowed model, language and voice."""
    model_id: str
    model: SpeechModel
    language: str
    voice: str


class TtsCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default: str
    models: dict[str, SpeechModel] = Field(min_length=1)
    voice_labels: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _default(self) -> TtsCatalog:
        if self.default not in self.models:
            raise ValueError(f"The default speech model {self.default!r} is not in the catalog")
        return self

    @classmethod
    def load(cls, path: str | Path) -> TtsCatalog:
        """Raises ``ValidationError`` for an invalid catalog, ``OSError`` for an unreadable file."""
        return cls.model_validate(yaml.safe_load(Path(path).read_text()))

    def select(self, model_id: str, language: str, voice: str | None = None) -> Selection:
        """The allowed combination; ``voice`` None takes the language's default voice. Raises
        :class:`UnsupportedSpeech` with a message the player can show."""
        model = self.models.get(model_id)
        if model is None:
            raise UnsupportedSpeech(f"The speech model {model_id!r} is not offered.")
        voices = model.languages.get(language)
        if voices is None:
            raise UnsupportedSpeech(f"{model.label} has no voice for the language {language!r}.")
        if voice is None:
            voice = voices[0]
        elif voice not in voices:
            raise UnsupportedSpeech(f"{model.label} has no voice {voice!r} for the language {language!r}.")
        return Selection(model_id=model_id, model=model, language=language, voice=voice)
