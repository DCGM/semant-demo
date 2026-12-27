"""
Routes for span-discussion chat (``span_chat.py``) and annotation-set discussion (``set_chat.py``, #978).

``POST /api/ai/discuss_span`` streams an assistant reply (NDJSON) reasoning about
whether a single span fits its tag. Each line is a :class:`SpanChatDelta`:

- ``{"delta": "..."}`` — incremental text from the assistant
- ``{"done": true}`` — final marker; close the stream client-side
- ``{"error": "..."}`` — an error after the stream started

The reply is one AI operation, admitted against the caller's daily allowance before the
stream starts (a refusal is a 429) and settled when the stream ends, also when the client
disconnects, before the stream starts too.
"""
from __future__ import annotations

import logging
from contextlib import aclosing
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from semant_demo.adapters.llm.gateway import FeatureChat, OperationScope
from semant_demo.adapters.llm.usage import LlmRequestRefused
from semant_demo.adapters.sql.attributes import AttributeRepository
from semant_demo.config import Config
from semant_demo.features.annotations.quality_check import CheckLimits, CheckRun, prepare_check, runnable
from semant_demo.features.annotations.schemas import (
    AnnotationChatEvent, AnnotationCheckEvent, CheckAnnotationsRequest, CheckPlan, DiscussAnnotationsRequest,
    DiscussSpanRequest, SpanChatDelta,
)
from semant_demo.features.annotations.set_chat import SetChatBudget, SetDiscussion, prepare_set_discussion
from semant_demo.features.annotations.service import AnnotationStore
from semant_demo.features.annotations.span_chat import SpanDiscussion, prepare_discussion
from semant_demo.features.quota.principal import get_allowance_budget
from semant_demo.features.quota.schemas import QUOTA_EXHAUSTED_RESPONSES
from semant_demo.features.quota.service import AllowanceBudget
from semant_demo.routes.dependencies import (
    get_annotation_chat, get_annotation_check, get_annotation_store, get_attribute_definitions, get_config, get_span_chat,
)
from semant_demo.routes.streaming import OperationStreamingResponse
from semant_demo.users.auth import current_active_user
from semant_demo.users.models import User

logger = logging.getLogger(__name__)

exp_router = APIRouter()

_NDJSON_MEDIA_TYPE = "application/x-ndjson"
STREAM_FAILED_MESSAGE = "The assistant reply failed."


def _ndjson(event: SpanChatDelta | AnnotationChatEvent | AnnotationCheckEvent) -> bytes:
    return (event.model_dump_json(exclude_none=True) + "\n").encode("utf-8")


async def _stream(discussion: SpanDiscussion, operation: OperationScope) -> AsyncGenerator[bytes, None]:
    async with operation:
        try:
            async with aclosing(discussion.deltas()) as deltas:
                async for delta in deltas:
                    yield _ndjson(SpanChatDelta(delta=delta))
        except Exception as e:
            # Provider and storage errors may echo the conversation or credentials; a server
            # refusal (e.g. a conversation above the input limit) has a safe message.
            logger.error("Span discussion stream failed: %s", type(e).__name__)
            message = str(e) if isinstance(e, LlmRequestRefused) else STREAM_FAILED_MESSAGE
            yield _ndjson(SpanChatDelta(error=message))
            return
    yield _ndjson(SpanChatDelta(done=True))


@exp_router.post("/api/ai/discuss_span", response_class=StreamingResponse, responses=QUOTA_EXHAUSTED_RESPONSES)
async def discuss_span(
    body: DiscussSpanRequest,
    store: AnnotationStore = Depends(get_annotation_store),
    provider: FeatureChat = Depends(get_span_chat),
    config: Config = Depends(get_config),
    current_user: User = Depends(current_active_user),
    budget: AllowanceBudget = Depends(get_allowance_budget),
):
    """
    Stream an assistant reply discussing whether the given span fits its tag.

    The request body carries the full chat history; the backend resolves
    span / document / tag context and prepends it as a system message before
    streaming the reply from the span_chat feature's model tier.
    """
    discussion = await prepare_discussion(store, current_user, body, provider,
                                          context_chars=config.SPAN_CHAT_CONTEXT_CHARS,
                                          history_limit=config.SPAN_CHAT_HISTORY_LIMIT)
    operation = provider.operation(budget)
    await operation.admit()
    return OperationStreamingResponse(_stream(discussion, operation), operation, _NDJSON_MEDIA_TYPE)


def set_chat_budget(config: Config) -> SetChatBudget:
    return SetChatBudget(input_chars=config.ANNOTATION_CHAT_INPUT_CHARS,
                         max_annotations=config.ANNOTATION_CHAT_MAX_ANNOTATIONS,
                         context_chars=config.ANNOTATION_CHAT_CONTEXT_CHARS,
                         text_chars=config.ANNOTATION_CHAT_TEXT_CHARS,
                         history_limit=config.ANNOTATION_CHAT_HISTORY_LIMIT,
                         history_chars=config.ANNOTATION_CHAT_HISTORY_CHARS)


