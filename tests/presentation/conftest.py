"""
Shared fixtures for presentation-layer (FastAPI) tests.

Creates an in-memory SQLite async database, builds the required schema,
and provides an ``httpx.AsyncClient`` wired to the FastAPI app with the
session dependency overridden so no real PostgreSQL is needed.

SQLite does not natively support PostgreSQL-style array columns, so we
register event listeners on the engine to transparently serialise Python
lists to JSON strings on INSERT/UPDATE and deserialise them on SELECT.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


# ---------------------------------------------------------------------------
# Result wrappers — SQLite stores lists as JSON text strings.  The
# controllers expect Python lists (as PostgreSQL ARRAY columns provide).
# These wrappers transparently parse JSON strings back into Python lists
# when results are accessed via ``.mappings()``.
# ---------------------------------------------------------------------------

def _maybe_parse_json(value):
    """If *value* is a string that looks like a JSON array, parse it."""
    if isinstance(value, str) and value.startswith("["):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, ValueError):
            pass
    return value


class _JsonRowMapping:
    """Dict-like wrapper around a SQLAlchemy RowMapping that auto-parses JSON."""

    def __init__(self, mapping):
        self._mapping = mapping

    def __getitem__(self, key):
        return _maybe_parse_json(self._mapping[key])

    def __contains__(self, key):
        return key in self._mapping

    def __iter__(self):
        return iter(self._mapping)

    def keys(self):
        return self._mapping.keys()

    def values(self):
        return [_maybe_parse_json(v) for v in self._mapping.values()]

    def items(self):
        return [(k, _maybe_parse_json(v)) for k, v in self._mapping.items()]

    def get(self, key, default=None):
        if key in self._mapping:
            return _maybe_parse_json(self._mapping[key])
        return default


class _JsonMappingResult:
    """Wrapper around a SQLAlchemy MappingResult that yields _JsonRowMapping."""

    def __init__(self, mapping_result):
        self._mapping_result = mapping_result

    def first(self):
        row = self._mapping_result.first()
        return _JsonRowMapping(row) if row is not None else None

    def all(self):
        return [_JsonRowMapping(r) for r in self._mapping_result.all()]

    def __iter__(self):
        for r in self._mapping_result:
            yield _JsonRowMapping(r)


class _JsonCursorResult:
    """Wrapper around a CursorResult whose .mappings() returns JSON-aware rows."""

    def __init__(self, cursor_result):
        self._cursor_result = cursor_result

    def mappings(self):
        return _JsonMappingResult(self._cursor_result.mappings())

    def first(self):
        return self._cursor_result.first()

    def all(self):
        return self._cursor_result.all()

    def __getattr__(self, name):
        return getattr(self._cursor_result, name)


# ---------------------------------------------------------------------------
# Session wrapper — hides ``get_bind`` and ``bind`` so the discovery
# endpoint's session-factory resolution falls through to ``_session_factory``.
# Wraps ``execute`` so results auto-parse JSON strings.
# ---------------------------------------------------------------------------

class _TestSession:
    """Thin wrapper around an AsyncSession.

    - Proxies all attribute access to the underlying session
    - Hides ``get_bind`` and ``bind`` so the trigger_discovery endpoint's
      fallback chain reaches ``_session_factory``
    - Wraps ``execute`` results to auto-parse JSON-serialised lists
    """

    _HIDDEN = {"get_bind", "bind"}

    def __init__(self, session: AsyncSession, session_factory):
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_session_factory", session_factory)

    async def execute(self, *args, **kwargs):
        result = await object.__getattribute__(self, "_session").execute(*args, **kwargs)
        return _JsonCursorResult(result)

    def __getattr__(self, name: str):
        if name in _TestSession._HIDDEN:
            raise AttributeError(name)
        return getattr(object.__getattribute__(self, "_session"), name)

    def __setattr__(self, name: str, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._session, name, value)

# ---------------------------------------------------------------------------
# Schema DDL for SQLite (mirrors the PostgreSQL schema used by controllers)
# ---------------------------------------------------------------------------

_DDL = """
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    target_industries TEXT DEFAULT '[]',
    target_seniorities TEXT DEFAULT '[]',
    target_departments TEXT DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(id),
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    linkedin_url TEXT DEFAULT '',
    industry TEXT DEFAULT '',
    employee_count INTEGER DEFAULT 0,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(id),
    account_id TEXT NOT NULL REFERENCES accounts(id),
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    linkedin_url TEXT DEFAULT '',
    title TEXT DEFAULT '',
    seniority TEXT,
    department TEXT,
    score REAL DEFAULT 0.0,
    source TEXT,
    verified INTEGER DEFAULT 0,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(id),
    action TEXT NOT NULL,
    detail TEXT,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS suppression_list (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    reason TEXT,
    created_at TIMESTAMP NOT NULL
);
"""


# ---------------------------------------------------------------------------
# SQLite adapter: serialise lists to JSON and parse them back
# ---------------------------------------------------------------------------

# Register an adapter so sqlite3 stores Python lists as JSON strings
sqlite3.register_adapter(list, json.dumps)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def db_engine():
    """Create an in-memory async SQLite engine and initialise the schema."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        json_serializer=json.dumps,
        json_deserializer=json.loads,
    )
    async with engine.begin() as conn:
        for statement in _DDL.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                await conn.execute(text(stmt))
    yield engine
    await engine.dispose()


