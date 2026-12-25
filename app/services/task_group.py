import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.task_group import TaskGroup
from app.models.user import User
from app.repositories.task_group import TaskGroupRepository
from app.schemas.task_group import TaskGroupCreate, TaskGroupRead


def to_read(group: TaskGroup, task_count: int) -> TaskGroupRead:
    """The model has no task_count column, so the response is built from the group plus its count."""
    columns = {name: getattr(group, name) for name in TaskGroupRead.model_fields if name != "task_count"}
    return TaskGroupRead.model_validate({**columns, "task_count": task_count})


class TaskGroupService:
    def __init__(self, db: AsyncSession):
        self.repo = TaskGroupRepository(db)

    async def get(self, group_id: uuid.UUID, current_user: User) -> TaskGroup:
        group = await self.repo.get_owned(group_id, current_user.id)
        if group is None:
            raise NotFoundError(f"Task group {group_id} does not exist", code="task_group_not_found")
        return group

    async def get_read(self, group_id: uuid.UUID, current_user: User) -> TaskGroupRead:
        group = await self.get(group_id, current_user)
        return to_read(group, await self.repo.count_tasks(group.id))

    async def list(self, current_user: User, skip: int, limit: int) -> tuple[list[TaskGroupRead], int]:
        rows, total = await self.repo.list_owned(current_user.id, skip, limit)
        return [to_read(group, count) for group, count in rows], total

    async def create(self, payload: TaskGroupCreate, current_user: User) -> TaskGroupRead:
        if await self.repo.name_taken(current_user.id, payload.name):
            raise ConflictError(f"You already have a group called {payload.name!r}", code="task_group_name_taken")
        position = await self.repo.next_position(current_user.id)
        group = await self.repo.create({**payload.model_dump(), "owner_id": current_user.id, "position": position})
        return to_read(group, 0)  # a brand-new group has no tasks
