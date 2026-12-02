"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload --app-dir backend
Docs:         http://localhost:8000/docs
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.db.models  # noqa: F401  (registers every ORM model so relationships resolve)
from app import __version__
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware
from app.modules.auth.router import router as auth_router
from app.modules.career_paths.router import roles_router as career_roles_router
from app.modules.career_paths.router import router as career_recommendations_router
from app.modules.health.router import router as health_router
from app.modules.jobs.router import admin_router as admin_jobs_router
from app.modules.jobs.router import router as jobs_router
from app.modules.profiles.router import router as profile_router
from app.modules.recommendations.router import router as recommendations_router
from app.modules.resumes.router import router as resume_router
from app.modules.saved_jobs.router import router as saved_jobs_router
from app.modules.skills.router import router as skills_router
from app.modules.users.router import router as me_router
from app.shared.embeddings import get_embedder


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Kick off model loading in a background thread. Startup does NOT wait for it, and a
    # missing/broken model only disables semantic matching (rules-only scoring).
    embedder = get_embedder()
    if embedder is not None and get_settings().embedding_warmup_on_startup:
        embedder.start_loading()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Backend for CareerMatch, a job and career recommendation engine.",
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    # Reject oversized bodies before they are parsed (uploads are spooled to disk otherwise).
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(SecurityHeadersMiddleware, api_prefix=settings.api_v1_prefix)
    if settings.cors_origins:
        # Added last = outermost, so even early rejections (e.g. 413) carry CORS headers.
        # Tokens travel in the Authorization header (no cookies), so credentials stay off.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Content-Disposition"],
            max_age=600,
        )
    routers = (
        health_router,
        auth_router,
        me_router,
        profile_router,
        recommendations_router,
        career_recommendations_router,
        saved_jobs_router,
        resume_router,
        skills_router,
        jobs_router,
        career_roles_router,
        admin_jobs_router,
    )
    for router in routers:
        app.include_router(router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
