import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PaginationDep, TaskServiceDep
from app.models.task import Task, TaskStatus
from app.schemas.common import Page
from app.schemas.task import TaskCreate, TaskRead, TaskUpdate

# Every route needs login, and each user only ever sees their own tasks.
router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED, summary="Create a task")
async def create_task(payload: TaskCreate, service: TaskServiceDep, current_user: CurrentUser) -> Task:
    return await service.create(payload, current_user)


@router.get("", response_model=Page[TaskRead], summary="List my tasks")
async def list_tasks(
    service: TaskServiceDep,
    current_user: CurrentUser,
    page: PaginationDep,
    status: TaskStatus | None = None,  # ?status=todo; anything not in TaskStatus is a 422
) -> Page[TaskRead]:
    """Your tasks in the order you arranged them (by position), one page at a time."""
    tasks, total = await service.list(current_user, page.skip, page.limit, status)
    return Page[TaskRead](
        items=[TaskRead.model_validate(t) for t in tasks], total=total, skip=page.skip, limit=page.limit
    )


@router.get("/{task_id}", response_model=TaskRead, summary="Get one task")
async def get_task(task_id: uuid.UUID, service: TaskServiceDep, current_user: CurrentUser) -> Task:
    return await service.get(task_id, current_user)


@router.patch("/{task_id}", response_model=TaskRead, summary="Change a task")
async def update_task(
    task_id: uuid.UUID, payload: TaskUpdate, service: TaskServiceDep, current_user: CurrentUser
) -> Task:
    """Send only the fields to change plus the `version` you loaded. 409 if the task changed since."""
    return await service.update(task_id, payload, current_user)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a task")
async def delete_task(task_id: uuid.UUID, service: TaskServiceDep, current_user: CurrentUser) -> None:
    """Soft delete: the task disappears from every list and lookup, but the row is kept."""
    await service.delete(task_id, current_user)
