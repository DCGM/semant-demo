"""OpenRouter's speech endpoint (#350): ``POST {OPENAI_API_URL}/audio/speech``.

OpenAI-compatible: ``model``, ``input``, ``voice``, ``response_format``, plus OpenRouter's
``provider`` field (a language option of some providers). The response is the raw audio
(``Content-Type`` its media type) and the ``X-Generation-Id`` header; it reports no usage or
cost. Speech is not a chat completion, so it is not sent through the LLM gateway; it reuses its
credentials and endpoint (``OPENAI_API_KEY``, ``OPENAI_API_URL``).

Errors carry no provider text: a provider message may echo the request (the text) or the key.
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

MAX_AUDIO_BYTES = 20 * 1024 * 1024
"""Longest audio accepted for one segment; far above a segment's few hundred characters."""


class SpeechNotConfigured(RuntimeError):
    """No provider key: refused before any request (HTTP 502, as the LLM gateway's)."""


class SpeechProviderError(RuntimeError):
    """The provider did not return audio. ``status`` is its HTTP status (None: no answer, e.g. a
    timeout); the message is server-authored."""

    def __init__(self, message: str, status: int | None = None, generation_id: str | None = None):
        super().__init__(message)
        self.status = status
        self.generation_id = generation_id


@dataclass(frozen=True)
class SpeechAudio:
    audio: bytes
    media_type: str
    generation_id: str | None


class OpenRouterSpeech:
    """Application-scoped. ``transport`` replaces the network (tests and the local profile use
    the fake providers)."""

    def __init__(self, api_key: str, base_url: str | None, timeout_seconds: float,
                 transport: httpx.AsyncBaseTransport | None = None):
        self._api_key = api_key
        self._url = (base_url or "https://openrouter.ai/api/v1").rstrip("/") + "/audio/speech"
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    async def synthesize(self, model: str, text: str, voice: str, response_format: str,
                         provider: dict | None = None) -> SpeechAudio:
        """``text`` spoken by ``voice``. Raises :class:`SpeechNotConfigured` without a key and
        :class:`SpeechProviderError` when no audio comes back."""
        if not self._api_key:
            raise SpeechNotConfigured("Read aloud is not configured on this server (no provider key).")
        body: dict = {"model": model, "input": text, "voice": voice, "response_format": response_format}
        if provider:
            body["provider"] = provider
        try:
            response = await self._client.post(self._url, json=body,
                                               headers={"Authorization": f"Bearer {self._api_key}"})
        except httpx.TimeoutException as e:
            raise SpeechProviderError("The speech provider did not answer in time.") from e
        except httpx.HTTPError as e:
            raise SpeechProviderError("The speech provider could not be reached.") from e
        generation_id = response.headers.get("x-generation-id")
        media_type = response.headers.get("content-type", "").split(";")[0].strip()
        if response.status_code != 200:
            raise SpeechProviderError("The speech provider refused the request.", response.status_code, generation_id)
        if not media_type.startswith("audio/") or not response.content:
            raise SpeechProviderError("The speech provider returned no audio.", response.status_code, generation_id)
        if len(response.content) > MAX_AUDIO_BYTES:
            raise SpeechProviderError("The speech provider returned too much audio.", response.status_code,
                                      generation_id)
        return SpeechAudio(response.content, media_type, generation_id)

    async def aclose(self) -> None:
        await self._client.aclose()
