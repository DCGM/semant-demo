"""The methods the evidence spike compares (#926): what each marks in a pair's passage.

* ``lexical-words``: 740a's word marks (the baseline);
* ``lexical-sentence``: the sentence with the most distinct query words (a cheap baseline);
* ``sentence-similarity`` (candidate 1): the sentence most similar to the query by the search
  embedding, marked only when it stands out from the passage's other sentences by ``margin``;
* ``verbatim-quotes`` (candidate 2): quotes a model returns, each kept only where it occurs
  verbatim in the passage; the others are rejected and counted.

The two candidates call models: an embedding endpoint, a generative model. They run only with
``--allow-model-calls``, and only as #926's open decisions allow.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from semant_demo.benchmarks.evidence_spans.lexical import search_terms, term_matches, term_spans
from semant_demo.benchmarks.evidence_spans.records import Pair, Prediction, Span, occurrences
from semant_demo.benchmarks.evidence_spans.sentences import sentences
from semant_demo.benchmarks.search_relevance.llm import InvalidReply

PAGE_SIZE = 20
"""Results Search shows at once: the unit a latency and a cost are measured for."""


class Embedder(Protocol):
    """The search vector's client (``bootstrap.create_embedder``): queries and documents embedded
    as the application embeds them."""

    async def embed_query(self, query: str) -> list[float]: ...

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


Ask = Callable[[list[dict[str, str]]], Awaitable[tuple[list[str] | None, str | None]]]
"""A model call with retries (``search_relevance.llm.ask`` with ``parse_quotes``): the quotes, or
None and the reason (a class name, never text)."""


class Method(Protocol):
    name: str

    def provenance(self) -> dict[str, Any]: ...

    async def mark(self, pair: Pair) -> Prediction: ...


@dataclass
class LexicalWords:
    name: str = "lexical-words"

    def provenance(self) -> dict[str, Any]:
        return {"method": self.name, "rule": "features/search/queryMatches.ts (#925)"}

    async def mark(self, pair: Pair) -> Prediction:
        spans = term_spans(pair.text, search_terms(pair.query), pair.joins)
        return Prediction(pair_id=pair.pair_id, method=self.name, spans=tuple(spans))


@dataclass
class LexicalSentence:
    name: str = "lexical-sentence"

    def provenance(self) -> dict[str, Any]:
        return {"method": self.name, "rule": "the sentence with the most distinct query words; none without one"}

    async def mark(self, pair: Pair) -> Prediction:
        matches = term_matches(pair.text, search_terms(pair.query), pair.joins)
        best: tuple[int, Span] | None = None
        for sentence in sentences(pair.text):
            found = {term for (s, e), term in matches if sentence[0] <= s and e <= sentence[1]}
            if found and (best is None or len(found) > best[0]):
                best = (len(found), sentence)
        return Prediction(pair_id=pair.pair_id, method=self.name, spans=(best[1],) if best else ())


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


def standout_sentence(sentence_spans: Sequence[Sequence[int]], scores: Sequence[float], margin: float
                      ) -> tuple[Span, ...]:
    """The best-scoring sentence when it exceeds the median of the others by at least ``margin``;
    nothing for a passage of one sentence (marking all of it says nothing). The report recomputes
    marks for other margins from the stored scores."""
    if len(scores) < 2:
        return ()
    best = max(range(len(scores)), key=lambda i: scores[i])
    others = [score for i, score in enumerate(scores) if i != best]
    if scores[best] - statistics.median(others) < margin:
        return ()
    start, end = sentence_spans[best]
    return ((start, end),)


@dataclass
class SentenceSimilarity:
    embedder: Embedder
    margin: float
    vector: dict[str, Any]
    """The search vector's provenance (id, model, endpoint without credentials)."""
    name: str = "sentence-similarity"
    _queries: dict[str, list[float]] = field(default_factory=dict)

    def provenance(self) -> dict[str, Any]:
        return {"method": self.name, "margin": self.margin, "vector": self.vector}

    async def mark(self, pair: Pair) -> Prediction:
        spans = sentences(pair.text)
        if not spans:
            return Prediction(pair_id=pair.pair_id, method=self.name, details={"sentences": [], "scores": []})
        try:
            if pair.query not in self._queries:
                self._queries[pair.query] = await self.embedder.embed_query(pair.query)
            query = self._queries[pair.query]
            embedded = await self.embedder.embed_documents([pair.text[s:e] for s, e in spans])
        except Exception as e:  # a failed call: the pair marks nothing, the run goes on
            return Prediction(pair_id=pair.pair_id, method=self.name, error=f"embedding_failed: {type(e).__name__}")
        scores = [round(cosine(query, vector), 6) for vector in embedded]
        return Prediction(pair_id=pair.pair_id, method=self.name, spans=standout_sentence(spans, scores, self.margin),
                          details={"sentences": [list(span) for span in spans], "scores": scores})


