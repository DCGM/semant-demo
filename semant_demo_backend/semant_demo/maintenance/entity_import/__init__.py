"""Import a versioned PeopleGator snapshot: identities and exactly located person mentions (#945).

A snapshot is a set of PeopleGator PAGE files (``<snapshot>/<documentId>/page_xml/<pageId>.xml``,
read as is) and an import manifest (``source.py``) naming the source namespace, the identity
database that minted the ids, the run and the documents covered. It replaces the mentions this
source imported into each covered document it is written for; other documents and sources are
untouched. There is no synchronization: a newer snapshot is imported the same way.

Check (read-only, the default): what an import would add, change, remove and skip, per document,
and an audit of the documents this source imported earlier::

    python -m semant_demo.maintenance.entity_import --check REPORT --source NAMESPACE \\
        --snapshot DIR --manifest FILE [--document-ids FILE]
    python -m semant_demo.maintenance.entity_import --check REPORT --source NAMESPACE   # audit only

Import::

    python -m semant_demo.maintenance.entity_import --write REPORT --confirm-endpoint HOST:PORT \\
        --source NAMESPACE --snapshot DIR --manifest FILE --document-ids FILE

Clear the mentions of documents whose text changed after their import and that no snapshot fits::

    python -m semant_demo.maintenance.entity_import --write REPORT --confirm-endpoint HOST:PORT \\
        --source NAMESPACE --clear-stale --document-ids FILE

Per document an import locates every mention exactly (``locate.py``; one that cannot be is skipped
with a reason, never placed approximately), then writes in this order: its identities (upserted;
their values are taken over the whole snapshot, so a partial import gives the same values as a
full one), its mentions (upserted, then this source's other mentions of the document deleted), its
identity lists (``entity_ids.rebuild``) and last its import record (``EntityImport``: source,
identity instance, run, producer, input and canonical-text fingerprints, counts, ``status``).
Identities are never deleted. Ids are deterministic (uuid5 of ``<source>:<peoplegator_id>`` for an
identity, of ``<source>:<documentId>:<documentStartChar>:<documentEndChar>`` for a mention), so the
same snapshot imported again converges to the same objects, and a changed link updates the same
mention.

A document ends as ``planned`` (check) / ``imported`` (write), or is not imported:
``missing_input`` (the snapshot does not cover it), ``incomplete_input`` (a page with a layout has
no PAGE file, or one is unreadable), ``missing_document``, ``no_pages`` (no page manifest),
``no_chunk_positions`` or ``failed`` (run the same write again). With ``--clear-stale``:
``cleared``, ``not_stale``, ``not_imported`` or ``failed``.

The audit lists recorded documents whose canonical text (chunk ids, positions and text) changed
since their import (``stale``: re-import them, or ``--clear-stale`` them) or that were cleared
(``cleared``), and of the selected documents those whose last import did not finish
(``incomplete``: run the write again).

``REPORT`` (a new JSON file, replaced after each document) holds the endpoint, the manifest, the
counts, every document with its mention and identity changes and its skipped mentions, and the
audit. Exit code 0 when every document was imported (or would be) and the audit found nothing, 1
otherwise, 2 when refused before anything is written: a missing collection (``entity_schema``
creates them), ``--source`` other than the manifest's, a snapshot from another identity instance
than this source's earlier imports, another ``--confirm-endpoint``, a write without
``--document-ids`` or an existing ``REPORT``. Run while nothing else writes these documents'
chunks or mentions.
"""
