import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.task import Task
from app.models.user import User
from app.repositories.task import TaskRepository
from app.schemas.task import TaskCreate


class TaskService:
    def __init__(self, db: AsyncSession):
        self.repo = TaskRepository(db)

    async def get(self, task_id: uuid.UUID, current_user: User) -> Task:
        # Someone else's task gets the same 404 as a missing one: we don't even admit it exists
        task = await self.repo.get_owned(task_id, current_user.id)
        if task is None:
            raise NotFoundError(f"Task {task_id} does not exist", code="task_not_found")
        return task

    async def create(self, payload: TaskCreate, current_user: User) -> Task:
        position = await self.repo.next_position(current_user.id)
        return await self.repo.create({**payload.model_dump(), "owner_id": current_user.id, "position": position})
