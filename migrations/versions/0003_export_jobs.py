"""Add background export jobs for Milestone 4.

Revision ID: 0003_export_jobs
Revises: 0002_processing_contract
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_export_jobs"
down_revision = "0002_processing_contract"
branch_labels = None
depends_on = None


def upgrade():
    status = postgresql.ENUM("QUEUED", "RUNNING", "COMPLETED", "FAILED", name="export_job_status_enum")
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("filter_spec", postgresql.JSONB(), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("file_path", sa.String(1024)),
        sa.Column("row_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("failure_message", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_export_jobs_status", "export_jobs", ["status"])


def downgrade():
    op.drop_table("export_jobs")
    postgresql.ENUM(name="export_job_status_enum").drop(op.get_bind())
