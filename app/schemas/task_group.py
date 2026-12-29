from typing import Annotated

from pydantic import BaseModel, StringConstraints

GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]  # like "#1a2b3c"


class TaskGroupCreate(BaseModel):
    name: GroupName
    description: str | None = None
    color: Color | None = None


class TaskGroupUpdate(BaseModel):
    name: GroupName | None = None
    description: str | None = None
    color: Color | None = None