@pytest.fixture
async def session_factory(db_engine):
    """Async session factory bound to the in-memory SQLite engine."""
    return async_sessionmaker(db_engine, expire_on_commit=False)


@pytest.fixture
async def app(session_factory):
    """Build a FastAPI app for testing with lifespan skipped.

    The ``_get_session`` dependency in every controller is overridden to
    use the in-memory SQLite session factory instead of the real one.

    We wrap the real session_factory so that each yielded session has a
    ``_session_factory`` attribute — the trigger_discovery endpoint falls
    back to this when resolving the background-task session factory.
    """
    from contextlib import asynccontextmanager

    from fastapi import FastAPI

    from leadforge.presentation.api.campaign_controller import router as campaign_router
    from leadforge.presentation.api.contact_controller import router as contact_router
    from leadforge.presentation.api.export_controller import router as export_router
    from leadforge.presentation.api.suppression_controller import router as suppression_router

    # Build app WITHOUT lifespan to avoid database connection attempts
    test_app = FastAPI(title="LeadForge Test")

    test_app.include_router(campaign_router)
    test_app.include_router(contact_router)
    test_app.include_router(export_router)
    test_app.include_router(suppression_router)

    @test_app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # Wrap session_factory so sessions are wrapped in _TestSession which
    # hides get_bind/bind and exposes _session_factory for the discover
    # endpoint's background-task fallback chain.
    @asynccontextmanager
    async def _patched_session_factory():
        async with session_factory() as session:
            yield _TestSession(session, session_factory)

    # Store on app.state so the controllers' _get_session can find it
    test_app.state.session_factory = _patched_session_factory

    return test_app


