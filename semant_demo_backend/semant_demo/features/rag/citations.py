"""The ``[doc N]`` citations of a RAG answer (#370).

An answer cites ``sources[N-1]`` of its own ``RagResponse`` by ``[doc N]`` (models also write
``[docN]``, ``[doc 1, doc 2]`` or ``[dokument N]``). A pipeline numbers the passages it shows the
model in the order of the sources it returns; this module finds the citations that have no such
source. They are reported, never moved to another source: the chat page leaves them as written.
:func:`normalize_citations` rewrites every form as ``[docN]``, the form the contextual chats use
(``features/chat/service.CITATION``, #932).
"""
import logging
import re

logger = logging.getLogger(__name__)

_BRACKETS = re.compile(r"\[([^\[\]]+)\]")
_CITATION = re.compile(r"\b(?:doc|dokument)\s*(\d+)\b", re.IGNORECASE)


def cited_numbers(answer: str) -> list[int]:
    """The source numbers ``N`` of the answer's citations, in order of appearance."""
    return [int(number) for brackets in _BRACKETS.finditer(answer)
            for number in _CITATION.findall(brackets.group(1))]


def unresolved_citations(answer: str, source_count: int) -> list[int]:
    """The cited numbers without a source among ``source_count`` sources."""
    return [n for n in cited_numbers(answer) if not 1 <= n <= source_count]


def check_citations(answer: str, source_count: int, pipeline: str) -> None:
    """Logs (without content) how many citations of the answer have no source."""
    unresolved = unresolved_citations(answer, source_count)
    if unresolved:
        logger.warning("RAG answer cites sources it does not return",
                       extra={"rag.pipeline": pipeline, "rag.unresolved_citations": len(unresolved),
                              "rag.sources": source_count})


def normalize_citations(answer: str) -> str:
    """``answer`` with each citation as ``[docN]``: ``[doc 1, dokument 2]`` becomes
    ``[doc1], [doc2]``; other text inside such brackets is kept around them (``[see doc 2]``:
    ``see [doc2]``). Brackets without a citation are left as they are."""
    def bracket(match: re.Match) -> str:
        content = match.group(1)
        if not _CITATION.search(content):
            return match.group(0)
        return _CITATION.sub(lambda citation: f"[doc{int(citation.group(1))}]", content).strip()
    return _BRACKETS.sub(bracket, answer)
