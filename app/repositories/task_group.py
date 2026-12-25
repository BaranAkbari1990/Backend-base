import uuid
from decimal import Decimal

from sqlalchemy import and_, func, select

from app.models.task import Task
from app.models.task_group import TaskGroup
from app.repositories.base import BaseRepository


class TaskGroupRepository(BaseRepository[TaskGroup]):
    model = TaskGroup

    async def get_owned(self, group_id: uuid.UUID, owner_id: int) -> TaskGroup | None:
        stmt = self._not_deleted(select(TaskGroup).where(TaskGroup.id == group_id, TaskGroup.owner_id == owner_id))
        return await self.db.scalar(stmt)

    async def name_taken(self, owner_id: int, name: str, exclude_id: uuid.UUID | None = None) -> bool:
        """Does the owner already have a live group with this name? (exclude_id: ignore this group itself)"""
        stmt = self._not_deleted(select(TaskGroup.id).where(TaskGroup.owner_id == owner_id, TaskGroup.name == name))
        if exclude_id is not None:
            stmt = stmt.where(TaskGroup.id != exclude_id)
        return await self.db.scalar(stmt) is not None

    async def next_position(self, owner_id: int) -> Decimal:
        stmt = self._not_deleted(select(func.max(TaskGroup.position)).where(TaskGroup.owner_id == owner_id))
        last: Decimal | None = await self.db.scalar(stmt)
        return (last or Decimal(0)) + 1

    async def count_tasks(self, group_id: uuid.UUID) -> int:
        stmt = select(func.count(Task.id)).where(Task.group_id == group_id, Task.deleted_at.is_(None))
        return await self.db.scalar(stmt) or 0

    async def list_owned(self, owner_id: int, skip: int, limit: int) -> tuple[list[tuple[TaskGroup, int]], int]:
        """One page of the owner's groups, each with its task count, in one query (no N+1)."""
        groups = self._not_deleted(select(TaskGroup).where(TaskGroup.owner_id == owner_id))
        total = await self.db.scalar(select(func.count()).select_from(groups.subquery())) or 0

        # LEFT JOIN so groups with no tasks still appear (with count 0); deleted tasks don't count
        stmt = (
            select(TaskGroup, func.count(Task.id))
            .outerjoin(Task, and_(Task.group_id == TaskGroup.id, Task.deleted_at.is_(None)))
            .where(TaskGroup.owner_id == owner_id, TaskGroup.deleted_at.is_(None))
            .group_by(TaskGroup.id)
            .order_by(TaskGroup.position, TaskGroup.id)
            .offset(skip)
            .limit(limit)
        )
        rows = (await self.db.execute(stmt)).all()
        return [(group, count) for group, count in rows], total
