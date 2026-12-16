"""Deterministic HTTP stand-ins for the embedding service, an OpenAI-compatible embedding
endpoint (``/openai/v1/embeddings``: the second search vector), Topicer and LLM chat
(Ollama ``/ollama/api/chat`` and OpenAI-compatible ``/openai/v1/chat/completions``) and speech
(``/openai/v1/audio/speech``: silent wav).

Used by the browser-test profile (``tests/e2e_server.py``), where the backend reaches its
providers over HTTP, and as the ``llm_transport`` of the LLM gateway in tests. Every other
provider route answers 501, so a feature that would call an unfaked provider fails
visibly instead of reaching a real service; ``retry-after-ms: 1`` lets the OpenAI client
retry it without its backoff of up to a second.

Chat replies report token usage (whitespace-separated words) unless the requested model
name contains ``no-usage``. OpenAI-compatible replies also report an OpenRouter-style
``usage.cost`` (``FAKE_COST_PER_TOKEN`` per token) when the model name contains
``reported-cost``, also in the final usage chunk of a stream, and an invalid negative one when
it contains ``negative-cost``. With tools offered, the OpenAI fake acts as a minimal agent:
it searches for the question, then synthesizes the found passages, then answers.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from semant_demo.benchmarks.search_relevance import prompts as benchmark_prompts
from semant_demo.features.annotations.check_prompts import CHECK_REQUEST
from semant_demo.features.translation.prompts import TRANSLATION_REQUEST
from semant_demo.maintenance.chunk_titles import EXCERPT_BLOCK, LANGUAGE_BLOCK
from tests.corpus import Corpus
from tests.fakes import SECOND_VECTOR, fake_embedding, second_embedding

FAKE_REASON = "fake provider: tag example found in text"
FAKE_COST_PER_TOKEN = 3e-6
# Read without importing semant_demo, whose settings must see the profile's environment.
DEFAULT_LLM_MODELS_CONFIG = Path(__file__).parents[1] / "semant_demo" / "configs" / "llm_models.yaml"
# The annotation vector embedded by the fake embedding service; its `id` is the one stored in
# existing local development data.
FAKE_ANNOTATION_VECTOR_CONFIG = Path(__file__).parents[1] / "semant_demo" / "configs" / "annotation_vector_gemma.yaml"


FAKE_SPEECH_SECONDS_PER_CHAR = 0.03
"""Length of the fake speech: short, so a browser test plays segments through quickly."""
FAKE_SPEECH_RATE = 8000


def fake_speech_wav(text: str) -> bytes:
    """A silent 8 kHz mono 8-bit wav of ``FAKE_SPEECH_SECONDS_PER_CHAR`` per character."""
    samples = max(int(len(text) * FAKE_SPEECH_SECONDS_PER_CHAR * FAKE_SPEECH_RATE), 1)
    header = (b"RIFF" + (36 + samples).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
              + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") + FAKE_SPEECH_RATE.to_bytes(4, "little")
              + FAKE_SPEECH_RATE.to_bytes(4, "little") + (1).to_bytes(2, "little") + (8).to_bytes(2, "little")
              + b"data" + samples.to_bytes(4, "little"))
    return header + b"\x80" * samples


def fake_speech_pcm(text: str) -> bytes:
    """Silent raw 16-bit pcm, as long as ``fake_speech_wav`` at 8 kHz (shorter at a higher rate)."""
    return b"\x00\x00" * max(int(len(text) * FAKE_SPEECH_SECONDS_PER_CHAR * FAKE_SPEECH_RATE), 1)


def fake_provider_environ(config_dir: Path, fake_url: str, fake_port: int) -> dict[str, str]:
    """Application settings that point every AI provider at the fakes served on
    ``fake_url`` (port ``fake_port``), with no API keys, so no live or paid provider can be
    reached (tiers on keyed providers are refused before any request). Writes the model tier
    catalog and the search vectors they use into ``config_dir``; the annotation vector
    uses the fake embedding service. Used by the browser-test
    profile (``tests/e2e_server.py``) and the local development profile (``tests/local_dev.py``)."""
    # The default model tiers without per-tier endpoints: every tier uses the fake provider.
    catalog = yaml.safe_load(DEFAULT_LLM_MODELS_CONFIG.read_text())
    for tier in catalog["tiers"].values():
        tier.pop("base_url", None)
    llm_models_path = config_dir / "llm_models.yaml"
    llm_models_path.write_text(yaml.safe_dump(catalog))
    # Both named chunk vectors of the fixture store (#217), embedded by the fake providers.
    search_vectors_path = config_dir / "search_vectors.yaml"
    search_vectors_path.write_text(yaml.safe_dump({"default": "fake-default", "vectors": [
        {"id": "fake-default", "name": "Fake default", "description": "The test store's default vector.",
         "target_vector": "default", "embedding": {"provider": "embedding_service"}, "private_text": True},
        {"id": "fake-small", "name": "Fake small", "description": "The test store's second vector.",
         "target_vector": SECOND_VECTOR, "embedding": {"provider": "openai", "base_url": f"{fake_url}/openai/v1",
                                                 "model": "fake-small"}, "private_text": True},
    ]}))
    return {
        "LLM_MODELS_CONFIG": str(llm_models_path),
        "SEARCH_VECTORS_CONFIG": str(search_vectors_path),
        "ANNOTATION_VECTOR_CONFIG": str(FAKE_ANNOTATION_VECTOR_CONFIG),
        "EMBEDDING_SERVICE_HOST": "127.0.0.1",
        "EMBEDDING_SERVICE_PORT": str(fake_port),
        "TOPICER_URL": fake_url,
        "OPENAI_API_URL": f"{fake_url}/openai/v1",
        "OLLAMA_URLS": f"{fake_url}/ollama",
        "OPENAI_API_KEY": "e2e-fake-openrouter-key",
        "GOOGLE_API_KEY": "",
    }


FAKE_THINKING = "The request asks for an answer.\nI will give it on one line."
"""The reasoning of a fake Ollama model asked to think; never part of the answer."""

TITLE_EXCERPT = EXCERPT_BLOCK.split("{text}")[0]
"""Marks a chunk title request: the excerpt block of maintenance/chunk_titles.py's prompt."""
TITLE_INSTRUCTION = "\n\n" + LANGUAGE_BLOCK.split("{language}")[0]
"""Ends the excerpt of a chunk title request: the language instruction that follows it."""


