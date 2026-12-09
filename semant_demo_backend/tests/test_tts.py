"""Read aloud (features/tts, #350): segmenting and speech text, the model/voice catalog and its
prices, document segments read in the caller's scope (UTF-16 ranges, collection gaps, ends,
access), text segments, synthesis with charging and telemetry (success, refusal, provider
failure, cancellation), and through the application the routes for signed-in and anonymous
callers with the fake speech provider."""
import asyncio
import base64
import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from semant_demo.adapters.sql.quota import usd_to_micro
from semant_demo.adapters.tts.openrouter import SpeechAudio, SpeechProviderError, pcm_as_wav
from semant_demo.config import Config
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.quota.service import QuotaExhausted
from semant_demo.features.tts import service
from semant_demo.features.tts.catalog import SpeechPrice, TtsCatalog, UnsupportedSpeech
from semant_demo.features.tts.schemas import (
    MAX_TEXT_CHARS, DocumentPosition, DocumentSource, SpeechSegmentRequest, SpeechTextRequest, TextSource)
from semant_demo.features.tts.segments import Joined, cut, speech_text
from semant_demo.features.tts.service import SpeechService, TtsSettings
from tests.test_chat.test_document_chat import FakeDocuments
from tests.test_quota.test_ai_routes import ai, assert_refused  # noqa: F401 (the ``ai`` fixture)
from tests.test_summarization.test_document_service import COLLECTION, DOCUMENT, OTHER, OWNER, FakeCollections, chunk

CATALOG = TtsCatalog.load(Config().TTS_MODELS_CONFIG)
QWEN, HEYGEN, GEMINI = "qwen/qwen-audio-3.1-tts-flash", "heygen/heygen-voice-1-turbo", \
    "google/gemini-3.8-flash-lite-tts"
QWEN_CS = "qwen-audio-3.1-tts-flash-jitrenka_cs"


#################
# Segments      #
#################

def test_a_segment_ends_at_a_paragraph_or_sentence_end_else_at_a_space():
    text = "První věta je tady. Druhá věta pokračuje dál a dál bez konce"

    assert cut(text, 0, 30) == len("První věta je tady.")
    assert cut(text, 0, 15) == len("První věta je tady.")  # a sentence may run on a little to end
    assert cut(text, 0, 12) == len("První věta")  # too far: the last space
    assert cut("Krátká. " + "slovo " * 10, 0, 40) == 37  # an early sentence end is not used
    paragraphs = "Nadpis kapitoly.\nPrvní odstavec má větu. A ještě jednu větu tady."
    assert cut(paragraphs, 0, 60) == len("Nadpis kapitoly.\nPrvní odstavec má větu.")  # the last sentence end
    assert cut("Úvod a nadpis\n\nText pokračuje. Dále a dále bez konce", 0, 40) == len("Úvod a nadpis")
    assert cut("x" * 50, 0, 20) == 20  # no space at all: the limit
    assert cut(text, 0, 500) == len(text)


def test_speech_text_joins_words_split_across_lines_and_collapses_whitespace():
    assert speech_text("  Hrad-\n  ní  zeď\n\na   věž ") == "Hradní zeď a věž"
    assert speech_text("Praha –\nBrno") == "Praha – Brno"  # a dash between words is no hyphenation


def test_a_joined_text_maps_its_indices_back_to_the_pieces():
    joined = Joined([("a", "xxAhoj", 2, 6, True), ("b", "světe", 0, 5, False), ("c", "!", 0, 1, False)])

    assert joined.text == "Ahoj\n\nsvěte!"
    assert joined.locate(4, closing=True) == (joined.pieces[0], 6)  # the end of "Ahoj"
    assert joined.locate(5, closing=False) == (joined.pieces[1], 0)  # the separator: the next start
    assert joined.locate(11, closing=True) == (joined.pieces[1], 5)
    assert joined.locate(11, closing=False) == (joined.pieces[2], 0)
    assert joined.locate(12, closing=True) == (joined.pieces[2], 1)


#################
# Catalog       #
#################

def test_the_catalog_allows_only_listed_combinations_and_never_substitutes():
    assert CATALOG.default == QWEN
    assert CATALOG.select(QWEN, "cs").voice == QWEN_CS
    assert CATALOG.select(HEYGEN, "de").voice == "nadine"
    assert CATALOG.select(GEMINI, "sk", "Puck").voice == "Puck"
    with pytest.raises(UnsupportedSpeech, match="no voice for the language 'it'"):
        CATALOG.select(QWEN, "it")
    with pytest.raises(UnsupportedSpeech, match="no voice 'Kore'"):
        CATALOG.select(QWEN, "cs", "Kore")  # a voice of another model is never taken
    with pytest.raises(UnsupportedSpeech, match="not offered"):
        CATALOG.select("openai/gpt-audio", "en")