async def _set_stream(discussion: SetDiscussion, operation: OperationScope) -> AsyncGenerator[bytes, None]:
    evidence = discussion.evidence
    yield _ndjson(AnnotationChatEvent(coverage=evidence.coverage, sources=evidence.sources))
    async with operation:
        try:
            async with aclosing(discussion.deltas()) as deltas:
                async for delta in deltas:
                    yield _ndjson(AnnotationChatEvent(delta=delta))
        except Exception as e:
            logger.error("Annotation set discussion stream failed: %s", type(e).__name__)
            message = str(e) if isinstance(e, LlmRequestRefused) else STREAM_FAILED_MESSAGE
            yield _ndjson(AnnotationChatEvent(error=message))
            return
    yield _ndjson(AnnotationChatEvent(citations=discussion.citations()))
    yield _ndjson(AnnotationChatEvent(done=True))


@exp_router.post("/api/ai/discuss_annotations", response_class=StreamingResponse,
                 responses=QUOTA_EXHAUSTED_RESPONSES)
async def discuss_annotations(
    body: DiscussAnnotationsRequest,
    store: AnnotationStore = Depends(get_annotation_store),
    definitions: AttributeRepository = Depends(get_attribute_definitions),
    provider: FeatureChat = Depends(get_annotation_chat),
    config: Config = Depends(get_config),
    current_user: User = Depends(current_active_user),
    budget: AllowanceBudget = Depends(get_allowance_budget),
):
    """
    Stream an assistant reply about a fixed set of the collection's annotations (#978) as
    ``AnnotationChatEvent`` NDJSON lines: first the coverage of the set and the labels the reply
    may cite, then text deltas, the validated citations and ``done``.

    The set's annotations are read and checked (collection access, membership, source still in
    the collection) before the stream starts; ids that cannot be read are counted, never replaced.
    """
    operation = provider.operation(budget)
    # A cheap quota check before the set (up to thousands of annotations) is read (#1017).
    discussion = await prepare_set_discussion(store, definitions, current_user, body, provider,
                                              set_chat_budget(config), before_reading=operation.check)
    await operation.admit()
    return OperationStreamingResponse(_set_stream(discussion, operation), operation, _NDJSON_MEDIA_TYPE)


def check_limits(config: Config) -> CheckLimits:
    return CheckLimits(max_annotations=config.ANNOTATION_CHECK_MAX_ANNOTATIONS,
                       batch_size=max(1, config.ANNOTATION_CHECK_BATCH_SIZE),
                       context_chars=config.ANNOTATION_CHECK_CONTEXT_CHARS,
                       text_chars=config.ANNOTATION_CHECK_TEXT_CHARS)


@exp_router.post("/api/ai/check_annotations/plan", response_model=CheckPlan)
async def plan_annotation_check(
    body: CheckAnnotationsRequest,
    store: AnnotationStore = Depends(get_annotation_store),
    definitions: AttributeRepository = Depends(get_attribute_definitions),
    provider: FeatureChat = Depends(get_annotation_check),
    config: Config = Depends(get_config),
    current_user: User = Depends(current_active_user),
) -> CheckPlan:
    """
    What a quality check of the set (#980) would review: readable and checkable annotations, whether
    a bound is needed, batches and the reservation estimate. No model call, no allowance used.
    """
    run = await prepare_check(store, definitions, current_user, body, provider, check_limits(config))
    return run.plan


async def _check_stream(run: CheckRun) -> AsyncGenerator[bytes, None]:
    async with aclosing(run.events()) as events:
        async for event in events:
            yield _ndjson(event)


@exp_router.post("/api/ai/check_annotations", response_class=StreamingResponse,
                 responses=QUOTA_EXHAUSTED_RESPONSES)
async def check_annotations(
    body: CheckAnnotationsRequest,
    store: AnnotationStore = Depends(get_annotation_store),
    definitions: AttributeRepository = Depends(get_attribute_definitions),
    provider: FeatureChat = Depends(get_annotation_check),
    config: Config = Depends(get_config),
    current_user: User = Depends(current_active_user),
    budget: AllowanceBudget = Depends(get_allowance_budget),
):
    """
    Stream a session-only quality check of a fixed set of the collection's annotations (#980) as
    ``AnnotationCheckEvent`` NDJSON lines: ``start`` with the plan and the model's configuration,
    one ``batch`` per batch with its validated findings (or its error), then ``end`` with the
    outcome. Nothing is changed or stored. Access, the set and the plan are checked before the
    stream; the first batch is admitted against the daily allowance before it (429), each later
    one right before it is sent.
    """
    # A cheap quota check before the set is read, as for the set chat (#1017).
    run = await prepare_check(store, definitions, current_user, body, provider, check_limits(config),
                              before_reading=provider.operation(budget).check)
    runnable(run)
    await run.admit(budget)
    return OperationStreamingResponse(_check_stream(run), run, _NDJSON_MEDIA_TYPE)