def fake_title(excerpt: str) -> str:
    """The deterministic title of a chunk title request: the excerpt's first four words."""
    return " ".join(excerpt.split()[:4])


# ---- search benchmark generator (semant_demo/benchmarks/search_relevance/prompts.py) ----
# Markers in a passage or query steer the fake: FAKE-INVALID (an intent reply that is not JSON),
# FAKE-COPY (a query copying the passage, also when regenerated), FAKE-UNTRANSLATABLE (no
# translation), FAKE-IRRELEVANT (the judge grades the passage 0).
FAKE_TRANSLATION_MARK = {"ces": "a", "eng": "the", "deu": "und"}
"""A word appended to a fake translation into the language (the language heuristic sees it)."""


def _between(prompt: str) -> str:
    return prompt.split("<<<\n", 1)[1].rsplit("\n>>>", 1)[0]


def fake_intent(prompt: str) -> str:
    """Need and query of an intent request: the query is every other word of the passage's first
    ten (so it shares words with the passage without copying a phrase); the need names its
    first three words."""
    passage = _between(prompt)
    if "FAKE-INVALID" in passage:
        return "I cannot write JSON today."
    found = passage.split()
    query = " ".join(found) if "FAKE-COPY" in passage else " ".join(found[:10:2])
    return json.dumps({"need": f"Information about {' '.join(found[:3])}.", "query": query}, ensure_ascii=False)


def fake_translation(prompt: str) -> str:
    """The query with the target language's ``FAKE_TRANSLATION_MARK`` word appended."""
    query = _between(prompt)
    if "FAKE-UNTRANSLATABLE" in query:
        return "{}"
    code = re.findall(r"\((\w{3})\)\.\nReply", prompt)[-1]
    return json.dumps({"translation": f"{query} {FAKE_TRANSLATION_MARK.get(code, code)}"}, ensure_ascii=False)


def fake_reader_translation(prompt: str) -> str:
    """A contextual translation (#349): ``Fake translation (<target code>): <source text>``, so a test
    can tell the target language and the source the server read."""
    code = re.search(re.escape(TRANSLATION_REQUEST) + r" \w+ \((\w{3})\)\.", prompt).group(1)
    return f"Fake translation ({code}): {_between(prompt)}"


