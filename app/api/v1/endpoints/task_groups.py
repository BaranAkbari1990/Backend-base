import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PaginationDep, TaskGroupServiceDep
from app.schemas.common import Page
from app.schemas.task_group import TaskGroupCreate, TaskGroupRead

# Groups (like folders) for tasks. Each user only ever sees their own groups.
router = APIRouter(prefix="/task-groups", tags=["task groups"])


@router.post("", response_model=TaskGroupRead, status_code=status.HTTP_201_CREATED, summary="Create a group")
async def create_group(
    payload: TaskGroupCreate, service: TaskGroupServiceDep, current_user: CurrentUser
) -> TaskGroupRead:
    """Names must be unique among your groups (409 task_group_name_taken)."""
    return await service.create(payload, current_user)


@router.get("", response_model=Page[TaskGroupRead], summary="List my groups")
async def list_groups(
    service: TaskGroupServiceDep, current_user: CurrentUser, page: PaginationDep
) -> Page[TaskGroupRead]:
    """Your groups in order (by position), each with how many tasks it holds."""
    groups, total = await service.list(current_user, page.skip, page.limit)
    return Page[TaskGroupRead](items=groups, total=total, skip=page.skip, limit=page.limit)


@router.get("/{group_id}", response_model=TaskGroupRead, summary="Get one group")
async def get_group(group_id: uuid.UUID, service: TaskGroupServiceDep, current_user: CurrentUser) -> TaskGroupRead:
    return await service.get_read(group_id, current_user)
