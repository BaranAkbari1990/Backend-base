import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
GroupDescription = Annotated[str, Field(max_length=1000)]
# A 7-character hex color like "#1a2b3c"
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class OnTasks(StrEnum):
    """What happens to a group's tasks when the group is deleted."""

    UNASSIGN = "unassign"  # the tasks move to the inbox
    DELETE = "delete"  # the tasks are deleted too


class TaskGroupCreate(BaseModel):
    name: GroupName
    description: GroupDescription | None = None
    color: Color | None = None


class TaskGroupUpdate(BaseModel):
    """PATCH body: send only what you want to change, plus the version you last saw.

    Leaving a field out keeps it. "description": null or "color": null clears it.
    "is_archived": true archives the group (it then takes no new tasks); false brings it back.
    """

    model_config = ConfigDict(extra="forbid")

    name: GroupName | None = None
    description: GroupDescription | None = None
    color: Color | None = None
    is_archived: bool | None = None
    version: int = Field(ge=1, description="The group's version when you loaded it")

    @field_validator("name", "is_archived")
    @classmethod
    def not_null(cls, value: object) -> object:
        # Leaving these out is fine (unchanged), but they can't be emptied
        if value is None:
            raise ValueError("can't be null; leave it out to keep the current value")
        return value


class TaskGroupAddTasks(BaseModel):
    """Body of POST /task-groups/{id}/tasks: the tasks to put in the group, in the order they should go."""

    model_config = ConfigDict(extra="forbid")

    task_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)

    @field_validator("task_ids")
    @classmethod
    def drop_repeats(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        # The same id twice means the same task: keep the first, so the order stays as sent
        return list(dict.fromkeys(value))


class TaskGroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    color: str | None
    position: Decimal
    is_archived: bool
    version: int
    owner_id: int
    task_count: int = Field(description="How many (not deleted) tasks are in this group")
    created_at: datetime
    updated_at: datetime
