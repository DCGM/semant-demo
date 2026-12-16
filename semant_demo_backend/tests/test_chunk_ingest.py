"""The append-only chunk import without a store (#313): input validation and the plan.

The plan decides from what is stored: a new document starts at ``DOCUMENT_START``, an
append continues from the stored tail with the shared position calculator, a replay
writes nothing, and anything that would change, interleave or skip stored chunks is
rejected.
"""
import hashlib
import json
import re
from types import SimpleNamespace
from uuid import UUID

import pytest

from semant_demo.adapters.weaviate.chunk_ingest import StoredChunk
from semant_demo.adapters.weaviate.chunk_positions import OrderStats
from semant_demo.features.documents.positions import ChunkPosition, chunk_positions
from semant_demo.maintenance import chunk_ingest
from semant_demo.maintenance.chunk_ingest import InputChanged, InputChunk, index_input, load, plan

DOC, OTHER = UUID(int=1), UUID(int=2)
TEXTS = ["hel", "lo world", "", ", ſtará 18", "48­"]


def cid(i: int, document: UUID = DOC) -> UUID:
    return UUID(int=document.int * 1000 + i)


def line(i: int, document: UUID = DOC, **extra) -> dict:
    return {"id": str(cid(i, document)), "document": str(document), "order": i, "text": TEXTS[i % len(TEXTS)],
            **extra}


def write_jsonl(path, records) -> list:
    path.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records), encoding="utf-8")
    return [path]


def read_input(paths):
    """The first pass and every document's chunks read again, as the import reads them."""
    index = index_input(paths)
    return SimpleNamespace(documents=load(index, index.documents), invalid=index.invalid,
                           unattributed=index.unattributed, ignored=index.ignored, lines=index.lines)


def chunks(orders, document: UUID = DOC) -> list[InputChunk]:
    return [InputChunk(cid(i, document), document, i, TEXTS[i % len(TEXTS)], {}, f"in:{i}") for i in orders]


def stored(orders, positions=True, document: UUID = DOC, text=None, fields=None) -> list[StoredChunk]:
    """Stored chunks equal to the input ``chunks(range(0, ...))`` with the calculator's positions."""
    every = list(range(max(orders) + 1))
    computed = list(chunk_positions(TEXTS[i % len(TEXTS)] for i in every))
    return [StoredChunk(cid(i, document), document, i, text or TEXTS[i % len(TEXTS)], fields or {},
                        computed[i] if positions else None) for i in orders]


# ── Input ────────────────────────────────────────────────────────────────


def test_valid_lines_are_grouped_by_document(tmp_path):
    data = read_input(write_jsonl(tmp_path / "a.jsonl", [line(0), line(1, OTHER), line(1), line(2, OTHER)]))
    assert [c.order for c in data.documents[DOC]] == [0, 1]
    assert [c.order for c in data.documents[OTHER]] == [1, 2]
    assert not data.invalid and not data.unattributed and data.lines == 4


def test_source_fields_are_kept_and_legacy_document_metadata_and_vectors_ignored(tmp_path):
    data = read_input(write_jsonl(tmp_path / "a.jsonl", [
        line(0, start_page_id="p1", from_page=3, to_page=4, end_paragraph=True, language="ces",
             title="Kronika", year=1920, author="X", vector_index=7),
        line(1, vector=[0.1, 0.2])]))
    assert data.documents[DOC][0].fields == {"start_page_id": "p1", "from_page": 3, "to_page": 4,
                                             "end_paragraph": True, "language": "ces"}
    assert data.ignored == {"title": 1, "year": 1, "author": 1, "vector_index": 1, "vector": 1}
    assert not data.invalid


def test_files_are_read_in_path_order(tmp_path):
    write_jsonl(tmp_path / "b.jsonl", [line(1)])
    write_jsonl(tmp_path / "a.jsonl", [line(0)])
    data = read_input([tmp_path / "b.jsonl", tmp_path / "a.jsonl"])
    assert [c.order for c in data.documents[DOC]] == [0, 1] and not data.invalid


