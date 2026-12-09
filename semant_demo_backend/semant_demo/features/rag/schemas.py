"""RAG HTTP models and the pipelines' inputs. The internal state of the adaptive RAG lives with
its implementation (``pipelines/incremental_rag.py``)."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from semant_demo.features.chat.schemas import MAX_HISTORY_TURNS, MAX_QUESTION_CHARS, MAX_TURN_CHARS, ChatTurn
from semant_demo.features.search.schemas import SearchResultChunk, SearchType

MAX_SOURCE_IDS = 200
"""Most sources one request may name by id (an Explain or a rating), as ``ChatTurn.chunk_ids``."""


def _clipped(value: Any) -> Any:
    """Text longer than ``MAX_TURN_CHARS`` cut to it: an earlier answer of the Chat assistant may be
    that long, and the conversation must go on (the old route took any length)."""
    return value[:MAX_TURN_CHARS] if isinstance(value, str) else value


def _clipped_turns(turns: Any) -> Any:
    """Earlier turns (as sent) with their text cut by :func:`_clipped`."""
    if not isinstance(turns, list):
        return turns
    return [{**turn, "text": _clipped(turn.get("text"))} if isinstance(turn, dict) else turn for turn in turns]


class RagRouteConfig(BaseModel):
    id: str
    name: str
    description: str
    # What the configuration's pipeline supports (#932): earlier turns of the conversation
    # (without it, only the question is used) and explaining a part of an answer.
    history: bool = False
    explain: bool = False
    # Whether it may search the web (the Adaptive pipeline); never in a side-panel chat (#986).
    web_search: bool = False

# rag message format for purpose of history

class RagChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RagSearch(BaseModel):
    search_type: SearchType = SearchType.hybrid
    alpha: float = 0.5
    limit: int = 10
    search_query: str | None = None
    min_year: int | None = None
    max_year: int | None = None
    min_date: datetime | None = None
    max_date: datetime | None = None
    language: str | None = None

class RagRequest(BaseModel):
    """What a pipeline answers (built by ``service.prepare_chat``, not sent by a client)."""
    question: str
    # chat history, to keep context
    history: list[RagChatMessage] | None = None
    # search parameters
    rag_search: RagSearch
    # The previous answer's sources, read again on the server (#554): the Adaptive pipeline
    # starts a follow-up from them.
    previous_documents: list[SearchResultChunk] = []
    # False in a side-panel chat (#986): the answer stays within the chat's scope, so a pipeline
    # that can search the web does not.
    web_search_allowed: bool = True


class RagChatRequest(BaseModel):
    """A question to the Chat assistant's configuration ``rag_id`` (#932), answered as NDJSON chat
    events. ``history``: the earlier turns, an answer's ``[docK]`` citing its ``chunk_ids[K - 1]``;
    the server reads the last answer's sources again by id (#554) and never takes source text from
    the client. ``vector``: the search vector of every retrieval (``GET /api/search/vectors``);
    None: the default."""
    model_config = ConfigDict(extra="forbid")

    rag_id: str
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    vector: str | None = None

    @field_validator("history", mode="before")
    @classmethod
    def _clip_history(cls, turns: Any) -> Any:
        return _clipped_turns(turns)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, question: str) -> str:
        if not question.strip():
            raise ValueError("The question must not be blank.")
        return question


class RagResponse(BaseModel):
    """A pipeline's answer (internal; the route streams it as chat events)."""
    rag_answer: str
    time_spent: float
    response_id: str
    sources: list[SearchResultChunk]
    # The configuration that answered (#932).
    strategy_id: str | None = None


class ExplainRequest(BaseModel):
    """What a pipeline explains (built by ``service.explain``, not sent by a client)."""
    rag_id: str
    selected_text: str
    # full text of an answer from which selected_text came from
    full_answer: str
    # chat history, to keep context
    history: list[RagChatMessage] | None = None
    # sources / chunks of the id question
    sources: list[SearchResultChunk]


class ExplainSelectionRequest(BaseModel):
    """A part (``selected_text``) of the answer ``answer`` to explain, by the configuration that
    gave it. ``chunk_ids``: that answer's sources, its ``[docK]`` citing ``chunk_ids[K - 1]``; the
    server reads them again (#554). ``history``: the turns before that answer."""
    model_config = ConfigDict(extra="forbid")

    rag_id: str
    selected_text: str = Field(max_length=MAX_TURN_CHARS)
    answer: str = Field(max_length=MAX_TURN_CHARS)
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    chunk_ids: list[UUID] = Field(default_factory=list, max_length=MAX_SOURCE_IDS)

    @field_validator("selected_text", "answer", mode="before")
    @classmethod
    def _clip_text(cls, text: Any) -> Any:
        return _clipped(text)

    @field_validator("history", mode="before")
    @classmethod
    def _clip_history(cls, turns: Any) -> Any:
        return _clipped_turns(turns)


class Explanation(BaseModel):
    """``explanation`` cites ``[docK]``: ``chunk_ids[K - 1]``, the sources that could still be read,
    in the request's order."""
    explanation: str
    chunk_ids: list[UUID] = []


MAX_URL_CHARS = 2000


class FeedbackSource(BaseModel):
    """A source of the rated answer: a corpus chunk, or a web page (``url``; a longer address is
    cut to ``MAX_URL_CHARS``, so the rating is kept)."""
    chunk_id: UUID
    origin: Literal["corpus", "web"] = "corpus"
    url: str | None = Field(None, max_length=MAX_URL_CHARS)

    @field_validator("url", mode="before")
    @classmethod
    def _clip_url(cls, url: Any) -> Any:
        return url[:MAX_URL_CHARS] if isinstance(url, str) else url


class FeedbackRequest(BaseModel):
    rag_id: str
    # The rated answer's id, made by the page; ratings of one answer replace each other, so an
    # empty id (no answer) is refused rather than shared by unrelated ratings.
    response_id: str = Field(min_length=1, max_length=200)
    question: str
    sources: list[FeedbackSource] = Field(default_factory=list, max_length=MAX_SOURCE_IDS)
    answer: str
    rating: int                                     # should be: 1 - like / -1 - dislike
    error_types: list[str] | None = None
    comment: str | None = None