def test_prices_per_character_and_per_token_estimate_costs_and_reservations():
    per_character = SpeechPrice(per_character=0.00004)
    per_token = SpeechPrice(per_token={"input": 0.0000005, "output": 0.000006, "output_tokens_per_second": 25})

    assert per_character.cost(100, 99.0) == pytest.approx(0.004)
    assert per_token.cost(400, 10.0) == pytest.approx(100 * 0.0000005 + 250 * 0.000006)
    assert per_token.reservation(400) >= per_token.cost(400, 400 / 15)  # covers fast speech too
    assert CATALOG.models[HEYGEN].provider_options("cs") == {"options": {"heygen": {"language": "cs"}}}
    assert CATALOG.models[GEMINI].provider_options("cs") is None
    assert CATALOG.models[HEYGEN].audio_seconds(44_100 * 2) == pytest.approx(1.0)
    assert per_character.per_character_estimate() == pytest.approx(0.00004)
    assert 0 < CATALOG.models[QWEN].price.per_character_estimate() < CATALOG.models[QWEN].price.reservation(1)
    with pytest.raises(ValidationError):
        SpeechPrice(per_character=0.1, per_token={"input": 1, "output": 1, "output_tokens_per_second": 1})


#############################
# Document and text sources #
#############################

class PublicDocuments(FakeDocuments):
    """FakeDocuments of which DOCUMENT is also public (all its chunks)."""

    async def is_public(self, document_id):
        return document_id == DOCUMENT

    def _in_scope(self, document_id, collection_id):
        if collection_id is None and document_id == DOCUMENT:
            return list(self.chunks)
        return super()._in_scope(document_id, collection_id)


class PrivateDocuments(FakeDocuments):
    async def is_public(self, document_id):
        return False


def source(start_chunk, offset=0, end=None, collection=COLLECTION, position=None) -> DocumentSource:
    """A range from ``offset`` in ``start_chunk`` to ``end`` (from that chunk's start), read from ``position``."""
    return DocumentSource(document_id=DOCUMENT, collection_id=collection, chunk_id=start_chunk.id, start=offset,
                          end=end, position=None if position is None else DocumentPosition(chunk_id=position[0].id,
                                                                                            offset=position[1]))


async def read(documents, src, limit=1000, user=OWNER):
    return await service.read_document_segment(documents, FakeCollections(), user, src, limit)


async def test_a_document_segment_runs_across_chunks_and_reports_its_utf16_range_and_the_next_start():
    first = chunk(0, text="𝔄 Kronika. ", end_paragraph=False)  # an astral character: 2 UTF-16 units
    second = chunk(1, text="Farář psal. Hejtman přijel.")
    third = chunk(2, text="Konec.")
    documents = FakeDocuments([first, second, third])

    segment = await read(documents, source(first, offset=3), limit=20)

    assert segment.text == "Kronika. Farář psal."
    r = segment.document_range
    assert (r.chunk_id, r.order, r.start, r.end, r.end_order) == (first.id, 0, 3, 12 + 11, 1)  # the reader's range
    assert segment.next_position == DocumentPosition(chunk_id=second.id, offset=12)
    rest = await read(documents, source(first, offset=3, position=(second, 12)), limit=20)
    assert rest.text == "Hejtman přijel."
    assert (rest.document_range.chunk_id, rest.document_range.start, rest.document_range.end) == (second.id, 12, 27)
    assert rest.next_position == DocumentPosition(chunk_id=third.id, offset=0)
    assert segment.telemetry["chunk_ids"] == [str(first.id), str(second.id)]
    assert segment.telemetry["document_id"] == str(DOCUMENT)


async def test_a_paragraph_end_separates_chunks_and_the_last_segment_has_no_next():
    first, second = chunk(0, text="Nadpis"), chunk(1, text="Text.")
    segment = await read(FakeDocuments([first, second]), source(first))

    assert segment.text == "Nadpis\n\nText."
    assert speech_text(segment.text) == "Nadpis Text."
    assert segment.next_position is None


