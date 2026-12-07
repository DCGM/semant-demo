"""Smoke cases of contextual translation (#349) with the real ``small`` tier: the reply is in the
requested language, text already in it stays as it is, and mixed-language or OCR text is not
turned into a third language. A handful of synthetic sentences, not a translation-quality benchmark.

Marked ``live`` (paid provider calls): never part of ``make check``. Run only when authorized:

    OPENAI_API_KEY=... .venv/bin/python -m pytest -m live tests/test_translation_live.py

Each case is one call of the ``small`` tier (well under a cent at the catalogue's prices).
"""
import os
import re
from pathlib import Path

import pytest

import semant_demo
from semant_demo.adapters.llm.gateway import LlmGateway, ProviderSettings
from semant_demo.adapters.llm.models import ModelCatalog
from semant_demo.features.translation.prompts import translation_messages
from semant_demo.features.translation.service import FEATURE

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY (paid provider calls)"),
]

CZECH_LETTERS = re.compile(r"[ěščřžůĚŠČŘŽŮ]")
GERMAN_WORDS = re.compile(r"\b(der|die|das|und|nicht|ist|wurde|Kirche)\b")
ENGLISH_WORDS = re.compile(r"\b(the|and|was|of|church|wrote)\b", re.IGNORECASE)

CZECH = "Léta Páně 1784 vyhořel kostel svatého Václava a farář Jan Novák psal o tom do kroniky."
GERMAN = "Im Jahre 1784 brannte die Kirche des heiligen Wenzel ab, und der Pfarrer schrieb darüber in die Chronik."


async def translate(text: str, target: str, source_language: str | None) -> str:
    catalog = ModelCatalog.load(Path(semant_demo.__file__).parent / "configs" / "llm_models.yaml")
    llm = LlmGateway(catalog, ProviderSettings(openai_api_key=os.environ["OPENAI_API_KEY"],
                                               openai_base_url=os.environ.get("OPENAI_API_URL") or None))
    async with llm.operation(FEATURE):
        return (await llm.complete(FEATURE, translation_messages(text, target, source_language),
                                   temperature=0.0)).strip()


async def test_czech_asked_for_in_czech_stays_czech():
    reply = await translate(CZECH, "ces", "ces")

    assert CZECH_LETTERS.search(reply) and not ENGLISH_WORDS.search(reply), reply
    assert "Václava" in reply and "1784" in reply, reply


async def test_german_into_czech():
    reply = await translate(GERMAN, "ces", "deu")

    assert CZECH_LETTERS.search(reply) and not GERMAN_WORDS.search(reply) and not ENGLISH_WORDS.search(reply), reply
    assert "1784" in reply, reply


async def test_czech_into_german():
    reply = await translate(CZECH, "deu", "ces")

    assert GERMAN_WORDS.search(reply) and not CZECH_LETTERS.search(reply.replace("Václav", "")), reply


async def test_a_mixed_passage_whose_catalogue_language_is_wrong_comes_out_in_czech_only():
    # Catalogued as German, the passage is Czech with one German sentence.
    reply = await translate(f"{CZECH} {GERMAN}", "ces", "deu")

    assert CZECH_LETTERS.search(reply) and not GERMAN_WORDS.search(reply) and not ENGLISH_WORDS.search(reply), reply


async def test_czech_ocr_text_into_czech_is_not_translated_into_english():
    ocr = "Lèta Pánè 1784 vyhoøel kostel sv. Wáclawa, a faráø Jan Nowák psal o tom do kroni-\nky."
    reply = await translate(ocr, "ces", None)

    assert not ENGLISH_WORDS.search(reply), reply
    assert "1784" in reply and "kostel" in reply, reply
