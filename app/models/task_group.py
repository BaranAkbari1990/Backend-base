import uuid
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDeleteMixin, TimestampMixin


class TaskGroup(Base, TimestampMixin, SoftDeleteMixin):
    """A list or project that holds tasks, e.g. "Work" or "Home"."""

    __tablename__ = "task_groups"
    __table_args__ = (
        Index("ix_task_groups_owner_id_deleted_at", "owner_id", "deleted_at"),
        # One user can't have two live groups with the same name. "Live" matters: after a
        # group is (soft) deleted, its name can be used again. A partial index does exactly that:
        # it only covers rows WHERE deleted_at IS NULL. The service checks first for a clear
        # error; this index is the safety net if two requests race.
        Index(
            "uq_task_groups_owner_id_name_live",
            "owner_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(String(7))  # "#1a2b3c"
    position: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    __mapper_args__ = {"version_id_col": version}  # same optimistic locking as Task