def fake_judgement(prompt: str) -> str:
    """2 when every query word is in the passage, 1 when some are, else 0 (FAKE-IRRELEVANT: 0)."""
    passage = _between(prompt)
    if "FAKE-IRRELEVANT" in passage:
        return "0"
    query = set(prompt.split("\nQuery: ", 1)[1].split("\n", 1)[0].lower().split())
    words = set(passage.lower().split())
    return "2" if query <= words else "1" if query & words else "0"


def fake_check(prompt: str) -> str:
    """A quality check's batch (#980): suggests reviewing its first annotation (an attribute check:
    for its first attribute), with the last other tag or value offered as the alternative."""
    annotations = prompt.rsplit("<annotations>", 1)[1]
    first = re.search(r"^\[(A[0-9]+)]", annotations, re.MULTILINE)
    if first is None:
        return '{"findings": []}'
    finding: dict[str, Any] = {"annotation": first.group(1), "reason": "Fake review: the text may not match the definition."}
    attribute = re.search(r"^values: \[(B[0-9]+)]", annotations, re.MULTILINE)
    if attribute is not None:
        finding["attribute"] = attribute.group(1)
        values = re.findall(rf"^\[({attribute.group(1)}\.[0-9]+)]", prompt, re.MULTILINE)
        if len(values) > 1:
            finding["suggestion"] = values[-1]
    else:
        others = re.findall(r"^\[(T[0-9]+)]", prompt, re.MULTILINE)
        if others:
            finding["suggestion"] = others[-1]
    return json.dumps({"findings": [finding]})


def fake_chat_answer(messages: list[dict[str, Any]]) -> str:
    """Names how many ``[docN]`` passages the last user message holds and cites the last
    one, so a test can tell which subset of results was sent (citations are numbered per
    prompt). The system prompt is ignored (it shows example labels), except that an annotation-set
    discussion (#978) gets ``Fake answer about N annotation(s); first [A1], last [AN].``. A chunk title request
    gets ``fake_title`` of its excerpt, a contextual translation ``fake_reader_translation``; the
    search benchmark generator's requests get ``fake_intent``, ``fake_translation`` and
    ``fake_judgement``."""
    user_messages = [m for m in messages if m.get("role") == "user"]
    prompt = str(user_messages[-1].get("content", "")) if user_messages else ""
    system = next((str(m.get("content", "")) for m in messages if m.get("role") == "system"), "")
    if prompt.endswith(CHECK_REQUEST):
        return fake_check(prompt)
    if "\n<annotations>\n" in system:  # an annotation-set discussion (#978): cites its first and last label
        annotations = re.findall(r"^\[(A[0-9]+)]", system.rsplit("\n<annotations>\n", 1)[1], re.MULTILINE)
        return f"Fake answer about {len(annotations)} annotation(s); first [{annotations[0]}], last [{annotations[-1]}]."
    if TITLE_EXCERPT in prompt:
        return fake_title(prompt.split(TITLE_EXCERPT, 1)[1].rsplit(TITLE_INSTRUCTION, 1)[0])
    if prompt.startswith(TRANSLATION_REQUEST):
        return fake_reader_translation(prompt)
    if benchmark_prompts.INTENT_REQUEST in prompt:
        return fake_intent(prompt)
    if benchmark_prompts.TRANSLATION_REQUEST in prompt:
        return fake_translation(prompt)
    if prompt.endswith(benchmark_prompts.JUDGE_REQUEST):
        return fake_judgement(prompt)
    labels = sorted({int(n) for n in re.findall(r"\[doc ?([1-9][0-9]*)]", prompt)})
    if not labels:
        return "Fake summary without passages."
    return f"Fake summary of {len(labels)} passage(s); last [doc{labels[-1]}]."


def _pieces(text: str) -> list[str]:
    """``text`` split into streamed deltas that join back to it."""
    words = text.split(" ")
    return [words[0]] + [" " + w for w in words[1:]]


def _words(messages: list[dict[str, Any]]) -> int:
    return sum(len(str(m.get("content") or "").split()) for m in messages)


def _reports_usage(body: dict) -> bool:
    return "no-usage" not in str(body.get("model", ""))


def _reports_cost(body: dict) -> bool:
    return "reported-cost" in str(body.get("model", ""))


