"""The input of an entity import (#945): the import manifest and PeopleGator PAGE text mentions.

**Import manifest** (``semant.entity-import-manifest``, version 1): a small JSON file written for
one snapshot, kept outside the run folder (which is read as is, never modified)::

    {"schema": "semant.entity-import-manifest", "version": 1,
     "source": "peoplegator:tb-local-v3",
     "identityInstance": "PeopleGatorApp 1f6bcdb, volume peoplegator-id3_postgres-data",
     "runId": "semant-run-2026-12-12",
     "producer": {"commit": "8fe8b7e", "model": "...", "configuration": "...", "runTime": "2026-12-12/13"},
     "documents": [{"documentId": "<uuid>", "inputFingerprint": "sha256:..."}]}

``source`` is the namespace of the identity ids, ``identityInstance`` the identity database that
minted them (an import refuses a snapshot whose instance differs from the one recorded for the same
namespace: nothing in the PAGE XML identifies it). ``documents`` are the documents the snapshot
covers.

**PAGE text mentions** (PeopleGator ``docs/OUTPUT_FORMATS.md#page-text-mentions``, unchanged from
33ccb72 to 8fe8b7e): each ``TextLine/@custom`` JSON object may hold ``text_entities``, one object
per occurrence or occurrence fragment on the line: ``mention_id`` (page-local, shared by the
fragments of one occurrence), ``type``, ``name`` (the whole name, repeated on every fragment),
``start``/``end`` (zero-based code points in the line's ``TextEquiv/Unicode``, end exclusive),
``part``/``part_count`` (zero-based, only on the fragments of a multipart occurrence) and
``page_identity`` (null or the identity wrapper, repeated on every fragment). A wrapper without
``identity.peoplegator_id`` is an unresolved occurrence. A line without ``text_entities`` or with
an empty array has no mentions; a ``custom`` that names ``text_entities`` but is not a JSON object,
or whose ``text_entities`` is not an array of objects, makes the file unreadable (the document is
``incomplete_input``), never a page without mentions. Malformed items of a well-formed array are
skipped with a reason (``invalid_fragments``, ``incomplete_fragments``).
"""
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from semant_demo.maintenance.page_layout.parse import NAMESPACE_PREFIX, PageXmlError

MANIFEST_SCHEMA = "semant.entity-import-manifest"

INCOMPLETE_FRAGMENTS = "incomplete_fragments"
INVALID_FRAGMENTS = "invalid_fragments"


class Producer(BaseModel):
    """What produced the snapshot."""
    model_config = ConfigDict(extra="forbid")
    commit: str
    model: str
    configuration: str
    """The configuration used, e.g. its files and their digests."""
    runTime: str


class ManifestDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documentId: UUID
    inputFingerprint: str
    """The fingerprint of the run's input for the document (the producer's own)."""


class ImportManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    schema_name: Literal["semant.entity-import-manifest"] = Field(alias="schema")
    version: Literal[1]
    source: str = Field(min_length=1)
    identityInstance: str = Field(min_length=1)
    runId: str = Field(min_length=1)
    producer: Producer
    documents: list[ManifestDocument] = Field(min_length=1)

    def document_ids(self) -> list[UUID]:
        return [d.documentId for d in self.documents]


@dataclass(frozen=True)
class Fragment:
    line_id: str
    start: int
    end: int
    """Code points in the line's text, end exclusive."""
    part: int | None
    part_count: int | None


@dataclass(frozen=True)
class SourceMention:
    """One occurrence on a page, with its fragments in ``part`` order."""
    page_id: str
    mention_id: str
    entity_type: str | None
    name: str | None
    fragments: tuple[Fragment, ...]
    wrapper: dict[str, Any] | None
    """``page_identity`` as given."""
    problem: str | None = None
    """Why the fragments cannot be one occurrence (``incomplete_fragments``, ``invalid_fragments``)."""

    @property
    def identity(self) -> dict[str, Any] | None:
        identity = (self.wrapper or {}).get("identity")
        return identity if isinstance(identity, dict) else None

    @property
    def peoplegator_id(self) -> str | None:
        value = (self.identity or {}).get("peoplegator_id")
        return value if isinstance(value, str) and value.strip() else None


@dataclass(frozen=True)
class SourcePage:
    page_id: str
    lines: dict[str, str]
    """The text (``TextEquiv/Unicode``) of every line with an id."""
    mentions: tuple[SourceMention, ...]
    """In ``mention_id`` order."""
    duplicate_lines: frozenset[str] = frozenset()
    """Line ids that occur more than once on the page (their text and place are ambiguous)."""


def _text_entities(line_id: str | None, custom: str | None) -> list[dict[str, Any]]:
    """The line's ``text_entities``: empty when its ``custom`` has none. Raises ``PageXmlError``
    when they are there but malformed, so that a broken export is never read as no mentions."""
    if not custom or "text_entities" not in custom:
        return []
    try:
        data = json.loads(custom)
    except ValueError as e:
        raise PageXmlError(f"line {line_id}: its custom names text_entities but is not JSON") from e
    if not isinstance(data, dict):
        raise PageXmlError(f"line {line_id}: its custom names text_entities but is not a JSON object")
    entities = data.get("text_entities", [])
    if not isinstance(entities, list) or not all(isinstance(e, dict) for e in entities):
        raise PageXmlError(f"line {line_id}: text_entities is not an array of objects")
    return entities


