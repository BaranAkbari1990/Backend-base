from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import DbSession

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: DbSession) -> dict[str, str]:
    """Checks that the API is up and the database answers."""
    await db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
