"""Request and stream events of the contextual chat routes (ADR 0012).

The response is NDJSON, one :data:`ChatEvent` per line: ``delta`` events with the answer's
text, then ``sources`` and ``end``, or an ``error`` that ends the stream. A stream without
``end`` or ``error`` was interrupted.
"""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from semant_demo.features.documents.criteria import SearchCriteria

MAX_HISTORY_TURNS = 40
"""Earlier turns a request may carry (20 questions and answers); older ones are left out
by the client. The server drops more of the oldest when they do not fit the input limit."""
MAX_TURN_CHARS = 20000
MAX_QUESTION_CHARS = 4000
MAX_SEARCH_CHAT_RESULTS = 20
"""Most search results one Search chat question is about (#245; the first page of a passage
search): the page asks about the first of the selected or loaded results."""


class ChatTurn(BaseModel):
    """An earlier turn of the conversation.

    ``chunk_ids`` (assistant turns): the chunks its citations refer to, ``[docK]`` in
    ``text`` citing ``chunk_ids[K - 1]``. The server renumbers them for the current request
    and removes citations of chunks outside the scope; it never reads text from them.
    """
    role: Literal["user", "assistant"]
    text: str = Field(max_length=MAX_TURN_CHARS)
    chunk_ids: list[UUID] = Field(default_factory=list, max_length=200)


class ContextChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, question: str) -> str:
        """A question of only whitespace is refused (422), as the chat panel never sends one."""
        if not question.strip():
            raise ValueError("The question must not be blank.")
        return question


class SelectionFocus(BaseModel):
    """Text the user selected in the reader (#843): from ``start`` in chunk ``chunk_id`` to ``end``,
    half-open, in UTF-16 code units of that chunk's text; ``end`` may run on into the following
    chunks, as a span's does (ADR 0006, ``annotations/offsets.py``). The server reads the text."""
    model_config = ConfigDict(extra="forbid")

    kind: Literal["selection"]
    chunk_id: UUID
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def _not_empty(self) -> "SelectionFocus":
        if self.end <= self.start:
            raise ValueError("The selection must end after it starts.")
        return self


class AnnotationFocus(BaseModel):
    """The annotation open in the reader (#843): its span and tag are read from the collection."""
    model_config = ConfigDict(extra="forbid")

    kind: Literal["annotation"]
    span_id: UUID


DocumentFocus = Annotated[SelectionFocus | AnnotationFocus, Field(discriminator="kind")]


class DocumentChatRequest(ContextChatRequest):
    """A question about a document (#248). ``focus``: what the user selected in the reader, which
    the question may be about ("what does this mean?"); omitted when nothing is selected."""
    focus: DocumentFocus | None = None


class SearchChatRequest(ContextChatRequest):
    """A question about search results (#245). ``chunk_ids`` are the results the page chose
    (the first ``MAX_SEARCH_CHAT_RESULTS`` selected or loaded ones), in result order; ``criteria`` and
    ``user_collection_id`` are those of the search. The server reads the passages again
    under them, so an id the search could not have returned is left out (ADR 0006)."""
    model_config = ConfigDict(extra="forbid")

    chunk_ids: list[UUID] = Field(min_length=1, max_length=MAX_SEARCH_CHAT_RESULTS)
    criteria: SearchCriteria
    user_collection_id: str | None = None


class ChatSource(BaseModel):
    """A chunk cited as ``[doc{citation}]`` in this answer."""
    citation: int
    chunk_id: UUID
    document_id: UUID
    order: int | None
    from_page: int | None
    to_page: int | None
    """Null for a text-only document (#785)."""


class ChatDeltaEvent(BaseModel):
    event: Literal["delta"] = "delta"
    text: str


class ChatSourcesEvent(BaseModel):
    event: Literal["sources"] = "sources"
    sources: list[ChatSource]


class ChatEndEvent(BaseModel):
    """``coverage`` is ``all`` when every chunk of the scope was given to the model, ``part``
    when only ``used_chunks`` of the scope's ``total_chunks`` fitted the input limit (the first
    ones, in scope order), and ``retrieved`` when a document chat chose ``used_chunks`` of the
    document's ``total_chunks`` for the question (#843): by a search, or at a position of the
    document (``retrieval``). ``focus``: the answer was given the user's selection or open
    annotation (#843); a retrieved answer without ``retrieval`` read only the focus and the
    passages around it."""
    event: Literal["end"] = "end"
    coverage: Literal["all", "part", "retrieved"]
    used_chunks: int
    total_chunks: int
    retrieval: Literal["search", "beginning", "middle", "end"] | None = None
    focus: Literal["selection", "annotation"] | None = None


ChatErrorCode = Literal["too_large", "refused", "failed"]


class ChatErrorEvent(BaseModel):
    """An error after the stream started: ``too_large`` (the input went over the limit),
    ``refused`` (the allowance or a call limit refused a model call) or ``failed``.
    ``message`` is server-authored and safe to show."""
    event: Literal["error"] = "error"
    code: ChatErrorCode
    message: str


ChatEvent = ChatDeltaEvent | ChatSourcesEvent | ChatEndEvent | ChatErrorEvent
