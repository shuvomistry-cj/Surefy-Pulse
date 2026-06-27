from datetime import datetime, timezone
from functools import lru_cache

from flask import current_app
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import desc, func, select

from app.extensions import db
from app.models import UploadJob, UploadJobError, UploadJobStatus


@lru_cache(maxsize=4)
def _redis_for_url(url: str) -> Redis:
    return Redis.from_url(url, decode_responses=True, socket_connect_timeout=0.3, socket_timeout=0.3)


def _redis() -> Redis:
    return _redis_for_url(current_app.config["REDIS_URL"])


def _key(job_id: int) -> str:
    return f"surefy:upload-job:{job_id}"


def initialize_progress(job_id: int, total_rows: int) -> None:
    try:
        client = _redis()
        client.hset(_key(job_id), mapping={
            "total_rows": total_rows,
            "processed_rows": 0,
            "saved_rows": 0,
            "inserted_rows": 0,
            "updated_rows": 0,
            "dropped_rows": 0,
        })
        client.expire(_key(job_id), 7 * 24 * 3600)
    except RedisError:
        pass


def increment_progress(job_id: int, processed: int, saved: int, dropped: int, inserted: int = 0, updated: int = 0) -> None:
    try:
        client = _redis()
        pipeline = client.pipeline()
        pipeline.hincrby(_key(job_id), "processed_rows", processed)
        pipeline.hincrby(_key(job_id), "saved_rows", saved)
        pipeline.hincrby(_key(job_id), "inserted_rows", inserted)
        pipeline.hincrby(_key(job_id), "updated_rows", updated)
        pipeline.hincrby(_key(job_id), "dropped_rows", dropped)
        pipeline.execute()
    except RedisError:
        pass


def request_cancellation(job_id: int) -> None:
    try:
        _redis().hset(_key(job_id), "cancel_requested", 1)
    except RedisError:
        pass


def cancellation_requested(job_id: int) -> bool:
    try:
        if _redis().hget(_key(job_id), "cancel_requested") == "1":
            return True
    except RedisError:
        pass
    value = db.session.execute(
        select(UploadJob.cancel_requested).where(UploadJob.id == job_id)
    ).scalar_one_or_none()
    return bool(value)


def get_progress(job: UploadJob) -> dict:
    values = {}
    try:
        values = _redis().hgetall(_key(job.id))
    except RedisError:
        pass
    processed = int(values.get("processed_rows", job.processed_rows or 0))
    saved = int(values.get("saved_rows", job.saved_rows or 0))
    inserted = int(values.get("inserted_rows", job.inserted_rows or 0))
    updated = int(values.get("updated_rows", job.updated_rows or 0))
    dropped = int(values.get("dropped_rows", job.dropped_rows or 0))
    total = int(values.get("total_rows", job.total_rows or 0))
    unprocessed = max(total - processed, 0) if job.status == UploadJobStatus.FAILED else 0
    failed_rows = dropped + unprocessed
    row_error_reasons = []
    if dropped or job.status in {UploadJobStatus.COMPLETED, UploadJobStatus.FAILED, UploadJobStatus.CANCELLED}:
        row_error_reasons = [
            {"reason": reason, "count": int(count)}
            for reason, count in db.session.execute(
                select(UploadJobError.reason, func.count(UploadJobError.id).label("count"))
                .where(UploadJobError.upload_job_id == job.id)
                .group_by(UploadJobError.reason)
                .order_by(desc("count"))
                .limit(5)
            )
        ]
    eta = None
    if job.status == UploadJobStatus.RUNNING and job.started_at and processed and processed < total:
        started = job.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        elapsed = max((datetime.now(timezone.utc) - started).total_seconds(), 0.001)
        eta = (total - processed) / (processed / elapsed)
    return {
        "job_id": job.id,
        "status": job.status.value,
        "total_rows": total,
        "processed_rows": processed,
        "saved_rows": saved,
        "inserted_rows": inserted,
        "updated_rows": updated,
        "duplicate_rows": job.duplicate_rows or 0,
        "dropped_rows": dropped,
        "failed_rows": failed_rows,
        "unprocessed_rows": unprocessed,
        "progress_percent": round((processed / total * 100) if total else 0, 2),
        "eta_seconds": round(eta, 1) if eta is not None else None,
        "cancel_requested": job.cancel_requested,
        "failure_message": job.failure_message,
        "row_error_reasons": row_error_reasons,
    }