def _problem(raw: list[dict[str, Any]], lines: dict[str, str]) -> str | None:
    """Why the raw fragments of one occurrence are not one valid occurrence, None when they are."""
    first = raw[0]
    if any((f.get("type"), f.get("name"), f.get("page_identity")) != (first.get("type"), first.get("name"),
                                                                       first.get("page_identity")) for f in raw):
        return INVALID_FRAGMENTS  # the fragments of one occurrence disagree
    for f in raw:
        start, end, line = f.get("start"), f.get("end"), lines.get(f["_line"])
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            return INVALID_FRAGMENTS
        if line is not None and end > len(line):
            return INVALID_FRAGMENTS
    parts = [f.get("part") for f in raw]
    counts = [f.get("part_count") for f in raw]
    if parts == [None] and counts == [None]:
        return None
    if any(v is not None and type(v) is not int for v in parts + counts):
        return INVALID_FRAGMENTS
    if None in parts or None in counts or len(set(counts)) != 1:
        return INCOMPLETE_FRAGMENTS
    if counts[0] < 2 or sorted(parts) != list(range(counts[0])):
        return INCOMPLETE_FRAGMENTS
    return None


def parse_page(data: bytes, page_id: str) -> SourcePage:
    """The lines and text mentions of one PeopleGator PAGE file. Raises ``PageXmlError`` when the
    file is not PAGE XML or a line's ``text_entities`` are malformed."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise PageXmlError(f"not well-formed XML: {e}") from e
    namespace = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""
    if not namespace.startswith(NAMESPACE_PREFIX) or root.tag != f"{{{namespace}}}PcGts":
        raise PageXmlError(f"not PAGE XML: root element {root.tag}")
    ns = f"{{{namespace}}}"
    lines: dict[str, str] = {}
    duplicates: set[str] = set()
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in root.iter(ns + "TextLine"):
        line_id = line.get("id")
        unicode = line.find(f"{ns}TextEquiv/{ns}Unicode")
        if line_id:
            if line_id in lines:
                duplicates.add(line_id)
            lines[line_id] = (unicode.text if unicode is not None else None) or ""
        for entity in _text_entities(line_id, line.get("custom")):
            grouped[str(entity.get("mention_id"))].append({**entity, "_line": line_id})

    mentions = []
    for mention_id in sorted(grouped):
        raw = grouped[mention_id]
        problem = INVALID_FRAGMENTS if any(not f["_line"] for f in raw) else _problem(raw, lines)
        ordered = raw if problem else sorted(raw, key=lambda f: f.get("part") or 0)
        wrapper = raw[0].get("page_identity")
        entity_type, name = raw[0].get("type"), raw[0].get("name")
        mentions.append(SourceMention(
            page_id=page_id, mention_id=mention_id, entity_type=entity_type if isinstance(entity_type, str) else None,
            name=name if isinstance(name, str) else None,
            fragments=tuple(Fragment(f["_line"] or "", f.get("start") if type(f.get("start")) is int else -1,
                                     f.get("end") if type(f.get("end")) is int else -1,
                                     f.get("part"), f.get("part_count")) for f in ordered),
            wrapper=wrapper if isinstance(wrapper, dict) else None, problem=problem))
    return SourcePage(page_id=page_id, lines=lines, mentions=tuple(mentions), duplicate_lines=frozenset(duplicates))


# --- identity values ---

_DATE = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?")


def year_of(value: Any) -> int | None:
    """The year of a ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD`` date that exists; None otherwise."""
    if not isinstance(value, str) or not (match := _DATE.fullmatch(value.strip())):
        return None
    year, month, day = (int(g) if g else None for g in match.groups())
    try:
        date(year, 1 if month is None else month, 1 if day is None else day)  # 00 is no month or day
    except ValueError:
        return None
    return year


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _values(mention: SourceMention) -> dict[str, Any]:
    """The Entity properties one occurrence says (None: says nothing)."""
    identity = mention.identity or {}
    other = identity.get("other_ids") if isinstance(identity.get("other_ids"), dict) else {}
    return {
        "type": _text(mention.entity_type),
        "name": _text(identity.get("name")) or (" ".join(mention.name.split()) if mention.name else None),
        "description": _text(identity.get("description")) or _text(identity.get("short_description")),
        "birthYear": year_of(identity.get("birth_date")),
        "deathYear": year_of(identity.get("death_date")),
        "wikidataId": _text(other.get("wikidata_id")),
        "nkcrId": _text(other.get("nlcr_authority_id")),
    }


ENTITY_VALUES = ("type", "name", "description", "birthYear", "deathYear", "wikidataId", "nkcrId")


@dataclass(frozen=True)
class Identities:
    values: dict[str, dict[str, Any]]
    """Per ``peoplegator_id``: each property in ``ENTITY_VALUES``, None when no occurrence says it."""
    conflicts: Counter
    """Per property: the identities whose occurrences gave different non-null values."""


def identities(mentions: Iterable[SourceMention]) -> Identities:
    """The values of every identity: per property, the most frequent non-null value among its
    occurrences (one vote per occurrence), ties by the lowest value in lexicographic order."""
    votes: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for mention in mentions:
        if mention.peoplegator_id is None or mention.problem:
            continue
        for prop, value in _values(mention).items():
            if value is not None:
                votes[mention.peoplegator_id][prop][value] += 1
    values, conflicts = {}, Counter()
    for peoplegator_id, by_prop in votes.items():
        chosen = {}
        for prop in ENTITY_VALUES:
            counter = by_prop.get(prop)
            if not counter:
                chosen[prop] = None
                continue
            if len(counter) > 1:
                conflicts[prop] += 1
            chosen[prop] = min(counter.items(), key=lambda item: (-item[1], str(item[0])))[0]
        values[peoplegator_id] = chosen
    return Identities(values, conflicts)
