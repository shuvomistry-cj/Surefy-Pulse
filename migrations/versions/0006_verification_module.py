"""Add verification module storage.

Revision ID: 0006_verification_module
Revises: 0005_upload_merge_counters
Create Date: 2026-06-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_verification_module"
down_revision = "0005_upload_merge_counters"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "master_contacts",
        sa.Column("checkedVerification", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("master_contacts", sa.Column("verificationCheckedAt", sa.DateTime(timezone=True)))
    op.add_column("master_contacts", sa.Column("verifiedNameUpdatedAt", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_master_contacts_verification_queue",
        "master_contacts",
        ["status", "checkedVerification"],
    )

    op.create_table(
        "verification_api_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("master_contact_id", sa.BigInteger()),
        sa.Column("mobileNumber", sa.String(length=50)),
        sa.Column("error_message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["master_contact_id"], ["master_contacts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_verification_api_errors_created_at",
        "verification_api_errors",
        ["created_at"],
    )


def downgrade():
    op.drop_index("ix_verification_api_errors_created_at", table_name="verification_api_errors")
    op.drop_table("verification_api_errors")
    op.drop_index("ix_master_contacts_verification_queue", table_name="master_contacts")
    op.drop_column("master_contacts", "verifiedNameUpdatedAt")
    op.drop_column("master_contacts", "verificationCheckedAt")
    op.drop_column("master_contacts", "checkedVerification")
