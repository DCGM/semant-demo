"""The benchmark store's size on disk by collection and searchable text field (#1068).

The store's container (``container.py``) lists every file under Weaviate's data directory with
its size in bytes (``find … -type f -exec stat -c '%s %n'``); ``parse_listing`` reads that list and
``summarize`` attributes each file to a collection and, within it, to its object store, its
vector indexes, one property's inverted index buckets or the rest.

The layout this relies on (Weaviate 1.2x and later, the pinned 1.40 included)::

    <data>/<collection, lower case>/<shard>/lsm/objects/…               the objects (every property's value)
    <data>/<collection>/<shard>/lsm/property_<name>[_searchable|_rangeable|__…]/…   one property's indexes
    <data>/<collection>/<shard>/lsm/vectors…/…, <shard>/<…>.hnsw.commitlog.d/…       vector indexes
    <data>/<collection>/<shard>/…                                        counters, property lengths, …

A searchable text field whose buckets are not found is listed in ``unseparated``: its bytes are
then only in the collection's total (the fallback the issue asks for), and a collection whose
directory has no ``lsm`` buckets at all is reported with its total only. A value of a property
is also kept in ``objects``, which is not split by property: a field's bytes are its index.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

DATA_PATH = "/var/lib/weaviate"
"""Weaviate's ``PERSISTENCE_DATA_PATH`` in the store's container (``container.run_arguments``)."""
BUCKET_SUFFIXES = ("_searchable", "_rangeable")
"""A property's buckets besides ``property_<name>``; meta buckets add ``__<kind>``."""


@dataclass(frozen=True)
class CollectionLayout:
    properties: Sequence[str]
    """Every property of the collection (to attribute ``property_*`` buckets)."""
    searchable_text: Sequence[str]
    """Its text properties with a searchable (BM25) index: the fields reported one by one."""


def parse_listing(output: str, root: str = DATA_PATH) -> dict[str, int]:
    """``<bytes> <path>`` lines -> path relative to ``root`` -> bytes. A line that is not one
    is refused (``ValueError``): a listing of another format must not pass for sizes."""
    files: dict[str, int] = {}
    prefix = root.rstrip("/") + "/"
    for number, line in enumerate(output.splitlines(), 1):
        if not line.strip():
            continue
        size, _, path = line.partition(" ")
        if not size.isdigit() or not path.startswith(prefix):
            raise ValueError(f"line {number} of the listing is not '<bytes> {prefix}…'")
        files[path[len(prefix):]] = int(size)
    return files


def property_of_bucket(bucket: str, properties: Sequence[str]) -> str | None:
    """The property a ``property_*`` bucket belongs to; the longest name that fits, so that
    ``property_text_lower`` is ``text_lower``'s, not ``text``'s."""
    if not bucket.startswith("property_"):
        return None
    rest = bucket[len("property_"):]
    best = None
    for name in properties:
        if rest == name:
            suffix = ""
        elif rest.startswith(name):
            suffix = rest[len(name):]
            if suffix not in BUCKET_SUFFIXES and not suffix.startswith("__"):
                continue
        else:
            continue
        if best is None or len(name) > len(best):
            best = name
    return best


def _part(parts: Sequence[str], layout: CollectionLayout) -> tuple[str, str | None]:
    """(kind, property) of a file below ``<collection>/`` (``parts`` start at the shard): kind is
    ``objects``, ``vectors``, ``property`` or ``other``."""
    if len(parts) < 2:
        return "other", None
    inside = parts[1:]  # below the shard
    if inside[0] == "lsm":
        if len(inside) < 3:
            return "other", None
        bucket = inside[1]
        if bucket == "objects":
            return "objects", None
        if bucket.startswith("vectors"):
            return "vectors", None
        name = property_of_bucket(bucket, layout.properties)
        return ("property", name) if name is not None else ("other", None)
    if ".hnsw" in inside[0] or inside[0].startswith("vectors"):
        return "vectors", None
    return "other", None


def summarize(files: Mapping[str, int], collections: Mapping[str, CollectionLayout]) -> dict:
    """The store's total and, per collection, its total, ``objects_bytes``, ``vector_bytes``,
    ``property_bytes`` (all its property indexes), ``other_bytes``, ``fields`` (searchable text
    field -> bytes of its indexes) and ``unseparated`` (searchable text fields not found)."""
    by_directory = {name.lower(): name for name in collections}
    found: dict[str, dict] = {}
    for name, layout in collections.items():
        found[name] = {"bytes": 0, "objects_bytes": 0, "vector_bytes": 0, "property_bytes": 0, "other_bytes": 0,
                       "shards": set(), "fields": {}, "lsm": False}
    for path, size in files.items():
        parts = path.split("/")
        name = by_directory.get(parts[0].lower()) if len(parts) > 1 else None
        if name is None:
            continue
        entry, layout = found[name], collections[name]
        entry["bytes"] += size
        if len(parts) > 2:  # <collection>/<shard>/…; a file of the collection directory is no shard
            entry["shards"].add(parts[1])
        kind, prop = _part(parts[1:], layout)
        if len(parts) > 2 and parts[2] == "lsm":
            entry["lsm"] = True
        if kind == "property":
            entry["property_bytes"] += size
            if prop in layout.searchable_text:
                entry["fields"][prop] = entry["fields"].get(prop, 0) + size
        else:
            entry[{"objects": "objects_bytes", "vectors": "vector_bytes"}.get(kind, "other_bytes")] += size
    for name, entry in found.items():
        layout = collections[name]
        separated = entry.pop("lsm")
        entry["shards"] = len(entry["shards"])
        entry["fields"] = {f: entry["fields"][f] for f in layout.searchable_text if f in entry["fields"]} \
            if separated else {}
        entry["unseparated"] = [f for f in layout.searchable_text if f not in entry["fields"]]
    return {"store_bytes": sum(files.values()), "collections": found}