@pytest.mark.parametrize("record, reason", [
    (line(0, unknown=1), "unknown field 'unknown'"),
    (line(0, startChar=0), "positions and word counts are computed by the import"),
    (line(0, wordCount=2), "positions and word counts are computed by the import"),
    ({**line(0), "order": "1"}, "'order' is not int"),
    ({**line(0), "order": True}, "'order' is not int"),
    ({**line(0), "text": None}, "'text' is not text"),
    ({**line(0), "id": "x"}, "'id' is not a UUID"),
    ({k: v for k, v in line(0).items() if k != "text"}, "missing 'text'"),
    (line(0, from_page="3"), "'from_page' is not int"),
    (line(0, end_paragraph=1), "'end_paragraph' is not boolean"),
])
def test_an_invalid_line_rejects_its_document(tmp_path, record, reason):
    data = read_input(write_jsonl(tmp_path / "a.jsonl", [record, line(1)]))
    assert reason in data.invalid[DOC]


def test_lines_without_a_document_are_reported(tmp_path):
    data = read_input(write_jsonl(tmp_path / "a.jsonl", ["not json", "[1]", {"order": 0}, line(0)]))
    assert len(data.unattributed) == 3 and DOC in data.documents


@pytest.mark.parametrize("orders", [[0, 2], [1, 0], [0, 1, 1]])
def test_input_orders_must_be_consecutive(tmp_path, orders):
    records = [{**line(i), "id": str(UUID(int=500 + n))} for n, i in enumerate(orders)]
    data = read_input(write_jsonl(tmp_path / "a.jsonl", records))
    assert "orders must be consecutive" in data.invalid[DOC]


def test_a_chunk_id_used_twice_rejects_both_documents(tmp_path):
    data = read_input(write_jsonl(tmp_path / "a.jsonl", [line(0), {**line(0, OTHER), "id": str(cid(0))}]))
    assert set(data.invalid) == {DOC, OTHER}


def test_a_chunk_id_used_again_in_another_file_rejects_both_documents(tmp_path):
    write_jsonl(tmp_path / "a.jsonl", [line(0), line(1)])
    write_jsonl(tmp_path / "b.jsonl", [line(0, OTHER), {**line(1, OTHER), "id": str(cid(1))}])
    data = read_input([tmp_path / "b.jsonl", tmp_path / "a.jsonl"])
    assert set(data.invalid) == {DOC, OTHER}
    assert data.invalid[DOC] == f"{tmp_path / 'b.jsonl'}:2: chunk {cid(1)} also at {tmp_path / 'a.jsonl'}:2"


def test_different_ids_with_the_same_64_bit_fold_are_not_duplicates(tmp_path):
    high, low = 0x1234, 0xABCD
    first, second = UUID(int=(high << 64) | low), UUID(int=(low << 64) | high)
    data = read_input(write_jsonl(tmp_path / "a.jsonl", [{**line(0), "id": str(first)},
                                                         {**line(0, OTHER), "id": str(second)}]))
    assert not data.invalid and [c.id for c in data.documents[DOC]] == [first]


def test_a_document_is_read_again_from_its_lines_between_other_lines(tmp_path):
    path = tmp_path / "a.jsonl"
    data = read_input(write_jsonl(path, [line(0), "", line(0, OTHER), "not json", line(1), line(2), line(1, OTHER)]))
    assert [(c.order, c.text, c.line) for c in data.documents[DOC]] == [
        (0, TEXTS[0], f"{path}:1"), (1, TEXTS[1], f"{path}:5"), (2, TEXTS[2], f"{path}:6")]
    assert [c.line for c in data.documents[OTHER]] == [f"{path}:3", f"{path}:7"]


