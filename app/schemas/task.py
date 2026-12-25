import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.task import TaskStatus

# Spaces around the title are removed first, so "   " counts as empty and is rejected
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=10_000)]


class TaskCreate(BaseModel):
    """What the client may send to create a task.

    No status (always starts as todo; closing a task is its own endpoint), no position (goes to
    the end), no owner (the logged-in user), no id or version (the server sets those).
    """

    title: Title
    description: Description | None = None


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    completed_at: datetime | None
    position: Decimal
    version: int
    owner_id: int
    created_at: datetime
    updated_at: datetime
