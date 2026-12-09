"""Speech telemetry (#350): one row per read-aloud segment attempt.

The allowance (``llm_quota_operation``/``llm_quota_call``) records what every AI call costs; this
table adds what only speech has: the voice and language, the segment of which playback, which
source text and its fingerprint. Refused, failed and cancelled attempts are recorded too.

It never holds text or audio. ``text_fingerprint`` is a server-keyed HMAC of the exact text
synthesized, so the same text read by different models can be compared without storing it. A
document source (``input_mode`` ``canonical_source``) is identified by its document, collection,
chunks and UTF-16 offsets, read under the caller's access when the row was written; a supplied
text (``text``) has no document fields at all. Rows are for administrative analysis by SQL;
no endpoint reads them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import sqlalchemy.sql.functions as funcs
from sqlalchemy import JSON, BigInteger, Column, DateTime, Float, Index, Integer, String
from sqlalchemy.ext.asyncio import async_sessionmaker

from semant_demo.adapters.sql.base import Base


class TtsSegmentEventRow(Base):
    __tablename__ = "tts_segment_event"

    id = Column(Integer, primary_key=True, autoincrement=True)
    recorded_at = Column(DateTime(timezone=True), server_default=funcs.now(), nullable=False)
    principal_kind = Column(String(16), nullable=False)
    principal_id = Column(String(64), nullable=False)
    quota_operation_id = Column(String(36), nullable=True)
    playback_id = Column(String(64), nullable=False)
    segment_index = Column(Integer, nullable=False)
    input_mode = Column(String(16), nullable=False)  # canonical_source | text
    document_id = Column(String(36), nullable=True)
    collection_id = Column(String(36), nullable=True)
    chunk_ids = Column(JSON, nullable=True)
    start_offset = Column(Integer, nullable=True)  # UTF-16, in the first chunk (or the supplied text)
    end_offset = Column(Integer, nullable=True)  # UTF-16, in the last chunk (or the supplied text)
    text_chars = Column(Integer, nullable=False)
    text_fingerprint = Column(String(64), nullable=True)
    source_language = Column(String(16), nullable=True)
    language = Column(String(16), nullable=False)
    provider = Column(String(32), nullable=False)
    model = Column(String(200), nullable=False)
    voice = Column(String(100), nullable=False)
    output_format = Column(String(16), nullable=False)
    playback_rate = Column(Float, nullable=True)
    status = Column(String(16), nullable=False)  # success | refused | error | cancelled
    error_kind = Column(String(64), nullable=True)
    provider_status = Column(Integer, nullable=True)
    generation_id = Column(String(200), nullable=True)
    latency_ms = Column(Integer, nullable=True)
    audio_bytes = Column(Integer, nullable=True)
    audio_seconds = Column(Float, nullable=True)
    cost_micro_usd = Column(BigInteger, nullable=True)  # NULL: unknown
    cost_source = Column(String(16), nullable=True)
    price_basis = Column(String(16), nullable=False)

    __table_args__ = (Index("ix_tts_segment_event_model", "model", "voice", "language"),
                      Index("ix_tts_segment_event_principal", "principal_kind", "principal_id"),
                      Index("ix_tts_segment_event_fingerprint", "text_fingerprint"))


@dataclass(frozen=True)
class TtsSegmentEvent:
    principal_kind: str
    principal_id: str
    playback_id: str
    segment_index: int
    input_mode: str
    text_chars: int
    language: str
    provider: str
    model: str
    voice: str
    output_format: str
    price_basis: str
    status: str
    quota_operation_id: str | None = None
    document_id: str | None = None
    collection_id: str | None = None
    chunk_ids: list[str] | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    text_fingerprint: str | None = None
    source_language: str | None = None
    playback_rate: float | None = None
    error_kind: str | None = None
    provider_status: int | None = None
    generation_id: str | None = None
    latency_ms: int | None = None
    audio_bytes: int | None = None
    audio_seconds: float | None = None
    cost_micro_usd: int | None = None
    cost_source: str | None = None


class TtsEventRepository:
    def __init__(self, session_maker: async_sessionmaker):
        self.session_maker = session_maker

    async def record(self, event: TtsSegmentEvent) -> None:
        async with self.session_maker() as session:
            session.add(TtsSegmentEventRow(**asdict(event)))
            await session.commit()
