"""Contextual translation (features/translation, #349) with fake stores and a fake LLM: the server
reads the requested range from the checked document scope (a collection's chunks only, or a public
document), refuses denied, out-of-scope, too long and stale requests before any model call, and
translates into Czech or a chosen language; through the application, the route's statuses, the
fake provider's translation and the daily allowance."""
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from semant_demo.adapters.llm.usage import LlmInputTooLarge
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.documents.schemas import Document
from semant_demo.features.summarization.service import SafeLlmFailure
from semant_demo.features.translation import service
from semant_demo.features.translation.prompts import TRANSLATION_REQUEST
from semant_demo.features.translation.schemas import MAX_TRANSLATION_CHARS, TranslationRequest
from semant_demo.features.user_collections.access import AuthenticationRequired
from semant_demo.routes.dependencies import get_documents, get_user_collections
from tests.fakes import FakeLlm
from tests.test_quota.test_ai_routes import ai, assert_refused  # noqa: F401 (the ``ai`` fixture)
from tests.test_summarization.test_document_service import COLLECTION, DOCUMENT, OTHER, OWNER, SHARED, \
    FakeCollections, chunk

PUBLIC_DOCUMENT = uuid4()


class FakeDocuments:
    """The document's ``chunks``: those with ``in_user_collection`` are in COLLECTION; read without a
    collection, DOCUMENT is restricted and PUBLIC_DOCUMENT (the same chunks) public."""

    def __init__(self, chunks, language: str | None = "ces"):
        self.chunks = chunks
        self.language = language
        self.reads = 0

    def _in_scope(self, document_id, collection_id):
        if collection_id is None:
            return list(self.chunks) if document_id == PUBLIC_DOCUMENT else []
        return [c for c in self.chunks if document_id == DOCUMENT and collection_id == COLLECTION
                and c.in_user_collection]

    async def is_public(self, document_id):
        return document_id == PUBLIC_DOCUMENT

    async def read(self, document_id):
        if document_id not in (DOCUMENT, PUBLIC_DOCUMENT):
            return None
        return Document(id=document_id, title="Kronika", language=self.language)

    async def read_scope_orders(self, document_id, collection_id=None):
        self.reads += 1
        return [(c.id, c.order) for c in self._in_scope(document_id, collection_id)]

    async def read_chunks_at_orders(self, document_id, orders, collection_id=None):
        self.reads += 1
        return sorted((c for c in self._in_scope(document_id, collection_id) if c.order in orders),
                      key=lambda c: c.order)

    async def read_chunk_orders(self, document_id, chunk_ids):
        return {c.id: c.order for c in self.chunks if c.id in chunk_ids and document_id in (DOCUMENT, PUBLIC_DOCUMENT)}

    async def read_chunk(self, chunk_id):
        return next((c for c in self.chunks if c.id == chunk_id), None)


def chunks_of(*texts: str, outside: tuple[int, ...] = ()):
    return [chunk(i, text=text, in_user_collection=i not in outside) for i, text in enumerate(texts)]


def request(anchor, start, end, **fields) -> TranslationRequest:
    return TranslationRequest(**{"document_id": DOCUMENT, "collection_id": COLLECTION, "chunk_id": anchor.id,
                                 "start": start, "end": end, **fields})


async def translate(documents, body, user=OWNER, llm=None):
    return await service.translate(documents, FakeCollections(), llm or FakeLlm("Translated."), user, body)


def prompt(llm: FakeLlm) -> str:
    [(feature, messages, _)] = llm.calls
    assert feature == "translation"
    return messages[-1]["content"]


