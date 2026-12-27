"""LLM gateway (adapters/llm/): tier policy, LangChain models against fake HTTP providers,
usage records for streamed, non-streamed, failed, abandoned and unmetered calls, feature
limits and operations, and cost sources (provider-reported, price, local rate, unknown)."""
import asyncio
import json
import logging

import anyio
import httpx
import openai
import pytest
import yaml
from httpx import ASGITransport
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from semant_demo.adapters.llm.gateway import FeatureChat, LlmGateway, ProviderSettings
from semant_demo.adapters.llm.models import Capability, FeatureLimits, LlmConfigurationError, ModelCatalog
from semant_demo.adapters.llm.usage import (
    LlmInputTooLarge, LlmNotConfigured, LlmOperationLimitExceeded, reported_cost,
)
from semant_demo.config import SCRIPT_PATH, Config
from semant_demo.core.request_context import current_request_id
from tests.corpus import load_corpus
from tests.fake_providers import FAKE_COST_PER_TOKEN, create_fake_provider_app

API_KEY = "sk-test-secret-key"
PROMPT = "Kdo byl Jan Novák? [doc1] Jan Novák byl kronikář. [doc2] Novák psal kroniku."

CATALOG = {
    "tiers": {
        "tiny": {"provider": "ollama", "model": "fake-tiny", "input_price": 0, "output_price": 0},
        "small": {"provider": "openai", "model": "fake-small-no-usage"},
        "medium": {"provider": "openai", "model": "fake-medium", "capabilities": ["tools"],
                   "input_price": 2.0, "output_price": 10.0},
        "large": {"provider": "google", "model": "fake-gemini"},
    },
    "features": {
        "summary": {"default": "tiny", "allowed": ["tiny", "small"]},
        "chat": {"default": "medium"},
        "gemini": {"default": "large"},
    },
}


class RecordingMetrics:
    def __init__(self):
        self.calls = []

    def record_llm_call(self, **kwargs):
        self.calls.append(kwargs)


class CountingTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner):
        self.inner = inner
        self.paths = []
        self.payloads = []

    async def handle_async_request(self, request):
        self.paths.append(request.url.path)
        self.payloads.append(json.loads(request.content))
        return await self.inner.handle_async_request(request)


@pytest.fixture
def transport():
    return CountingTransport(ASGITransport(app=create_fake_provider_app(load_corpus())))


@pytest.fixture
def metrics():
    return RecordingMetrics()


def gateway(transport, metrics=None, catalog=None, **providers) -> LlmGateway:
    settings = {"openai_api_key": API_KEY, "openai_base_url": "http://fake/openai/v1",
                "ollama_base_url": "http://fake/ollama", **providers}
    return LlmGateway(ModelCatalog.from_dict(catalog or CATALOG), ProviderSettings(**settings), metrics,
                      http_transport=transport)


def messages(text=PROMPT):
    return [{"role": "system", "content": "Odpovídej stručně."}, {"role": "user", "content": text}]


# ── tier policy ────────────────────────────────────────────────────────────

def test_the_deployed_catalog_gives_every_feature_a_permitted_tier():
    catalog = ModelCatalog.load(SCRIPT_PATH / "configs" / "llm_models.yaml")

    assert set(catalog.features) == {"search_summary", "document_summary", "context_chat", "question", "translation", "span_chat", "annotation_chat", "annotation_check", "rag"}
    for feature, policy in catalog.features.items():
        assert catalog.resolve(feature).tier == policy.default
    # Agentic RAG needs tool calling on the RAG default tier.
    assert Capability.tools in catalog.resolve("rag").capabilities


@pytest.mark.parametrize(("feature", "tier", "message"), [
    ("summary", "medium", "may not use tier medium"),
    ("summary", "gpt-4o", "Unknown model tier"),
    ("unknown", None, "No model tiers are configured"),
])
def test_a_feature_cannot_use_a_tier_or_model_it_is_not_allowed(feature, tier, message):
    with pytest.raises(LlmConfigurationError, match=message):
        ModelCatalog.from_dict(CATALOG).resolve(feature, tier)


