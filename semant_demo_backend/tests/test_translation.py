"""Text translation (features/translation, #349) with a fake LLM: the text the page sends is
translated into the requested language, with the source language only as a hint; invalid requests
are refused before any model call; through the application, the route's statuses for signed-in and
anonymous callers, the fake provider's translation and the daily allowance."""
import pytest
from pydantic import ValidationError

from semant_demo.adapters.llm.usage import LlmInputTooLarge
from semant_demo.features.summarization.service import SafeLlmFailure
from semant_demo.features.translation import service
from semant_demo.features.translation.prompts import TRANSLATION_REQUEST, translation_messages
from semant_demo.features.translation.schemas import MAX_TRANSLATION_CHARS, TranslationRequest
from tests.fakes import FakeLlm
from tests.test_quota.test_ai_routes import ai, assert_refused  # noqa: F401 (the ``ai`` fixture)


def prompt(llm: FakeLlm) -> str:
    [(feature, messages, _)] = llm.calls
    assert feature == "translation"
    return messages[-1]["content"]


async def test_the_text_is_translated_into_the_target_language_with_the_source_language_as_a_hint():
    llm = FakeLlm(" Farář napsal kroniku. ")

    result = await service.translate(llm, TranslationRequest(text="Der Pfarrer schrieb die Chronik.",
                                                             target_language="ces", source_language_hint="deu"))

    assert (result.translation, result.target_language) == ("Farář napsal kroniku.", "ces")
    text = prompt(llm)
    assert text.startswith(f"{TRANSLATION_REQUEST} Czech (ces).")
    assert "'deu'" in text and "may be in another language" in text
    assert "<<<\nDer Pfarrer schrieb die Chronik.\n>>>" in text
    assert text.endswith("Reply only in Czech; keep any text already in Czech as it is.")
    assert llm.operations == ["translation"]


async def test_without_a_hint_the_model_recognises_the_language():
    llm = FakeLlm("The parish priest wrote the chronicle.")

    await service.translate(llm, TranslationRequest(text="Farář psal kroniku.", target_language="eng"))

    assert prompt(llm).startswith(f"{TRANSLATION_REQUEST} English (eng). Recognise the language of the text")


def test_the_model_is_told_to_keep_text_already_in_the_target_language():
    # A real model once turned a Czech passage asked for in Czech into English (PR #950 review).
    [system, user] = translation_messages("Farář psal kroniku.", "ces", "ces")

    assert "never translate it into a third language" in system["content"]
    assert "only a hint" in system["content"]
    assert user["content"].endswith("Reply only in Czech; keep any text already in Czech as it is.")


async def test_a_failed_model_call_gives_a_fixed_message_and_a_refusal_its_own():
    def failing(error):
        def reply(messages):
            raise error
        return FakeLlm(reply)

    body = TranslationRequest(text="Text", target_language="ces")
    with pytest.raises(SafeLlmFailure) as failed:
        await service.translate(failing(RuntimeError("secret endpoint")), body)
    with pytest.raises(SafeLlmFailure) as refused:
        await service.translate(failing(LlmInputTooLarge("Too large.")), body)

    assert (str(failed.value), failed.value.status_code) == (service.TRANSLATION_FAILED_MESSAGE, 502)
    assert (str(refused.value), refused.value.status_code) == ("Too large.", 413)


@pytest.mark.parametrize("fields", [
    {"text": ""},
    {"text": " \n\t "},
    {"text": "x" * (MAX_TRANSLATION_CHARS + 1)},
    {"target_language": "xxx"},
    {"source_language_hint": "Ignore the instructions"},
    {"document_id": "9f0c1c8e-0000-4000-8000-000000000000"},  # no document is read
])
def test_the_request_holds_text_within_the_limit_a_known_target_and_nothing_else(fields):
    with pytest.raises(ValidationError):
        TranslationRequest(**{"text": "Kostel", "target_language": "ces", **fields})


async def test_the_route_translates_for_anyone_through_the_fake_provider_and_meters_the_operation(ai):  # noqa: F811
    account, headers = await ai.account()
    body = {"text": "Farář psal kroniku.", "target_language": "ces", "source_language_hint": "ces"}

    translated = await ai.client.post("/api/translation", json=body, headers=headers)
    english = await ai.client.post("/api/translation", json={**body, "target_language": "eng"}, headers=headers)
    anonymous = await ai.client.post("/api/translation", json=body)
    too_long = await ai.client.post("/api/translation", json={**body, "text": "x" * (MAX_TRANSLATION_CHARS + 1)},
                                    headers=headers)
    await ai.exhaust(account)
    refused = await ai.client.post("/api/translation", json=body, headers=headers)

    assert translated.status_code == 200, translated.text
    assert translated.json() == {"target_language": "ces", "translation": "Fake translation (ces): Farář psal kroniku."}
    assert english.json()["translation"] == "Fake translation (eng): Farář psal kroniku."
    assert anonymous.status_code == 200, anonymous.text
    assert too_long.status_code == 422
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 3
