import os

# Tests run against SQLite in memory (async driver: aiosqlite), so no PostgreSQL is needed.
os.environ["DATABASE_URL_OVERRIDE"] = "sqlite+aiosqlite:///:memory:"

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base


@pytest.fixture()
async def client() -> AsyncIterator[AsyncClient]:
    # A fresh in-memory database for every test. StaticPool keeps the single connection
    # alive, because an in-memory SQLite database disappears when its connection closes.
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite ignores foreign keys unless asked; turn them on so ON DELETE CASCADE works like Postgres
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    testing_session = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with testing_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()
