import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.task_group import TaskGroup
from app.models.user import User
from app.repositories.task import TaskRepository
from app.repositories.task_group import TaskGroupRepository
from app.schemas.task_group import OnTasks, TaskGroupCreate, TaskGroupRead, TaskGroupUpdate


def to_read(group: TaskGroup, task_count: int) -> TaskGroupRead:
    """The model has no task_count column, so the response is built from the group plus its count."""
    columns = {name: getattr(group, name) for name in TaskGroupRead.model_fields if name != "task_count"}
    return TaskGroupRead.model_validate({**columns, "task_count": task_count})


class TaskGroupService:
    def __init__(self, db: AsyncSession):
        self.repo = TaskGroupRepository(db)
        self.tasks = TaskRepository(db)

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

    async def update(self, group_id: uuid.UUID, payload: TaskGroupUpdate, current_user: User) -> TaskGroupRead:
        group = await self.get(group_id, current_user)
        if payload.version != group.version:
            # The client edited an old copy: refuse instead of overwriting newer changes
            raise ConflictError(
                f"Group was changed since you loaded it (you have version {payload.version}, "
                f"the current one is {group.version}). Load it again and retry.",
                code="version_conflict",
            )
        changes = payload.model_dump(exclude_unset=True, exclude={"version"})
        if "name" in changes and await self.repo.name_taken(current_user.id, changes["name"], exclude_id=group.id):
            raise ConflictError(f"You already have a group called {changes['name']!r}", code="task_group_name_taken")
        group = await self.repo.update(group, changes)
        return to_read(group, await self.repo.count_tasks(group.id))

    async def delete(self, group_id: uuid.UUID, current_user: User, on_tasks: OnTasks | None) -> None:
        """Soft-deletes the group. A group with tasks needs on_tasks, so no task is lost by accident."""
        group = await self.get(group_id, current_user)
        tasks = await self.tasks.all_in_group(group.id)
        if tasks and on_tasks is None:
            raise ConflictError(
                f"Group {group.name!r} still has {len(tasks)} task(s). Say what to do with them: "
                "?on_tasks=unassign (move them to the inbox) or ?on_tasks=delete (delete them too).",
                code="task_group_not_empty",
            )

        now = datetime.now(UTC)
        if on_tasks is OnTasks.UNASSIGN:
            # Each group has its own order, so the tasks join the end of the inbox, keeping their order
            start = await self.tasks.next_position(current_user.id, group_id=None)
            for offset, task in enumerate(tasks):
                task.group_id = None
                task.position = start + offset
        elif on_tasks is OnTasks.DELETE:
            for task in tasks:
                task.deleted_at = now
        group.deleted_at = now

        # Nothing is saved until here: the tasks and the group change together, or not at all
        await self.repo.commit()
