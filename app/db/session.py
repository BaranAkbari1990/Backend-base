from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# The same postgresql+psycopg URL works for async: psycopg 3 has both modes.
# If Postgres is down, give up connecting after 5 seconds instead of hanging the request
_connect_args = {"connect_timeout": 5} if settings.DATABASE_URL.startswith("postgresql") else {}
engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True, echo=False, connect_args=_connect_args)

# expire_on_commit=False: after commit, objects keep their values. In async code a
# lazy reload would need an `await` that attribute access can't do.
SessionLocal = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency: one DB session per request, closed when the request ends."""
    async with SessionLocal() as db:
        yield db