def test_the_first_pass_fingerprints_each_file(tmp_path):
    path = write_jsonl(tmp_path / "a.jsonl", [line(0)])[0]
    assert index_input([path]).fingerprints == [
        {"path": str(path.resolve()), "size": path.stat().st_size,
         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]


def test_a_document_whose_lines_changed_after_the_first_pass_is_refused(tmp_path):
    path = write_jsonl(tmp_path / "a.jsonl", [line(0), line(1, OTHER)])[0]
    index = index_input([path])
    path.write_text(path.read_text().replace(f'"{TEXTS[0]}"', '"HEL"'), encoding="utf-8")  # same length
    assert [c.order for c in load(index, [OTHER])[OTHER]] == [1]  # its lines are unchanged
    with pytest.raises(InputChanged, match="changed after the input was checked"):
        load(index, [DOC])


def test_a_directory_stands_for_its_jsonl_files_and_each_file_is_read_once(tmp_path):
    chunks_ = tmp_path / "chunks"
    (chunks_ / "deeper").mkdir(parents=True)
    a, b = write_jsonl(chunks_ / "a.jsonl", [line(0)])[0], write_jsonl(chunks_ / "b.jsonl", [line(1)])[0]
    write_jsonl(chunks_ / "deeper" / "c.jsonl", [line(2)])
    (chunks_ / "notes.txt").write_text("not input")
    (tmp_path / "link.jsonl").symlink_to(a)
    files, skipped = chunk_ingest.input_files([chunks_, a, tmp_path / "link.jsonl"])
    assert files == [a, b]
    assert skipped == {chunks_: 2}  # the subdirectory and notes.txt


def test_a_missing_file_or_a_directory_without_jsonl_files_is_refused(tmp_path):
    absent = tmp_path / "absent.jsonl"
    (tmp_path / "broken.jsonl").symlink_to(absent)
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "a.jsonl").symlink_to(absent)
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / "a.json").touch()
    for given, message in [(absent, "No such input file"), (tmp_path / "broken.jsonl", "No such input file"),
                           (tmp_path / "links", "No such input file"), (tmp_path / "empty", "No \\*.jsonl files")]:
        with pytest.raises(LookupError, match=message):
            chunk_ingest.input_files([given])


async def test_the_command_refuses_a_directory_without_jsonl_files(tmp_path, capsys):
    assert await chunk_ingest._main(["--check", str(tmp_path / "c.json"), str(tmp_path)]) == 2
    assert "No *.jsonl files" in capsys.readouterr().err
    assert not (tmp_path / "c.json").exists()


@pytest.mark.parametrize("write, leftover", [
    (True, "documents.txt"), (True, "manifest.jsonl"), (False, "manifest.jsonl")])
async def test_a_new_checkpoint_next_to_an_earlier_runs_files_is_refused_before_anything(tmp_path, write, leftover):
    """A new run would append to them (#641); the store is not read, and nothing is written or deleted."""
    checkpoint = tmp_path / "run.json"
    earlier = tmp_path / f"run.json.{leftover}"
    earlier.write_text(f"{UUID(int=7)}\n", encoding="utf-8")
    inputs = write_jsonl(tmp_path / "in.jsonl", [line(0)])

    with pytest.raises(LookupError, match=f"{re.escape(str(earlier))}.*new checkpoint file name"):
        await chunk_ingest.run(None, None, inputs, checkpoint=checkpoint, endpoint="test", write_=write,
                               backup={"offline_backup": "copy"} if write else None)

    assert earlier.read_text(encoding="utf-8") == f"{UUID(int=7)}\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(["in.jsonl", earlier.name])


async def test_a_check_is_not_refused_for_a_leftover_document_list_it_does_not_write(tmp_path, monkeypatch):
    class Preflight(Exception):
        pass

    async def preflight(client, names):
        raise Preflight
    monkeypatch.setattr(chunk_ingest, "preflight", preflight)
    (tmp_path / "run.json.documents.txt").write_text("", encoding="utf-8")
    with pytest.raises(Preflight):   # past the refusal, to the first read of the store
        await chunk_ingest.run(None, None, write_jsonl(tmp_path / "in.jsonl", [line(0)]),
                               checkpoint=tmp_path / "run.json", endpoint="test", write_=False)


# ── Plan ─────────────────────────────────────────────────────────────────


def none() -> OrderStats:
    return OrderStats(0, None, None)


def test_a_new_document_starts_at_the_document_start_and_may_start_at_any_order():
    result = plan(chunks([5, 6]), none(), {}, [], document_exists=False)
    assert result.action == "new" and result.create_document
    assert [p for _, p in result.inserts] == list(chunk_positions(TEXTS[i] for i in (5 % 5, 6 % 5)))