async def test_a_selection_across_passages_is_read_on_the_server_and_translated_into_czech_by_default():
    chunks = chunks_of("Der Pfarrer ", "schrieb die Chronik.", "Ende.")
    llm = FakeLlm(" Farář napsal kroniku. ")

    result = await translate(FakeDocuments(chunks, language="deu"), request(chunks[0], 4, 32), llm=llm)

    assert result.source_text == "Pfarrer schrieb die Chronik."
    assert result.translation == "Farář napsal kroniku."
    assert (result.target_language, result.source_language) == ("ces", "deu")
    assert result.chunk_ids == [chunks[0].id, chunks[1].id]
    assert (result.document_id, result.collection_id, result.chunk_id, result.start, result.end) \
        == (DOCUMENT, COLLECTION, chunks[0].id, 4, 32)
    text = prompt(llm)
    assert text.startswith(f"{TRANSLATION_REQUEST} Czech (ces).") and "'deu'" in text
    assert "<<<\nPfarrer schrieb die Chronik.\n>>>" in text
    assert llm.operations == ["translation"]


async def test_the_same_source_is_retranslated_into_another_target_language():
    chunks = chunks_of("Farář psal kroniku.")
    llm = FakeLlm("The parish priest wrote the chronicle.")

    result = await translate(FakeDocuments(chunks, language=None), request(chunks[0], 0, 19, target_language="eng"),
                             llm=llm)

    assert (result.target_language, result.source_language) == ("eng", None)
    assert prompt(llm).startswith(f"{TRANSLATION_REQUEST} English (eng). The source language is not known")


async def test_utf16_offsets_of_the_reader_select_the_same_characters():
    # "𝔄" is two UTF-16 code units but one Python character.
    chunks = chunks_of("𝔄 Lhota: kostel")

    result = await translate(FakeDocuments(chunks), request(chunks[0], 3, 8))

    assert result.source_text == "Lhota"


async def test_a_shared_user_may_translate_and_a_public_document_needs_no_collection():
    chunks = chunks_of("Kostel ", "sv. Václava", outside=(1,))
    shared = await translate(FakeDocuments(chunks), request(chunks[0], 0, 6), user=SHARED)
    # Read as the public document, the chunk outside the collection is the document's text.
    public = await translate(FakeDocuments(chunks), request(chunks[0], 0, 18, document_id=PUBLIC_DOCUMENT,
                                                             collection_id=None), user=None)

    assert shared.source_text == "Kostel"
    assert (public.source_text, public.collection_id) == ("Kostel sv. Václava", None)


@pytest.mark.parametrize("user, document, collection, error", [
    (OTHER, DOCUMENT, COLLECTION, NotFoundError),  # no access to the collection
    (None, DOCUMENT, COLLECTION, AuthenticationRequired),
    (OWNER, uuid4(), COLLECTION, NotFoundError),  # not a document of the collection
    (None, DOCUMENT, None, NotFoundError),  # a restricted document without its collection
])
async def test_a_document_the_caller_cannot_read_is_refused_before_any_read_or_model_call(user, document, collection,
                                                                                         error):
    chunks = chunks_of("Tajná kronika")
    documents, llm = FakeDocuments(chunks), FakeLlm()

    with pytest.raises(error):
        await translate(documents, request(chunks[0], 0, 5, document_id=document, collection_id=collection), user=user,
                        llm=llm)

    assert (documents.reads, llm.calls, llm.operations) == (0, [], [])


async def test_a_selection_running_on_beyond_the_collection_is_refused_not_shortened():
    chunks = chunks_of("V kolekci. ", "Mimo kolekci.", outside=(1,))
    llm = FakeLlm()

    with pytest.raises(InvalidRequestError) as raised:
        await translate(FakeDocuments(chunks), request(chunks[0], 3, 20), llm=llm)

    assert str(raised.value) == service.BEYOND_SCOPE
    assert (llm.calls, llm.operations) == ([], [])


async def test_a_passage_outside_the_collection_is_not_found():
    chunks = chunks_of("V kolekci. ", "Mimo kolekci.", outside=(1,))
    llm = FakeLlm()

    with pytest.raises(NotFoundError):
        await translate(FakeDocuments(chunks), request(chunks[1], 0, 4), llm=llm)

    assert llm.operations == []


