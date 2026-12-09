"""Read aloud (#350): one segment synthesized per request, metered and recorded.

Two more requests read without synthesizing or charging: the text of one segment
(:func:`text_segment`, for the browser's own speech) and the speakable length of a source
(:func:`source_length`, for the estimate shown before a long playback). Both read a document
under the caller's access, as synthesis does.

A playback asks for its segments one after another; each request:

1. checks the model, language and voice against the catalog (``UnsupportedSpeech``, 422);
2. reads the segment's text. A ``document`` source is read under the caller's access, checked
   again for every segment, so a playback stops when access is lost; only the chunks of the
   collection scope are read (a gap ends a segment, the next one starts after it). A ``text``
   source is spoken as given and no document is read;
3. admits the segment against the caller's daily AI allowance (``QuotaExhausted``, 429) with
   an upper estimate of its cost, synthesizes it, and settles the estimated cost;
4. records one telemetry row (``adapters/sql/tts_events.py``) for every attempt that reached a
   charge decision: refused, failed, cancelled or spoken.

Generation is bounded: a segment is at most ``TTS_SEGMENT_CHARS`` characters (the first of a
playback ``TTS_FIRST_SEGMENT_CHARS``, for a quick start) and nothing is synthesized ahead of
the player's request. Logs never carry text.
"""
from __future__ import annotations

import asyncio
import base64
import bisect
import hashlib
import hmac
import logging
import time
from dataclasses import dataclass, field, replace
from typing import Any

from semant_demo.adapters.sql.quota import CallRecord, usd_to_micro
from semant_demo.adapters.sql.tts_events import TtsEventRepository, TtsSegmentEvent
from semant_demo.adapters.tts.openrouter import OpenRouterSpeech, SpeechNotConfigured, SpeechProviderError
from semant_demo.adapters.weaviate.documents import DocumentRepository
from semant_demo.adapters.weaviate.user_collections import UserCollectionRepository
from semant_demo.config import Config
from semant_demo.core.errors import InvalidRequestError, NotFoundError
from semant_demo.features.annotations.offsets import code_point_offset, utf16_offset
from semant_demo.features.documents import service as documents_service
from semant_demo.features.documents.positions import text_length
from semant_demo.features.documents.schemas import DocumentChunk
from semant_demo.features.quota.service import AllowanceBudget, QuotaExhausted
from semant_demo.features.tts.catalog import Selection, TtsCatalog
from semant_demo.features.tts.schemas import (
    MAX_TEXT_CHARS, DocumentPosition, DocumentRange, DocumentSource, SpeechCapabilities, SpeechLanguage,
    SpeechLengthResponse, SpeechModelInfo, SpeechSegmentRequest, SpeechSegmentResponse, SpeechTextRequest,
    SpeechTextResponse, SpeechVoice, TextRange, TextSource)
from semant_demo.features.tts.segments import Joined, cut, skip_space, speech_text
from semant_demo.features.user_collections.access import Principal

logger = logging.getLogger(__name__)

FEATURE = "tts"
FOLLOWING_CHUNKS = 8
"""Most chunks read for one segment (the segment's length usually ends it sooner)."""
MAX_BLANK_SKIPS = 5
"""Chunk runs without speakable text skipped before a segment gives up (and the playback ends)."""
GONE_TEXT = "The text to read aloud is no longer in this document or collection."
OUTSIDE_TEXT = "The position to read from lies outside the text of its passage."
UNORDERED_TEXT = "This passage has no position in the document, so it cannot be read aloud."
SPEECH_FAILED = "The speech provider could not read this text aloud. Please try again."
MAX_COUNTED_CHARS = 1_000_000
"""Most characters :func:`source_length` counts; a longer source is reported as at least this long."""


