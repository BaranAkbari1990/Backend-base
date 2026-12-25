"""create task groups

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25 23:58:23.607436
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "task_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("position", sa.Numeric(precision=20, scale=10), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_groups_owner_id_deleted_at", "task_groups", ["owner_id", "deleted_at"], unique=False)
    op.create_index(
        "uq_task_groups_owner_id_name_live",
        "task_groups",
        ["owner_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.add_column("tasks", sa.Column("group_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_tasks_group_id"), "tasks", ["group_id"], unique=False)
    op.create_foreign_key(
        "fk_tasks_group_id_task_groups", "tasks", "task_groups", ["group_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("fk_tasks_group_id_task_groups", "tasks", type_="foreignkey")
    op.drop_index(op.f("ix_tasks_group_id"), table_name="tasks")
    op.drop_column("tasks", "group_id")
    op.drop_index(
        "uq_task_groups_owner_id_name_live",
        table_name="task_groups",
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("ix_task_groups_owner_id_deleted_at", table_name="task_groups")
    op.drop_table("task_groups")
