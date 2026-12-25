import uuid
from decimal import Decimal

from sqlalchemy import ColumnElement, func, or_, select

from app.models.task import Task, TaskStatus
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository[Task]):
    model = Task

    async def get_owned(self, task_id: uuid.UUID, owner_id: int) -> Task | None:
        """The task, only if it belongs to owner_id and isn't deleted. Otherwise None."""
        stmt = self._not_deleted(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
        return await self.db.scalar(stmt)

    async def list_owned(
        self,
        owner_id: int,
        skip: int,
        limit: int,
        status: TaskStatus | None = None,
        group_id: uuid.UUID | None = None,
    ) -> tuple[list[Task], int]:
        """One page of the owner's tasks, in the order they arranged them, plus how many there are in total.

        group_id given: only that group's tasks. Left out: all tasks, whatever group they are in.
        """
        stmt = self._not_deleted(select(Task).where(Task.owner_id == owner_id))
        if group_id is not None:
            stmt = stmt.where(Task.group_id == group_id)
        if status is not None:
            stmt = stmt.where(Task.status == status)

        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        # id breaks ties: if two tasks ever share a position, their order still never changes
        # between requests, so paging can't show a task twice or skip one.
        page = stmt.order_by(Task.position, Task.id).offset(skip).limit(limit)
        return list((await self.db.scalars(page)).all()), total

    async def get_many_owned(
        self, task_ids: list[uuid.UUID], owner_id: int, *, reload: bool = False
    ) -> dict[uuid.UUID, Task]:
        """The owner's (not deleted) tasks among task_ids, by id. Ids that aren't found are simply missing.

        reload=True: overwrite tasks already in memory with exactly what the database now holds.
        """
        stmt = self._not_deleted(select(Task).where(Task.id.in_(task_ids), Task.owner_id == owner_id))
        if reload:
            stmt = stmt.execution_options(populate_existing=True)
        return {task.id: task for task in (await self.db.scalars(stmt)).all()}

    @staticmethod
    def _in_list(owner_id: int, group_id: uuid.UUID | None) -> ColumnElement[bool]:
        """The owner's tasks in one list: a group, or the inbox when group_id is None.

        Every list keeps its own order: positions are only ever compared inside one list.
        """
        in_group = Task.group_id.is_(None) if group_id is None else Task.group_id == group_id
        return (Task.owner_id == owner_id) & in_group

    async def all_in_list(self, owner_id: int, group_id: uuid.UUID | None) -> list[Task]:
        """Every (not deleted) task in the list, in order. No paging: for changing them all at once."""
        stmt = self._not_deleted(select(Task).where(self._in_list(owner_id, group_id)))
        return list((await self.db.scalars(stmt.order_by(Task.position, Task.id))).all())

    async def next_in_list(
        self, owner_id: int, group_id: uuid.UUID | None, after: Task | None, skip: Task
    ) -> Task | None:
        """The task that comes right after `after` in the list (the first one if after is None), ignoring `skip`."""
        stmt = self._not_deleted(select(Task).where(self._in_list(owner_id, group_id), Task.id != skip.id))
        if after is not None:
            # "Later in the order": a bigger position, or the same position and a bigger id (the tie-breaker)
            stmt = stmt.where(
                or_(Task.position > after.position, (Task.position == after.position) & (Task.id > after.id))
            )
        return await self.db.scalar(stmt.order_by(Task.position, Task.id).limit(1))

    async def next_position(self, owner_id: int, group_id: uuid.UUID | None = None) -> Decimal:
        """One after the last task in the same list (None = the inbox), so a new task goes to the end."""
        stmt = self._not_deleted(select(func.max(Task.position)).where(self._in_list(owner_id, group_id)))
        last: Decimal | None = await self.db.scalar(stmt)
        return (last or Decimal(0)) + 1
