"""Smoke cases of read aloud (#350) against the real OpenRouter speech endpoint: every model of the
catalog speaks one short sentence in each of Czech, German and English it is listed for, with
its default voice, in its configured format; and every catalog voice is still one OpenRouter
lists for its model. Not a speech-quality evaluation: listen to the saved files for that.

Marked ``live`` (paid provider calls): never part of ``make check``. Run only when authorized:

    OPENAI_API_KEY=... .venv/bin/python -m pytest -m live tests/test_tts_live.py

At most 8 synthesis calls of about 60 characters each (well under a cent in all at the listed
prices); the voice check reads OpenRouter's free model list. Set ``TTS_LIVE_AUDIO_DIR`` to keep
the audio for listening.
"""
import os
from pathlib import Path

import httpx
import pytest

from semant_demo.adapters.tts.openrouter import OpenRouterSpeech
from semant_demo.config import Config
from semant_demo.features.tts.catalog import TtsCatalog

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY (paid provider calls)"),
]

CATALOG = TtsCatalog.load(Config().TTS_MODELS_CONFIG)
BASE_URL = os.environ.get("OPENAI_API_URL") or "https://openrouter.ai/api/v1"
SENTENCES = {
    "cs": "Léta Páně 1784 vyhořel kostel svatého Václava.",
    "de": "Im Jahre 1784 brannte die Kirche des heiligen Wenzel ab.",
    "en": "In the year 1784 the church of Saint Wenceslas burned down.",
}
MEDIA_TYPES = {"mp3": {"audio/mpeg", "audio/mp3"}, "wav": {"audio/wav", "audio/x-wav", "audio/wave"},
               "pcm": {"audio/wav"}}  # wrapped by the adapter
CASES = [(model_id, language) for model_id, model in CATALOG.models.items() for language in SENTENCES
         if language in model.languages]


@pytest.mark.parametrize("model_id, language", CASES)
async def test_each_model_speaks_each_listed_language_in_its_format(model_id, language):
    model = CATALOG.models[model_id]
    selection = CATALOG.select(model_id, language)
    speech = OpenRouterSpeech(os.environ["OPENAI_API_KEY"], BASE_URL, 60.0)
    try:
        audio = await speech.synthesize(model_id, SENTENCES[language], selection.voice, model.response_format,
                                        model.provider_options(language), model.sample_rate)
    finally:
        await speech.aclose()

    assert audio.media_type in MEDIA_TYPES[model.response_format], audio.media_type
    seconds = model.audio_seconds(len(audio.audio))
    assert len(audio.audio) > 8_000 and seconds < 30, (len(audio.audio), seconds)
    if folder := os.environ.get("TTS_LIVE_AUDIO_DIR"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / f"{model_id.replace('/', '_')}-{language}.{'mp3' if model.response_format == 'mp3' else 'wav'}").write_bytes(audio.audio)


async def test_every_catalog_voice_is_listed_by_openrouter_for_its_model():
    async with httpx.AsyncClient(timeout=30) as client:
        listed = (await client.get(f"{BASE_URL.rstrip('/')}/models", params={"output_modalities": "speech"})).json()
    voices = {model["id"]: set(model.get("supported_voices") or []) for model in listed["data"]}
    for model_id, model in CATALOG.models.items():
        assert model_id in voices, f"{model_id} is no longer an OpenRouter speech model"
        missing = {voice for names in model.languages.values() for voice in names} - voices[model_id]
        assert not missing, f"{model_id} no longer lists {sorted(missing)}"
