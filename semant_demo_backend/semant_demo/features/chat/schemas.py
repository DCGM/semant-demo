"""Request and stream events of the contextual chat routes (ADR 0012).

The response is NDJSON, one :data:`ChatEvent` per line: ``delta`` events with the answer's
text, then ``sources`` and ``end``, or an ``error`` that ends the stream. A stream without
``end`` or ``error`` was interrupted.
"""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from semant_demo.config import MAX_PASSAGES_LIMIT
from semant_demo.features.documents.criteria import SearchCriteria
from semant_demo.features.search.schemas import SearchResultChunk
from semant_demo.features.summarization.schemas import SummaryLength

MAX_HISTORY_TURNS = 40
"""Earlier turns a request may carry (20 questions and answers); older ones are left out
by the client. The server drops more of the oldest when they do not fit the input limit."""
MAX_TURN_CHARS = 20000
MAX_QUESTION_CHARS = 4000
MAX_SEARCH_CHAT_RESULTS = 20
"""Most search results a Search chat summary is of (#245, #651; the first page of a passage search):
the first of the selected or loaded results. A question about more results searches within them
(#931)."""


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
    """A ``question`` about the scope, or a summary of it (``summarize``: its length level, #651);
    exactly one of them. A summary is made with the page's summarizer configuration and its own
    model tier, from the scope alone: ``history`` is not given to it.

    ``strategy`` (#986): the Chat assistant configuration (``GET /api/rag/configurations``) that answers a
    question, within the same scope and without web search; None: the chat's own strategy. It does not
    apply to a summary, nor to a document question with a ``focus``, which the chat's own strategy
    answers (the end event's ``strategy`` is then None). An unknown one is refused (400)."""
    question: str | None = Field(None, min_length=1, max_length=MAX_QUESTION_CHARS)
    summarize: SummaryLength | None = None
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    strategy: str | None = Field(None, min_length=1, max_length=200)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, question: str | None) -> str | None:
        """A question of only whitespace is refused (422), as the chat panel never sends one."""
        if question is not None and not question.strip():
            raise ValueError("The question must not be blank.")
        return question

    @model_validator(mode="after")
    def _question_or_summary(self) -> "ContextChatRequest":
        if (self.question is None) == (self.summarize is None):
            raise ValueError("Send exactly one of question or summarize.")
        return self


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
    """A question about a document (#248), or its summary. ``focus``: what the user selected in
    the reader, which the question may be about ("what does this mean?"); omitted when nothing is
    selected, and never sent with ``summarize`` (a summary is of the document)."""
    focus: DocumentFocus | None = None

    @model_validator(mode="after")
    def _no_focus_for_a_summary(self) -> "DocumentChatRequest":
        if self.summarize is not None and self.focus is not None:
            raise ValueError("A summary is of the document; it takes no focus.")
        return self


class SearchChatRequest(ContextChatRequest):
    """A question about search results (#245, #931), or their summary. ``chunk_ids`` are the results the
    chat is about, in result order: the search's whole ranking (its ``ranked_ids``) or the user's
    selection of them; a summary is of the first ``MAX_SEARCH_CHAT_RESULTS``. ``criteria``,
    ``user_collection_id`` and ``vector`` are those of the search. The server reads the passages again
    under them, so an id the search could not have returned is left out (ADR 0006); a question about
    many results searches only within them."""
    model_config = ConfigDict(extra="forbid")

    chunk_ids: list[UUID] = Field(min_length=1, max_length=MAX_PASSAGES_LIMIT)
    criteria: SearchCriteria
    user_collection_id: str | None = None
    vector: str | None = None
    """The search's vector (``GET /api/search/vectors``), which a search within the results embeds the
    question's queries with; None: the default."""


class CollectionChatRequest(ContextChatRequest):
    """A question about a user collection (#247): its passages and facts (statistics, tags, its
    documents' metadata) are read for it. There is no summary of a whole collection, so
    ``summarize`` is refused. ``vector``: the search vector the question's queries are embedded with
    (``GET /api/search/vectors``); None: the default."""
    model_config = ConfigDict(extra="forbid")

    vector: str | None = None

    @model_validator(mode="after")
    def _no_summary(self) -> "CollectionChatRequest":
        if self.summarize is not None:
            raise ValueError("A collection is not summarized; ask a question.")
        return self


ChatFact = Literal["stats", "tags", "documents"]
"""Collection facts an answer was given (#247)."""


class ChatSource(BaseModel):
    """A chunk cited as ``[doc{citation}]`` in this answer (the Chat assistant lists every passage
    its answer was written from, cited or not, numbered as the model saw them, #932). ``origin``
    ``web``: a web search result
    a Chat assistant pipeline used (#370, #932), with its ``url`` and ``title``; its ids are made up
    for this answer and name no corpus chunk or document."""
    citation: int
    chunk_id: UUID
    document_id: UUID
    order: int | None
    from_page: int | None
    to_page: int | None
    """Null for a text-only document (#785)."""
    origin: Literal["corpus", "web"] = "corpus"
    url: str | None = None
    title: str | None = None
    passage: SearchResultChunk | None = None
    """The cited passage as the server read it (its text, document and pages), for a chat page
    that lists its sources (the Chat assistant, #932); the contextual chats leave it out."""


class ChatDeltaEvent(BaseModel):
    event: Literal["delta"] = "delta"
    text: str


class ChatSourcesEvent(BaseModel):
    event: Literal["sources"] = "sources"
    sources: list[ChatSource]


class ChatEndEvent(BaseModel):
    """``coverage`` is ``all`` when every chunk of the scope was given to the model, ``part``
    when only ``used_chunks`` of the scope's ``total_chunks`` fitted the input limit (the first
    ones, in scope order), and ``retrieved`` when the chat chose ``used_chunks`` of the scope's
    ``total_chunks`` for the question (``retrieval``): by a search, at a position of a document
    (#843), or a search's best-ranked results (``top``, Search chat, #931). ``focus``: the answer was given the user's selection or open
    annotation (#843); a retrieved answer without ``retrieval`` read only the focus and the
    passages around it. ``facts``: the collection facts the answer was given besides passages (collection
    chat, #247); a retrieved answer without ``retrieval`` and with facts read no passages.
    ``strategy``: the Chat assistant configuration that answered (#932; in a side-panel chat when the
    user chose it, #986); its pipeline retrieved from the public corpus or the chat's scope, so
    ``total_chunks`` is ``used_chunks``, the passages it gave the model."""
    event: Literal["end"] = "end"
    coverage: Literal["all", "part", "retrieved"]
    used_chunks: int
    total_chunks: int
    retrieval: Literal["search", "beginning", "middle", "end", "top"] | None = None
    focus: Literal["selection", "annotation"] | None = None
    facts: list[ChatFact] = Field(default_factory=list)
    strategy: str | None = None


ChatErrorCode = Literal["too_large", "refused", "failed"]


class ChatErrorEvent(BaseModel):
    """An error after the stream started: ``too_large`` (the input went over the limit),
    ``refused`` (the allowance or a call limit refused a model call) or ``failed``.
    ``message`` is server-authored and safe to show."""
    event: Literal["error"] = "error"
    code: ChatErrorCode
    message: str


ChatEvent = ChatDeltaEvent | ChatSourcesEvent | ChatEndEvent | ChatErrorEvent
