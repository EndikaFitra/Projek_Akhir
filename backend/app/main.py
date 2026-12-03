"""FastAPI application for the academic-regulation RAG chatbot."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import (
    ApiError,
    api_error_handler,
    http_exception_handler,
    rate_limit_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.ratelimit import limiter
from app.db.session import get_engine
from app.services.startup import seed_admin_on_startup

API_V1_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await seed_admin_on_startup()
    yield
    await get_engine().dispose()


def create_app() -> FastAPI:
    """Build the FastAPI application (middleware + routers)."""
    settings = get_settings()
    configure_logging()
    application = FastAPI(
        title="Chatbot Peraturan Akademik API",
        description=(
            "Backend for the Retrieval-Augmented Generation chatbot answering questions about "
            "higher-education academic regulations."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    # Added first so CORS stays outermost and also decorates error responses.
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.state.limiter = limiter
    application.add_exception_handler(ApiError, api_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    application.add_exception_handler(Exception, unhandled_error_handler)
    application.include_router(api_router, prefix=API_V1_PREFIX)
    return application


app = create_app()
