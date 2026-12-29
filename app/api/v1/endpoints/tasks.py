from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.core.exceptions import NotFoundError
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(db: DbSession):
    tasks = await db.scalars(select(Task))
    return tasks.all()


@router.get("/{task_id}")
async def get_task(task_id: UUID, db: DbSession):
    task = await db.get(Task, task_id)
    if task is None:
        raise NotFoundError("Task does not exist", code="task_not_found")
    return task


@router.post("", status_code=201)
async def create_task(data: TaskCreate, db: DbSession):
    task = Task(
        title=data.title,
        description=data.description,
        status=data.status,
        group_id=data.group_id,
    )
    db.add(task)
    await db.commit()
    return task


@router.patch("/{task_id}")
async def update_task(task_id: UUID, data: TaskUpdate, db: DbSession):
    task = await get_task(task_id, db)
    if data.title is not None:
        task.title = data.title
    if data.description is not None:
        task.description = data.description
    if data.status is not None:
        task.status = data.status
    if data.group_id is not None:
        task.group_id = data.group_id
    await db.commit()
    return task


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: UUID, db: DbSession):
    task = await get_task(task_id, db)
    await db.delete(task)
    await db.commit()
