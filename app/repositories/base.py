from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import ConflictError
from app.db.base import Base, SoftDeleteMixin


class BaseRepository[ModelT: Base]:
    """Generic CRUD operations shared by every repository.

    Every method that talks to the database is `async` and is called with `await`.
    For models with SoftDeleteMixin, soft-deleted rows are invisible to get() and list().
    """

    model: type[ModelT]

    def __init__(self, db: AsyncSession):
        self.db = db

    def _not_deleted[S: Select[Any]](self, stmt: S) -> S:
        """Adds "deleted_at IS NULL" for soft-deletable models. Every query goes through here."""
        if issubclass(self.model, SoftDeleteMixin):
            stmt = stmt.where(self.model.deleted_at.is_(None))
        return stmt

    async def get(self, obj_id: Any) -> ModelT | None:
        obj = await self.db.get(self.model, obj_id)
        if isinstance(obj, SoftDeleteMixin) and obj.deleted_at is not None:
            return None
        return obj

    async def list(self, skip: int = 0, limit: int = 100, **filters: Any) -> tuple[list[ModelT], int]:
        stmt = self._not_deleted(select(self.model).filter_by(**filters))
        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = await self.db.scalars(stmt.order_by(*inspect(self.model).primary_key).offset(skip).limit(limit))
        return list(rows.all()), total

    async def commit(self) -> None:
        """Save every pending change in one transaction: all of it is saved, or none of it.

        Turns "the database refused it" errors into clean 409s instead of 500s.
        """
        try:
            await self.db.commit()
        except StaleDataError as exc:
            # Only for models with a version column: someone saved a newer version first
            await self.db.rollback()
            raise ConflictError(
                "This was changed by someone else in the meantime. Load it again and retry.",
                code="version_conflict",
            ) from exc
        except IntegrityError as exc:
            # A unique rule in the database said no (e.g. two sign-ups with one email at the same
            # moment). Services check first and give a specific error; this catches the race.
            await self.db.rollback()
            raise ConflictError("This conflicts with existing data", code="conflict") from exc

    async def create(self, data: dict[str, Any]) -> ModelT:
        obj = self.model(**data)
        self.db.add(obj)  # add() only marks the object; nothing is sent yet, so no await
        await self.commit()
        await self.db.refresh(obj)
        return obj

    async def update(self, obj: ModelT, data: dict[str, Any]) -> ModelT:
        for field, value in data.items():
            setattr(obj, field, value)
        await self.commit()
        await self.db.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        """Hard delete: the row is gone for good. Soft-deletable models use soft_delete instead."""
        await self.db.delete(obj)
        await self.db.commit()

    async def soft_delete(self, obj: ModelT) -> None:
        """Marks the row as deleted. It stays in the table, but get() and list() no longer see it."""
        if not isinstance(obj, SoftDeleteMixin):
            raise TypeError(f"{type(obj).__name__} has no deleted_at column; use delete()")
        await self.update(obj, {"deleted_at": datetime.now(UTC)})
