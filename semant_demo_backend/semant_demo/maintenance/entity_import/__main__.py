"""The command line of the entity import (see the package docstring)."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from semant_demo.maintenance import entity_import
from semant_demo.maintenance.chunk_document_public import read_document_ids
from semant_demo.maintenance.entity_import.run import QUERY_TIMEOUT, Refused, exit_code, run
from semant_demo.maintenance.entity_import.source import ImportManifest


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m semant_demo.maintenance.entity_import",
                                description=entity_import.__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, metavar="REPORT", help="plan and audit (read-only)")
    mode.add_argument("--write", type=Path, metavar="REPORT", help="import (or with --clear-stale, clear)")
    p.add_argument("--confirm-endpoint", metavar="HOST:PORT", help="with --write: the configured Weaviate endpoint")
    p.add_argument("--source", required=True, metavar="NAMESPACE", help="the source namespace, e.g. peoplegator:x")
    p.add_argument("--snapshot", type=Path, metavar="DIR", help="the snapshot: <documentId>/page_xml/<pageId>.xml")
    p.add_argument("--manifest", type=Path, metavar="FILE", help="the import manifest of the snapshot")
    p.add_argument("--document-ids", type=Path, metavar="FILE", help="only these documents (one UUID per line)")
    p.add_argument("--clear-stale", action="store_true",
                   help="with --write: remove the mentions of these documents if their text changed since the import")
    return p


async def _main(argv: list[str]) -> int:
    from semant_demo.adapters.filesystem.page_assets import PageAssetStore
    from semant_demo.adapters.weaviate.client import connect_weaviate
    from semant_demo.config import Config

    args = _parser().parse_args(argv)
    if args.clear_stale and (not args.write or args.snapshot or args.manifest):
        print("--clear-stale goes with --write and without --snapshot or --manifest", file=sys.stderr)
        return 2
    if bool(args.snapshot) != bool(args.manifest) or (args.write and not args.clear_stale and not args.snapshot):
        print("Give --snapshot and --manifest together (an import needs both)", file=sys.stderr)
        return 2
    config = Config()
    endpoint = f"{config.WEAVIATE_HOST}:{config.WEAVIATE_REST_PORT}"
    if args.write and args.confirm_endpoint != endpoint:
        print(f"Refusing to write: configured endpoint {endpoint}, --confirm-endpoint {args.confirm_endpoint}",
              file=sys.stderr)
        return 2
    manifest = None
    if args.manifest:
        try:
            manifest = ImportManifest.model_validate_json(args.manifest.read_bytes())
        except (OSError, ValidationError) as e:
            print(f"Cannot read the manifest {args.manifest}: {e}", file=sys.stderr)
            return 2
    print(f"Weaviate endpoint: {endpoint}; page assets: {config.PAGE_ASSETS_DIR or '(none)'}", file=sys.stderr)
    client = await connect_weaviate(config, query_timeout=QUERY_TIMEOUT)
    try:
        result = await run(client, config.collectionNames, PageAssetStore(config.PAGE_ASSETS_DIR or None),
                           report=args.write or args.check, endpoint=endpoint, source=args.source,
                           write=bool(args.write), snapshot_folder=args.snapshot, manifest=manifest,
                           document_ids=read_document_ids(args.document_ids) if args.document_ids else None,
                           clear=args.clear_stale)
        print(json.dumps({k: result[k] for k in ("mode", "source", "counts", "audit_counts", "lines")}, indent=2))
        return exit_code(result)
    except Refused as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        await client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
