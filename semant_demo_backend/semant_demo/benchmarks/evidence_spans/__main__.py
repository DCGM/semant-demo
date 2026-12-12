"""The evidence spike's commands (#926); see the package docstring and docs/SEARCH_BENCHMARK.md.

    python -m semant_demo.benchmarks.evidence_spans pairs DATASET --out PAIRS.jsonl [--limit 100]
    python -m semant_demo.benchmarks.evidence_spans label-template PAIRS.jsonl --out LABELS.jsonl
    python -m semant_demo.benchmarks.evidence_spans predict PAIRS.jsonl --method METHOD --out DIR
    python -m semant_demo.benchmarks.evidence_spans report PAIRS.jsonl LABELS.jsonl DIR --out REPORT.md

Every output holds corpus text and is refused inside the repository.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from semant_demo.benchmarks.evidence_spans.records import Label, Pair, Prediction
from semant_demo.benchmarks.search_relevance.contracts import (
    ContractError, iter_jsonl, load_dataset, sha256_file, to_json, write_jsonl)
from semant_demo.benchmarks.search_relevance.llm import Refused

REPOSITORY = Path(__file__).resolve().parents[4]
BACKEND = REPOSITORY / "semant_demo_backend"
LEXICAL = ("lexical-words", "lexical-sentence")
MODEL_METHODS = ("sentence-similarity", "verbatim-quotes")


def outside_repository(path: Path) -> Path:
    """``path``, refused (``ContractError``) inside a git working tree (this checkout, another one
    or a worktree of it): pairs, labels, predictions and reports hold corpus text, never committed."""
    resolved = path.expanduser().resolve()
    if any((folder / ".git").exists() for folder in (resolved, *resolved.parents)):
        raise ContractError(f"{path}: inside a git working tree; corpus text is kept outside any repository")
    return resolved


def _new(path: Path) -> Path:
    out = outside_repository(path)
    if out.exists():
        raise ContractError(f"{path} exists; choose another name (nothing is overwritten)")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _pairs(path: Path) -> dict[str, Pair]:
    return {pair.pair_id: pair for pair in iter_jsonl(path, Pair)}


def cmd_pairs(args) -> dict:
    from semant_demo.benchmarks.evidence_spans.pairs import build_pairs

    dataset = load_dataset(args.dataset)
    pairs = build_pairs(dataset, args.limit, args.seed, args.min_grade)
    out = _new(args.out)
    write_jsonl(out, pairs)
    return {"pairs": len(pairs), "out": str(out), "dataset": dataset.ref().model_dump(mode="json")}


def cmd_label_template(args) -> dict:
    pairs = _pairs(args.pairs)
    out = _new(args.out)
    write_jsonl(out, [Label(pair_id=pair_id) for pair_id in pairs])
    return {"labels": len(pairs), "out": str(out),
            "next": "for each pair set status (evidence | document_level) and, for evidence, copy the quotes "
                    "verbatim from the pair's text"}


def _method(name: str, args):
    from semant_demo.benchmarks.evidence_spans import methods

    if name == "lexical-words":
        return methods.LexicalWords(), lambda: None
    if name == "lexical-sentence":
        return methods.LexicalSentence(), lambda: None
    if not args.allow_model_calls:
        raise Refused(f"{name} calls a model: pass --allow-model-calls, and only as #926's open decisions allow")
    if args.config is None:
        raise Refused(f"{name} needs --config (semant_demo/configs/evidence_spike.yaml)")
    from pydantic import ValidationError

    from semant_demo.benchmarks.evidence_spans.config import QUOTES_FEATURE, load_config
    from semant_demo.config import Config

    try:
        config, sha = load_config(args.config)
    except (OSError, ValidationError, ValueError) as e:
        raise Refused(f"{args.config}: {type(e).__name__}: {e}") from None
    args.config_sha256, args.concurrency = sha, config.concurrency
    if name == "sentence-similarity":
        from semant_demo.bootstrap import create_embedder
        from semant_demo.features.search.vectors import load_search_vectors_settings

        section = config.sentence_similarity
        vectors_file = section.search_vectors if section.search_vectors.is_absolute() else BACKEND / section.search_vectors
        try:
            settings = load_search_vectors_settings(vectors_file)
        except (OSError, ValidationError, ValueError) as e:
            raise Refused(f"{vectors_file}: {type(e).__name__}: {e}") from None
        wanted = section.vector or settings.default
        vector = next((v for v in settings.vectors if v.id == wanted), None)
        if vector is None:
            raise Refused(f"{section.search_vectors} has no vector {wanted}")
        embedding = vector.embedding
        return methods.SentenceSimilarity(
            create_embedder(embedding, Config()), section.margin,
            {"id": vector.id, "provider": embedding.provider, "model": embedding.model, "endpoint": embedding.base_url,
             "query_prefix": embedding.query_prefix, "document_prefix": embedding.document_prefix}), lambda: None
    from semant_demo.adapters.llm.gateway import LlmGateway, ProviderSettings
    from semant_demo.benchmarks.search_relevance.llm import UsageTotals, ask, model_provenance

    usage = UsageTotals()
    llm = LlmGateway(config.catalog(), ProviderSettings.from_config(Config()), usage)
    provenance = model_provenance(llm, QUOTES_FEATURE)  # refuses a missing setting before any call

    async def call(messages):
        return await ask(llm, QUOTES_FEATURE, messages, methods.parse_quotes)
    def cost() -> float | None:
        """The cost so far; unknown once a call's price was (a model the price table lacks)."""
        return None if usage.totals["unknown_cost_calls"] else usage.totals["cost_usd"]
    return methods.VerbatimQuotes(call, provenance), cost