def fake_agent_step(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The tool call the fake agent makes next, or ``None`` when it answers."""
    called = [c["function"]["name"] for m in messages if m.get("role") == "assistant"
              for c in m.get("tool_calls") or []]
    question = next(str(m.get("content")) for m in messages if m.get("role") == "user")
    if "weaviate_search" not in called:
        return {"name": "weaviate_search", "arguments": {"query": question}}
    if "synthesize_evidence" not in called:
        found = next(str(m.get("content")) for m in reversed(messages) if m.get("role") == "tool")
        return {"name": "synthesize_evidence", "arguments": {"question": question, "retrieved_documents": found}}
    return None


def openai_chat_reply(body: dict) -> dict[str, Any]:
    """The assistant ``message`` an OpenAI-compatible endpoint returns for ``body``."""
    messages = body.get("messages", [])
    step = fake_agent_step(messages) if body.get("tools") else None
    if step is not None:
        call_id = f"call_{len(messages)}"
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": call_id, "type": "function",
            "function": {"name": step["name"], "arguments": json.dumps(step["arguments"], ensure_ascii=False)}}]}
    if body.get("tools"):
        synthesized = next(str(m.get("content")) for m in reversed(messages) if m.get("role") == "tool")
        return {"role": "assistant", "content": synthesized}
    return {"role": "assistant", "content": fake_chat_answer(messages)}


def propose_spans(text: str, tags: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One proposal per occurrence of a tag example in ``text`` (Python str offsets)."""
    proposals = []
    for tag in tags:
        for example in tag.get("examples") or []:
            start = text.find(example) if example else -1
            while start >= 0:
                proposals.append({
                    "tag": {"id": tag["id"], "name": tag.get("name", "")},
                    "span_start": start,
                    "span_end": start + len(example),
                    "reason": FAKE_REASON,
                    "confidence": 1.0,
                })
                start = text.find(example, start + 1)
    return proposals


FAKE_TOPICER_CALL_COST_USD = 0.0001
"""Reported cost of each fake Topicer model call."""
FAKE_TOPICER_CONFIGS = ("llm-openrouter", "fake-local")
"""Configurations the fake Topicer lists; the first is the backend's default ``TOPICER_CONFIG_NAME``."""


def _require_config(config_name: str | None) -> None:
    # As the real Topicer: an unknown configuration is 404.
    if config_name is not None and config_name not in FAKE_TOPICER_CONFIGS:
        raise HTTPException(404, f"Config {config_name} not found.")


def fake_topicer_usage(calls: int) -> dict[str, Any]:
    """Topicer's ``LLMUsage`` (DCGM/topicer#81) of ``calls`` successful, priced calls."""
    call = {"provider": "fake", "model": "fake-topicer", "outcome": "success", "input_tokens": 100,
            "output_tokens": 10, "usage_source": "reported", "cost_usd": FAKE_TOPICER_CALL_COST_USD,
            "cost_source": "reported"}
    return {"attempted_calls": calls, "completed_calls": calls, "failed_calls": 0, "calls": [call] * calls}


def create_fake_provider_app(corpus: Corpus, stream_delay: float = 0.0) -> FastAPI:
    """``stream_delay``: seconds between two Topicer ``/texts`` answers (the first after a
    pause is immediate, concurrent calls answer one by one), so a browser test can act
    (cancel, navigate) while a suggestion run is still under way."""
    app = FastAPI(title="Fake AI providers")
    answer_lock = asyncio.Lock()
    last_answer = [float("-inf")]

    async def paced(request: Request) -> bool:
        """Wait for this call's turn; False when the caller left meanwhile (a cancelled run),
        so its calls hold up no later run."""
        if not stream_delay:
            return True
        async with answer_lock:
            loop = asyncio.get_running_loop()
            while (wait := last_answer[0] + stream_delay - loop.time()) > 0:
                if await request.is_disconnected():
                    return False
                await asyncio.sleep(min(wait, 0.1))
            if await request.is_disconnected():
                return False
            last_answer[0] = loop.time()
            return True

    @app.post("/embed_query")
    async def embed_query(body: dict):
        return {"embedding": fake_embedding(body["query"])}

    @app.post("/embed_documents")
    async def embed_documents(body: dict):
        return {"embeddings": [fake_embedding(t) for t in body["texts"]]}

    # OpenAI-compatible embeddings (a search vector's query model, #217): the second vector.
    @app.post("/openai/v1/embeddings")
    async def openai_embeddings(body: dict):
        return {"object": "list", "model": body["model"],
                "data": [{"object": "embedding", "index": i, "embedding": second_embedding(t)}
                         for i, t in enumerate(body["input"])]}

    @app.get("/v1/configs")
    async def configs():
        return list(FAKE_TOPICER_CONFIGS)

    @app.post("/v1/tags/propose/texts")
    async def propose_texts(body: dict, request: Request, config_name: str | None = None):
        _require_config(config_name)
        if not await paced(request):
            return JSONResponse({"detail": "client left"}, status_code=499)
        chunk = body["text_chunk"]
        return {"text_chunk": chunk, "tag_span_proposals": propose_spans(chunk["text"], body["tags"]),
                "usage": fake_topicer_usage(1)}

    @app.post("/ollama/api/chat")
    async def ollama_chat(body: dict):
        answer = fake_chat_answer(body.get("messages", []))
        usage = ({"prompt_eval_count": _words(body.get("messages", [])), "eval_count": len(answer.split())}
                 if _reports_usage(body) else {})
        last = {"model": body.get("model", ""), "created_at": "2026-01-01T00:00:00Z", "done": True,
                "done_reason": "stop", "message": {"role": "assistant", "content": ""}, **usage}
        # Asked to think (``think``), the model reasons first; Ollama returns it apart from the answer.
        thinking = {"thinking": FAKE_THINKING} if body.get("think") is True else {}
        if not body.get("stream", True):
            return {**last, "message": {"role": "assistant", "content": answer, **thinking}}

        async def lines():
            if thinking:
                yield json.dumps({"model": body.get("model", ""), "created_at": "2026-01-01T00:00:00Z",
                                  "done": False, "message": {"role": "assistant", "content": "", **thinking}}) + "\n"
            for piece in _pieces(answer):
                yield json.dumps({"model": body.get("model", ""), "created_at": "2026-01-01T00:00:00Z",
                                  "done": False, "message": {"role": "assistant", "content": piece}}) + "\n"
            yield json.dumps(last) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.post("/openai/v1/chat/completions")
    async def openai_chat(body: dict):
        message = openai_chat_reply(body)
        usage = {"prompt_tokens": _words(body.get("messages", [])),
                 "completion_tokens": len(str(message.get("content") or "").split())}
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
        if _reports_cost(body):
            usage["cost"] = usage["total_tokens"] * FAKE_COST_PER_TOKEN
        elif "negative-cost" in str(body.get("model", "")):
            usage["cost"] = -1.0
        base = {"id": "fake", "created": 1767225600, "model": body.get("model", "")}
        if not body.get("stream"):
            return {**base, "object": "chat.completion",
                    "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                    **({"usage": usage} if _reports_usage(body) else {})}

        def chunk(**fields) -> str:
            return "data: " + json.dumps({**base, "object": "chat.completion.chunk", **fields}) + "\n\n"

        async def events():
            for piece in _pieces(str(message.get("content") or "")):
                yield chunk(choices=[{"index": 0, "delta": {"content": piece}, "finish_reason": None}])
            yield chunk(choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}])
            if _reports_usage(body) and (body.get("stream_options") or {}).get("include_usage"):
                yield chunk(choices=[], usage=usage)
            yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/openai/v1/audio/speech")
    async def openai_speech(body: dict):
        """Silent audio as long as ``FAKE_SPEECH_SECONDS_PER_CHAR`` per character of the input: raw
        pcm when pcm is asked for, else wav whatever format was asked for; a model whose name
        contains ``fail-speech`` fails (502)."""
        if "fail-speech" in str(body.get("model", "")):
            return JSONResponse(status_code=502, content={"error": {"message": "fake speech failure"}})
        if not body.get("input") or not body.get("voice"):
            return JSONResponse(status_code=400, content={"error": {"message": "input and voice are required"}})
        if body.get("response_format") == "pcm":
            return Response(content=fake_speech_pcm(str(body["input"])), media_type="audio/pcm",
                            headers={"x-generation-id": "gen-tts-fake"})
        return Response(content=fake_speech_wav(str(body["input"])), media_type="audio/wav",
                        headers={"x-generation-id": "gen-tts-fake"})

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def not_faked(path: str, request: Request):
        return JSONResponse(
            status_code=501,
            content={"detail": f"{request.method} /{path} is not provided by the fake AI providers."},
            headers={"retry-after-ms": "1"},
        )

    return app
