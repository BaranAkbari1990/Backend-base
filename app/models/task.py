import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDeleteMixin, TimestampMixin


class TaskStatus(StrEnum):
    """The only values status can have. A typo like "dnoe" is rejected instead of saved."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


class Task(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "tasks"
    __table_args__ = (
        # The most common query: "this user's tasks that aren't deleted"
        Index("ix_tasks_owner_id_deleted_at", "owner_id", "deleted_at"),
    )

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
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Decimal so a task can later be moved between two others: (1 + 2) / 2 = 1.5, no renumbering
    position: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    # Goes up by one on every change, so two edits can't silently overwrite each other
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # null = not in any group (the "inbox"). Indexed, because "tasks of group X" is a common query.
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_groups.id", ondelete="SET NULL", name="fk_tasks_group_id_task_groups"),
        index=True,
        default=None,
    )

    # SQLAlchemy now manages `version` itself: every UPDATE becomes
    #   UPDATE tasks SET ..., version = 3 WHERE id = ? AND version = 2
    # If someone else changed the row in between, no row matches, and SQLAlchemy raises
    # StaleDataError instead of overwriting their change (BaseRepository turns that into a 409).
    __mapper_args__ = {"version_id_col": version}
