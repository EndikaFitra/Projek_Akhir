"""Command-line entry point for the offline RAG pipeline.

Usage::

    uv run python -m rag.cli normalize [--source PATH] [--manifest PATH]
                                       [--by-type PATH] [--out PATH]

Later tasks add `chunk`, `index`, `query` and `ingest` subcommands.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from rag.config import RAGConfig
from rag.corpus.build import build_corpus

Handler = Callable[[argparse.Namespace], int]


def _path(value: str) -> Path:
    return Path(value).expanduser().resolve()


def _cmd_normalize(args: argparse.Namespace) -> int:
    base = RAGConfig()
    updates: dict[str, Path] = {}
    if args.source is not None:
        updates["documents_dir"] = args.source
    if args.manifest is not None:
        updates["manifest_path"] = args.manifest
    if args.by_type is not None:
        updates["by_type_dir"] = args.by_type
    config = base.model_copy(update=updates)
    out_dir: Path = args.out if args.out is not None else config.corpus_dir

    result = build_corpus(config, out_dir)

    print(f"Dokumen sumber   : {result.n_source_files}")
    print(f"Dokumen OK       : {len(result.documents)}")
    print(f"Peraturan        : {result.n_regulation}")
    print(f"Duplikat         : {result.n_duplicates} ({len(result.dedup.clusters)} klaster)")
    print(f"Gagal            : {len(result.failures)}")
    print(f"corpus_digest    : {result.corpus_digest}")
    for name, path in result.output_paths.items():
        print(f"{name:<17}: {path}")
    for failure in result.failures:
        print(f"GAGAL {failure.source_file}: {failure.error}", file=sys.stderr)
    return 1 if result.failures else 0


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser with all subcommands."""
    parser = argparse.ArgumentParser(prog="rag.cli", description="Pipeline RAG offline.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    normalize = sub.add_parser(
        "normalize", help="Normalisasi korpus → artifacts/corpus/documents.jsonl"
    )
    normalize.add_argument("--source", type=_path, help="Direktori *.md (default data/documents)")
    normalize.add_argument("--manifest", type=_path, help="Path manifest.json sumber")
    normalize.add_argument("--by-type", type=_path, help="Direktori documents_by_type")
    normalize.add_argument("--out", type=_path, help="Direktori output (default artifacts/corpus)")
    normalize.set_defaults(handler=_cmd_normalize)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
