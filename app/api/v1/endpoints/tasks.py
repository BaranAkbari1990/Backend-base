import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, TaskServiceDep
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskRead

# Every route needs login, and each user only ever sees their own tasks.
router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED, summary="Create a task")
async def create_task(payload: TaskCreate, service: TaskServiceDep, current_user: CurrentUser) -> Task:
    return await service.create(payload, current_user)


@router.get("/{task_id}", response_model=TaskRead, summary="Get one task")
async def get_task(task_id: uuid.UUID, service: TaskServiceDep, current_user: CurrentUser) -> Task:
    return await service.get(task_id, current_user)
