from typing import Any

from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base


class BaseRepository[ModelT: Base]:
    """Generic CRUD operations shared by every repository.

    Every method that talks to the database is `async` and is called with `await`.
    """

    model: type[ModelT]

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, obj_id: Any) -> ModelT | None:
        return await self.db.get(self.model, obj_id)

    async def list(self, skip: int = 0, limit: int = 100, **filters: Any) -> tuple[list[ModelT], int]:
        stmt = select(self.model).filter_by(**filters)
        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = await self.db.scalars(stmt.order_by(*inspect(self.model).primary_key).offset(skip).limit(limit))
        return list(rows.all()), total

    async def create(self, data: dict[str, Any]) -> ModelT:
        obj = self.model(**data)
        self.db.add(obj)  # add() only marks the object; nothing is sent yet, so no await
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def update(self, obj: ModelT, data: dict[str, Any]) -> ModelT:
        for field, value in data.items():
            setattr(obj, field, value)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        await self.db.delete(obj)
        await self.db.commit()
