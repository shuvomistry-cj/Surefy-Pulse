from pathlib import Path

from flask import Blueprint, current_app, jsonify, render_template, request, send_file
from sqlalchemy import func, select

from app.extensions import db
from app.models import ExportJob, ExportJobStatus, MasterContact

from .query import FilterValidationError, build_predicate, filter_metadata, serialize_contact


bp = Blueprint("filter", __name__)


@bp.get("/filter-data")
def index():
    total_contacts = db.session.scalar(select(func.count()).select_from(MasterContact))
    return render_template("filter/index.html", fields=filter_metadata(), total_contacts=total_contacts)


@bp.post("/api/filter-data/search")
def search():
    spec = request.get_json(silent=True) or {}
    try:
        predicate = build_predicate(spec)
        page_size = min(max(int(spec.get("page_size", 25)), 1), 100)
        cursor = int(spec.get("cursor") or 0)
    except (FilterValidationError, TypeError, ValueError) as exc:
        return jsonify(error=str(exc)), 400
    base = select(MasterContact)
    count_query = select(func.count()).select_from(MasterContact)
    if predicate is not None:
        base = base.where(predicate)
        count_query = count_query.where(predicate)
    total = db.session.scalar(count_query)
    rows = db.session.scalars(base.where(MasterContact.id > cursor).order_by(MasterContact.id).limit(page_size + 1)).all()
    has_more = len(rows) > page_size
    rows = rows[:page_size]
    return jsonify(
        rows=[serialize_contact(row) for row in rows],
        total_count=total,
        next_cursor=rows[-1].id if rows and has_more else None,
        page_size=page_size,
    )


@bp.post("/api/filter-data/exports")
def create_export():
    spec = request.get_json(silent=True) or {}
    try:
        build_predicate(spec)
    except FilterValidationError as exc:
        return jsonify(error=str(exc)), 400
    job = ExportJob(filter_spec=spec, status=ExportJobStatus.QUEUED)
    db.session.add(job)
    db.session.commit()
    from .tasks import enqueue_export
    enqueue_export(job.id)
    db.session.refresh(job)
    return jsonify(id=job.id, status=job.status.value), 202


@bp.get("/api/filter-data/exports/<int:job_id>")
def export_status(job_id):
    job = db.get_or_404(ExportJob, job_id)
    return jsonify(id=job.id, status=job.status.value, row_count=job.row_count, error=job.failure_message,
                   download_url=f"/api/filter-data/exports/{job.id}/download" if job.status == ExportJobStatus.COMPLETED else None)


@bp.get("/api/filter-data/exports/<int:job_id>/download")
def download_export(job_id):
    job = db.get_or_404(ExportJob, job_id)
    if job.status != ExportJobStatus.COMPLETED or not job.file_path:
        return jsonify(error="Export is not ready."), 409
    export_root = Path(current_app.config["EXPORT_FOLDER"]).resolve()
    path = Path(job.file_path).resolve()
    if not path.is_relative_to(export_root) or not path.is_file():
        return jsonify(error="Export file is unavailable."), 404
    return send_file(path, as_attachment=True, download_name=f"surefy-contacts-{job.id}.csv")