def test_required_capabilities_are_checked():
    catalog = ModelCatalog.from_dict(CATALOG)

    assert catalog.resolve("chat", requires=[Capability.tools]).model == "fake-medium"
    with pytest.raises(LlmConfigurationError, match="lacks tools"):
        catalog.resolve("summary", requires=[Capability.tools])


@pytest.mark.parametrize(("features", "message"), [
    ({"x": {"default": "tiny", "allowed": ["small"]}}, "default tier tiny is not allowed"),
    ({"x": {"default": "huge"}}, "Invalid LLM model catalog"),
])
def test_an_inconsistent_catalog_is_rejected(features, message):
    tiers = {"tiny": CATALOG["tiers"]["tiny"], "small": CATALOG["tiers"]["small"]}
    with pytest.raises(LlmConfigurationError, match=message):
        ModelCatalog.from_dict({"tiers": tiers, "features": features})


def test_undefined_tiers_are_rejected():
    with pytest.raises(LlmConfigurationError, match="undefined tiers: large"):
        ModelCatalog.from_dict({"tiers": {"tiny": CATALOG["tiers"]["tiny"]},
                                "features": {"x": {"default": "tiny", "allowed": ["tiny", "large"]}}})



def test_deployed_openrouter_catalog_has_explicit_pricing_and_profiles():
    catalog = ModelCatalog.load(SCRIPT_PATH / "configs" / "llm_models.yaml")
    assert all(t.provider == "openai" for t in catalog.tiers.values())
    assert all(t.input_price is not None and t.output_price is not None for t in catalog.tiers.values())
    assert catalog.resolve("search_summary").reasoning == {"enabled": False}
    assert catalog.resolve("rag", "small").reasoning["effort"] == "low"
    assert catalog.resolve("question").model == "anthropic/claude-haiku-5.5"
    assert catalog.resolve("rag").tier == "medium"
    assert catalog.resolve("rag", "large").model == "anthropic/claude-sonnet-5.5"
    assert catalog.policy("rag").limits.max_calls == 20   # policy of the limited test deployment


@pytest.mark.parametrize("reasoning", [
    {"enabled": False, "effort": "low"},
    {"effort": "wrong"},
    {"exclude": "false"},
])
def test_catalog_rejects_invalid_reasoning_settings(reasoning):
    with pytest.raises(LlmConfigurationError):
        ModelCatalog.from_dict({
            "tiers": {"small": {"provider": "openai", "model": "example", "reasoning": reasoning}},
            "features": {"x": {"default": "small"}},
        })


async def test_openrouter_request_applies_tier_reasoning_and_omits_claude_temperature(transport):
    catalog = ModelCatalog.load(SCRIPT_PATH / "configs" / "llm_models.yaml")
    llm = LlmGateway(catalog, ProviderSettings(openai_api_key=API_KEY,
                     openai_base_url="http://fake/openai/v1"), http_transport=transport)
    await llm.complete("search_summary", messages(), temperature=0.0, max_tokens=50)
    await llm.complete("rag", messages(), tier="small", temperature=0.4, max_tokens=100)
    await llm.complete("span_chat", messages(), temperature=0.2, max_tokens=100)
    await llm.complete("rag", messages(), tier="large", temperature=0.3, max_tokens=100)

    assert transport.paths == ["/openai/v1/chat/completions"] * 4
    tiny, small, medium, large = transport.payloads
    assert tiny["reasoning"] == {"enabled": False}
    assert small["reasoning"] == {"effort": "low", "exclude": True}
    assert medium["reasoning"] == {"effort": "low", "exclude": True}
    assert large["reasoning"] == {"effort": "low", "exclude": True}
    assert "temperature" not in tiny and "temperature" not in small and "temperature" not in large
    assert medium["temperature"] == 0.2



def ollama_catalog(thinking=None) -> dict:
    tier = {"provider": "ollama", "model": "fake-thinking", "input_price": 0, "output_price": 0}
    return {"tiers": {"tiny": tier | ({"thinking": thinking} if thinking else {})},
            "features": {"summary": {"default": "tiny"}}}


