from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.mapping.schema import schema_payload, suggest_mapping
from app.models import Tag, UploadJob, UploadJobStatus
from app.settings.service import get_default_country_code, get_default_worker_count

from .services import SourceFileError, inspect_source, save_upload


bp = Blueprint("upload", __name__, url_prefix="/uploads")


@bp.get("/health")
def health():
    return {"component": "upload", "status": "ready"}


@bp.post("")
def create_upload():
    source = request.files.get("file")
    if source is None or not source.filename:
        return jsonify(error="Choose a .xlsx or .csv file to upload."), 400

    stored_path: Path | None = None
    try:
        stored_path = save_upload(source, Path(current_app.config["UPLOAD_FOLDER"]))
        headers, preview, total_rows = inspect_source(stored_path)
    except SourceFileError as exc:
        if stored_path is not None:
            stored_path.unlink(missing_ok=True)
        return jsonify(error=str(exc)), 400

    default_worker_count = get_default_worker_count()
    default_country_code = get_default_country_code()
    job = UploadJob(
        filename=source.filename[:255],
        stored_path=str(stored_path),
        source_headers=headers,
        total_rows=total_rows,
        worker_count=default_worker_count,
        status=UploadJobStatus.QUEUED,
        uploaded_by=(request.form.get("uploaded_by") or "").strip()[:255] or None,
    )
    db.session.add(job)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        stored_path.unlink(missing_ok=True)
        current_app.logger.exception("Could not persist uploaded job")
        return jsonify(
            error="Upload parsed successfully, but PostgreSQL is not configured. Run: flask --app run.py doctor"
        ), 503
    tags = list(db.session.execute(select(Tag.name).order_by(Tag.name).limit(500)).scalars())
    return jsonify(
        job_id=job.id,
        filename=job.filename,
        total_rows=job.total_rows,
        headers=headers,
        preview=preview,
        suggested_mapping=suggest_mapping(headers),
        schema=schema_payload(),
        tags=tags,
        defaults={
            "country_code": default_country_code,
            "worker_count": default_worker_count,
            "max_workers": current_app.config["MAX_WORKER_COUNT"],
        },
    ), 201
