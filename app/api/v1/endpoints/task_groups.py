import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PaginationDep, TaskGroupServiceDep, TaskServiceDep
from app.models.task import Task, TaskStatus
from app.schemas.common import Page
from app.schemas.task import TaskRead
from app.schemas.task_group import OnTasks, TaskGroupAddTasks, TaskGroupCreate, TaskGroupRead, TaskGroupUpdate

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


@router.patch("/{group_id}", response_model=TaskGroupRead, summary="Change or archive a group")
async def update_group(
    group_id: uuid.UUID, payload: TaskGroupUpdate, service: TaskGroupServiceDep, current_user: CurrentUser
) -> TaskGroupRead:
    """Send only the fields to change plus the `version` you loaded. 409 if the group changed since,
    or if the new name is already used by another of your groups."""
    return await service.update(group_id, payload, current_user)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a group")
async def delete_group(
    group_id: uuid.UUID,
    service: TaskGroupServiceDep,
    current_user: CurrentUser,
    on_tasks: OnTasks | None = None,
) -> None:
    """Soft delete. If the group still has tasks you must choose: `?on_tasks=unassign` moves them to the
    inbox, `?on_tasks=delete` deletes them too. Without it, a group with tasks gives 409 task_group_not_empty."""
    await service.delete(group_id, current_user, on_tasks)


@router.get("/{group_id}/tasks", response_model=Page[TaskRead], summary="List the tasks in a group")
async def list_group_tasks(
    group_id: uuid.UUID,
    service: TaskServiceDep,
    current_user: CurrentUser,
    page: PaginationDep,
    status: TaskStatus | None = None,
) -> Page[TaskRead]:
    """The group's tasks in their order inside this group (by position). 404 if the group isn't yours."""
    tasks, total = await service.list_in_group(group_id, current_user, page.skip, page.limit, status)
    return Page[TaskRead](
        items=[TaskRead.model_validate(t) for t in tasks], total=total, skip=page.skip, limit=page.limit
    )


@router.post("/{group_id}/tasks", response_model=list[TaskRead], summary="Put several tasks in a group")
async def add_tasks_to_group(
    group_id: uuid.UUID, payload: TaskGroupAddTasks, service: TaskGroupServiceDep, current_user: CurrentUser
) -> list[Task]:
    """`{"task_ids": [...]}` (1 to 100). All or nothing: if any id is wrong, no task moves and you get a 422
    listing the bad ones. Tasks from other groups or the inbox join the end of this group, in the order sent."""
    return await service.add_tasks(group_id, payload, current_user)
