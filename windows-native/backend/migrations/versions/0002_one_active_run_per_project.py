"""at most one queued/running run per project (database-enforced)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24

Before the partial unique index is created, any pre-existing duplicate active runs (which the old check-then-create race
could produce) are resolved exactly like the startup orphan recovery does: all but the newest active run of a project are
marked failed with code INTERRUPTED and remain resumable. No row is deleted.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ACTIVE = "status IN ('queued', 'running')"


def upgrade() -> None:
    op.execute(f"""
        UPDATE runs SET status = 'failed',
            error = '{{"code": "INTERRUPTED", "message": "duplicate active run resolved during upgrade; resume to continue", "details": null}}'
        WHERE {ACTIVE} AND id NOT IN (
            SELECT id FROM (
                SELECT id, ROW_NUMBER() OVER (PARTITION BY project_id ORDER BY created_at DESC, id DESC) AS rn
                FROM runs WHERE {ACTIVE}
            ) WHERE rn = 1
        )""")
    op.create_index("uq_runs_one_active_per_project", "runs", ["project_id"], unique=True,
                    sqlite_where=sa.text(ACTIVE))


def downgrade() -> None:
    op.drop_index("uq_runs_one_active_per_project", table_name="runs")
