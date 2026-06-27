from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template

from app.extensions import db
from app.mapping.schema import validate_mapping
from app.models import UploadJob, UploadJobStatus


bp = Blueprint("processing", __name__)


@bp.get("/raw-data-processing")
def index():
    return render_template("processing/index.html")


@bp.post("/api/jobs/<int:job_id>/start")
def start(job_id: int):
    job = db.get_or_404(UploadJob, job_id)
    if job.status != UploadJobStatus.QUEUED or job.celery_task_id:
        return jsonify(error="This job has already been started."), 409
    errors = validate_mapping(job.source_headers or [], job.column_mapping or {}, job.job_options or {})
    if errors:
        return jsonify(error="Save a complete mapping before processing.", details=errors), 400
    from .tasks import enqueue_upload_job

    try:
        task_id = enqueue_upload_job(job.id)
    except Exception as exc:
        return jsonify(error=f"The processing queue is unavailable: {exc}"), 503
    job.celery_task_id = task_id
    db.session.commit()
    return jsonify(job_id=job.id, task_id=task_id, status=job.status.value), 202


@bp.get("/api/jobs/<int:job_id>/progress")
def progress(job_id: int):
    job = db.get_or_404(UploadJob, job_id)
    from .progress import get_progress

    snapshot = get_progress(job)
    return jsonify(snapshot)


@bp.post("/api/jobs/<int:job_id>/cancel")
def cancel(job_id: int):
    job = db.get_or_404(UploadJob, job_id)
    if job.status in {UploadJobStatus.COMPLETED, UploadJobStatus.CANCELLED, UploadJobStatus.FAILED}:
        return jsonify(error=f"A {job.status.value.lower()} job cannot be cancelled."), 409
    job.cancel_requested = True
    if job.status == UploadJobStatus.QUEUED:
        job.status = UploadJobStatus.CANCELLED
        job.finished_at = datetime.now(timezone.utc)
    db.session.commit()
    from .progress import request_cancellation

    request_cancellation(job.id)
    return jsonify(job_id=job.id, cancel_requested=True)
