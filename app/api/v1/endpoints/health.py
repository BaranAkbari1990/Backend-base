import logging

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
from app.core.exceptions import ServiceUnavailableError

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health")
async def health(db: DbSession) -> dict[str, str]:
    """Checks that the API is up and the database answers.

    200 = all good. 503 = the API runs but can't reach the database, so load balancers and
    Docker know to stop sending traffic here for now (500 would wrongly mean "bug in the code").
    """
    try:
        await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Health check: database unreachable", exc_info=exc)
        raise ServiceUnavailableError("Database is unreachable", code="database_unreachable") from exc
    return {"status": "ok", "database": "ok"}
