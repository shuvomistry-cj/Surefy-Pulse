import csv
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models import ExportJob, ExportJobStatus, MasterContact

from .query import build_predicate, serialize_contact


def run_export(export_id: int):
    job = db.session.get(ExportJob, export_id)
    if not job:
        return
    job.status = ExportJobStatus.RUNNING
    db.session.commit()
    try:
        query = select(MasterContact).order_by(MasterContact.id)
        predicate = build_predicate(job.filter_spec)
        if predicate is not None:
            query = query.where(predicate)
        folder = Path(current_app.config["EXPORT_FOLDER"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"export-{job.id}.csv"
        count = 0
        with path.open("w", encoding="utf-8-sig", newline="") as output:
            writer = None
            result = db.session.execute(query.execution_options(stream_results=True, yield_per=10000)).scalars()
            for contact in result:
                row = serialize_contact(contact)
                if writer is None:
                    writer = csv.DictWriter(output, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                count += 1
        job.file_path = str(path)
        job.row_count = count
        job.status = ExportJobStatus.COMPLETED
        job.finished_at = datetime.now(timezone.utc)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        job = db.session.get(ExportJob, export_id)
        job.status = ExportJobStatus.FAILED
        job.failure_message = str(exc)[:2000]
        job.finished_at = datetime.now(timezone.utc)
        db.session.commit()
        raise


def enqueue_export(export_id):
    from app.celery_app import celery

    return celery.send_task("app.filter.tasks.export_contacts", args=[export_id]) if not celery.conf.task_always_eager else export_contacts.apply(args=[export_id])


from app.celery_app import celery


@celery.task(name="app.filter.tasks.export_contacts")
def export_contacts(export_id):
    run_export(export_id)
