"""The "plan once" retrieval strategy shared by the chats (#846, #931): one planning call turns the
question (and the end of the conversation, for references like "that person") into an action,
the chat reads the passages it points to through its scope-bound retriever
(``features/search/scoped.PassageRetriever``), and the answer is generated from them.

What is shared here: the plan (its JSON reply and the fallback to searching the question), the
planning call's input (the last exchanges without citations), and the search: the planned queries
run within the scope at once, their hits merged rank by rank after the last answer's citations.
What a chat adds: its planning prompt and the actions it allows (a document reads a position,
``range``; search results their best-ranked ones, ``top``; a user's selection may be enough,
``none``), and how the passages are read and framed (``document_evidence`` for the document chat).

Logs never carry the question, the history, queries or passage text.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from semant_demo.features.chat.schemas import ChatTurn, ContextChatRequest
from semant_demo.features.search.scoped import PassageRetriever

logger = logging.getLogger(__name__)

Action = Literal["search", "range", "top", "none"]
Position = Literal["beginning", "middle", "end"]
Method = Literal["whole", "search", "beginning", "middle", "end", "top", "focus"]
"""How the passages were chosen: the whole scope, a search, a range at a position (a document), the
best-ranked results (search results), or only the user's selection and the passages around it."""

PLAN_MAX_TOKENS = 300
PLAN_HISTORY_EXCHANGES = 2
"""Earlier exchanges the plan sees, to resolve references; each turn cut to ``PLAN_TURN_CHARS``."""
PLAN_TURN_CHARS = 1000
MAX_QUERY_CHARS = 200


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
class Plan:
    """``search`` with ``queries``, ``range`` at ``position``, ``top`` (the best-ranked results) or
    ``none`` (the user's selection is enough). ``fallback``: the planning reply could not be used,
    so the question itself is the one query."""
    action: Action
    queries: tuple[str, ...] = ()
    position: Position | None = None
    fallback: bool = False


def parse_plan(reply: str, question: str, max_queries: int, actions: Collection[Action]) -> Plan:
    """The plan in ``reply`` if its action is one of ``actions``; a search for ``question`` when the
    reply holds no usable plan (a search is always allowed)."""
    start = reply.find("{")
    try:
        # The first JSON object; text after it (even with braces) is ignored.
        data = json.JSONDecoder().raw_decode(reply, start)[0] if start >= 0 else None
    except ValueError:
        data = None
    if isinstance(data, dict):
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
    return Plan("search", (question.strip()[:MAX_QUERY_CHARS],), fallback=True)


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
                         settings: PlanOnceSettings, actions: Collection[Action], label: str) -> Plan:
    """One model call choosing the retrieval (inside the caller's operation, so it is counted and
    charged with the answer). Model errors propagate; an unusable reply falls back to a search.
    Logged with ``label`` and the plan's shape only."""
    reply = await llm.complete(feature, messages, max_tokens=PLAN_MAX_TOKENS)
    plan = parse_plan(reply, question, settings.max_queries, actions)
    logger.info("%s plan: %s, %d queries%s", label, plan.position or plan.action, len(plan.queries),
                " (fallback)" if plan.fallback else "")
    return plan


async def search_hits(queries: Sequence[str], retriever: PassageRetriever, settings: PlanOnceSettings,
                      remembered: Sequence[UUID], in_scope: Collection[UUID], max_hits: int,
                      known: Collection[UUID] = frozenset()) -> list[UUID]:
    """The chunks to read for a search plan, in priority order, at most ``max_hits``: the chunks
    the last answer cited (``remembered``, at most ``remembered_citations``) that are still
    ``in_scope``, then the hits of ``queries`` rank by rank (the best of each query first). The
    queries run at once (one failing cancels the others). Chunks among ``known`` (given to the
    model anyway) are left out, so they cost no room."""
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(retriever.search(query, settings.search_limit)) for query in queries]
    except ExceptionGroup as errors:
        raise errors.exceptions[0] from None
    ranked = [task.result() for task in tasks]
    ids = [chunk_id for chunk_id in remembered[:settings.remembered_citations] if chunk_id in in_scope]
    for rank in range(max((len(found) for found in ranked), default=0)):
        ids.extend(found[rank] for found in ranked if rank < len(found))
    return [chunk_id for chunk_id in dict.fromkeys(ids) if chunk_id not in known][:max_hits]
