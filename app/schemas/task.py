import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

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
    group_id: uuid.UUID | None = Field(default=None, description="Put the task in this group; leave out for the inbox")


class TaskUpdate(BaseModel):
    """PATCH body: send only what you want to change, plus the version you last saw.

    Leaving a field out keeps it. Sending "description": null clears the description.
    Status can't be changed here: closing and reopening a task are their own endpoints.
    """

    # Unknown fields (like "status" or "owner_id") are an error, not silently ignored,
    # so a client finds out at once that the change didn't happen.
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    version: int = Field(ge=1, description="The task's version when you loaded it")

    @field_validator("title")
    @classmethod
    def title_not_null(cls, value: str | None) -> str:
        # Leaving title out is fine (unchanged), but a task can't have no title at all
        if value is None:
            raise ValueError("title can't be null; leave it out to keep the current title")
        return value


class TaskMove(BaseModel):
    """Body of POST /tasks/{id}/move.

    group_id: the list to move to; null means the inbox. Leave it out to stay in the current list.
    after_task_id: the task to go right after (it must be in that list); null or left out means first.
    """

    model_config = ConfigDict(extra="forbid")

    group_id: uuid.UUID | None = None
    after_task_id: uuid.UUID | None = None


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
    group_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