def test_an_existing_empty_document_gets_its_chunks_without_being_created():
    result = plan(chunks([0, 1]), none(), {}, [], document_exists=True)
    assert result.action == "new" and not result.create_document and len(result.inserts) == 2


def test_an_append_continues_from_the_stored_tail():
    result = plan(chunks([3, 4]), OrderStats(3, 0, 2), {}, stored([2]), document_exists=True, head=[0, 1])
    everything = list(chunk_positions(TEXTS[i] for i in range(5)))
    assert result.action == "append" and result.replayed == 0
    assert [(c.order, p) for c, p in result.inserts] == [(3, everything[3]), (4, everything[4])]


def test_a_replay_of_the_stored_chunks_plus_new_ones_inserts_only_the_new_ones():
    result = plan(chunks(range(5)), OrderStats(3, 0, 2), {cid(i): stored([i])[0] for i in range(3)}, stored(range(3)),
                  document_exists=True)
    assert result.action == "append" and result.replayed == 3 and [c.order for c, _ in result.inserts] == [3, 4]


def test_a_complete_replay_writes_nothing():
    result = plan(chunks(range(3)), OrderStats(3, 0, 2), {cid(i): stored([i])[0] for i in range(3)}, stored(range(3)),
                  document_exists=True)
    assert result.action == "replayed" and not result.inserts and result.replayed == 3


@pytest.mark.parametrize("input_orders, stats, reason", [
    ([4], OrderStats(3, 0, 2), "gap"),
    ([0], OrderStats(2, 1, 2), "before_start"),
    ([3], OrderStats(2, 0, 2), "nonconsecutive_store"),
])
def test_gaps_inserts_before_the_stored_chunks_and_nonconsecutive_stores_are_rejected(input_orders, stats, reason):
    result = plan(chunks(input_orders), stats, {}, stored([stats.last]), document_exists=True)
    assert result.action == "rejected" and result.reason.startswith(reason) and not result.inserts


def hidden_gaps(n: int, missing_orders=None):
    """Heads (the sorted stored orders before a tail at ``n - 1``) in which one duplicate hides
    one gap, so that the count and range still say ``0..n - 1``: every such head, or those
    missing one of ``missing_orders``."""
    for missing in missing_orders or range(1, n - 1):
        for duplicate in range(n - 1):
            if duplicate != missing:
                yield sorted([o for o in range(n - 1) if o != missing] + [duplicate])


LONG = 2 * chunk_ingest.WINDOW + 51
"""A document whose head ``examine`` reads in three windows."""


@pytest.mark.parametrize("n", [*range(3, 11), LONG])
def test_a_duplicate_hiding_a_gap_before_the_tail_is_rejected(n):
    """Stored orders such as [0, 1, 1, 3] have the count and range of 0..3; an append at 4
    reads only the tail, so the orders before it are checked too. Every head of up to ten
    stored chunks (even and odd counts); in a long document, gaps at the window edges."""
    window = chunk_ingest.WINDOW
    edges = [1, window - 1, window, window + 1, 2 * window, n - 2] if n == LONG else None
    tail, append = stored([n - 1]), chunks([n])
    heads = list(hidden_gaps(n, edges))
    assert heads
    for head in heads:
        result = plan(append, OrderStats(n, 0, n - 1), {}, tail, document_exists=True, head=head)
        assert result.action == "rejected" and result.reason.startswith("nonconsecutive_store"), head
        assert not result.inserts
    result = plan(append, OrderStats(n, 0, n - 1), {}, tail, document_exists=True, head=list(range(n - 1)))
    assert result.action == "append" and [c.order for c, _ in result.inserts] == [n]


@pytest.mark.parametrize("head", [[0, 1], [0, 1, 2, 2], [1, 2, 3]])
def test_a_head_other_than_the_orders_before_the_tail_is_rejected(head):
    """A head that misses an order, holds one more or starts elsewhere (a store that changed
    between the reads) is rejected as well."""
    result = plan(chunks([4]), OrderStats(4, 0, 3), {}, stored([3]), document_exists=True, head=head)
    assert result.action == "rejected" and result.reason.startswith("nonconsecutive_store") and not result.inserts


