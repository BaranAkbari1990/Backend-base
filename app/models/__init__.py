# Import every model here so Alembic's autogenerate can see them.
from app.db.base import Base
from app.models.item import Item
from app.models.task import Task, TaskStatus
from app.models.task_group import TaskGroup
from app.models.user import User

__all__ = ["Base", "Item", "Task", "TaskGroup", "TaskStatus", "User"]
