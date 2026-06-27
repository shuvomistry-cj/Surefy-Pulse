"""Create the Milestone 1 foundation schema.

Revision ID: 0001_foundations
Revises: None
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0001_foundations"
down_revision = None
branch_labels = None
depends_on = None


gender_enum = sa.Enum("MALE", "FEMALE", "OTHER", "UNKNOWN", name="gender_enum")
title_enum = sa.Enum("MR", "MRS", "MS", "MX", name="title_enum")
verification_status_enum = sa.Enum(
    "VERIFIED", "UNVERIFIED", "SEMI_VERIFIED", name="verification_status_enum"
)
profile_type_enum = sa.Enum(
    "PERSONAL", "FREELANCER", "PROFESSIONAL", "BUSINESS", name="profile_type_enum"
)
address_type_enum = sa.Enum("AADHAR", "HOME", "OFFICE", "OTHER", name="address_type_enum")
upload_job_status_enum = sa.Enum(
    "QUEUED", "RUNNING", "COMPLETED", "CANCELLED", "FAILED", name="upload_job_status_enum"
)


def upgrade():
    op.create_table(
        "master_contacts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("mobileNumber", sa.String(length=50), nullable=False),
        sa.Column("countryCode", sa.String(length=4), nullable=False),
        sa.Column("carrierName", sa.Text()),
        sa.Column("email", sa.Text()),
        sa.Column("fullName", sa.Text()),
        sa.Column("firstName", sa.Text()),
        sa.Column("middleName", sa.Text()),
        sa.Column("lastName", sa.Text()),
        sa.Column("gender", gender_enum, server_default="UNKNOWN", nullable=False),
        sa.Column("title", title_enum),
        sa.Column("profilePicture", sa.Text()),
        sa.Column("dateOfBirth", sa.Date()),
        sa.Column("status", verification_status_enum, server_default="UNVERIFIED", nullable=False),
        sa.Column("profileType", profile_type_enum, server_default="PERSONAL", nullable=False),
        sa.Column("tag", sa.String(length=100), nullable=False),
        sa.Column("badges", sa.Text()),
        sa.Column("fullAddress", sa.String(length=255), nullable=False),
        sa.Column("street", sa.String(length=255)),
        sa.Column("houseNo", sa.String(length=100)),
        sa.Column("postalCode", sa.String(length=100)),
        sa.Column("locality", sa.String(length=100)),
        sa.Column("taluka", sa.String(length=100)),
        sa.Column("district", sa.String(length=100)),
        sa.Column("city", sa.String(length=100)),
        sa.Column("state", sa.String(length=100)),
        sa.Column("country", sa.String(length=100), server_default="India", nullable=False),
        sa.Column("addressType", address_type_enum, server_default="HOME", nullable=False),
        sa.Column("website", sa.Text()),
        sa.Column("facebook", sa.Text()),
        sa.Column("twitter", sa.Text()),
        sa.Column("currentSalary", sa.Numeric(12, 2)),
        sa.Column("totalExperience", sa.Integer()),
        sa.Column("currentCompany", sa.Text()),
        sa.Column("currentDesignation", sa.Text()),
        sa.Column("currentIndustry", sa.Text()),
        sa.Column("previousCompany", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("previousDesignation", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("createdAt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updatedAt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_master_contacts_mobile_number", "master_contacts", ["mobileNumber"], unique=True)
    for name, column in (
        ("state", "state"),
        ("district", "district"),
        ("postal_code", "postalCode"),
        ("tag", "tag"),
        ("status", "status"),
        ("profile_type", "profileType"),
        ("gender", "gender"),
    ):
        op.create_index(f"ix_master_contacts_{name}", "master_contacts", [column])
    op.execute(
        """
        CREATE FUNCTION set_master_contacts_updated_at() RETURNS trigger AS $$
        BEGIN
            NEW."updatedAt" = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_master_contacts_updated_at
        BEFORE UPDATE ON master_contacts
        FOR EACH ROW EXECUTE FUNCTION set_master_contacts_updated_at()
        """
    )

    op.create_table(
        "pincode_lookup",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("pincode", sa.String(length=6), nullable=False),
        sa.Column("locality", sa.String(length=255), nullable=False),
        sa.Column("taluk", sa.String(length=100)),
        sa.Column("district", sa.String(length=100)),
        sa.Column("state", sa.String(length=100)),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pincode_lookup_pincode", "pincode_lookup", ["pincode"])

    op.create_table(
        "upload_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("stored_path", sa.String(length=1024)),
        sa.Column("uploaded_by", sa.String(length=255)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("total_rows", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("processed_rows", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("saved_rows", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("dropped_rows", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("worker_count", sa.Integer(), server_default="10", nullable=False),
        sa.Column("status", upload_job_status_enum, server_default="QUEUED", nullable=False),
        sa.Column("error_log_path", sa.String(length=1024)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("worker_count BETWEEN 1 AND 30", name="ck_upload_jobs_worker_count"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_upload_jobs_status", "upload_jobs", ["status"])

    op.create_table(
        "upload_job_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("upload_job_id", sa.BigInteger(), nullable=False),
        sa.Column("row_number", sa.BigInteger()),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["upload_job_id"], ["upload_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_upload_job_errors_job_id", "upload_job_errors", ["upload_job_id"])

    op.create_table(
        "tags",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )


def downgrade():
    op.drop_table("tags")
    op.drop_index("ix_upload_job_errors_job_id", table_name="upload_job_errors")
    op.drop_table("upload_job_errors")
    op.drop_index("ix_upload_jobs_status", table_name="upload_jobs")
    op.drop_table("upload_jobs")
    op.drop_index("ix_pincode_lookup_pincode", table_name="pincode_lookup")
    op.drop_table("pincode_lookup")
    for name in ("gender", "profile_type", "status", "tag", "postal_code", "district", "state"):
        op.drop_index(f"ix_master_contacts_{name}", table_name="master_contacts")
    op.drop_index("uq_master_contacts_mobile_number", table_name="master_contacts")
    op.execute("DROP TRIGGER trg_master_contacts_updated_at ON master_contacts")
    op.drop_table("master_contacts")
    op.execute("DROP FUNCTION set_master_contacts_updated_at()")

    bind = op.get_bind()
    for enum_type in (
        upload_job_status_enum,
        address_type_enum,
        profile_type_enum,
        verification_status_enum,
        title_enum,
        gender_enum,
    ):
        enum_type.drop(bind, checkfirst=True)
