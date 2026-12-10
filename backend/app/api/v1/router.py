"""Aggregate router for API v1 (mounted under `/api/v1`)."""

from fastapi import APIRouter

from app.api.v1 import (
    admin_documents,
    admin_evaluations,
    admin_monitoring,
    admin_users,
    auth,
    chat,
    health,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin_users.router)
api_router.include_router(admin_documents.router)
api_router.include_router(admin_monitoring.router)
api_router.include_router(admin_evaluations.router)
api_router.include_router(chat.router)