async def test_chunks_outside_the_collection_are_never_read_and_a_gap_ends_a_segment():
    first, outside, after = chunk(0, text="Ve sbírce."), chunk(1, text="Mimo sbírku.", in_user_collection=False), \
        chunk(2, text="Zase ve sbírce.")
    documents = FakeDocuments([first, outside, after])

    segment = await read(documents, source(first))
    following = await read(documents, source(after))

    assert segment.text == "Ve sbírce."
    assert segment.next_position == DocumentPosition(chunk_id=after.id, offset=0)
    assert following.text == "Zase ve sbírce." and following.next_position is None
    assert all(1 not in orders for orders in documents.order_reads)
    with pytest.raises(NotFoundError):
        await read(documents, source(outside))  # a chunk outside the collection is not readable


async def test_a_public_document_is_read_whole_and_an_end_bounds_the_reading():
    first, second, third = chunk(0, text="Jedna. "), chunk(1, text="Dvě tři. "), chunk(2, text="Čtyři.")
    documents = PublicDocuments([first, second, third])

    segment = await read(documents, source(first, end=7 + 3, collection=None), user=None)
    bounded = await read(documents, source(first, start := 2, end=7 + 3, collection=None), limit=3, user=None)
    past = await read(documents, source(first, end=7 + 3, collection=None, position=(second, 3)), user=None)

    assert segment.text == "Jedna. \n\nDvě" and speech_text(segment.text) == "Jedna. Dvě"
    assert (segment.document_range.end, segment.document_range.end_order) == (10, 1)
    assert segment.next_position is None
    assert bounded.text == "dna" and bounded.document_range.start == start
    assert past.text == "" and past.next_position is None  # the range is read to its end


async def test_a_whole_document_is_read_from_the_first_chunk_of_its_scope():
    outside, first, second = chunk(0, text="Mimo.", in_user_collection=False), chunk(1, text="První."), \
        chunk(2, text="Druhá.")
    whole = DocumentSource(document_id=DOCUMENT, collection_id=COLLECTION)

    segment = await read(FakeDocuments([outside, first, second]), whole)

    assert segment.text == "První.\n\nDruhá." and segment.document_range.chunk_id == first.id
    with pytest.raises(ValidationError):
        DocumentSource(document_id=DOCUMENT, start=3)


async def test_whitespace_only_passages_are_skipped():
    blank, text = chunk(0, text="   "), chunk(1, text="Slovo.")

    segment = await read(FakeDocuments([blank, text]), source(blank))

    assert segment.text == "Slovo." and segment.document_range.chunk_id == text.id


async def test_access_positions_and_ranges_are_checked_for_every_segment():
    first, second = chunk(0, text="Jedna."), chunk(1, text="Dvě.")
    documents = PrivateDocuments([first, second])

    with pytest.raises(NotFoundError):
        await read(documents, source(first), user=OTHER)  # no access to the collection
    with pytest.raises(NotFoundError):
        await read(documents, source(first, collection=None), user=OWNER)  # not public
    with pytest.raises(NotFoundError):
        await read(documents, source(SimpleNamespace(id=uuid4())))
    with pytest.raises(InvalidRequestError):
        await read(documents, source(first, offset=7))
    with pytest.raises(NotFoundError):
        await read(documents, source(first, position=(SimpleNamespace(id=uuid4()), 0)))
    with pytest.raises(ValidationError):
        source(second, offset=3, end=2)


def test_a_text_segment_is_cut_from_its_offset_with_utf16_offsets():
    text = "𝔄 První věta. Druhá věta."

    segment = service.read_text_segment(TextSource(text=text), limit=14)
    rest = service.read_text_segment(TextSource(text=text, offset=segment.next_offset), limit=14)

    assert segment.text == "𝔄 První věta."
    assert (segment.text_range.start, segment.text_range.end, segment.next_offset) == (0, 14, 15)
    assert rest.text == "Druhá věta." and rest.next_offset is None
    assert segment.telemetry == {"input_mode": "text", "start_offset": 0, "end_offset": 14}


@pytest.mark.parametrize("fields", [{"text": ""}, {"text": "   "}, {"text": "x" * (MAX_TEXT_CHARS + 1)},
                                    {"offset": -1}, {"document_id": str(DOCUMENT)}])
def test_a_text_source_is_bounded_and_carries_no_document(fields):
    with pytest.raises(ValidationError):
        TextSource(**{"text": "Kostel", **fields})


#################
# Synthesis     #
#################

