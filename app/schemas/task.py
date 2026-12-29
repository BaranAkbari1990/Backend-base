from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models.task import TaskStatus

# Spaces around the title are removed first, so "   " counts as empty and is rejected
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TaskCreate(BaseModel):
    title: Title
    description: str | None = None
    status: TaskStatus = TaskStatus.TODO
    group_id: UUID | None = None


class TaskUpdate(BaseModel):
    title: Title | None = None
    description: str | None = None
    status: TaskStatus | None = None
    group_id: UUID | None = None
