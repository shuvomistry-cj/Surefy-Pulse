from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from uuid import uuid4

from celery import chord, group
from flask import current_app
from sqlalchemy import update

from app.celery_app import celery
from app.extensions import db
from app.models import UploadJob, UploadJobStatus
from app.pipeline.bulk import bulk_write_batch
from app.pipeline.enrichment import load_pincode_index
from app.pipeline.readers import count_duplicate_mobiles, iter_file_batches, split_ranges
from app.pipeline.transform import transform_chunk

from .progress import cancellation_requested, increment_progress, initialize_progress


def enqueue_upload_job(job_id: int) -> str:
    if current_app.config.get("CELERY_TASK_ALWAYS_EAGER"):
        app = current_app._get_current_object()
        task_id = f"local-{uuid4()}"

        def _run_locally():
            with app.app_context():
                run_upload_job_locally(job_id)

        Thread(target=_run_locally, daemon=True, name=f"surefy-upload-{job_id}").start()
        return task_id
    result = coordinate_upload.apply_async(args=(job_id,))
    return result.id


def run_upload_job_locally(job_id: int):
    job = db.session.get(UploadJob, job_id)
    if job is None:
        return {"error": "job not found"}
    if job.cancel_requested:
        job.status = UploadJobStatus.CANCELLED
        job.finished_at = datetime.now(timezone.utc)
        db.session.commit()
        return {"cancelled": True}
    job.status = UploadJobStatus.RUNNING
    job.started_at = datetime.now(timezone.utc)
    job.processed_rows = job.saved_rows = job.inserted_rows = job.updated_rows = job.duplicate_rows = job.dropped_rows = 0
    db.session.commit()
    initialize_progress(job.id, job.total_rows)
    job.duplicate_rows = count_duplicate_mobiles(
        Path(job.stored_path),
        job.total_rows,
        (job.column_mapping or {}).get("mobileNumber", ""),
        current_app.config.get("PROCESSING_BATCH_SIZE", 10000),
    )
    db.session.commit()
    results = [process_range.run(job.id, start, end) for start, end in split_ranges(job.total_rows, job.worker_count)]
    return finalize_upload.run(results, job.id)


@celery.task(name="surefy.coordinate_upload")
def coordinate_upload(job_id: int):
    job = db.session.get(UploadJob, job_id)
    if job is None:
        return {"error": "job not found"}
    if job.cancel_requested:
        job.status = UploadJobStatus.CANCELLED
        job.finished_at = datetime.now(timezone.utc)
        db.session.commit()
        return {"cancelled": True}
    job.status = UploadJobStatus.RUNNING
    job.started_at = datetime.now(timezone.utc)
    job.processed_rows = job.saved_rows = job.inserted_rows = job.updated_rows = job.duplicate_rows = job.dropped_rows = 0
    db.session.commit()
    initialize_progress(job.id, job.total_rows)
    ranges = split_ranges(job.total_rows, job.worker_count)
    try:
        job.duplicate_rows = count_duplicate_mobiles(
            Path(job.stored_path),
            job.total_rows,
            (job.column_mapping or {}).get("mobileNumber", ""),
            current_app.config.get("PROCESSING_BATCH_SIZE", 10000),
        )
        db.session.commit()
        workflow = chord(
            group(process_range.s(job.id, start, end) for start, end in ranges),
            finalize_upload.s(job.id),
        )
        result = workflow.apply_async()
    except Exception as exc:
        job.status = UploadJobStatus.FAILED
        job.finished_at = datetime.now(timezone.utc)
        job.failure_message = f"{type(exc).__name__}: {exc}"
        db.session.commit()
        return {"error": job.failure_message}
    return {"workflow_id": result.id, "ranges": len(ranges)}


@celery.task(name="surefy.process_range")
def process_range(job_id: int, start: int, end: int):
    job = db.session.get(UploadJob, job_id)
    if job is None:
        return {"processed": 0, "saved": 0, "dropped": 0, "error": "job not found"}
    database_url = db.engine.url.render_as_string(hide_password=False)
    totals = {"processed": 0, "saved": 0, "inserted": 0, "updated": 0, "dropped": 0, "cancelled": False, "error": None}
    try:
        pincode_index = load_pincode_index(database_url)
        for batch_start, raw in iter_file_batches(
            Path(job.stored_path), start, end, current_app.config.get("PROCESSING_BATCH_SIZE", 10000)
        ):
            if cancellation_requested(job_id):
                totals["cancelled"] = True
                break
            result = transform_chunk(
                raw,
                job.column_mapping or {},
                job.derived_fields or [],
                job.job_options or {},
                pincode_index,
                source_row_start=batch_start + 2,
            )
            write_result = bulk_write_batch(
                database_url,
                job_id,
                result.frame,
                result.errors,
                update_policy=(job.job_options or {}).get("update_policy") or {},
            )
            saved = write_result.saved_rows
            dropped = result.dropped_rows
            totals["processed"] += result.processed_rows
            totals["saved"] += saved
            totals["inserted"] += write_result.inserted_rows
            totals["updated"] += write_result.updated_rows
            totals["dropped"] += dropped
            increment_progress(
                job_id,
                result.processed_rows,
                saved,
                dropped,
                inserted=write_result.inserted_rows,
                updated=write_result.updated_rows,
            )
            db.session.execute(
                update(UploadJob)
                .where(UploadJob.id == job_id)
                .values(
                    processed_rows=UploadJob.processed_rows + result.processed_rows,
                    saved_rows=UploadJob.saved_rows + saved,
                    inserted_rows=UploadJob.inserted_rows + write_result.inserted_rows,
                    updated_rows=UploadJob.updated_rows + write_result.updated_rows,
                    dropped_rows=UploadJob.dropped_rows + dropped,
                )
            )
            db.session.commit()
    except Exception as exc:
        db.session.rollback()
        totals["error"] = f"{type(exc).__name__}: {exc}"
    return totals


@celery.task(name="surefy.finalize_upload")
def finalize_upload(results: list[dict], job_id: int):
    job = db.session.get(UploadJob, job_id)
    if job is None:
        return {"error": "job not found"}
    errors = [result["error"] for result in results if result.get("error")]
    cancelled = job.cancel_requested or any(result.get("cancelled") for result in results)
    job.processed_rows = sum(result.get("processed", 0) for result in results)
    job.saved_rows = sum(result.get("saved", 0) for result in results)
    job.inserted_rows = sum(result.get("inserted", 0) for result in results)
    job.updated_rows = sum(result.get("updated", 0) for result in results)
    job.dropped_rows = sum(result.get("dropped", 0) for result in results)
    job.finished_at = datetime.now(timezone.utc)
    if errors:
        job.status = UploadJobStatus.FAILED
        job.failure_message = "; ".join(errors)
    elif cancelled:
        job.status = UploadJobStatus.CANCELLED
    else:
        job.status = UploadJobStatus.COMPLETED
    db.session.commit()
    return {"job_id": job.id, "status": job.status.value, "errors": errors}