@pytest.fixture
async def client(app) -> AsyncGenerator[AsyncClient, None]:
    """httpx AsyncClient wired to the test app via ASGITransport."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Seed-data helpers
# ---------------------------------------------------------------------------

FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
CAMPAIGN_ID = "camp-test-001"
ACCOUNT_ID = "acc-test-001"


@pytest.fixture
async def seeded_campaign(session_factory) -> str:
    """Insert a campaign row and return its ID."""
    async with session_factory() as session:
        await session.execute(
            text(
                """
                INSERT INTO campaigns (id, name, description, target_industries,
                                       target_seniorities, target_departments,
                                       status, created_at, updated_at)
                VALUES (:id, :name, :desc, :ind, :sen, :dep, :status, :ca, :ua)
                """
            ),
            {
                "id": CAMPAIGN_ID,
                "name": "Test Campaign",
                "desc": "A test campaign",
                "ind": [],
                "sen": [],
                "dep": [],
                "status": "draft",
                "ca": FIXED_NOW,
                "ua": FIXED_NOW,
            },
        )
        await session.commit()
    return CAMPAIGN_ID


@pytest.fixture
async def seeded_account(session_factory, seeded_campaign) -> str:
    """Insert an account row linked to the seeded campaign."""
    async with session_factory() as session:
        await session.execute(
            text(
                """
                INSERT INTO accounts (id, campaign_id, name, domain,
                                      linkedin_url, industry, employee_count,
                                      created_at)
                VALUES (:id, :cid, :name, :domain, :url, :ind, :emp, :ca)
                """
            ),
            {
                "id": ACCOUNT_ID,
                "cid": CAMPAIGN_ID,
                "name": "Acme Corp",
                "domain": "acme.com",
                "url": "https://linkedin.com/company/acme",
                "ind": "Technology",
                "emp": 500,
                "ca": FIXED_NOW,
            },
        )
        await session.commit()
    return ACCOUNT_ID


@pytest.fixture
async def seeded_contacts(session_factory, seeded_campaign, seeded_account) -> list[str]:
    """Insert several contact rows and return their IDs."""
    contacts_data = [
        {
            "id": "con-001",
            "campaign_id": CAMPAIGN_ID,
            "account_id": ACCOUNT_ID,
            "first_name": "Jane",
            "last_name": "Doe",
            "email": "jane.doe@acme.com",
            "linkedin_url": "https://linkedin.com/in/janedoe",
            "title": "VP of Engineering",
            "seniority": "VP",
            "department": "Engineering",
            "score": 92.0,
            "source": "zoominfo",
            "verified": 1,
            "created_at": FIXED_NOW,
        },
        {
            "id": "con-002",
            "campaign_id": CAMPAIGN_ID,
            "account_id": ACCOUNT_ID,
            "first_name": "Bob",
            "last_name": "Smith",
            "email": "bob.smith@acme.com",
            "linkedin_url": "https://linkedin.com/in/bobsmith",
            "title": "Director of IT",
            "seniority": "Director",
            "department": "IT",
            "score": 75.0,
            "source": "sales_nav",
            "verified": 0,
            "created_at": FIXED_NOW,
        },
        {
            "id": "con-003",
            "campaign_id": CAMPAIGN_ID,
            "account_id": ACCOUNT_ID,
            "first_name": "Alice",
            "last_name": "Johnson",
            "email": "alice@acme.com",
            "linkedin_url": "",
            "title": "Manager",
            "seniority": "Manager",
            "department": "Engineering",
            "score": 50.0,
            "source": "zoominfo",
            "verified": 0,
            "created_at": FIXED_NOW,
        },
    ]
    async with session_factory() as session:
        for c in contacts_data:
            await session.execute(
                text(
                    """
                    INSERT INTO contacts (id, campaign_id, account_id, first_name,
                                          last_name, email, linkedin_url, title,
                                          seniority, department, score, source,
                                          verified, created_at)
                    VALUES (:id, :campaign_id, :account_id, :first_name,
                            :last_name, :email, :linkedin_url, :title,
                            :seniority, :department, :score, :source,
                            :verified, :created_at)
                    """
                ),
                c,
            )
        await session.commit()
    return [c["id"] for c in contacts_data]


@pytest.fixture
async def seeded_audit_log(session_factory, seeded_campaign) -> list[str]:
    """Insert audit log entries and return their IDs."""
    entries = [
        {
            "id": "audit-001",
            "campaign_id": CAMPAIGN_ID,
            "action": "campaign_created",
            "detail": "Campaign created",
            "created_at": FIXED_NOW,
        },
        {
            "id": "audit-002",
            "campaign_id": CAMPAIGN_ID,
            "action": "discovery_started",
            "detail": "Pipeline started",
            "created_at": datetime(2026, 3, 2, 12, 0, 0, tzinfo=UTC),
        },
    ]
    async with session_factory() as session:
        for e in entries:
            await session.execute(
                text(
                    """
                    INSERT INTO audit_log (id, campaign_id, action, detail, created_at)
                    VALUES (:id, :campaign_id, :action, :detail, :created_at)
                    """
                ),
                e,
            )
        await session.commit()
    return [e["id"] for e in entries]
