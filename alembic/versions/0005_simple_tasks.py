"""keep only simple tasks and groups

Removes users, ownership, soft delete, ordering, versions and archiving.
Rows that were already soft-deleted are deleted for good, or they would show up again.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM tasks WHERE deleted_at IS NOT NULL")
    op.execute("DELETE FROM task_groups WHERE deleted_at IS NOT NULL")

    op.drop_index("ix_tasks_owner_id_deleted_at", table_name="tasks")
    for column in ("owner_id", "deleted_at", "position", "version", "completed_at"):
        op.drop_column("tasks", column)

    op.drop_index("ix_task_groups_owner_id_deleted_at", table_name="task_groups")
    op.drop_index("uq_task_groups_owner_id_name_live", table_name="task_groups")
    for column in ("owner_id", "deleted_at", "position", "version", "is_archived"):
        op.drop_column("task_groups", column)

    op.drop_table("users")


def downgrade() -> None:
    raise NotImplementedError("The deleted data can't be rebuilt; restore a database backup instead")
