from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.core.exceptions import NotFoundError
from app.models.task_group import TaskGroup
from app.schemas.task_group import TaskGroupCreate, TaskGroupUpdate

router = APIRouter(prefix="/task-groups", tags=["task groups"])


@router.get("")
async def list_groups(db: DbSession):
    groups = await db.scalars(select(TaskGroup))
    return groups.all()


@router.get("/{group_id}")
async def get_group(group_id: UUID, db: DbSession):
    group = await db.get(TaskGroup, group_id)
    if group is None:
        raise NotFoundError("Group does not exist", code="task_group_not_found")
    return group


@router.post("", status_code=201)
async def create_group(data: TaskGroupCreate, db: DbSession):
    group = TaskGroup(
        name=data.name,
        description=data.description,
        color=data.color,
    )
    db.add(group)
    await db.commit()
    return group


@router.patch("/{group_id}")
async def update_group(group_id: UUID, data: TaskGroupUpdate, db: DbSession):
    group = await get_group(group_id, db)
    if data.name is not None:
        group.name = data.name
    if data.description is not None:
        group.description = data.description
    if data.color is not None:
        group.color = data.color
    await db.commit()
    return group


@router.delete("/{group_id}", status_code=204)
async def delete_group(group_id: UUID, db: DbSession):
    group = await get_group(group_id, db)
    await db.delete(group)
    await db.commit()