@pytest.mark.parametrize("thinking, think", [("separate", True), ("off", False), (None, "unset")])
async def test_ollama_tier_thinking_is_separated_by_ollama_or_off(transport, thinking, think):
    llm = gateway(transport, catalog=ollama_catalog(thinking))

    reply = await llm.complete("summary", messages())
    streamed = "".join([text async for text in llm.stream("summary", messages())])

    assert [p.get("think", "unset") for p in transport.payloads] == [think, think]
    # The model's thinking (in whatever format) is never part of the answer.
    assert reply == streamed == "Fake summary of 2 passage(s); last [doc2]."


@pytest.mark.parametrize("tier", [
    {"provider": "ollama", "model": "m", "thinking": "on"},
    {"provider": "ollama", "model": "m", "thinking": True},
    {"provider": "openai", "model": "m", "thinking": "off"},   # OpenRouter tiers use reasoning
])
def test_catalog_rejects_invalid_thinking_settings(tier):
    with pytest.raises(LlmConfigurationError, match="thinking"):
        ModelCatalog.from_dict({"tiers": {"tiny": tier}, "features": {"x": {"default": "tiny"}}})


def test_an_unquoted_thinking_off_is_read_as_off():
    # YAML reads an unquoted off as false.
    spec = yaml.safe_load("tiers:\n  tiny:\n    provider: ollama\n    model: m\n    thinking: off\n"
                          "features:\n  x:\n    default: tiny\n")
    assert spec["tiers"]["tiny"]["thinking"] is False
    assert ModelCatalog.from_dict(spec).resolve("x").thinking == "off"


# ── non-streamed calls ─────────────────────────────────────────────────────

async def test_openai_compatible_call_records_provider_usage_and_estimated_cost(transport, metrics):
    reply = await gateway(transport, metrics).complete("chat", messages(), temperature=0.0, max_tokens=50)

    assert reply == "Fake summary of 2 passage(s); last [doc2]."
    assert transport.paths == ["/openai/v1/chat/completions"]
    [call] = metrics.calls
    assert call["attributes"] == {"feature": "chat", "tier": "medium", "provider": "openai",
                                  "model": "fake-medium", "usage_source": "provider",
                                  "cost_source": "price"}
    input_tokens = len(" ".join(m["content"] for m in messages()).split())
    assert (call["outcome"], call["input_tokens"], call["output_tokens"]) == ("success", input_tokens, 7)
    assert call["cost_usd"] == pytest.approx((input_tokens * 2.0 + 7 * 10.0) / 1_000_000)


async def test_ollama_call_records_provider_usage(transport, metrics):
    reply = await gateway(transport, metrics).complete("summary", messages())

    assert reply == "Fake summary of 2 passage(s); last [doc2]."
    assert transport.paths == ["/ollama/api/chat"]
    [call] = metrics.calls
    assert call["attributes"]["provider"] == "ollama" and call["attributes"]["usage_source"] == "provider"
    assert call["output_tokens"] == 7 and call["cost_usd"] == 0


async def test_missing_provider_usage_is_estimated_not_reported_as_zero(transport, metrics):
    await gateway(transport, metrics).complete("summary", messages(), tier="small")

    [call] = metrics.calls
    assert call["attributes"]["usage_source"] == "estimated"
    assert call["input_tokens"] > 0 and call["output_tokens"] > 0
    assert call["cost_usd"] is None   # the small tier has no price


async def test_calls_inside_langchain_chains_are_metered(transport, metrics):
    model = gateway(transport, metrics).chat_model("chat", temperature=0.0)
    chain = ChatPromptTemplate.from_messages([("user", "{question}")]) | model | StrOutputParser()

    await chain.ainvoke({"question": PROMPT})
    await chain.ainvoke({"question": PROMPT})

    assert [c["attributes"]["feature"] for c in metrics.calls] == ["chat", "chat"]
    assert all(c["attributes"]["usage_source"] == "provider" for c in metrics.calls)


