from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# The same postgresql+psycopg URL works for async: psycopg 3 has both modes.
_connect_args: dict[str, object] = {}
if settings.DATABASE_URL.startswith("postgresql"):
    _connect_args = {
        "connect_timeout": 5,  # if Postgres is down, give up after 5 s instead of hanging the request
        # Every connection talks UTC, whatever timezone the server machine is set to,
        # so the API always returns times like 2026-12-25T09:30:00+00:00 (as the spec requires)
        "options": "-c timezone=UTC",
    }
engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True, echo=False, connect_args=_connect_args)

# expire_on_commit=False: after commit, objects keep their values. In async code a
# lazy reload would need an `await` that attribute access can't do.
SessionLocal = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency: one DB session per request, closed when the request ends."""
    async with SessionLocal() as db:
        yield db
