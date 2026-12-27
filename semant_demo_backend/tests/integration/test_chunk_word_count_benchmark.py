"""Throughput of the chunk position and word count backfill (#756): a controlled measurement.

Run on a throwaway store of the deployed Weaviate version::

    scripts/with-test-weaviate.sh sh -c 'cd semant_demo_backend && \\
        ../.venv/bin/python -m pytest -m benchmark tests/integration/test_chunk_word_count_benchmark.py -s'

Builds synthetic documents (``SEMANT_WORD_COUNT_BENCHMARK_DOCUMENTS`` of
``SEMANT_WORD_COUNT_BENCHMARK_CHUNKS`` chunks of about 600 characters, Czech text with
words split by chunk boundaries) in collections of its own, positioned as after #463 and
without ``wordCount``, then times ``chunk_positions --check`` and ``--write`` (which
declares and writes only ``wordCount``) and a second check. It prints one JSON report of
documents and chunks per second (``SEMANT_WORD_COUNT_BENCHMARK_REPORT`` also writes it to
that file) and asserts the counts; the times depend on the machine, the store and its
load and are not limits. The production corpus differs in document lengths and text; the
report is a lower bound on what the pass costs per chunk, not a forecast for it.
"""
import json
import os
import time
from types import SimpleNamespace
from uuid import UUID

import pytest
from weaviate.classes.config import DataType, Property, ReferenceProperty
from weaviate.classes.data import DataObject

from semant_demo.adapters.weaviate.chunk_positions import position_values
from semant_demo.features.documents.positions import chunk_positions, word_spans
from semant_demo.maintenance import chunk_positions as backfill

pytestmark = pytest.mark.benchmark

DOCS, CHUNKS = "WordCountBenchmarkDocuments", "WordCountBenchmarkChunks"
DOCUMENTS = int(os.environ.get("SEMANT_WORD_COUNT_BENCHMARK_DOCUMENTS", "200"))
CHUNKS_PER_DOCUMENT = int(os.environ.get("SEMANT_WORD_COUNT_BENCHMARK_CHUNKS", "50"))
SENTENCE = "Roku 1848 přijel hejtman Jan Novák do Brna a ubytoval se v hostinci U Modrého lva. "


def _texts() -> list[str]:
    """About 600 characters per chunk, cut inside words as OCR chunking does."""
    text = SENTENCE * (CHUNKS_PER_DOCUMENT * 600 // len(SENTENCE) + 1)
    return [text[i * 600:(i + 1) * 600] for i in range(CHUNKS_PER_DOCUMENT)]


def quiet(_line: str) -> None:
    pass


@pytest.fixture
async def benchmark_store(weaviate_client, collection_names):
    client = weaviate_client
    names = collection_names.model_copy(update={"document_collection_name": DOCS, "chunks_collection_name": CHUNKS})
    for name in (CHUNKS, DOCS):
        await client.collections.delete(name)
    await client.collections.create(DOCS, properties=[Property(name="title", data_type=DataType.TEXT)])
    await client.collections.create(CHUNKS, properties=[
        Property(name="text", data_type=DataType.TEXT), Property(name="order", data_type=DataType.INT),
        Property(name="startChar", data_type=DataType.INT), Property(name="startWord", data_type=DataType.INT),
        Property(name="wordOpenAtStart", data_type=DataType.BOOL)],
        references=[ReferenceProperty(name="document", target_collection=DOCS)])
    texts = _texts()
    positions = [position_values(p) for p in chunk_positions(texts)]
    documents = [UUID(int=d + 1) for d in range(DOCUMENTS)]
    await client.collections.get(DOCS).data.insert_many([DataObject(uuid=d, properties={}) for d in documents])
    for start in range(0, DOCUMENTS, 20):
        result = await client.collections.get(CHUNKS).data.insert_many([
            DataObject(properties={"text": t, "order": i, **positions[i]}, references={"document": d})
            for d in documents[start:start + 20] for i, t in enumerate(texts)])
        assert not result.errors
    try:
        yield SimpleNamespace(client=client, names=names, words=len(word_spans("".join(texts))))
    finally:
        for name in (CHUNKS, DOCS):
            await client.collections.delete(name)


async def _timed(store, tmp_path, name: str, write: bool) -> tuple[dict, dict]:
    start = time.perf_counter()
    result = await backfill.run(store.client, store.names, checkpoint=tmp_path / f"{name}.json", endpoint="test",
                                write=write, word_counts=True, progress=quiet)
    seconds = time.perf_counter() - start
    chunks = result["counts"]["chunks"]
    return result, {"pass": name, "seconds": round(seconds, 2), "documents_per_second": round(DOCUMENTS / seconds, 1),
                    "chunks_per_second": round(chunks / seconds), "chunks_written": result["counts"]["chunks_written"]}


async def test_backfill_throughput(benchmark_store, tmp_path):
    report = {"weaviate": (await benchmark_store.client.get_meta())["version"], "documents": DOCUMENTS,
              "chunks_per_document": CHUNKS_PER_DOCUMENT, "concurrency": backfill.CONCURRENCY, "passes": []}

    check, line = await _timed(benchmark_store, tmp_path, "check", write=False)
    report["passes"].append(line)
    assert check["missing_properties"] == ["wordCount"]
    assert check["counts"]["word_counts_missing"] == DOCUMENTS * CHUNKS_PER_DOCUMENT
    written, line = await _timed(benchmark_store, tmp_path, "write", write=True)
    report["passes"].append(line)
    assert written["counts"]["chunks_written"] == DOCUMENTS * CHUNKS_PER_DOCUMENT and backfill.exit_code(written) == 0
    again, line = await _timed(benchmark_store, tmp_path, "check_again", write=False)
    report["passes"].append(line)
    assert again["counts"]["consistent"] == DOCUMENTS and backfill.exit_code(again) == 0

    print(json.dumps(report, indent=2))
    if os.environ.get("SEMANT_WORD_COUNT_BENCHMARK_REPORT"):
        with open(os.environ["SEMANT_WORD_COUNT_BENCHMARK_REPORT"], "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
