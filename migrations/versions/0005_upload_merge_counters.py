"""Add upload merge counters.

Revision ID: 0005_upload_merge_counters
Revises: 0004_app_settings
Create Date: 2026-06-23
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_upload_merge_counters"
down_revision = "0004_app_settings"
branch_labels = None
depends_on = None


def upgrade():
    for column in ("inserted_rows", "updated_rows", "duplicate_rows"):
        op.add_column(
            "upload_jobs",
            sa.Column(column, sa.BigInteger(), server_default="0", nullable=False),
        )


def downgrade():
    for column in ("duplicate_rows", "updated_rows", "inserted_rows"):
        op.drop_column("upload_jobs", column)
