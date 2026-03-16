"""
FastAPI Application Factory.

Architectural Intent:
- Single entry point for constructing the FastAPI application
- Lifespan context manager initialises and tears down shared resources
  (database engine, connection pool, dependency container)
- CORS middleware configured for local development and production origins
- All domain-specific routers are registered here

Key Design Decisions:
1. Factory pattern (create_app) so tests can build an isolated app instance
2. Dependency container is attached to app.state for DI access in controllers
3. Lifespan replaces deprecated on_event("startup") / on_event("shutdown")
4. Health endpoint lives directly on the root app, not in a sub-router
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from leadforge.presentation.api.campaign_controller import router as campaign_router
from leadforge.presentation.api.contact_controller import router as contact_router
from leadforge.presentation.api.export_controller import router as export_router
from leadforge.presentation.api.suppression_controller import router as suppression_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle.

    Startup:
    - Create async SQLAlchemy engine and session factory
    - Warm up connection pool
    - Store shared resources on app.state for dependency injection

    Shutdown:
    - Dispose of the database engine and release connections
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from leadforge.infrastructure.config.settings import get_settings

    settings = get_settings()

    engine = create_async_engine(
        settings.database_url,
        echo=settings.database_echo,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.settings = settings

    logger.info("LeadForge API started — database pool ready")
    yield

    await engine.dispose()
    logger.info("LeadForge API shutdown — database pool disposed")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""

    app = FastAPI(
        title="LeadForge API",
        description="Automated lead generation accelerator — discover, enrich, and score B2B contacts.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # ---- CORS -----------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---- Routers --------------------------------------------------------
    app.include_router(campaign_router)
    app.include_router(contact_router)
    app.include_router(export_router)
    app.include_router(suppression_router)

    # ---- Health ---------------------------------------------------------
    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