class FakeSpeech:
    configured = True

    def __init__(self, result=None):
        self.result = result or SpeechAudio(b"\x00" * 16_000, "audio/mpeg", "gen-1")
        self.calls = []

    async def synthesize(self, model, text, voice, response_format, provider=None, sample_rate=None):
        self.calls.append((model, text, voice, response_format, provider, sample_rate))
        if isinstance(self.result, BaseException):
            raise self.result
        if callable(self.result):
            return await self.result()
        return self.result


class FakeEvents:
    def __init__(self):
        self.events = []

    async def record(self, event):
        self.events.append(event)


class FakeBudget:
    principal = SimpleNamespace(kind="guest", id="guest-hash")

    def __init__(self, refuse=False):
        self.refuse = refuse
        self.admitted, self.settled = [], []

    async def admit(self, feature, reserve_usd):
        if self.refuse:
            raise QuotaExhausted(SimpleNamespace(reset_at=datetime.datetime(2026, 12, 8, tzinfo=datetime.timezone.utc)))
        self.admitted.append((feature, reserve_usd))
        return "op-1"

    async def settle_calls(self, admission, calls):
        self.settled.append((admission, calls))


def speech_service(speech) -> SpeechService:
    return SpeechService(CATALOG, speech, FakeEvents(), TtsSettings(600, 250, b"key"))


def text_request(text="Farář psal kroniku. Hejtman přijel.", **fields) -> SpeechSegmentRequest:
    return SpeechSegmentRequest(**{"source": {"kind": "text", "text": text}, "model": HEYGEN, "language": "cs",
                                   "playback_id": "playback-1", "playback_rate": 1.25, **fields})


async def test_a_spoken_segment_is_charged_at_its_estimated_cost_and_recorded_without_its_text():
    speech, budget = FakeSpeech(), FakeBudget()
    tts = speech_service(speech)

    response = await service.synthesize_segment(tts, text_request(), budget)

    assert base64.b64decode(response.audio) == b"\x00" * 16_000
    assert (response.media_type, response.voice, response.characters) == ("audio/mpeg", "nadine", 35)
    assert speech.calls == [(HEYGEN, "Farář psal kroniku. Hejtman přijel.", "nadine", "pcm",
                             {"options": {"heygen": {"language": "cs"}}}, 44_100)]
    [(feature, reserve)] = budget.admitted
    assert feature == "tts" and reserve == pytest.approx(35 * 0.000004)
    [(_, [call])] = budget.settled
    assert (call.outcome, call.cost_source, call.cost_usd) == ("success", "price", pytest.approx(35 * 0.000004))
    [event] = tts.events.events
    assert (event.status, event.input_mode, event.document_id, event.chunk_ids) == ("success", "text", None, None)
    assert (event.model, event.voice, event.language, event.playback_rate) == (HEYGEN, "nadine", "cs", 1.25)
    assert (event.generation_id, event.audio_bytes, event.cost_micro_usd, event.quota_operation_id) == \
        ("gen-1", 16_000, usd_to_micro(35 * 0.000004), "op-1")
    assert event.text_fingerprint == TtsSettings(600, 250, b"key").fingerprint("Farář psal kroniku. Hejtman přijel.")
    assert "Farář" not in repr(event)


async def test_the_same_text_has_the_same_fingerprint_across_models_and_the_first_segment_is_shorter():
    tts = speech_service(FakeSpeech())
    long_text = "Věta číslo jedna. " * 40

    first = await service.synthesize_segment(tts, text_request(long_text), FakeBudget())
    later = await service.synthesize_segment(tts, text_request(long_text, model=GEMINI, segment_index=1),
                                             FakeBudget())

    assert first.characters <= 250 < later.characters <= 600
    short = await service.synthesize_segment(tts, text_request("Krátce."), FakeBudget())
    again = await service.synthesize_segment(tts, text_request("Krátce.", model=GEMINI), FakeBudget())
    events = tts.events.events
    assert short.characters == again.characters == 7
    assert events[2].text_fingerprint == events[3].text_fingerprint
    assert (events[3].price_basis, events[3].output_format) == ("per_token", "wav")


async def test_a_refused_segment_is_recorded_without_a_provider_call():
    speech = FakeSpeech()
    tts = speech_service(speech)

    with pytest.raises(QuotaExhausted):
        await service.synthesize_segment(tts, text_request(), FakeBudget(refuse=True))

    assert speech.calls == []
    [event] = tts.events.events
    assert (event.status, event.error_kind, event.quota_operation_id) == ("refused", "quota", None)