@pytest.mark.parametrize("start, end, error", [
    (20, 25, InvalidRequestError),  # starts beyond the passage's text
    (0, MAX_TRANSLATION_CHARS + 1, service.TranslationTooLong),
    (2, 5, InvalidRequestError),  # only whitespace
])
async def test_invalid_ranges_are_refused_before_the_model_call(start, end, error):
    chunks = chunks_of("A      konec.")
    documents, llm = FakeDocuments(chunks), FakeLlm()

    with pytest.raises(error):
        await translate(documents, request(chunks[0], start, end), llm=llm)

    assert llm.operations == []
    if error is service.TranslationTooLong:
        assert documents.reads == 0


async def test_a_failed_model_call_gives_a_fixed_message_and_a_refusal_its_own():
    chunks = chunks_of("Text")

    def failing(error):
        def reply(messages):
            raise error
        return FakeLlm(reply)

    with pytest.raises(SafeLlmFailure) as failed:
        await translate(FakeDocuments(chunks), request(chunks[0], 0, 4), llm=failing(RuntimeError("secret endpoint")))
    with pytest.raises(SafeLlmFailure) as refused:
        await translate(FakeDocuments(chunks), request(chunks[0], 0, 4), llm=failing(LlmInputTooLarge("Too large.")))

    assert (str(failed.value), failed.value.status_code) == (service.TRANSLATION_FAILED_MESSAGE, 502)
    assert (str(refused.value), refused.value.status_code) == ("Too large.", 413)


def test_the_request_names_a_non_empty_range_and_a_known_target_language():
    anchor = chunk(0)
    with pytest.raises(ValidationError):
        request(anchor, 5, 5)
    with pytest.raises(ValidationError):
        request(anchor, 0, 5, target_language="xxx")
    with pytest.raises(ValidationError):
        request(anchor, 0, 5, text="Client text is never taken.")


async def test_the_route_translates_through_the_fake_provider_and_meters_the_operation(ai):  # noqa: F811
    account, headers = await ai.account()
    chunks = chunks_of("Farář ", "psal kroniku.")

    class Collections(FakeCollections):
        async def read_access_record(self, collection_id):
            return (UUID(account.id), set()) if collection_id == COLLECTION else None

    ai.app.dependency_overrides[get_user_collections] = lambda: Collections()
    ai.app.dependency_overrides[get_documents] = lambda: FakeDocuments(chunks)
    body = {"document_id": str(DOCUMENT), "collection_id": str(COLLECTION), "chunk_id": str(chunks[0].id),
            "start": 0, "end": 19}

    translated = await ai.client.post("/api/translation", json=body, headers=headers)
    english = await ai.client.post("/api/translation", json={**body, "target_language": "eng"}, headers=headers)
    anonymous = await ai.client.post("/api/translation", json=body)
    too_long = await ai.client.post("/api/translation", json={**body, "end": MAX_TRANSLATION_CHARS + 1},
                                    headers=headers)
    beyond = await ai.client.post("/api/translation", json={**body, "end": 40}, headers=headers)
    invalid = await ai.client.post("/api/translation", json={**body, "end": 0}, headers=headers)
    await ai.exhaust(account)
    refused = await ai.client.post("/api/translation", json=body, headers=headers)

    assert translated.status_code == 200, translated.text
    assert translated.json()["translation"] == "Fake translation (ces): Farář psal kroniku."
    assert translated.json()["source_text"] == "Farář psal kroniku."
    assert english.json()["translation"] == "Fake translation (eng): Farář psal kroniku."
    assert (anonymous.status_code, too_long.status_code, beyond.status_code, invalid.status_code) == (401, 413, 400, 422)
    assert too_long.json()["detail"] == service.TOO_LONG
    assert_refused(refused, "account")
    assert len(ai.provider.paths) == 2
    assert ai.rows("SELECT feature, status FROM llm_quota_operation ORDER BY started_at") \
        == [("translation", "settled"), ("translation", "settled"), ("test", "settled")]
