import builtins
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.models.task import Task, TaskStatus
from app.models.task_group import TaskGroup
from app.models.user import User
from app.repositories.task import TaskRepository
from app.repositories.task_group import TaskGroupRepository
from app.schemas.common import ErrorDetail
from app.schemas.task import TaskCreate, TaskMove, TaskUpdate

# When two neighbours are closer than this, there is no room left between them: renumber the list.
# Positions keep 10 decimal places, so halving a gap again and again would soon run out of digits.
MIN_GAP = Decimal("0.000001")
DIGITS = Decimal("0.0000000001")


class TaskService:
    def __init__(self, db: AsyncSession):
        self.repo = TaskRepository(db)
        self.groups = TaskGroupRepository(db)

    async def get(self, task_id: uuid.UUID, current_user: User) -> Task:
        # Someone else's task gets the same 404 as a missing one: we don't even admit it exists
        task = await self.repo.get_owned(task_id, current_user.id)
        if task is None:
            raise NotFoundError(f"Task {task_id} does not exist", code="task_not_found")
        return task

    async def list(
        self, current_user: User, skip: int, limit: int, status: TaskStatus | None = None
    ) -> tuple[list[Task], int]:
        return await self.repo.list_owned(current_user.id, skip, limit, status)

    async def _owned_group(self, group_id: uuid.UUID, current_user: User) -> TaskGroup:
        group = await self.groups.get_owned(group_id, current_user.id)
        if group is None:
            raise NotFoundError(f"Task group {group_id} does not exist", code="task_group_not_found")
        return group

    async def list_in_group(
        self, group_id: uuid.UUID, current_user: User, skip: int, limit: int, status: TaskStatus | None = None
    ) -> tuple[builtins.list[Task], int]:  # plain "list" here would mean the list() method above
        await self._owned_group(group_id, current_user)  # 404 for a missing group, not an empty list
        return await self.repo.list_owned(current_user.id, skip, limit, status, group_id=group_id)

    async def create(self, payload: TaskCreate, current_user: User) -> Task:
        if payload.group_id is not None:
            group = await self._owned_group(payload.group_id, current_user)
            if group.is_archived:
                raise ConflictError(
                    f"Group {group.name!r} is archived and takes no new tasks. Unarchive it first.",
                    code="task_group_archived",
                )
        position = await self.repo.next_position(current_user.id, payload.group_id)
        return await self.repo.create({**payload.model_dump(), "owner_id": current_user.id, "position": position})

    async def update(self, task_id: uuid.UUID, payload: TaskUpdate, current_user: User) -> Task:
        task = await self.get(task_id, current_user)
        if payload.version != task.version:
            # The client edited an old copy: refuse instead of overwriting newer changes
            raise ConflictError(
                f"Task was changed since you loaded it (you have version {payload.version}, "
                f"the current one is {task.version}). Load it again and retry.",
                code="version_conflict",
            )
        # exclude_unset: only the fields the client actually sent, so "left out" != "null"
        changes = payload.model_dump(exclude_unset=True, exclude={"version"})
        # SQLAlchemy raises the version by one itself; if another request saved in the
        # tiny gap since our check, the repository turns that into the same 409.
        return await self.repo.update(task, changes)

    async def delete(self, task_id: uuid.UUID, current_user: User) -> None:
        # get() already hides deleted tasks, so deleting twice is a 404 the second time
        task = await self.get(task_id, current_user)
        await self.repo.soft_delete(task)

    async def complete(self, task_id: uuid.UUID, current_user: User) -> Task:
        """Marks the task done and records when. Closing an already-done task changes nothing."""
        task = await self.get(task_id, current_user)
        if task.status == TaskStatus.DONE:
            # Not an error: a double click or a retried request should just get the task back,
            # with its original completed_at (and no version bump, since nothing changed).
            return task
        # Later stages add more here (activity log, next repeat of a recurring task); that's
        # why closing is its own operation instead of a PATCH on status.
        return await self.repo.update(task, {"status": TaskStatus.DONE, "completed_at": datetime.now(UTC)})

    async def reopen(self, task_id: uuid.UUID, current_user: User) -> Task:
        """Puts the task back to todo and forgets when it was completed."""
        task = await self.get(task_id, current_user)
        if task.status == TaskStatus.TODO:
            return task  # already open: nothing to do
        return await self.repo.update(task, {"status": TaskStatus.TODO, "completed_at": None})

    async def move(self, task_id: uuid.UUID, payload: TaskMove, current_user: User) -> Task:
        """Puts the task in a list (a group or the inbox), right after another task or first."""
        task = await self.get(task_id, current_user)
        # group_id left out: stay in the same list and only change the order
        group_id = payload.group_id if "group_id" in payload.model_fields_set else task.group_id

        if group_id is not None and group_id != task.group_id:
            group = await self._owned_group(group_id, current_user)
            if group.is_archived:
                raise ConflictError(
                    f"Group {group.name!r} is archived and takes no new tasks. Unarchive it first.",
                    code="task_group_archived",
                )

        after = None
        if payload.after_task_id is not None:
            after = await self.repo.get_owned(payload.after_task_id, current_user.id)
            problem = None
            if payload.after_task_id == task.id:
                problem = "a task can't go after itself"
            elif after is None:
                problem = f"task {payload.after_task_id} does not exist"
            elif after.group_id != group_id:
                problem = "that task is not in the list you are moving to"
            if problem:
                raise UnprocessableError(
                    "after_task_id is not valid", details=[ErrorDetail(field="after_task_id", issue=problem)]
                )

        # The two neighbours: `after`, and the task that now follows it (None at either end of the list)
        following = await self.repo.next_in_list(current_user.id, group_id, after, skip=task)
        if after is None:
            # To the top: just before the current first task (or 1 in an empty list)
            position = following.position - 1 if following is not None else Decimal(1)
        elif following is None:
            position = after.position + 1  # to the bottom
        elif following.position - after.position >= MIN_GAP:
            position = ((after.position + following.position) / 2).quantize(DIGITS)  # in the middle
        else:
            position = await self._renumber(current_user.id, group_id, task, after)

        # The moved task and any renumbered ones are saved in one transaction
        return await self.repo.update(task, {"group_id": group_id, "position": position})

    async def _renumber(self, owner_id: int, group_id: uuid.UUID | None, task: Task, after: Task) -> Decimal:
        """No room between the neighbours: number the whole list 1, 2, 3, ... again.

        Returns the moved task's new position; the others are changed in the session and saved with it.
        """
        others = [t for t in await self.repo.all_in_list(owner_id, group_id) if t.id != task.id]
        slot = next(i for i, t in enumerate(others) if t.id == after.id) + 1
        for number, item in enumerate(others[:slot] + [task] + others[slot:], start=1):
            item.position = Decimal(number)
        return task.position