@pytest.mark.parametrize("status, cost", [(400, 0.0), (502, None), (None, None)])
async def test_a_provider_failure_gives_a_fixed_message_and_charges_only_what_may_have_been_generated(status, cost):
    budget = FakeBudget()
    tts = speech_service(FakeSpeech(SpeechProviderError("refused: secret text", status, "gen-x")))

    with pytest.raises(service.TtsFailure) as failure:
        await service.synthesize_segment(tts, text_request(), budget)

    assert str(failure.value) == service.SPEECH_FAILED and failure.value.status_code == 502
    [(_, [call])] = budget.settled
    assert (call.outcome, call.cost_usd) == ("error", cost)
    [event] = tts.events.events
    assert (event.status, event.provider_status, event.generation_id) == ("error", status, "gen-x")


async def test_a_segment_cancelled_during_synthesis_keeps_its_reservation_and_is_recorded():
    started = asyncio.Event()

    async def hang():
        started.set()
        await asyncio.sleep(10)

    budget, tts = FakeBudget(), speech_service(FakeSpeech(hang))
    task = asyncio.create_task(service.synthesize_segment(tts, text_request(), budget))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    [(_, [call])] = budget.settled
    assert (call.outcome, call.cost_usd, call.cost_source) == ("cancelled", None, "unknown")
    [event] = tts.events.events
    assert (event.status, event.error_kind) == ("cancelled", "cancelled_during_synthesis")


async def test_an_unsupported_combination_is_refused_before_reading_or_charging():
    budget, tts = FakeBudget(), speech_service(FakeSpeech())

    with pytest.raises(UnsupportedSpeech):
        await service.synthesize_segment(tts, text_request(language="it"), budget)

    assert budget.admitted == [] and tts.events.events == []


async def test_a_document_segment_is_recorded_with_its_source_reference():
    first = chunk(0, text="Farář psal kroniku.")
    request = SpeechSegmentRequest(source=source(first), model=QWEN, language="de", playback_id="playback-2",
                                   source_language="ces")
    tts = speech_service(FakeSpeech())

    response = await service.synthesize_segment(tts, request, FakeBudget(), FakeDocuments([first]),
                                                FakeCollections(), OWNER)

    assert response.document_range.chunk_id == first.id and response.next_position is None
    [event] = tts.events.events
    assert (event.input_mode, event.document_id, event.collection_id, event.chunk_ids) == \
        ("canonical_source", str(DOCUMENT), str(COLLECTION), [str(first.id)])
    assert (event.start_offset, event.end_offset, event.source_language, event.voice) == (0, 19, "ces", "qwen-audio-3.1-tts-flash-lerche_de")


#####################################
# Text for the browser, and lengths #
#####################################

async def test_the_browser_gets_the_segment_text_without_synthesis_charge_or_record():
    first, second = chunk(0, text="Farář psal-\nkroniku. "), chunk(1, text="Hejtman přijel.")
    speech = FakeSpeech()
    tts = speech_service(speech)

    answer = await service.text_segment(tts, SpeechTextRequest(source=source(first)), FakeDocuments([first, second]),
                                        FakeCollections(), OWNER)

    assert answer.text == "Farář psalkroniku. Hejtman přijel."  # as spoken: the hyphenation joined
    assert answer.document_range.chunk_id == first.id and answer.next_position is None
    assert speech.calls == [] and tts.events.events == []
    with pytest.raises(NotFoundError):
        await service.text_segment(tts, SpeechTextRequest(source=source(first, collection=None)), PrivateDocuments([first]),
                                   FakeCollections(), None)


async def test_the_length_of_a_source_counts_what_would_be_spoken_in_the_callers_scope():
    first, outside, after = chunk(0, text="Ve  sbírce. "), chunk(1, text="Mimo.", in_user_collection=False), \
        chunk(2, text="Zase ve sbírce.")
    documents = FakeDocuments([first, outside, after])

    whole = await service.source_length(DocumentSource(document_id=DOCUMENT, collection_id=COLLECTION), documents,
                                        FakeCollections(), OWNER)
    from_here = await service.source_length(source(after, 5), documents, FakeCollections(), OWNER)
    ranged = await service.source_length(source(first, 0, end=6), documents, FakeCollections(), OWNER)
    text = await service.source_length(TextSource(text="Jedna  dvě", offset=7), documents, FakeCollections(), OWNER)

    assert (whole.characters, whole.complete) == (len("Ve sbírce.") + len("Zase ve sbírce."), True)
    assert from_here.characters == len("ve sbírce.")
    assert ranged.characters == len("Ve sb")  # "Ve  sb", spoken with one space
    assert text.characters == len("dvě")
    with pytest.raises(NotFoundError):
        await service.source_length(source(outside), documents, FakeCollections(), OWNER)