def test_a_changed_text_of_a_stored_chunk_is_a_conflict():
    result = plan(chunks(range(3)), OrderStats(2, 0, 1), {}, stored(range(2), text="other"), document_exists=True)
    assert result.action == "rejected" and "stores another text" in result.reason


def test_a_changed_source_field_is_a_conflict():
    result = plan(chunks(range(3)), OrderStats(2, 0, 1), {}, stored(range(2), fields={"language": "ces"}),
                  document_exists=True)
    assert result.action == "rejected" and "language" in result.reason


def test_a_stored_position_other_than_the_computed_one_is_a_conflict():
    rows = stored(range(2))
    rows[1] = StoredChunk(rows[1].id, DOC, 1, rows[1].text, {}, ChunkPosition(99, 0, False))
    result = plan(chunks(range(3)), OrderStats(2, 0, 1), {}, rows, document_exists=True)
    assert result.action == "rejected" and "position" in result.reason


def test_a_tail_without_positions_is_refused():
    result = plan(chunks([2]), OrderStats(2, 0, 1), {}, stored([1], positions=False), document_exists=True,
                  head=[0])
    assert result.action == "rejected" and result.reason.startswith("positions_missing")


def test_an_input_id_stored_elsewhere_is_a_conflict():
    elsewhere = StoredChunk(cid(0), OTHER, 0, TEXTS[0], {}, None)
    result = plan(chunks([0]), none(), {cid(0): elsewhere}, [], document_exists=False)
    assert result.action == "rejected" and result.reason.startswith("conflict")


def test_chunks_of_a_missing_document_object_are_refused():
    result = plan(chunks([3]), OrderStats(3, 0, 2), {}, stored([2]), document_exists=False)
    assert result.action == "rejected" and result.reason.startswith("dangling_document")


def test_exit_code():
    done = {"done": True, "blocked": 0, "invalid_lines": 0, "counts": {"rejected": 0}}
    assert chunk_ingest.exit_code(done) == 0
    for change in ({"done": False}, {"blocked": 1}, {"invalid_lines": 1}, {"counts": {"rejected": 1}}):
        assert chunk_ingest.exit_code(done | change) == 1


@pytest.mark.parametrize("argv", [
    ["--check", "c.json", "--offline-backup", "note", "in.jsonl"],
    ["--check", "c.json", "--backup-id", "b", "in.jsonl"],
    ["--check", "c.json", "--bulk", "in.jsonl"],
    ["--check", "c.json", "--batch", "5", "in.jsonl"],
    ["--write", "w.json", "--offline-backup", "note", "--batch", "5", "in.jsonl"],
])
async def test_a_check_with_a_backup_option_or_a_batch_without_bulk_is_refused(argv, capsys):
    assert await chunk_ingest._main(argv) == 2
    assert "belong" in capsys.readouterr().err


@pytest.mark.parametrize("option", ["--page", "--batch"])
@pytest.mark.parametrize("value", ["0", "-1", "x"])
def test_page_and_batch_must_be_positive(option, value):
    with pytest.raises(SystemExit) as raised:
        chunk_ingest._parser().parse_args(["--write", "w.json", "--bulk", option, value, "in.jsonl"])
    assert raised.value.code == 2


@pytest.mark.parametrize("kwargs, message", [
    ({"batch": 5}, "--batch belongs to --bulk"),
    ({"bulk": True, "page": 0}, "must be positive"),
    ({"bulk": True, "batch": 0}, "must be positive"),
])
async def test_run_refuses_a_batch_without_bulk_and_a_non_positive_page_or_batch(tmp_path, kwargs, message):
    with pytest.raises(LookupError, match=message):
        await chunk_ingest.run(None, None, [], checkpoint=tmp_path / "w.json", endpoint="test", write_=True,
                               backup={"offline_backup": "note"}, **kwargs)
    assert not (tmp_path / "w.json").exists()
