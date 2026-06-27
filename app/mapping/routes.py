from flask import Blueprint, jsonify, request
from sqlalchemy import select

from app.extensions import db
from app.mapping.schema import DERIVED_FIELD_NAMES, UPDATE_POLICY_FIELD_NAMES, validate_mapping
from app.models import AddressType, ProfileType, Tag, UploadJob, UploadJobStatus, VerificationStatus


bp = Blueprint("mapping", __name__, url_prefix="/mapping")


@bp.get("/health")
def health():
    return {"component": "mapping", "status": "ready"}


@bp.put("/jobs/<int:job_id>")
def save_mapping(job_id: int):
    job = db.get_or_404(UploadJob, job_id)
    if job.status != UploadJobStatus.QUEUED or job.celery_task_id:
        return jsonify(error="Mapping cannot be changed after processing starts."), 409

    payload = request.get_json(silent=True) or {}
    mapping = payload.get("mapping") if isinstance(payload.get("mapping"), dict) else {}
    options = payload.get("options") if isinstance(payload.get("options"), dict) else {}
    derived = payload.get("derived_fields")
    if not isinstance(derived, list):
        derived = list(DERIVED_FIELD_NAMES)

    errors = validate_mapping(job.source_headers or [], mapping, options)
    worker_count = options.get("worker_count", 10)
    try:
        worker_count = int(worker_count)
    except (TypeError, ValueError):
        errors.append("worker_count must be an integer")
        worker_count = 10
    if not 1 <= worker_count <= 30:
        errors.append("worker_count must be between 1 and 30")

    update_policy = payload.get("update_policy") if isinstance(payload.get("update_policy"), dict) else {}
    clean_update_policy = {
        field: ("UPDATE" if str(update_policy.get(field, "IGNORE")).upper() == "UPDATE" else "IGNORE")
        for field in UPDATE_POLICY_FIELD_NAMES
    }

    enum_options = (
        ("status", VerificationStatus, "UNVERIFIED"),
        ("profile_type", ProfileType, "PERSONAL"),
        ("address_type", AddressType, "HOME"),
    )
    clean_options = dict(options)
    for key, enum_type, default in enum_options:
        value = str(options.get(key, default)).upper()
        if value not in enum_type.__members__:
            errors.append(f"Invalid {key}")
        clean_options[key] = value
    if errors:
        return jsonify(error="Mapping is incomplete.", details=errors), 400

    clean_options.update(
        worker_count=worker_count,
        tag=str(options["tag"]).strip()[:100],
        badges=str(options.get("badges", "")).strip() or None,
        country_code=str(options.get("country_code", "+91")).strip()[:4],
        auto_country_code=bool(options.get("auto_country_code", True)),
        update_policy=clean_update_policy,
    )
    job.column_mapping = {key: value for key, value in mapping.items() if value}
    job.derived_fields = [field for field in derived if field in DERIVED_FIELD_NAMES]
    job.job_options = clean_options
    job.worker_count = worker_count

    tag = db.session.execute(select(Tag).where(Tag.name == clean_options["tag"])).scalar_one_or_none()
    if tag is None:
        db.session.add(Tag(name=clean_options["tag"]))
    db.session.commit()
    return jsonify(job_id=job.id, mapped=len(job.column_mapping), ready=True)
