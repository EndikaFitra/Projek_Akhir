"""Command-line entry point for the offline RAG pipeline.

Usage::

    uv run python -m rag.cli normalize [--source PATH] [--manifest PATH]
                                       [--by-type PATH] [--out PATH]
    uv run python -m rag.cli chunk [--method {recursive,hierarchical,semantic,all}]
                                   [--corpus PATH] [--out PATH]
    uv run python -m rag.cli index [--method {recursive,hierarchical,semantic,all}]
                                   [--chunks PATH] [--chroma-host HOST] [--chroma-port PORT]

Later tasks add `query` and `ingest` subcommands.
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


def _cmd_chunk(args: argparse.Namespace) -> int:
    from rag.chunking import pipeline, registry

    config = RAGConfig()
    corpus_dir: Path = args.corpus if args.corpus is not None else config.corpus_dir
    out_dir: Path = args.out if args.out is not None else config.artifacts_dir / "chunks"
    methods = list(registry.METHODS) if args.method == "all" else [args.method]

    documents = pipeline.load_corpus(corpus_dir)
    print(f"Dokumen (non-duplikat): {len(documents)}")
    results = []
    for method in methods:
        chunker = registry.get_chunker(method, config)
        result = pipeline.chunk_corpus(documents, chunker, out_dir / f"{method}.jsonl", config)
        results.append(result)
        s = result.stats
        print(
            f"{method:<13} chunk={s.get('n_chunks', 0):>5}  mean={s.get('tokens_mean', 0)}"
            f"  median={s.get('tokens_median', 0)}  p95={s.get('tokens_p95', 0)}"
            f"  max={s.get('tokens_max', 0)}  <min={s.get('below_min', 0)}"
            f"  gagal={len(result.failures)}  {result.seconds}s"
        )
        for doc_id, error in result.failures:
            print(f"GAGAL {method} {doc_id}: {error}", file=sys.stderr)
    manifest = pipeline.update_manifest(
        out_dir, results, config, pipeline.corpus_digest(corpus_dir)
    )
    print(f"manifest: {manifest}")
    return 1 if any(r.failures for r in results) else 0


def _cmd_index(args: argparse.Namespace) -> int:
    from rag.chunking import registry
    from rag.indexing import pipeline

    updates: dict[str, object] = {}
    if args.chroma_host is not None:
        updates["chroma_host"] = args.chroma_host
    if args.chroma_port is not None:
        updates["chroma_port"] = args.chroma_port
    config = RAGConfig().model_copy(update=updates)
    chunks_dir: Path = args.chunks if args.chunks is not None else config.chunks_dir
    methods = list(registry.METHODS) if args.method == "all" else [args.method]

    try:
        results, manifest = pipeline.index_methods(methods, config=config, chunks_dir=chunks_dir)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for r in results:
        print(
            f"{r.method:<13} chunk={r.n_chunks:>5}  chroma={r.n_chroma:>5}"
            f"  bm25={r.n_bm25:>5}  hapus={r.n_deleted:>4}  {r.seconds}s"
        )
    print(f"manifest: {manifest}")
    return 0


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

    chunk = sub.add_parser("chunk", help="Chunking korpus → artifacts/chunks/{method}.jsonl")
    chunk.add_argument(
        "--method",
        choices=["recursive", "hierarchical", "semantic", "all"],
        default="all",
        help="Metode chunking (default all)",
    )
    chunk.add_argument("--corpus", type=_path, help="Direktori korpus (default artifacts/corpus)")
    chunk.add_argument("--out", type=_path, help="Direktori output (default artifacts/chunks)")
    chunk.set_defaults(handler=_cmd_chunk)

    index = sub.add_parser("index", help="Index chunk → Chroma (dense) + BM25 (sparse)")
    index.add_argument(
        "--method",
        choices=["recursive", "hierarchical", "semantic", "all"],
        default="all",
        help="Metode chunking (default all)",
    )
    index.add_argument("--chunks", type=_path, help="Direktori chunks (default artifacts/chunks)")
    index.add_argument("--chroma-host", help="Host Chroma (default $CHROMA_HOST / localhost)")
    index.add_argument("--chroma-port", type=int, help="Port Chroma (default $CHROMA_PORT / 8001)")
    index.set_defaults(handler=_cmd_index)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
