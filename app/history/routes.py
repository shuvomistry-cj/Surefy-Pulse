from pathlib import Path

from flask import Blueprint, current_app, jsonify, render_template, request
from sqlalchemy import func, select

from app.extensions import db
from app.models import UploadJob, UploadJobError, UploadJobStatus
from app.upload.services import SourceFileError, preview_source


bp = Blueprint("history", __name__)


def _job_dict(job):
    duration = None
    if job.started_at and job.finished_at:
        duration = round((job.finished_at - job.started_at).total_seconds(), 1)
    return {
        "id": job.id, "filename": job.filename, "uploaded_by": job.uploaded_by,
        "status": job.status.value, "created_at": job.created_at.isoformat(),
        "total_rows": job.total_rows, "processed_rows": job.processed_rows,
        "saved_rows": job.saved_rows, "inserted_rows": job.inserted_rows,
        "updated_rows": job.updated_rows, "duplicate_rows": job.duplicate_rows,
        "dropped_rows": job.dropped_rows,
        "failed_rows": job.dropped_rows + max(job.total_rows - job.processed_rows, 0) if job.status == UploadJobStatus.FAILED else job.dropped_rows,
        "unprocessed_rows": max(job.total_rows - job.processed_rows, 0) if job.status == UploadJobStatus.FAILED else 0,
        "worker_count": job.worker_count, "duration_seconds": duration,
        "failure_message": job.failure_message,
    }


@bp.get("/upload-history")
def index():
    jobs = db.session.scalars(select(UploadJob).order_by(UploadJob.id.desc()).limit(100)).all()
    return render_template("history/index.html", jobs=[_job_dict(job) for job in jobs])


@bp.get("/api/upload-history")
def jobs_api():
    cursor = int(request.args.get("cursor", 2**63 - 1))
    jobs = db.session.scalars(select(UploadJob).where(UploadJob.id < cursor).order_by(UploadJob.id.desc()).limit(51)).all()
    has_more = len(jobs) > 50
    jobs = jobs[:50]
    return jsonify(rows=[_job_dict(job) for job in jobs], next_cursor=jobs[-1].id if jobs and has_more else None)


@bp.get("/api/upload-history/<int:job_id>/preview")
def preview(job_id):
    job = db.get_or_404(UploadJob, job_id)
    if not job.stored_path:
        return jsonify(error="This upload has no retained source file."), 404
    path = Path(job.stored_path)
    if not path.is_file():
        return jsonify(error="The retained source file is unavailable."), 404
    try:
        headers, rows = preview_source(path, 25)
    except SourceFileError as exc:
        return jsonify(error=str(exc)), 422
    return jsonify(filename=job.filename, headers=headers, rows=rows, total_rows=job.total_rows, preview_count=len(rows))


@bp.get("/api/upload-history/<int:job_id>/errors")
def errors(job_id):
    db.get_or_404(UploadJob, job_id)
    cursor = int(request.args.get("cursor", 0))
    rows = db.session.scalars(
        select(UploadJobError).where(UploadJobError.upload_job_id == job_id, UploadJobError.id > cursor)
        .order_by(UploadJobError.id).limit(26)
    ).all()
    has_more = len(rows) > 25
    rows = rows[:25]
    total = db.session.scalar(select(func.count()).select_from(UploadJobError).where(UploadJobError.upload_job_id == job_id))
    return jsonify(rows=[{"id": row.id, "row_number": row.row_number, "reason": row.reason, "raw_data": row.raw_data} for row in rows],
                   total_count=total, next_cursor=rows[-1].id if rows and has_more else None)


@bp.delete("/api/upload-history/<int:job_id>")
def delete(job_id):
    job = db.get_or_404(UploadJob, job_id)
    if job.status in {UploadJobStatus.QUEUED, UploadJobStatus.RUNNING}:
        return jsonify(error="Active or queued uploads cannot be deleted."), 409
    if job.stored_path:
        upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
        source = Path(job.stored_path).resolve()
        if source.is_relative_to(upload_root):
            source.unlink(missing_ok=True)
    db.session.delete(job)
    db.session.commit()
    return "", 204
