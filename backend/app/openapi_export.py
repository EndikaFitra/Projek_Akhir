"""Export the FastAPI OpenAPI schema to a JSON file.

Usage:
    cd backend && uv run python -m app.openapi_export
    uv run python -m app.openapi_export --output ../docs/openapi.json
"""

import argparse
import json
from pathlib import Path

from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "openapi.json"


def export(output: Path = DEFAULT_OUTPUT) -> Path:
    """Write the current application schema to ``output`` and return its path."""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    written = export(args.output)
    print(f"OpenAPI schema written to {written}")


if __name__ == "__main__":
    main()
