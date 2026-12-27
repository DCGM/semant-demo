"""HTTP models of saved research selections: live filters (#824) and fixed selections (#825), parent #335."""
from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from semant_demo.features.annotations.schemas import MAX_RESOLVED_IDS, AnnotationFilters, AnnotationSort

MAX_SAVED_SELECTIONS = 200
"""Saved selections per collection."""
MAX_NAME_LENGTH = 200
MAX_SHOWN_ATTRIBUTES = 100
MAX_FIXED_MEMBERS = MAX_RESOLVED_IDS
"""Annotations one fixed selection keeps: as many as one workspace selection holds."""


class SavedSelectionKind(str, Enum):
    live = "live"
    """A saved annotation query, evaluated again on every open (#824)."""
    fixed = "fixed"
    """Saved annotation identities (#825): opening lists exactly these annotations as they are
    now, never other ones that match. Not a snapshot of their fields."""


class LiveQuery(BaseModel):
    """What a live filter keeps: the annotation query (#663) and how the workspace lists it.

    A Find similar source is not kept (it names one annotation); a similarity text is, as
    ``filters.ranking_query`` (#716), so opening ranks again by it."""
    model_config = ConfigDict(extra="forbid")

    filters: AnnotationFilters = Field(default_factory=AnnotationFilters)
    sort: AnnotationSort = AnnotationSort.document
    sort_attribute: UUID | None = None
    """With ``sort`` ``attribute`` only."""
    descending: bool = False
    shown_attribute_ids: list[UUID] = Field(default=[], max_length=MAX_SHOWN_ATTRIBUTES)
    """Attribute columns the workspace shows: a view setting, not a filter."""

    @model_validator(mode="after")
    def _sort_attribute(self) -> "LiveQuery":
        if (self.sort == AnnotationSort.attribute) != (self.sort_attribute is not None):
            raise ValueError("sort_attribute is required with the attribute sort and refused otherwise")
        if self.filters.annotation_ids is not None:
            # A live filter is evaluated again on open; a fixed set of annotations is no live filter (#825).
            raise ValueError("A live filter keeps no fixed annotations: remove the annotation_ids filter")
        return self


class FixedMember(BaseModel):
    """One annotation of a fixed selection and the versions it had when it was selected: its
    ``editVersion`` (#460) and ``attributeVersion`` (#331). Only these are kept, no field values."""
    model_config = ConfigDict(extra="forbid")

    id: UUID
    edit_version: int = Field(default=0, ge=0)
    attribute_version: int = Field(default=0, ge=0)


def _members(value: list[FixedMember] | None) -> list[FixedMember] | None:
    if value is not None and len({m.id for m in value}) != len(value):
        raise ValueError("An annotation can be kept only once")
    return value


class FixedMembers(BaseModel):
    """What a fixed selection keeps (stored form)."""
    members: list[FixedMember] = Field(min_length=1, max_length=MAX_FIXED_MEMBERS)

    @field_validator("members")
    @classmethod
    def _unique(cls, value: list[FixedMember]) -> list[FixedMember]:
        return _members(value)


def _name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("A name is required")
    return value


class PostSavedSelection(BaseModel):
    """A live filter (``query``) or a fixed selection (``members``): exactly one of them."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=MAX_NAME_LENGTH)
    query: LiveQuery | None = None
    members: list[FixedMember] | None = Field(default=None, min_length=1, max_length=MAX_FIXED_MEMBERS)
    """The annotations of a fixed selection (#825), e.g. the workspace selection, at the versions
    they were selected at."""

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        return _name(value)

    @field_validator("members")
    @classmethod
    def _unique(cls, value: list[FixedMember] | None) -> list[FixedMember] | None:
        return _members(value)

    @model_validator(mode="after")
    def _one_kind(self) -> "PostSavedSelection":
        if (self.query is None) == (self.members is None):
            raise ValueError("Give either a query (a live filter) or members (a fixed selection)")
        return self

    @property
    def kind(self) -> SavedSelectionKind:
        return SavedSelectionKind.live if self.query is not None else SavedSelectionKind.fixed


class PatchSavedSelection(BaseModel):
    """Renames a saved selection and/or replaces its query (a live filter's only: the members of
    a fixed selection are never replaced, 400)."""
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    query: LiveQuery | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return None if value is None else _name(value)

    @model_validator(mode="after")
    def _something(self) -> "PatchSavedSelection":
        if self.name is None and self.query is None:
            raise ValueError("Give a new name, a new query or both")
        return self


class SavedSelection(BaseModel):
    """A named, server-side research selection of one collection. Every reader of the collection
    sees it; its creator and the collection owner may rename, replace or delete it."""
    id: UUID
    collection_id: UUID
    kind: SavedSelectionKind
    name: str
    query: LiveQuery | None
    """A live filter's query; None for a fixed selection and when the stored query no longer fits
    the current query model (``unreadable``)."""
    member_count: int | None = None
    """A fixed selection: how many annotations it keeps (``.../members`` lists them)."""
    unreadable: bool = False
    created_by: UUID
    created_at: datetime
    updated_by: UUID
    updated_at: datetime
    can_edit: bool
    """Whether the requesting user may rename, replace or delete it."""


class MemberState(str, Enum):
    """What became of an annotation of a fixed selection since it was selected (#825)."""
    unchanged = "unchanged"
    changed = "changed"
    """Edited, reviewed, retagged or given other attribute values since it was selected: it is listed
    as it is now (its saved values were never kept)."""
    deleted = "deleted"
    """No longer an annotation of the collection."""


class FixedMemberStatus(BaseModel):
    id: UUID
    state: MemberState
    saved_edit_version: int
    saved_attribute_version: int
    edit_version: int | None = None
    """Now; None when ``deleted``."""
    attribute_version: int | None = None


class FixedSelectionMembers(BaseModel):
    """The annotations of a fixed selection, in the order they were saved, and what became of them.
    There is no per-annotation access state: every annotation of the collection is readable to
    whoever reads the collection, and losing that access denies the whole selection."""
    members: list[FixedMemberStatus]
    unchanged: int
    changed: int
    deleted: int
