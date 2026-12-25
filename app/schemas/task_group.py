import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
GroupDescription = Annotated[str, Field(max_length=1000)]
# A 7-character hex color like "#1a2b3c"
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class TaskGroupCreate(BaseModel):
    name: GroupName
    description: GroupDescription | None = None
    color: Color | None = None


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