async def cmd_predict(args) -> dict:
    from semant_demo.benchmarks.evidence_spans.methods import mark_pages

    out = outside_repository(args.out)
    target, about = out / f"{args.method}.jsonl", out / f"{args.method}.json"
    if target.exists() or about.exists():
        raise ContractError(f"{target} exists; choose another --out (nothing is overwritten)")
    pairs = list(_pairs(args.pairs).values())
    method, cost = _method(args.method, args)
    predictions, pages = await mark_pages(method, pairs, args.concurrency, cost)
    out.mkdir(parents=True, exist_ok=True)
    entry = write_jsonl(target, predictions)
    about.write_text(to_json({
        "method": method.provenance(), "pairs_sha256": sha256_file(args.pairs), "predictions": entry.model_dump(),
        "config_sha256": getattr(args, "config_sha256", None), "concurrency": args.concurrency,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pages": [asdict(page) for page in pages]}) + "\n", encoding="utf-8")
    return {"predictions": len(predictions), "failed": sum(p.error is not None for p in predictions),
            "out": str(target)}


def cmd_report(args) -> dict:
    from semant_demo.benchmarks.evidence_spans.pairs import check_labels
    from semant_demo.benchmarks.evidence_spans.report import render

    pairs = _pairs(args.pairs)
    labelled = check_labels(pairs, iter_jsonl(args.labels, Label))
    runs = {}
    for about in sorted(args.predictions.glob("*.json")):
        provenance = json.loads(about.read_text(encoding="utf-8"))
        if provenance.get("pairs_sha256") != sha256_file(args.pairs):
            raise ContractError(f"{about.name}: predicted for other pairs than {args.pairs.name}")
        predictions = {p.pair_id: p for p in iter_jsonl(about.with_suffix(".jsonl"), Prediction)}
        runs[provenance["method"]["method"]] = (provenance, predictions)
    if not runs:
        raise ContractError(f"{args.predictions}: no predictions")
    inputs = {"pairs_sha256": sha256_file(args.pairs), "labels_sha256": sha256_file(args.labels)}
    out = _new(args.out)
    out.write_text(render(pairs, labelled, runs, inputs, args.examples) + "\n", encoding="utf-8")
    return {"labelled": len(labelled), "methods": sorted(runs), "out": str(out)}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m semant_demo.benchmarks.evidence_spans",
                                description="The semantic-evidence spike (#926).")
    sub = p.add_subparsers(dest="command", required=True)
    pairs = sub.add_parser("pairs", help="relevant query–passage pairs from a benchmark dataset")
    pairs.add_argument("dataset", type=Path)
    pairs.add_argument("--out", type=Path, required=True)
    pairs.add_argument("--limit", type=int, default=100)
    pairs.add_argument("--seed", type=int, default=926)
    pairs.add_argument("--min-grade", type=int, default=2, choices=(1, 2))
    template = sub.add_parser("label-template", help="a labels file to fill in")
    template.add_argument("pairs", type=Path)
    template.add_argument("--out", type=Path, required=True)
    predict = sub.add_parser("predict", help="one method's marks for every pair")
    predict.add_argument("pairs", type=Path)
    predict.add_argument("--method", required=True, choices=LEXICAL + MODEL_METHODS)
    predict.add_argument("--out", type=Path, required=True, help="the predictions directory")
    predict.add_argument("--config", type=Path, help="semant_demo/configs/evidence_spike.yaml (model methods)")
    predict.add_argument("--concurrency", type=int, default=4, help="the lexical methods (model methods: --config)")
    predict.add_argument("--allow-model-calls", action="store_true",
                         help="needed by the model methods; only as #926's open decisions allow")
    report = sub.add_parser("report", help="the measures of every method against the labels")
    report.add_argument("pairs", type=Path)
    report.add_argument("labels", type=Path)
    report.add_argument("predictions", type=Path, help="the predictions directory")
    report.add_argument("--out", type=Path, required=True)
    report.add_argument("--examples", type=int, default=0, help="examples per outcome (they quote corpus text)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    commands = {"pairs": cmd_pairs, "label-template": cmd_label_template, "report": cmd_report}
    try:
        result = asyncio.run(cmd_predict(args)) if args.command == "predict" else commands[args.command](args)
    except (ContractError, Refused) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
