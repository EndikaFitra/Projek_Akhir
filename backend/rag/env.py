"""Load the repository `.env` for offline CLI entry points.

`rag/` and `eval/` deliberately do not import `app/`, so they cannot rely on
`app.core.config.Settings` (which loads `.env` through pydantic-settings).
Environment variables that already exist win over file values.
"""

from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


def load_env() -> None:
    """Load `<repo>/.env` and then `<backend>/.env`, never overriding real env vars."""
    for path in (REPO_ROOT / ".env", BACKEND_DIR / ".env"):
        if path.is_file():
            load_dotenv(path, override=False)
