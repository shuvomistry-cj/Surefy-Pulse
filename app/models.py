import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db


JSON_TYPE = JSON().with_variant(JSONB, "postgresql")
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


class Gender(enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"


class Title(enum.Enum):
    MR = "MR"
    MRS = "MRS"
    MS = "MS"
    MX = "MX"


class VerificationStatus(enum.Enum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    SEMI_VERIFIED = "SEMI_VERIFIED"


class ProfileType(enum.Enum):
    PERSONAL = "PERSONAL"
    FREELANCER = "FREELANCER"
    PROFESSIONAL = "PROFESSIONAL"
    BUSINESS = "BUSINESS"


class AddressType(enum.Enum):
    AADHAR = "AADHAR"
    HOME = "HOME"
    OFFICE = "OFFICE"
    OTHER = "OTHER"


class UploadJobStatus(enum.Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class ExportJobStatus(enum.Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class MasterContact(db.Model):
    __tablename__ = "master_contacts"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    mobile_number: Mapped[str] = mapped_column("mobileNumber", String(50), nullable=False)
    country_code: Mapped[str] = mapped_column("countryCode", String(4), nullable=False, default="+91")
    carrier_name: Mapped[str | None] = mapped_column("carrierName", Text)
    email: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str | None] = mapped_column("fullName", Text)
    first_name: Mapped[str | None] = mapped_column("firstName", Text)
    middle_name: Mapped[str | None] = mapped_column("middleName", Text)
    last_name: Mapped[str | None] = mapped_column("lastName", Text)
    gender: Mapped[Gender] = mapped_column(
        db.Enum(Gender, name="gender_enum"), nullable=False, default=Gender.UNKNOWN
    )
    title: Mapped[Title | None] = mapped_column(db.Enum(Title, name="title_enum"))
    profile_picture: Mapped[str | None] = mapped_column("profilePicture", Text)
    date_of_birth: Mapped[date | None] = mapped_column("dateOfBirth", Date)
    status: Mapped[VerificationStatus] = mapped_column(
        db.Enum(VerificationStatus, name="verification_status_enum"),
        nullable=False,
        default=VerificationStatus.UNVERIFIED,
    )
    checked_verification: Mapped[bool] = mapped_column(
        "checkedVerification", Boolean, nullable=False, default=False
    )
    verification_checked_at: Mapped[datetime | None] = mapped_column("verificationCheckedAt", DateTime(timezone=True))
    verified_name_updated_at: Mapped[datetime | None] = mapped_column("verifiedNameUpdatedAt", DateTime(timezone=True))
    profile_type: Mapped[ProfileType] = mapped_column(
        "profileType",
        db.Enum(ProfileType, name="profile_type_enum"),
        nullable=False,
        default=ProfileType.PERSONAL,
    )
    tag: Mapped[str] = mapped_column(String(100), nullable=False)
    badges: Mapped[str | None] = mapped_column(Text)
    full_address: Mapped[str] = mapped_column("fullAddress", String(255), nullable=False)
    street: Mapped[str | None] = mapped_column(String(255))
    house_no: Mapped[str | None] = mapped_column("houseNo", String(100))
    postal_code: Mapped[str | None] = mapped_column("postalCode", String(100))
    locality: Mapped[str | None] = mapped_column(String(100))
    taluka: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="India")
    address_type: Mapped[AddressType] = mapped_column(
        "addressType",
        db.Enum(AddressType, name="address_type_enum"),
        nullable=False,
        default=AddressType.HOME,
    )
    website: Mapped[str | None] = mapped_column(Text)
    facebook: Mapped[str | None] = mapped_column(Text)
    twitter: Mapped[str | None] = mapped_column(Text)
    current_salary: Mapped[Decimal | None] = mapped_column("currentSalary", Numeric(12, 2))
    total_experience: Mapped[int | None] = mapped_column("totalExperience")
    current_company: Mapped[str | None] = mapped_column("currentCompany", Text)
    current_designation: Mapped[str | None] = mapped_column("currentDesignation", Text)
    current_industry: Mapped[str | None] = mapped_column("currentIndustry", Text)
    previous_company: Mapped[list | None] = mapped_column("previousCompany", JSON_TYPE)
    previous_designation: Mapped[list | None] = mapped_column("previousDesignation", JSON_TYPE)
    created_at: Mapped[datetime] = mapped_column(
        "createdAt", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updatedAt", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("uq_master_contacts_mobile_number", "mobileNumber", unique=True),
        Index("ix_master_contacts_state", "state"),
        Index("ix_master_contacts_district", "district"),
        Index("ix_master_contacts_postal_code", "postalCode"),
        Index("ix_master_contacts_tag", "tag"),
        Index("ix_master_contacts_status", "status"),
        Index("ix_master_contacts_verification_queue", "status", "checkedVerification"),
        Index("ix_master_contacts_profile_type", "profileType"),
        Index("ix_master_contacts_gender", "gender"),
    )


class PincodeLookup(db.Model):
    __tablename__ = "pincode_lookup"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    locality: Mapped[str] = mapped_column(String(255), nullable=False)
    taluk: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (Index("ix_pincode_lookup_pincode", "pincode"),)


class UploadJob(db.Model):
    __tablename__ = "upload_jobs"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str | None] = mapped_column(String(1024))
    source_headers: Mapped[list | None] = mapped_column(JSON_TYPE)
    column_mapping: Mapped[dict | None] = mapped_column(JSON_TYPE)
    derived_fields: Mapped[list | None] = mapped_column(JSON_TYPE)
    job_options: Mapped[dict | None] = mapped_column(JSON_TYPE)
    uploaded_by: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    processed_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    saved_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    inserted_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    dropped_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    worker_count: Mapped[int] = mapped_column(nullable=False, default=10)
    status: Mapped[UploadJobStatus] = mapped_column(
        db.Enum(UploadJobStatus, name="upload_job_status_enum"),
        nullable=False,
        default=UploadJobStatus.QUEUED,
    )
    error_log_path: Mapped[str | None] = mapped_column(String(1024))
    failure_message: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(255))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    errors: Mapped[list["UploadJobError"]] = relationship(back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("worker_count BETWEEN 1 AND 30", name="ck_upload_jobs_worker_count"),
        Index("ix_upload_jobs_status", "status"),
    )


class UploadJobError(db.Model):
    __tablename__ = "upload_job_errors"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    upload_job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("upload_jobs.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int | None] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    raw_data: Mapped[dict | None] = mapped_column(JSON_TYPE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    job: Mapped[UploadJob] = relationship(back_populates="errors")

    __table_args__ = (Index("ix_upload_job_errors_job_id", "upload_job_id"),)


class Tag(db.Model):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AppSetting(db.Model):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict | list | str | int | bool | None] = mapped_column(JSON_TYPE, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class VerificationApiError(db.Model):
    __tablename__ = "verification_api_errors"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    master_contact_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("master_contacts.id", ondelete="SET NULL")
    )
    mobile_number: Mapped[str | None] = mapped_column("mobileNumber", String(50))
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (Index("ix_verification_api_errors_created_at", "created_at"),)


class ExportJob(db.Model):
    __tablename__ = "export_jobs"

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    filter_spec: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    status: Mapped[ExportJobStatus] = mapped_column(
        db.Enum(ExportJobStatus, name="export_job_status_enum"), nullable=False, default=ExportJobStatus.QUEUED
    )
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_path: Mapped[str | None] = mapped_column(String(1024))
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    failure_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_export_jobs_status", "status"),)