def test_raw_pcm_is_wrapped_into_a_playable_wav():
    wav = pcm_as_wav(b"\x00\x00" * 441, 44_100)

    assert wav[:4] == b"RIFF" and wav[8:16] == b"WAVEfmt "
    assert int.from_bytes(wav[24:28], "little") == 44_100 and int.from_bytes(wav[40:44], "little") == 882
    assert len(wav) == 44 + 882


#################
# Routes        #
#################

async def test_the_routes_read_a_text_aloud_for_anyone_and_meter_and_record_each_segment(ai):  # noqa: F811
    account, headers = await ai.account()
    body = {"source": {"kind": "text", "text": "Farář psal kroniku. " * 20}, "model": QWEN, "language": "cs",
            "playback_id": "route-playback"}

    capabilities = await ai.client.get("/api/tts/capabilities")
    first = await ai.client.post("/api/tts/segment", json=body, headers=headers)
    second = await ai.client.post("/api/tts/segment", headers=headers, json={
        **body, "segment_index": 1, "source": {**body["source"], "offset": first.json()["next_offset"]}})
    anonymous = await ai.client.post("/api/tts/segment", json={**body, "model": GEMINI, "voice": "Puck"})
    unsupported = await ai.client.post("/api/tts/segment", json={**body, "language": "it"}, headers=headers)
    pcm = await ai.client.post("/api/tts/segment", json={**body, "model": HEYGEN}, headers=headers)
    both = await ai.client.post("/api/tts/segment", headers=headers, json={
        **body, "source": {**body["source"], "document_id": str(DOCUMENT)}})
    await ai.exhaust(account)
    refused = await ai.client.post("/api/tts/segment", json=body, headers=headers)

    assert capabilities.status_code == 200
    caps = capabilities.json()
    assert caps["default_model"] == QWEN and caps["available"] is True
    assert [m["id"] for m in caps["models"]] == [QWEN, HEYGEN, GEMINI]
    assert all(m["estimated_usd_per_character"] > 0 for m in caps["models"])
    assert first.status_code == 200, first.text
    audio = base64.b64decode(first.json()["audio"])
    assert audio[:4] == b"RIFF" and first.json()["media_type"] == "audio/wav"
    assert first.json()["text_range"]["start"] == 0 and first.json()["characters"] <= 250
    assert second.status_code == 200 and second.json()["next_offset"] is None
    assert anonymous.status_code == 200 and anonymous.json()["voice"] == "Puck"
    assert unsupported.status_code == 422 and "no voice for the language 'it'" in unsupported.text
    assert pcm.status_code == 200 and pcm.json()["media_type"] == "audio/wav"  # raw pcm comes back as wav
    assert base64.b64decode(pcm.json()["audio"])[:4] == b"RIFF"
    assert both.status_code == 422
    assert_refused(refused, "account")
    assert ai.provider.paths.count("/openai/v1/audio/speech") == 4
    assert ai.rows("SELECT feature, status FROM llm_quota_operation WHERE feature = 'tts'") == \
        [("tts", "settled")] * 4
    rows = ai.rows("SELECT status, input_mode, document_id, principal_kind, segment_index FROM tts_segment_event"
                   " ORDER BY id")
    assert rows == [("success", "text", None, "account", 0), ("success", "text", None, "account", 1),
                    ("success", "text", None, "guest", 0), ("success", "text", None, "account", 0),
                    ("refused", "text", None, "account", 0)]


async def test_the_text_and_length_routes_charge_nothing(ai):  # noqa: F811
    source_body = {"kind": "text", "text": "Farář psal kroniku. " * 20}

    text = await ai.client.post("/api/tts/text", json={"source": source_body})
    length = await ai.client.post("/api/tts/length", json={"source": source_body})

    assert text.status_code == 200 and text.json()["text"].startswith("Farář psal kroniku.")
    assert text.json()["next_offset"] is not None
    assert length.status_code == 200 and length.json() == {"characters": 399, "complete": True}
    assert ai.provider.paths.count("/openai/v1/audio/speech") == 0
    assert ai.rows("SELECT COUNT(*) FROM llm_quota_operation WHERE feature = 'tts'") == [(0,)]


def test_the_catalog_file_is_valid_and_its_default_speaks_czech_german_and_english():
    catalog = TtsCatalog.load(Path(Config().TTS_MODELS_CONFIG))
    for language in ("cs", "de", "en"):
        assert catalog.select(catalog.default, language)
