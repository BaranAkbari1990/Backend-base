import uuid
from decimal import Decimal

from sqlalchemy import func, select

from app.models.task import Task
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository[Task]):
    model = Task

    async def get_owned(self, task_id: uuid.UUID, owner_id: int) -> Task | None:
        """The task, only if it belongs to owner_id and isn't deleted. Otherwise None."""
        stmt = self._not_deleted(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
        return await self.db.scalar(stmt)

    async def next_position(self, owner_id: int) -> Decimal:
        """One after the owner's last task, so a new task goes to the end of the list."""
        stmt = self._not_deleted(select(func.max(Task.position)).where(Task.owner_id == owner_id))
        last: Decimal | None = await self.db.scalar(stmt)
        return (last or Decimal(0)) + 1
