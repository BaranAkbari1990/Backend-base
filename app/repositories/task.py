import uuid
from decimal import Decimal

from sqlalchemy import func, select

from app.models.task import Task, TaskStatus
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository[Task]):
    model = Task

    async def get_owned(self, task_id: uuid.UUID, owner_id: int) -> Task | None:
        """The task, only if it belongs to owner_id and isn't deleted. Otherwise None."""
        stmt = self._not_deleted(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
        return await self.db.scalar(stmt)

    async def list_owned(
        self, owner_id: int, skip: int, limit: int, status: TaskStatus | None = None
    ) -> tuple[list[Task], int]:
        """One page of the owner's tasks, in the order they arranged them, plus how many there are in total."""
        stmt = self._not_deleted(select(Task).where(Task.owner_id == owner_id))
        if status is not None:
            stmt = stmt.where(Task.status == status)

        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        # id breaks ties: if two tasks ever share a position, their order still never changes
        # between requests, so paging can't show a task twice or skip one.
        page = stmt.order_by(Task.position, Task.id).offset(skip).limit(limit)
        return list((await self.db.scalars(page)).all()), total

    async def next_position(self, owner_id: int) -> Decimal:
        """One after the owner's last task, so a new task goes to the end of the list."""
        stmt = self._not_deleted(select(func.max(Task.position)).where(Task.owner_id == owner_id))
        last: Decimal | None = await self.db.scalar(stmt)
        return (last or Decimal(0)) + 1
