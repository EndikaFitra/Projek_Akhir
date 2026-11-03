"""Smoke test: the package skeleton is importable and the FastAPI app exists."""

from fastapi import FastAPI


def test_packages_importable() -> None:
    import app  # noqa: F401
    import eval  # noqa: F401
    import rag  # noqa: F401


def test_fastapi_app_exists() -> None:
    from app.main import app as fastapi_app

    assert isinstance(fastapi_app, FastAPI)
