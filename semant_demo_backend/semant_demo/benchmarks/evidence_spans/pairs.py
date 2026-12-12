"""Query–passage pairs of the evidence spike (#926) from a search benchmark dataset (#712's format).

A pair is a query of an intent and a chunk graded at least ``min_grade`` for that intent: the
passages a user would see as relevant results. Pairs are drawn round-robin over (query language,
passage language), so cross-language pairs are as present as the dataset allows, in an order that
depends only on the dataset and the seed.
"""
import random
from collections import defaultdict
from collections.abc import Iterable

from semant_demo.benchmarks.evidence_spans.records import Label, Pair
from semant_demo.benchmarks.search_relevance.contracts import ContractError, Dataset
from semant_demo.features.search.service import display_text


def display(stored: str) -> tuple[str, tuple[int, ...]]:
    """The chunk text as Search shows it (``display_text``) and where it joined a hyphenated line
    break, in Python offsets."""
    pieces = stored.split("-\n")
    joins, offset = [], 0
    for piece in pieces[:-1]:
        offset += len(piece)
        joins.append(offset)
    text = display_text(stored)
    assert len(text) == offset + len(pieces[-1])  # a line break becomes a space: no shift
    return text, tuple(joins)


def build_pairs(dataset: Dataset, limit: int, seed: int, min_grade: int = 2) -> list[Pair]:
    by_intent = defaultdict(list)
    for query in dataset.queries.values():
        by_intent[query.intent_id].append(query)
    groups: dict[tuple[str, str], list[Pair]] = defaultdict(list)
    for qrel in sorted(dataset.qrels, key=lambda q: (q.intent_id, str(q.chunk_id))):
        if qrel.grade < min_grade:
            continue
        chunk = dataset.corpus[qrel.chunk_id]
        text, joins = display(chunk.text)
        for query in sorted(by_intent[qrel.intent_id], key=lambda q: q.query_id):
            groups[(query.language, chunk.language)].append(Pair(
                pair_id=f"{query.query_id}~{chunk.chunk_id}", query_id=query.query_id, query=query.text,
                query_language=query.language, chunk_id=chunk.chunk_id, chunk_language=chunk.language,
                text=text, joins=joins, grade=qrel.grade, attributes=chunk.attributes))
    rng = random.Random(seed)
    queues = []
    for key in sorted(groups):
        group = groups[key]
        rng.shuffle(group)
        queues.append(group)
    pairs: list[Pair] = []
    while len(pairs) < limit and any(queues):
        for queue in queues:
            if queue and len(pairs) < limit:
                pairs.append(queue.pop())
    return pairs


def check_labels(pairs: dict[str, Pair], labels: Iterable[Label]) -> dict[str, tuple[Label, list[tuple[int, int]]]]:
    """The labelled pairs (not ``todo``) with their evidence spans. Raises ``ContractError`` naming
    every problem, so the labeller can correct them: a label of an unknown pair or a second label
    of a pair, an ``evidence`` label without quotes, a ``document_level`` one with quotes, and a
    quote that does not occur verbatim in its passage or occurs more than once (quote more of it)."""
    from semant_demo.benchmarks.evidence_spans.records import occurrences

    found, seen, problems = {}, set(), []
    for label in labels:
        pair = pairs.get(label.pair_id)
        if pair is None:
            problems.append(f"{label.pair_id}: no such pair")
            continue
        if label.pair_id in seen:
            problems.append(f"{label.pair_id}: labelled twice")
            continue
        seen.add(label.pair_id)
        if label.status == "todo":
            continue
        spans = []
        if label.status == "document_level" and label.quotes:
            problems.append(f"{label.pair_id}: document_level with quotes")
        if label.status == "evidence":
            if not label.quotes:
                problems.append(f"{label.pair_id}: evidence without quotes")
            for quote in label.quotes:
                where = occurrences(pair.text, quote)
                if not where:
                    problems.append(f"{label.pair_id}: quote not found verbatim: {quote[:40]!r}")
                elif len(where) > 1:
                    problems.append(f"{label.pair_id}: quote occurs {len(where)} times, quote more: {quote[:40]!r}")
                else:
                    spans.append(where[0])
        found[label.pair_id] = (label, spans)
    if problems:
        raise ContractError("labels: " + "; ".join(problems))
    return found