async def test_models_with_the_same_options_are_shared(transport):
    llm = gateway(transport)

    assert llm.chat_model("chat", temperature=0.2) is llm.chat_model("chat", temperature=0.2)
    assert llm.chat_model("chat", temperature=0.2) is not llm.chat_model("chat", temperature=0.3)


async def test_provider_errors_are_recorded_and_raised(transport, metrics):
    llm = gateway(transport, metrics, openai_base_url="http://fake/unfaked/v1")

    with pytest.raises(Exception):
        await llm.complete("chat", messages())

    [call] = metrics.calls
    assert call["outcome"] == "error" and call["attributes"]["usage_source"] == "estimated"
    assert call["input_tokens"] > 0 and call["output_tokens"] == 0


@pytest.mark.parametrize(("feature", "setting"), [("chat", "OPENAI_API_KEY"), ("gemini", "GOOGLE_API_KEY")])
async def test_a_provider_without_a_key_is_refused_before_any_request(transport, metrics, feature, setting,
                                                                      monkeypatch):
    # Not even a key in the process environment is used.
    monkeypatch.setenv("OPENAI_API_KEY", "process-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "process-key")
    llm = gateway(transport, metrics, openai_api_key="", google_api_key="")

    with pytest.raises(LlmNotConfigured, match=f"{setting} is not configured on the server"):
        await llm.complete(feature, messages())

    assert transport.paths == [] and metrics.calls == []


# ── streamed calls ─────────────────────────────────────────────────────────

@pytest.mark.parametrize(("feature", "path"), [("chat", "/openai/v1/chat/completions"),
                                               ("summary", "/ollama/api/chat")])
async def test_streamed_reply_records_provider_usage(transport, metrics, feature, path):
    chat = FeatureChat(gateway(transport, metrics), feature, temperature=0.4, max_tokens=100)

    deltas = [d async for d in chat.stream("Odpovídej stručně.", [{"role": "user", "content": PROMPT}])]

    assert len(deltas) > 1 and "".join(deltas) == "Fake summary of 2 passage(s); last [doc2]."
    assert transport.paths == [path]
    [call] = metrics.calls
    assert (call["outcome"], call["attributes"]["usage_source"], call["output_tokens"]) == ("success", "provider", 7)


async def test_abandoned_stream_records_the_partial_call_as_cancelled(transport, metrics):
    stream = gateway(transport, metrics).stream("chat", messages())

    first = await anext(stream)
    await stream.aclose()

    [call] = metrics.calls
    assert call["outcome"] == "cancelled" and call["attributes"]["usage_source"] == "estimated"
    assert call["output_tokens"] == -(-len(first) // 4)


async def test_missing_key_fails_a_stream_before_any_request(transport, metrics):
    chat = FeatureChat(gateway(transport, metrics, openai_api_key=""), "chat")

    with pytest.raises(LlmNotConfigured, match="OPENAI_API_KEY"):
        [d async for d in chat.stream("instructions", [{"role": "user", "content": "?"}])]
    assert transport.paths == [] and metrics.calls == []


# ── closing provider clients (#586) ────────────────────────────────────────

@pytest.fixture
def google_closes(monkeypatch):
    """The Google models whose public ``aclose()`` was called (no Google request is ever made)."""
    from langchain_google_genai import ChatGoogleGenerativeAI
    original = ChatGoogleGenerativeAI.aclose
    closed = []

    async def aclose(self):
        await asyncio.sleep(0)  # a checkpoint, where a cancellation would interrupt the close
        await original(self)
        closed.append(self)

    monkeypatch.setattr(ChatGoogleGenerativeAI, "aclose", aclose)
    return closed


async def test_models_on_the_test_transport_share_one_client_that_close_closes(transport):
    llm = gateway(transport)
    first, second = llm.chat_model("chat", temperature=0.2), llm.chat_model("summary", tier="small")
    await llm.complete("chat", messages(), temperature=0.2)
    stream = llm.stream("chat", messages())
    [d async for d in stream]

    client = first.http_async_client
    assert second.http_async_client is client and not client.is_closed

    await llm.close()

    assert client.is_closed


async def test_close_closes_the_cached_google_models(transport, google_closes):
    llm = gateway(transport)
    google = [llm.chat_model("gemini", temperature=t) for t in (0.1, 0.2)]
    llm.chat_model("chat")
    llm.chat_model("summary")

    await llm.close()

    assert google_closes == google


async def test_a_google_stream_closes_its_model_when_it_ends(transport, google_closes):
    llm = gateway(transport)  # no Google key: the stream fails before any request

    with pytest.raises(LlmNotConfigured):
        [d async for d in llm.stream("gemini", messages())]

    assert len(google_closes) == 1


async def test_a_cancelled_google_stream_still_closes_its_model(transport, google_closes):
    llm = gateway(transport)

    with anyio.CancelScope() as scope:
        scope.cancel()  # as a disconnected client's streaming response is
        [d async for d in llm.stream("gemini", messages())]

    assert len(google_closes) == 1


async def test_a_gateway_without_a_test_transport_closes_too(google_closes):
    llm = LlmGateway(ModelCatalog.from_dict(CATALOG), ProviderSettings())
    google = llm.chat_model("gemini")

    await llm.close()

    assert google_closes == [google]


async def test_a_closed_test_gateway_never_falls_back_to_the_network(transport):
    llm = gateway(transport, max_retries=0)
    await llm.close()

    with pytest.raises(openai.APIConnectionError) as failure:
        await llm.complete("chat", messages())
    assert "client has been closed" in str(failure.value.__cause__)  # the closed fake, not a real client
    assert transport.paths == []


async def test_a_failing_close_is_logged_and_the_rest_are_still_closed(transport, monkeypatch, caplog):
    from langchain_google_genai import ChatGoogleGenerativeAI
    attempts = []

    async def aclose(self):
        attempts.append(self)
        if len(attempts) == 1:
            raise RuntimeError("closed on another event loop")

    monkeypatch.setattr(ChatGoogleGenerativeAI, "aclose", aclose)
    llm = gateway(transport)
    google = [llm.chat_model("gemini", temperature=t) for t in (0.1, 0.2)]
    client = llm.chat_model("chat").http_async_client

    with caplog.at_level(logging.WARNING, logger="semant_demo.adapters.llm.gateway"):
        await llm.close()
        await llm.close()  # a second close has nothing left to close

    assert attempts == google and client.is_closed
    assert "Closing the clients of an LLM model failed: RuntimeError" in caplog.text


# ── content-free records ───────────────────────────────────────────────────

async def test_usage_log_carries_identity_but_no_content_or_secrets(transport, caplog):
    caplog.set_level(logging.INFO, logger="semant_demo.adapters.llm.usage")
    token = current_request_id.set("req-123")
    try:
        await gateway(transport).complete("chat", messages())
    finally:
        current_request_id.reset(token)

    [record] = [r for r in caplog.records if r.name == "semant_demo.adapters.llm.usage"]
    fields = {k: v for k, v in vars(record).items() if k.startswith(("llm.", "request."))}
    assert fields["request.id"] == "req-123"
    assert fields["llm.feature"] == "chat" and fields["llm.tier"] == "medium" and fields["llm.model"] == "fake-medium"
    assert fields["llm.usage_source"] == "provider" and fields["llm.cost_usd"] > 0
    assert fields["llm.cost_source"] == "price"
    rendered = record.getMessage() + repr(vars(record))
    for secret_or_content in (API_KEY, "Novák", "kronik", "Fake summary"):
        assert secret_or_content not in rendered


# ── limits (#397) ──────────────────────────────────────────────────────────

LIMITED = {
    "tiers": {**CATALOG["tiers"],
              "small": {"provider": "openai", "model": "fake-small-reported-cost", "input_price": 2.0,
                        "output_price": 10.0},
              "large": {"provider": "ollama", "model": "fake-local", "price_basis": "local_rate",
                        "input_price": 0.5, "output_price": 1.5}},
    "features": {
        "chat": {"default": "medium", "allowed": ["small", "medium", "large"],
                 "limits": {"max_output_tokens": 100, "max_input_tokens": 40, "max_calls": 2}},
        "unpriced": {"default": "tiny", "allowed": ["tiny"]},
    },
}
LIMITED["tiers"]["tiny"] = {"provider": "openai", "model": "fake-unpriced"}


def test_the_deployed_catalog_sets_explicit_limits_for_every_feature():
    with open(SCRIPT_PATH / "configs" / "llm_models.yaml") as f:
        raw = yaml.safe_load(f)
    catalog = ModelCatalog.load(SCRIPT_PATH / "configs" / "llm_models.yaml")

    for name, spec in raw["features"].items():
        assert set(spec["limits"]) == {"max_output_tokens", "max_input_tokens", "max_calls", "reserve_usd"}
        assert catalog.policy(name).limits == FeatureLimits(**spec["limits"])
        # A guest's default daily allowance admits a few operations of every feature.
        assert 0 < catalog.policy(name).limits.reserve_usd <= Config(environ={}).LLM_QUOTA_GUEST_DAILY_USD / 2
    # Multi-call operations have room for their documented fan-out; single calls do not.
    assert catalog.policy("search_summary").limits.max_calls >= 2 * 10 + 1
    assert catalog.policy("rag").limits.max_calls > catalog.policy("question").limits.max_calls == 1


def test_a_feature_without_limits_gets_the_conservative_defaults():
    assert ModelCatalog.from_dict(CATALOG).policy("chat").limits == FeatureLimits()


@pytest.mark.parametrize(("change", "message"), [
    ({"features": {"x": {"default": "tiny", "limits": {"max_calls": 0}}}}, "positive integer"),
    ({"features": {"x": {"default": "tiny", "limits": {"max_tokens": 10}}}}, "Unsupported limits"),
    ({"features": {"x": {"default": "tiny", "limits": {"max_output_tokens": True}}}}, "positive integer"),
    ({"tiers": {"tiny": {"provider": "ollama", "model": "m", "price_basis": "local_rate"}}}, "local_rate tier needs"),
    ({"tiers": {"tiny": {"provider": "ollama", "model": "m", "price_basis": "local_rate", "input_price": 0}}},
     "local_rate tier needs"),
    ({"tiers": {"tiny": {"provider": "openai", "model": "m", "input_price": -1, "output_price": 1}}}, "non-negative"),
    ({"tiers": {"tiny": {"provider": "openai", "model": "m", "input_price": float("nan"), "output_price": 1}}},
     "finite non-negative"),
    ({"tiers": {"tiny": {"provider": "openai", "model": "m", "input_price": 1, "output_price": float("inf")}}},
     "finite non-negative"),
    ({"tiers": {"tiny": {"provider": "openai", "model": "m", "price_basis": "invoice"}}}, "Invalid"),
])
def test_invalid_limits_and_prices_are_rejected(change, message):
    data = {"tiers": {"tiny": CATALOG["tiers"]["tiny"]}, "features": {"x": {"default": "tiny"}}, **change}
    with pytest.raises(LlmConfigurationError, match=message):
        ModelCatalog.from_dict(data)


@pytest.mark.parametrize(("requested", "sent"), [(None, 100), (50, 50), (5000, 100)])
async def test_output_tokens_are_capped_by_the_feature_limit(transport, requested, sent):
    llm = gateway(transport, catalog=LIMITED)

    await llm.complete("chat", messages("Krátce."), max_tokens=requested)
    [d async for d in llm.stream("chat", messages("Krátce."), max_tokens=requested)]
    await llm.chat_model("chat", max_tokens=requested).ainvoke("Krátce.")

    # LangChain sends max_tokens as Chat Completions max_completion_tokens.
    assert [p["max_completion_tokens"] for p in transport.payloads] == [sent] * 3


async def test_an_input_above_the_limit_is_refused_before_any_request(transport, metrics, caplog):
    llm = gateway(transport, metrics, catalog=LIMITED)
    long_prompt = "Novák " * 40   # about 60 estimated tokens, the limit is 40

    with pytest.raises(LlmInputTooLarge, match="too large") as refused:
        await llm.complete("chat", messages(long_prompt))
    with pytest.raises(LlmInputTooLarge):
        [d async for d in llm.stream("chat", messages(long_prompt))]

    assert refused.value.status_code == 413
    assert transport.paths == [] and metrics.calls == []
    assert "Novák" not in caplog.text and "LLM call refused" in caplog.text


async def test_calls_beyond_the_operation_limit_are_refused(transport, metrics):
    llm = gateway(transport, metrics, catalog=LIMITED)

    async with llm.operation("chat") as operation:
        await llm.complete("chat", messages("Krátce."))
        await llm.chat_model("chat", tier="small").ainvoke("Krátce.")
        with pytest.raises(LlmOperationLimitExceeded, match="more than the 2 language model calls"):
            await llm.complete("chat", messages("Krátce."))
    # Outside an operation, single calls are not counted.
    await llm.complete("chat", messages("Krátce."))

    assert len(transport.paths) == 3
    assert (operation.started_calls, operation.finished_calls, operation.unknown_cost_calls) == (2, 2, 0)
    assert operation.cost_sources == {"price", "provider"}
    assert operation.cost_usd == pytest.approx(sum(c["cost_usd"] for c in metrics.calls[:2]))


async def test_parallel_calls_share_the_operation_and_nested_operations_reuse_it(transport):
    llm = gateway(transport, catalog=LIMITED)

    async with llm.operation("chat") as outer:
        async with llm.operation("chat") as inner:
            assert inner is outer
        results = await asyncio.gather(*(llm.complete("chat", messages("Krátce.")) for _ in range(3)),
                                       return_exceptions=True)

    assert sum(isinstance(r, LlmOperationLimitExceeded) for r in results) == 1
    assert outer.started_calls == 2 and len(transport.paths) == 2


async def test_the_operation_log_is_content_free(transport, caplog):
    caplog.set_level(logging.INFO, logger="semant_demo.adapters.llm.usage")
    llm = gateway(transport, catalog=LIMITED)

    async with llm.operation("chat"):
        await llm.complete("chat", messages())

    [record] = [r for r in caplog.records if r.getMessage() == "LLM operation finished"]
    fields = {k: v for k, v in vars(record).items() if k.startswith("llm.")}
    assert fields["llm.feature"] == "chat" and fields["llm.operation.calls"] == 1
    assert fields["llm.operation.max_calls"] == 2 and fields["llm.operation.cost_usd"] > 0
    assert fields["llm.operation.cost_sources"] == "price"
    assert "Novák" not in repr(vars(record))


def test_provider_requests_have_a_timeout_and_few_retries(transport):
    llm = gateway(transport, catalog=LIMITED, timeout_seconds=7.0, max_retries=0)

    openai_model = llm.chat_model("chat")
    ollama_model = llm.chat_model("chat", tier="large")

    assert (openai_model.request_timeout, openai_model.max_retries) == (7.0, 0)
    assert ollama_model.client_kwargs["timeout"] == 7.0


# ── cost sources (#397) ────────────────────────────────────────────────────

async def test_a_provider_reported_cost_is_preferred_to_the_tier_prices(transport, metrics):
    llm = gateway(transport, metrics, catalog=LIMITED)

    await llm.complete("chat", messages("Krátce."), tier="small")
    [d async for d in llm.stream("chat", messages("Krátce."), tier="small")]

    for call in metrics.calls:
        assert call["attributes"]["cost_source"] == "provider"
        tokens = call["input_tokens"] + call["output_tokens"]
        assert call["cost_usd"] == pytest.approx(tokens * FAKE_COST_PER_TOKEN)
        assert call["cost_usd"] != pytest.approx((call["input_tokens"] * 2 + call["output_tokens"] * 10) / 1e6)


async def test_an_invalid_reported_cost_falls_back_to_the_tier_prices(transport, metrics):
    catalog = {**LIMITED, "tiers": {**LIMITED["tiers"], "small": {
        "provider": "openai", "model": "fake-negative-cost", "input_price": 2.0, "output_price": 10.0}}}
    llm = gateway(transport, metrics, catalog=catalog)

    await llm.complete("chat", messages("Krátce."), tier="small")
    [d async for d in llm.stream("chat", messages("Krátce."), tier="small")]

    for call in metrics.calls:
        assert (call["attributes"]["usage_source"], call["attributes"]["cost_source"]) == ("provider", "price")
        assert call["cost_usd"] == pytest.approx((call["input_tokens"] * 2 + call["output_tokens"] * 10) / 1e6)


async def test_without_a_reported_cost_provider_tokens_times_prices_are_used(transport, metrics):
    await gateway(transport, metrics, catalog=LIMITED).complete("chat", messages("Krátce."))

    [call] = metrics.calls
    assert (call["attributes"]["usage_source"], call["attributes"]["cost_source"]) == ("provider", "price")
    assert call["cost_usd"] == pytest.approx((call["input_tokens"] * 2 + call["output_tokens"] * 10) / 1e6)


async def test_estimated_tokens_are_priced_and_marked_as_estimated(transport, metrics):
    catalog = {**LIMITED, "tiers": {**LIMITED["tiers"], "medium": {
        "provider": "openai", "model": "fake-no-usage", "input_price": 2.0, "output_price": 10.0}}}

    await gateway(transport, metrics, catalog=catalog).complete("chat", messages("Krátce."))

    [call] = metrics.calls
    assert (call["attributes"]["usage_source"], call["attributes"]["cost_source"]) == ("estimated", "price")
    assert call["cost_usd"] > 0


async def test_an_unpriced_call_has_an_unknown_cost_never_zero(transport, metrics):
    llm = gateway(transport, metrics, catalog=LIMITED)

    async with llm.operation("unpriced") as operation:
        await llm.complete("unpriced", messages("Krátce."))

    [call] = metrics.calls
    assert call["attributes"]["cost_source"] == "unknown" and call["cost_usd"] is None
    assert operation.unknown_cost_calls == 1 and operation.cost_usd == 0


async def test_a_local_tier_is_charged_its_configured_rate(transport, metrics):
    await gateway(transport, metrics, catalog=LIMITED).complete("chat", messages("Krátce."), tier="large")

    [call] = metrics.calls
    assert call["attributes"]["provider"] == "ollama" and call["attributes"]["cost_source"] == "local_rate"
    assert call["cost_usd"] == pytest.approx((call["input_tokens"] * 0.5 + call["output_tokens"] * 1.5) / 1e6)


async def test_failed_and_abandoned_calls_are_priced_from_estimates(transport, metrics):
    failing = gateway(transport, metrics, catalog=LIMITED, openai_base_url="http://fake/unfaked/v1")
    with pytest.raises(Exception):
        await failing.complete("chat", messages("Krátce."), tier="small")
    stream = gateway(transport, metrics, catalog=LIMITED).stream("chat", messages("Krátce."), tier="small")
    await anext(stream)
    await stream.aclose()

    assert [(c["outcome"], c["attributes"]["usage_source"], c["attributes"]["cost_source"]) for c in metrics.calls] \
        == [("error", "estimated", "price"), ("cancelled", "estimated", "price")]
    assert all(c["cost_usd"] > 0 for c in metrics.calls)


@pytest.mark.parametrize(("usage", "cost"), [
    ({"cost": 0.0012}, 0.0012),
    ({"cost": 0}, 0.0),
    ({"cost": 0.0001, "is_byok": True, "cost_details": {"upstream_inference_cost": 0.002}}, 0.0021),
    ({"cost": 0.0001, "cost_details": {"upstream_inference_cost": 0.002}}, 0.0001),
    ({"prompt_tokens": 3}, None),
    ({"cost": "0.1"}, None),
    ({"cost": -0.001}, None),
    ({"cost": float("nan")}, None),
    ({"cost": float("inf")}, None),
    ({"cost": 0.0001, "is_byok": True, "cost_details": {"upstream_inference_cost": -0.002}}, None),
    ({"cost": 0.0001, "is_byok": True, "cost_details": {"upstream_inference_cost": float("nan")}}, None),
    (None, None),
])
def test_reported_cost_reads_openrouter_usage(usage, cost):
    assert reported_cost(usage) == (pytest.approx(cost) if cost is not None else None)