QUOTES_PROMPT_VERSION = "evidence-quotes/1"
QUOTES_SYSTEM = """You mark the evidence in a search result. You get a search query and a passage of a historical \
document (OCR text, which may contain errors). Return the shortest quotes from the passage that show why it is \
relevant to the query: the sentence or phrase that is about the query or answers it, even when it does not use the \
query's words. Copy every quote exactly, character for character, from the passage: do not correct OCR errors, \
translate, join or shorten with an ellipsis. Return at most 3 quotes. If no part of the passage is specifically \
about the query (only the document as a whole is relevant), return no quotes.
Answer with JSON only: {"quotes": ["..."]}"""
MAX_QUOTES = 3


def quotes_messages(pair: Pair) -> list[dict[str, str]]:
    return [{"role": "system", "content": QUOTES_SYSTEM},
            {"role": "user", "content": f"Query: {pair.query}\n\nPassage:\n{pair.text}"}]


def parse_quotes(reply: str) -> list[str]:
    """The quotes of a reply; raises ``InvalidReply`` (a message without text) when it has none."""
    start, end = reply.find("{"), reply.rfind("}")  # the object, whatever fence or words surround it
    try:
        data = json.loads(reply[start:end + 1]) if 0 <= start < end else None
    except json.JSONDecodeError:
        raise InvalidReply("not JSON") from None
    quotes = data.get("quotes") if isinstance(data, dict) else None
    if not isinstance(quotes, list) or not all(isinstance(quote, str) for quote in quotes):
        raise InvalidReply("no list of quotes")
    return quotes[:MAX_QUOTES]


@dataclass
class VerbatimQuotes:
    ask: Ask
    model: dict[str, Any]
    """The model's provenance (``search_relevance.llm.model_provenance``)."""
    name: str = "verbatim-quotes"

    def provenance(self) -> dict[str, Any]:
        return {"method": self.name, "model": self.model, "prompt_version": QUOTES_PROMPT_VERSION,
                "prompt_sha256": hashlib.sha256(QUOTES_SYSTEM.encode()).hexdigest()}

    async def mark(self, pair: Pair) -> Prediction:
        quotes, reason = await self.ask(quotes_messages(pair))
        if quotes is None:
            return Prediction(pair_id=pair.pair_id, method=self.name, error=reason)
        spans: set[Span] = set()
        rejected, repeated = [], 0
        for quote in quotes:
            found = occurrences(pair.text, quote)
            if not found:
                rejected.append(quote)
            repeated += len(found) > 1  # an integration would mark every occurrence too
            spans.update(found)
        return Prediction(pair_id=pair.pair_id, method=self.name, spans=tuple(sorted(spans)),
                          details={"returned": len(quotes), "rejected": rejected, "repeated": repeated})


@dataclass
class Page:
    """One page of results marked together, as Search would: its wall time and model cost."""
    pairs: int
    seconds: float
    cost_usd: float | None = None


async def mark_pages(method: Method, pairs: Sequence[Pair], concurrency: int,
                     cost: Callable[[], float | None] = lambda: None) -> tuple[list[Prediction], list[Page]]:
    """Every pair's prediction, a page of ``PAGE_SIZE`` at a time (its pairs at most ``concurrency``
    at once), with each page's wall time and the cost it added (``cost``: the usage total so far)."""
    from semant_demo.benchmarks.search_relevance.llm import gather

    async def timed(pair: Pair) -> Prediction:
        started = time.perf_counter()
        prediction = await method.mark(pair)
        return prediction.model_copy(update={"seconds": round(time.perf_counter() - started, 4)})

    predictions: list[Prediction] = []
    pages: list[Page] = []
    for first in range(0, len(pairs), PAGE_SIZE):
        page = pairs[first:first + PAGE_SIZE]
        spent, started = cost(), time.perf_counter()
        predictions += await gather(page, concurrency, timed)
        after = cost()
        pages.append(Page(pairs=len(page), seconds=round(time.perf_counter() - started, 4),
                          cost_usd=None if spent is None or after is None else round(after - spent, 6)))
    return predictions, pages
