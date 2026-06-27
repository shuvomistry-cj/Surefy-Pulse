from pathlib import Path

from flask import Blueprint, current_app, jsonify, render_template, request
from sqlalchemy import delete, func, select, text

from app.extensions import db
from app.models import AppSetting, ExportJob, MasterContact, Tag, UploadJob, UploadJobError, VerificationApiError

from .service import save_defaults, settings_payload


bp = Blueprint("settings", __name__)
RESET_PHRASE = "RESET DATABASE"


@bp.get("/settings")
def index():
    counts = {
        "contacts": db.session.scalar(select(func.count()).select_from(MasterContact)),
        "uploads": db.session.scalar(select(func.count()).select_from(UploadJob)),
        "exports": db.session.scalar(select(func.count()).select_from(ExportJob)),
    }
    tags = list(db.session.execute(select(Tag).order_by(Tag.name).limit(500)).scalars())
    return render_template(
        "settings/index.html",
        counts=counts,
        reset_phrase=RESET_PHRASE,
        defaults=settings_payload(),
        tags=tags,
    )


@bp.put("/api/settings/defaults")
def update_defaults():
    payload = request.get_json(silent=True) or {}
    try:
        worker_count = int(payload.get("default_worker_count"))
    except (TypeError, ValueError):
        return jsonify(error="Default worker count must be a number."), 400
    country_code = str(payload.get("default_country_code", "")).strip()
    try:
        save_defaults(worker_count, country_code)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(settings_payload())


@bp.post("/api/settings/tags")
def create_tag():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()[:100]
    if not name:
        return jsonify(error="Tag name is required."), 400
    existing = db.session.execute(select(Tag).where(func.lower(Tag.name) == name.lower())).scalar_one_or_none()
    if existing is None:
        existing = Tag(name=name)
        db.session.add(existing)
        db.session.commit()
    return jsonify(id=existing.id, name=existing.name), 201


@bp.delete("/api/settings/tags/<int:tag_id>")
def delete_tag(tag_id: int):
    tag = db.get_or_404(Tag, tag_id)
    db.session.delete(tag)
    db.session.commit()
    return "", 204


def _delete_retained_file(raw_path, configured_root):
    if not raw_path:
        return True
    root = Path(configured_root).resolve()
    path = Path(raw_path).resolve()
    if path.is_relative_to(root):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            return False
    return True


@bp.post("/api/settings/reset-database")
def reset_database():
    payload = request.get_json(silent=True) or {}
    if payload.get("confirmation") != RESET_PHRASE:
        return jsonify(error=f'Type "{RESET_PHRASE}" exactly to confirm.'), 400

    upload_paths = db.session.scalars(select(UploadJob.stored_path).where(UploadJob.stored_path.is_not(None))).all()
    export_paths = db.session.scalars(select(ExportJob.file_path).where(ExportJob.file_path.is_not(None))).all()
    deleted = {
        "contacts": db.session.scalar(select(func.count()).select_from(MasterContact)),
        "uploads": db.session.scalar(select(func.count()).select_from(UploadJob)),
        "exports": db.session.scalar(select(func.count()).select_from(ExportJob)),
    }

    if db.engine.dialect.name == "postgresql":
        # TRUNCATE is effectively constant-time even when master_contacts reaches the intended scale.
        db.session.execute(text(
            "TRUNCATE TABLE upload_job_errors, upload_jobs, export_jobs, tags, master_contacts "
            "RESTART IDENTITY CASCADE"
        ))
        db.session.execute(delete(VerificationApiError))
        db.session.execute(delete(AppSetting).where(AppSetting.key == "dashboard_stats_cache"))
    else:
        # Explicit order keeps the same behavior available to SQLite integration tests.
        db.session.execute(delete(UploadJobError))
        db.session.execute(delete(UploadJob))
        db.session.execute(delete(ExportJob))
        db.session.execute(delete(VerificationApiError))
        db.session.execute(delete(Tag))
        db.session.execute(delete(MasterContact))
        db.session.execute(delete(AppSetting).where(AppSetting.key == "dashboard_stats_cache"))
    db.session.commit()

    file_delete_failures = 0
    for path in upload_paths:
        file_delete_failures += not _delete_retained_file(path, current_app.config["UPLOAD_FOLDER"])
    for path in export_paths:
        file_delete_failures += not _delete_retained_file(path, current_app.config["EXPORT_FOLDER"])

    return jsonify(message="Database reset complete.", deleted=deleted, file_delete_failures=file_delete_failures)
