"""The "plan once" retrieval strategy shared by the chats (#846, #931): one planning call turns the
question (and the end of the conversation, for references like "that person") into an action,
the chat reads the passages it points to through its scope-bound retriever
(``features/search/scoped.PassageRetriever``), and the answer is generated from them.

What is shared here: the plan (its JSON reply and the fallback to searching the question), the
planning call's input (the last exchanges without citations), and the search: the planned queries
run within the scope at once, their hits merged rank by rank after the last answer's citations.
What a chat adds: its planning prompt and the actions it allows (a document reads a position,
``range``; search results their best-ranked ones, ``top``; a user's selection may be enough,
``none``), the facts it may read besides passages (a collection's statistics, tags or documents,
``facts``, #247), and how the passages are read and framed (``document_evidence`` for the document
chat).

Logs never carry the question, the history, queries or passage text.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from semant_demo.features.chat.schemas import ChatFact, ChatTurn, ContextChatRequest
from semant_demo.features.documents.criteria import MAX_TITLE_WORDS, MIN_WORD_LENGTH, TITLE_WORD
from semant_demo.features.user_collections import language_codes
from semant_demo.features.search.scoped import PassageRetriever

logger = logging.getLogger(__name__)

Action = Literal["search", "range", "top", "none"]
Position = Literal["beginning", "middle", "end"]
Fact = ChatFact
"""Facts about a collection a plan may ask for besides passages (#247)."""
Method = Literal["whole", "search", "beginning", "middle", "end", "top", "focus", "facts"]
"""How the passages were chosen: the whole scope, a search, a range at a position (a document), the
best-ranked results (search results), only the user's selection and the passages around it, or
none at all, only facts (a collection, #247)."""

PLAN_MAX_TOKENS = 300
PLAN_HISTORY_EXCHANGES = 2
"""Earlier exchanges the plan sees, to resolve references; each turn cut to ``PLAN_TURN_CHARS``."""
PLAN_TURN_CHARS = 1000
MAX_QUERY_CHARS = 200
MAX_FILTER_CHARS = 100
MAX_PLANNED_LANGUAGES = 10
"""Most languages a planned document filter keeps (each is matched by all its codes)."""


@dataclass(frozen=True)
class PlanOnceSettings:
    """The bounds every "plan once" chat has (its ``*_CHAT_*`` settings, ``config.py``)."""
    evidence_tokens: int = 10_000
    """Most tokens of passages chosen for a question when the scope is not sent whole."""
    history_tokens: int = 8_000
    """Most tokens of earlier turns sent with a question (newest exchanges first)."""
    hit_neighbours: int = 1
    """Chunks read on either side of each search hit."""
    search_limit: int = 10
    """Hits each planned query returns."""
    max_queries: int = 3
    """Most search queries one plan may make."""
    remembered_citations: int = 5
    """Chunks cited by the last answer that are read again, so a follow-up keeps its evidence."""


@dataclass(frozen=True)
class DocumentFilter:
    """Which documents a ``documents`` fact lists (#247), and in which order: ``title`` words that
    must all occur in the title (as the title filter of ``DocumentFilters``), ``author`` words that
    must each occur in the authors (the name the model gave, word by word), a publication year
    range (in order), ``languages`` (ISO 639-2/T codes, any of them), ``newest`` first instead of
    oldest first. ``unusable``: what the plan asked for that could not be used (e.g. ``language
    "Germanic"``), so the list can say it is not filtered by it. Nothing set: all, oldest first."""
    title: str | None = None
    author: str | None = None
    year_min: int | None = None
    year_max: int | None = None
    languages: tuple[str, ...] = ()
    newest: bool = False
    unusable: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    """``search`` with ``queries``, ``range`` at ``position``, ``top`` (the best-ranked results) or
    ``none`` (no passages: the user's selection or the facts are enough). ``facts``: what else to
    read (a collection chat's statistics, tags or documents, with ``document_filter``).
    ``fallback``: the planning reply could not be used, so the question itself is the one query."""
    action: Action
    queries: tuple[str, ...] = ()
    position: Position | None = None
    fallback: bool = False
    facts: tuple[Fact, ...] = ()
    document_filter: DocumentFilter | None = None


def parse_plan(reply: str, question: str, max_queries: int, actions: Collection[Action],
               facts: Collection[Fact] = ()) -> Plan:
    """The plan in ``reply`` if its action is one of ``actions``, with the facts it asks for among
    ``facts`` (others are ignored); a search for ``question`` without facts when the reply holds no
    usable plan (a search is always allowed)."""
    start = reply.find("{")
    try:
        # The first JSON object; text after it (even with braces) is ignored.
        data = json.JSONDecoder().raw_decode(reply, start)[0] if start >= 0 else None
    except ValueError:
        data = None
    fallback = Plan("search", (question.strip()[:MAX_QUERY_CHARS],), fallback=True)
    if isinstance(data, dict):
        # The facts asked for are read even when the action is unusable (the question is then searched).
        plan = _action(data, max_queries, actions) or fallback
        wanted = _facts(data.get("facts"), facts)
        document_filter = _document_filter(data.get("documents")) if "documents" in wanted else None
        return Plan(plan.action, plan.queries, plan.position, plan.fallback, wanted, document_filter)
    return fallback


def _action(data: dict, max_queries: int, actions: Collection[Action]) -> Plan | None:
    action = data.get("action")
    if action == "range" and "range" in actions and data.get("position") in ("beginning", "middle", "end"):
        return Plan("range", position=data["position"])
    if action in ("top", "none") and action in actions:
        return Plan(action)
    if action == "search" and isinstance(data.get("queries"), list):
        queries = [q.strip()[:MAX_QUERY_CHARS] for q in data["queries"] if isinstance(q, str) and q.strip()]
        queries = list(dict.fromkeys(queries))[:max_queries]
        if queries:
            return Plan("search", tuple(queries))
    return None


def _facts(value: object, allowed: Collection[Fact]) -> tuple[Fact, ...]:
    """The allowed facts named in ``value`` (a list), each once, in the order of ``allowed``."""
    if not isinstance(value, list):
        return ()
    named = {item for item in value if isinstance(item, str)}
    return tuple(fact for fact in allowed if fact in named)


def _document_filter(value: object) -> DocumentFilter | None:
    """The filter in ``value`` (an object); unusable fields are left out, None when none is usable."""
    if not isinstance(value, dict):
        return None

    def text(key: str) -> str | None:
        item = value.get(key)
        return item.strip()[:MAX_FILTER_CHARS] or None if isinstance(item, str) else None

    def words(key: str) -> list[str]:
        # Words as the title filter splits them; the store's wildcards (* ?) are never part of one.
        found = text(key)
        return [word for word in TITLE_WORD.findall(found) if len(word) >= MIN_WORD_LENGTH] if found else []

    unusable: list[str] = []

    def year(key: str) -> int | None:
        item = value.get(key)
        if _blank(item):
            return None
        # A year as a number or as decimal digits (isdigit also takes "²", which int refuses); bool is an
        # int; a future year is refused by the document filters.
        number = int(item.strip()) if isinstance(item, str) and item.strip().isdecimal() else item
        if isinstance(number, int) and not isinstance(number, bool) and 1 <= number <= datetime.now(UTC).year:
            return number
        unusable.append(f'{key} "{str(item)[:20]}"')
        return None

    def given_words(key: str) -> list[str]:
        found = list(dict.fromkeys(words(key)))[:MAX_TITLE_WORDS]
        if not _blank(value.get(key)) and not found:
            unusable.append(f'{key} "{str(value.get(key))[:MAX_FILTER_CHARS]}"')
        return found

    title, author = given_words("title"), given_words("author")
    first, last = year("year_min"), year("year_max")
    if first is not None and last is not None and first > last:
        first, last = last, first
    languages = _languages(value.get("language"), unusable)
    found = DocumentFilter(title=" ".join(title) or None, author=" ".join(author) or None, year_min=first,
                           year_max=last, languages=languages, newest=value.get("order") == "newest",
                           unusable=tuple(unusable))
    return None if found == DocumentFilter() else found


def _blank(item: object) -> bool:
    """A value the plan left empty (None, blank text, an empty list or object): not a filter asked for."""
    return item is None or (isinstance(item, str) and not item.strip()) or (isinstance(item, (list, dict))
                                                                           and not item)


LANGUAGE_SEPARATORS = re.compile(r"\s*(?:[,;/|]|\band\b|\bor\b)\s*", re.IGNORECASE)


def _languages(given: object, unusable: list[str]) -> tuple[str, ...]:
    """The canonical codes of the languages ``given`` (a code or an English name, several separated by
    commas, "or", ..., or a list), at most ``MAX_PLANNED_LANGUAGES``; one that is neither is added
    to ``unusable``."""
    items = [item for item in given if isinstance(item, str)] if isinstance(given, list) else \
        [given] if isinstance(given, str) else []
    if not _blank(given) and not items:
        unusable.append(f'language "{str(given)[:MAX_FILTER_CHARS]}"')
    codes: list[str] = []
    for item in items:
        for piece in filter(None, LANGUAGE_SEPARATORS.split(item.strip())):
            code = language_codes.canonical(piece) or language_codes.by_name(piece)
            # Codes separated by spaces ("ces deu").
            parts = [language_codes.canonical(word) for word in piece.split()] if code is None else [code]
            if parts and all(parts):
                codes.extend(part for part in parts if part)
            else:
                unusable.append(f'language "{piece[:MAX_FILTER_CHARS]}"')
    codes = list(dict.fromkeys(codes))
    if len(codes) > MAX_PLANNED_LANGUAGES:
        unusable.append(f"languages after the first {MAX_PLANNED_LANGUAGES}")
    return tuple(codes[:MAX_PLANNED_LANGUAGES])


def exchanges(history: Sequence[ChatTurn]) -> list[tuple[ChatTurn, ChatTurn]]:
    """The history's questions with their answers; a turn without its partner is left out,
    so the model always gets questions and answers in turn."""
    return [(turn, following) for turn, following in zip(history, history[1:])
            if turn.role == "user" and following.role == "assistant"]


def _plain(text: str) -> str:
    return re.sub(r"\[doc[1-9][0-9]*]", "", text)[:PLAN_TURN_CHARS]


def plan_messages(prompt: str, scope: str, request: ContextChatRequest, focus: str | None = None
                  ) -> list[dict[str, str]]:
    """The planning call's input: ``prompt``, then what the scope is (``scope``, one line), the last
    exchanges (citations removed), the user's selection (``focus``, a description with its text)
    and the question."""
    lines = [scope, ""]
    recent = exchanges(request.history)[-PLAN_HISTORY_EXCHANGES:]
    if recent:
        lines.append("Earlier conversation:")
        for question, answer in recent:
            lines.append(f"User: {_plain(question.text)}")
            lines.append(f"Assistant: {_plain(answer.text)}")
        lines.append("")
    if focus:
        lines.extend([focus, ""])
    lines.append(f"Question: {request.question}")
    return [{"role": "system", "content": prompt}, {"role": "user", "content": "\n".join(lines)}]


async def plan_retrieval(llm, feature: str, messages: list[dict[str, str]], question: str,
                         settings: PlanOnceSettings, actions: Collection[Action], label: str,
                         facts: Collection[Fact] = ()) -> Plan:
    """One model call choosing the retrieval (inside the caller's operation, so it is counted and
    charged with the answer). Model errors propagate; an unusable reply falls back to a search.
    Logged with ``label`` and the plan's shape only."""
    reply = await llm.complete(feature, messages, max_tokens=PLAN_MAX_TOKENS)
    plan = parse_plan(reply, question, settings.max_queries, actions, facts)
    logger.info("%s plan: %s, %d queries%s%s", label, plan.position or plan.action, len(plan.queries),
                f", facts {','.join(plan.facts)}" if plan.facts else "", " (fallback)" if plan.fallback else "")
    return plan


async def search_hits(queries: Sequence[str], retriever: PassageRetriever, settings: PlanOnceSettings,
                      remembered: Sequence[UUID], in_scope: Collection[UUID] | None, max_hits: int,
                      known: Collection[UUID] = frozenset()) -> list[UUID]:
    """The chunks to read for a search plan, in priority order, at most ``max_hits``: the chunks
    the last answer cited (``remembered``, at most ``remembered_citations``) that are still
    ``in_scope`` (None: the scope is checked when they are read, as a collection's is), then the
    hits of ``queries`` rank by rank (the best of each query first). The queries run at once (one
    failing cancels the others). Chunks among ``known`` (given to the model anyway) are left out,
    so they cost no room."""
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(retriever.search(query, settings.search_limit)) for query in queries]
    except ExceptionGroup as errors:
        raise errors.exceptions[0] from None
    ranked = [task.result() for task in tasks]
    ids = [chunk_id for chunk_id in remembered[:settings.remembered_citations]
           if in_scope is None or chunk_id in in_scope]
    for rank in range(max((len(found) for found in ranked), default=0)):
        ids.extend(found[rank] for found in ranked if rank < len(found))
    return [chunk_id for chunk_id in dict.fromkeys(ids) if chunk_id not in known][:max_hits]