class TtsFailure(Exception):
    """No audio: a server-authored message and its HTTP status (502, or 503 when unconfigured)."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class TtsSettings:
    segment_chars: int
    first_segment_chars: int
    fingerprint_key: bytes

    @classmethod
    def from_config(cls, config: Config) -> TtsSettings:
        key = config.TTS_FINGERPRINT_KEY.encode()
        if not key:
            key = hmac.new(config.JWT_SECRET.encode(), b"semant-tts-fingerprint", hashlib.sha256).digest()
        return cls(segment_chars=config.TTS_SEGMENT_CHARS, first_segment_chars=config.TTS_FIRST_SEGMENT_CHARS,
                   fingerprint_key=key)

    def fingerprint(self, text: str) -> str:
        return hmac.new(self.fingerprint_key, text.encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class SpeechService:
    """Application-scoped (``bootstrap``)."""
    catalog: TtsCatalog
    speech: OpenRouterSpeech
    events: TtsEventRepository
    settings: TtsSettings


def capabilities(service: SpeechService) -> SpeechCapabilities:
    labels = service.catalog.voice_labels
    return SpeechCapabilities(
        default_model=service.catalog.default, max_text_chars=MAX_TEXT_CHARS, available=service.speech.configured,
        models=[SpeechModelInfo(id=model_id, label=model.label, provider=model.provider,
                                estimated_usd_per_character=model.price.per_character_estimate(),
                                languages=[SpeechLanguage(code=code, voices=[SpeechVoice(id=v, label=labels.get(v, v.title()))
                                                                             for v in voices])
                                           for code, voices in model.languages.items()])
                for model_id, model in service.catalog.models.items()])


######################
# Reading a segment  #
######################

@dataclass(frozen=True)
class Segment:
    """The text of one segment (canonical, as read), where it lies and where the next one starts."""
    text: str
    document_range: DocumentRange | None = None
    text_range: TextRange | None = None
    next_position: DocumentPosition | None = None
    next_offset: int | None = None
    telemetry: dict[str, Any] = field(default_factory=dict)


def read_text_segment(source: TextSource, limit: int) -> Segment:
    """The segment of the supplied text from ``source.offset``."""
    text = source.text
    if source.offset > text_length(text):
        raise InvalidRequestError("The offset lies beyond the end of the text.")
    begin = skip_space(text, code_point_offset(text, source.offset))
    stop = cut(text, begin, limit) if begin < len(text) else begin
    following = skip_space(text, stop)
    start16, end16 = utf16_offset(text, begin), utf16_offset(text, stop)
    return Segment(text=text[begin:stop], text_range=TextRange(start=start16, end=end16),
                   next_offset=utf16_offset(text, following) if following < len(text) else None,
                   telemetry={"input_mode": "text", "start_offset": start16, "end_offset": end16})


async def read_document_segment(documents: DocumentRepository, collections: UserCollectionRepository,
                                user: Principal | None, source: DocumentSource, limit: int) -> Segment:
    """The segment of the document's range from ``source.position`` (else its start), read in the
    caller's scope. Raises "not found" when the document, collection or chunks are not readable (any
    more), ``InvalidRequestError`` for offsets outside the text."""
    scope = await documents_service.document_scope(documents, collections, user, source.document_id,
                                                   source.collection_id)
    index = await documents_service.read_scope_index(documents, scope)
    if source.chunk_id is None:  # the whole document: from the scope's first chunk
        first = await documents_service.read_scope_chunks(documents, scope, index.orders[:1]) if index.orders else []
        if not first:
            return Segment(text="")
        source = source.model_copy(update={"chunk_id": first[0].id})
    position = source.position or DocumentPosition(chunk_id=source.chunk_id, offset=source.start)
    ids = list(dict.fromkeys([source.chunk_id, position.chunk_id]))
    if any(chunk_id not in index.chunk_ids for chunk_id in ids):
        raise NotFoundError(GONE_TEXT)
    orders = await documents.read_chunk_orders(scope.document_id, ids)
    anchor_order, order = orders.get(source.chunk_id), orders.get(position.chunk_id)
    if anchor_order is None or order is None:
        raise InvalidRequestError(UNORDERED_TEXT)
    end = None if source.end is None else await _end_point(documents, scope, index, anchor_order, source.end)
    if order < anchor_order or (end is not None and (order, position.offset) >= end):
        return Segment(text="")  # nothing of the range is left from here

    for _ in range(MAX_BLANK_SKIPS):
        segment = await _segment_from(documents, scope, index, position, order, end, limit)
        if segment.text.strip() or segment.next_position is None:
            return segment
        position = segment.next_position
        order = segment.telemetry["next_order"]
    return replace(segment, next_position=None)


async def _end_point(documents: DocumentRepository, scope: documents_service.DocumentScope,
                     index: documents_service.ScopeIndex, anchor_order: int, end: int) -> tuple[int, int]:
    """The order of the chunk the range's ``end`` (UTF-16, from the anchor's start) lies in and the
    offset in it; consecutive chunks of the scope only, so a gap (or ``MAX_RANGE_CHUNKS``) ends the range."""
    in_scope = set(index.orders)
    orders = [anchor_order]
    while len(orders) < documents_service.MAX_RANGE_CHUNKS and orders[-1] + 1 in in_scope:
        orders.append(orders[-1] + 1)
    covered, last = 0, (anchor_order, 0)
    by_order: dict[int, DocumentChunk] = {}
    for batch_start in range(0, len(orders), FOLLOWING_CHUNKS):
        batch = orders[batch_start:batch_start + FOLLOWING_CHUNKS]
        for chunk in await documents_service.read_scope_chunks(documents, scope, batch):
            by_order.setdefault(chunk.order, chunk)
        for chunk_order in batch:
            chunk = by_order.get(chunk_order)
            if chunk is None:
                return last
            length = text_length(chunk.text)
            if covered + length >= end:
                return chunk_order, end - covered
            covered += length
            last = (chunk_order, length)
    return last


async def _segment_from(documents: DocumentRepository, scope: documents_service.DocumentScope,
                        index: documents_service.ScopeIndex, position: DocumentPosition, order: int,
                        end: tuple[int, int] | None, limit: int) -> Segment:
    end_order = None if end is None else end[0]
    in_scope = set(index.orders)
    run = [order]
    while (len(run) < FOLLOWING_CHUNKS and (end_order is None or run[-1] < end_order)
           and run[-1] + 1 in in_scope):
        run.append(run[-1] + 1)
    following_index = bisect.bisect_right(index.orders, run[-1])
    following = index.orders[following_index] if following_index < len(index.orders) else None
    if following is not None and end_order is not None and following > end_order:
        following = None

    by_order: dict[int, DocumentChunk] = {}
    for chunk in await documents_service.read_scope_chunks(documents, scope,
                                                           run + ([following] if following is not None else [])):
        by_order.setdefault(chunk.order, chunk)
    chunks: list[DocumentChunk] = []
    for run_order in run:
        if run_order not in by_order:
            break  # removed meanwhile: the segment ends before it
        chunks.append(by_order[run_order])
    if not chunks or chunks[0].id != position.chunk_id:
        raise NotFoundError(GONE_TEXT)
    anchor = chunks[0]
    if position.offset > text_length(anchor.text):
        raise InvalidRequestError(OUTSIDE_TEXT)
    if len(chunks) < len(run):
        following = None  # the playback ends where a chunk went missing

    parts = []
    for chunk in chunks:
        begin = code_point_offset(anchor.text, position.offset) if chunk is anchor else 0
        stop = code_point_offset(chunk.text, end[1]) if end is not None and chunk.order == end_order else len(chunk.text)
        parts.append((chunk, chunk.text, begin, max(begin, stop), chunk.end_paragraph))
    joined = Joined(parts)
    begin = skip_space(joined.text, 0)
    stop = cut(joined.text, begin, limit) if begin < len(joined.text) else begin
    first, first_index = joined.locate(begin, closing=False)
    last, last_index = joined.locate(stop, closing=True)
    rest = skip_space(joined.text, stop)
    next_position, next_order = None, None
    if rest < len(joined.text):
        piece, piece_index = joined.locate(rest, closing=False)
        next_position = DocumentPosition(chunk_id=piece.key.id, offset=utf16_offset(piece.text, piece_index))
        next_order = piece.key.order
    elif following is not None and following in by_order:
        next_position = DocumentPosition(chunk_id=by_order[following].id, offset=0)
        next_order = following

    covered = [chunk for chunk in chunks if first.key.order <= chunk.order <= last.key.order]
    start16, local_end16 = utf16_offset(first.text, first_index), utf16_offset(last.text, last_index)
    end16 = sum(text_length(chunk.text) for chunk in covered[:-1]) + local_end16
    return Segment(
        text=joined.text[begin:stop],
        document_range=DocumentRange(chunk_id=first.key.id, order=first.key.order, start=start16, end=end16,
                                     end_order=last.key.order),
        next_position=next_position,
        telemetry={"input_mode": "canonical_source", "document_id": str(scope.document_id),
                   "collection_id": str(scope.collection_id) if scope.collection_id else None,
                   "chunk_ids": [str(chunk.id) for chunk in covered], "start_offset": start16,
                   "end_offset": local_end16, "next_order": next_order})


async def read_segment(service: SpeechService, source: TextSource | DocumentSource, segment_index: int,
                       documents: DocumentRepository | None, collections: UserCollectionRepository | None,
                       user: Principal | None) -> Segment:
    """The segment of ``source`` at its position; the first of a playback is the shorter one."""
    limit = service.settings.first_segment_chars if segment_index == 0 else service.settings.segment_chars
    if isinstance(source, TextSource):
        return read_text_segment(source, limit)
    assert documents is not None and collections is not None
    return await read_document_segment(documents, collections, user, source, limit)


async def text_segment(service: SpeechService, request: SpeechTextRequest, documents: DocumentRepository,
                       collections: UserCollectionRepository, user: Principal | None) -> SpeechTextResponse:
    """The next segment of ``request.source`` as the text to speak, for the browser's own speech:
    no provider, no allowance, no telemetry. The document access errors as for synthesis."""
    segment = await read_segment(service, request.source, request.segment_index, documents, collections, user)
    spoken = speech_text(segment.text)
    if not spoken:
        return SpeechTextResponse(text="", document_range=segment.document_range, text_range=segment.text_range)
    return SpeechTextResponse(text=spoken, document_range=segment.document_range, text_range=segment.text_range,
                              next_position=segment.next_position, next_offset=segment.next_offset)


async def source_length(source: TextSource | DocumentSource, documents: DocumentRepository,
                        collections: UserCollectionRepository, user: Principal | None) -> SpeechLengthResponse:
    """How many characters reading ``source`` from its position would speak, counted as sent to a
    provider (at most ``MAX_COUNTED_CHARS``). A document is read in the caller's scope; the playback
    would cross gaps of a collection scope unless the source has an end, so the count does too."""
    if isinstance(source, TextSource):
        text = source.text[code_point_offset(source.text, min(source.offset, text_length(source.text))):]
        return SpeechLengthResponse(characters=len(speech_text(text)), complete=True)
    scope = await documents_service.document_scope(documents, collections, user, source.document_id,
                                                   source.collection_id)
    index = await documents_service.read_scope_index(documents, scope)
    if not index.orders:
        return SpeechLengthResponse(characters=0, complete=True)
    position = source.position or (DocumentPosition(chunk_id=source.chunk_id, offset=source.start)
                                   if source.chunk_id is not None else None)
    ids = list(dict.fromkeys(i for i in (source.chunk_id, position.chunk_id if position else None) if i))
    if any(chunk_id not in index.chunk_ids for chunk_id in ids):
        raise NotFoundError(GONE_TEXT)
    known = await documents.read_chunk_orders(scope.document_id, ids) if ids else {}
    anchor_order = known.get(source.chunk_id) if source.chunk_id else index.orders[0]
    order = known.get(position.chunk_id) if position else anchor_order
    if anchor_order is None or order is None:
        raise InvalidRequestError(UNORDERED_TEXT)
    end = None if source.end is None else await _end_point(documents, scope, index, anchor_order, source.end)
    orders = [o for o in index.orders if o >= order and (end is None or o <= end[0])]
    if end is not None:  # a range ends at a gap of the scope
        orders = [o for i, o in enumerate(orders) if o == order + i]
    characters, complete = 0, True
    for batch_start in range(0, len(orders), documents_service.MAX_SCOPE_READ):
        batch = orders[batch_start:batch_start + documents_service.MAX_SCOPE_READ]
        for chunk in await documents_service.read_scope_chunks(documents, scope, batch):
            begin = code_point_offset(chunk.text, position.offset) \
                if position is not None and chunk.order == order and chunk.id == position.chunk_id else 0
            stop = code_point_offset(chunk.text, end[1]) if end is not None and chunk.order == end[0] \
                else len(chunk.text)
            characters += len(speech_text(chunk.text[begin:max(begin, stop)]))
        if characters >= MAX_COUNTED_CHARS:
            characters, complete = MAX_COUNTED_CHARS, False
            break
    return SpeechLengthResponse(characters=characters, complete=complete)


##########################
# Synthesizing a segment #
##########################

async def synthesize_segment(service: SpeechService, request: SpeechSegmentRequest, budget: AllowanceBudget,
                             documents: DocumentRepository | None = None,
                             collections: UserCollectionRepository | None = None,
                             user: Principal | None = None) -> SpeechSegmentResponse:
    """The next segment of ``request.source`` spoken. Raises ``UnsupportedSpeech`` (422), the
    document access errors, ``QuotaExhausted`` (429) before the provider call, ``TtsFailure``."""
    selection = service.catalog.select(request.model, request.language, request.voice)
    segment = await read_segment(service, request.source, request.segment_index, documents, collections, user)

    response = SpeechSegmentResponse(audio=None, media_type=None, model=selection.model_id, voice=selection.voice,
                                     language=selection.language, document_range=segment.document_range,
                                     text_range=segment.text_range, next_position=segment.next_position,
                                     next_offset=segment.next_offset, characters=0)
    spoken = speech_text(segment.text)
    if not spoken:
        return response.model_copy(update={"next_position": None, "next_offset": None})

    event = _event(service, request, budget, selection, segment, spoken)
    try:
        admission = await budget.admit(FEATURE, selection.model.price.reservation(len(spoken)))
    except QuotaExhausted:
        await _record(service, replace(event, status="refused", error_kind="quota"))
        raise
    event = replace(event, quota_operation_id=admission)

    started = time.monotonic()
    try:
        audio = await service.speech.synthesize(selection.model_id, spoken, selection.voice,
                                                selection.model.response_format,
                                                selection.model.provider_options(selection.language),
                                                selection.model.sample_rate)
    except asyncio.CancelledError:
        # The player gave up the segment (stopped, skipped, left): charge the reservation.
        await asyncio.shield(_settle(service, budget, admission, selection, event, "cancelled", None, started,
                                     error_kind="cancelled_during_synthesis"))
        raise
    except SpeechNotConfigured as e:
        await _settle(service, budget, admission, selection, event, "error", 0.0, started, error_kind="not_configured")
        raise TtsFailure(str(e), 503) from e
    except SpeechProviderError as e:
        # A request the provider refused produced no audio; any other failure may have.
        refused = e.status is not None and 400 <= e.status < 500
        logger.warning("Speech synthesis failed: model=%s status=%s", selection.model_id, e.status)
        await _settle(service, budget, admission, selection, replace(event, generation_id=e.generation_id,
                                                                     provider_status=e.status),
                      "error", 0.0 if refused else None, started, error_kind="provider")
        raise TtsFailure(SPEECH_FAILED) from e

    seconds = selection.model.audio_seconds(len(audio.audio))
    cost = selection.model.price.cost(len(spoken), seconds)
    await _settle(service, budget, admission, selection,
                  replace(event, generation_id=audio.generation_id, provider_status=200, audio_bytes=len(audio.audio),
                          audio_seconds=round(seconds, 3)),
                  "success", cost, started)
    return response.model_copy(update={"audio": base64.b64encode(audio.audio).decode("ascii"),
                                       "media_type": audio.media_type, "characters": len(spoken)})


def _event(service: SpeechService, request: SpeechSegmentRequest, budget: AllowanceBudget, selection: Selection,
           segment: Segment, spoken: str) -> TtsSegmentEvent:
    source = {key: value for key, value in segment.telemetry.items() if key != "next_order"}
    return TtsSegmentEvent(
        principal_kind=budget.principal.kind, principal_id=budget.principal.id, playback_id=request.playback_id,
        segment_index=request.segment_index, text_chars=len(spoken), text_fingerprint=service.settings.fingerprint(spoken),
        source_language=request.source_language, language=selection.language, provider=selection.model.provider,
        model=selection.model_id, voice=selection.voice, output_format=selection.model.response_format,
        price_basis=selection.model.price.basis, playback_rate=request.playback_rate, status="pending", **source)


async def _settle(service: SpeechService, budget: AllowanceBudget, admission: str, selection: Selection,
                  event: TtsSegmentEvent, outcome: str, cost_usd: float | None, started: float,
                  error_kind: str | None = None) -> None:
    """Charge the segment (an unknown cost charges at least the reservation) and record it."""
    call = CallRecord(feature=FEATURE, tier="speech", provider=selection.model.provider, model=selection.model_id,
                      outcome=outcome, usage_source="estimated", cost_source="price" if cost_usd is not None else "unknown",
                      cost_usd=cost_usd)
    try:
        await budget.settle_calls(admission, [call])
    except Exception as e:  # the reservation stays charged
        logger.error("Settling a speech segment failed: %s", type(e).__name__)
    await _record(service, replace(event, status=outcome, error_kind=error_kind,
                                   latency_ms=round((time.monotonic() - started) * 1000),
                                   cost_micro_usd=usd_to_micro(cost_usd) if cost_usd is not None else None,
                                   cost_source=call.cost_source))


async def _record(service: SpeechService, event: TtsSegmentEvent) -> None:
    try:
        await service.events.record(event)
    except Exception as e:  # telemetry never fails the playback
        logger.error("Recording a speech segment event failed: %s", type(e).__name__)
