"""Persist mapping and processing configuration on upload jobs.

Revision ID: 0002_processing_contract
Revises: 0001_foundations
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0002_processing_contract"
down_revision = "0001_foundations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("upload_jobs", sa.Column("source_headers", postgresql.JSONB()))
    op.add_column("upload_jobs", sa.Column("column_mapping", postgresql.JSONB()))
    op.add_column("upload_jobs", sa.Column("derived_fields", postgresql.JSONB()))
    op.add_column("upload_jobs", sa.Column("job_options", postgresql.JSONB()))
    op.add_column("upload_jobs", sa.Column("celery_task_id", sa.String(length=255)))
    op.add_column("upload_jobs", sa.Column("failure_message", sa.Text()))
    op.add_column(
        "upload_jobs",
        sa.Column("cancel_requested", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade():
    for column in (
        "cancel_requested",
        "failure_message",
        "celery_task_id",
        "job_options",
        "derived_fields",
        "column_mapping",
        "source_headers",
    ):
        op.drop_column("upload_jobs", column)
