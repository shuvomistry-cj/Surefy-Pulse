from flask import Blueprint, current_app, jsonify
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db


bp = Blueprint("health", __name__)


@bp.get("/api/health")
def health():
    database_ok = False
    redis_ok = False
    try:
        db.session.execute(text("SELECT 1"))
        database_ok = True
    except SQLAlchemyError:
        db.session.rollback()
    if current_app.config["CELERY_TASK_ALWAYS_EAGER"]:
        redis_ok = True
    else:
        try:
            client = Redis.from_url(
                current_app.config["REDIS_URL"], socket_connect_timeout=0.3, socket_timeout=0.3
            )
            redis_ok = bool(client.ping())
        except RedisError:
            pass
    payload = {
        "status": "ok" if database_ok and redis_ok else "degraded",
        "database": "ok" if database_ok else "unavailable",
        "redis": "not required (local mode)" if current_app.config["CELERY_TASK_ALWAYS_EAGER"] else ("ok" if redis_ok else "unavailable"),
    }
    return jsonify(payload), 200 if database_ok and redis_ok else 503
