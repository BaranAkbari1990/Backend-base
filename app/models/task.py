import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class TaskStatus(StrEnum):
    """The only values status can have. A typo like "dnoe" is rejected instead of saved."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


class Task(Base, TimestampMixin):
    __tablename__ = "tasks"

    # UUIDv7: random enough that ids can't be guessed, but starts with the time, so new ids
    # sort after old ones (keeps the database index fast, unlike fully random UUIDv4).
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TaskStatus] = mapped_column(
        # Stored as text ("todo") with a CHECK constraint, not a Postgres ENUM type:
        # adding a status later is then a simple migration.
        Enum(
            TaskStatus,
            native_enum=False,
            create_constraint=True,  # the CHECK constraint: the database itself refuses other values
            length=20,
            values_callable=lambda e: [m.value for m in e],  # store "todo", not the name "TODO"
        ),
        default=TaskStatus.TODO,
        nullable=False,
    )
    # null = not in any group (the "inbox"). Indexed, because "tasks of group X" is a common query.
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_groups.id", ondelete="SET NULL", name="fk_tasks_group_id_task_groups"),
        index=True,
        default=None,
    )
