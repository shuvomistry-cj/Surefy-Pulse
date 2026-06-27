from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, func, select

from app.extensions import db
from app.models import AppSetting, Gender, MasterContact, ProfileType, VerificationStatus


CACHE_KEY = "dashboard_stats_cache"
CACHE_TTL_SECONDS = 60


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _display(value) -> str:
    if value is None or value == "":
        return "Unknown"
    return value.value if hasattr(value, "value") else str(value)


def _top(column, limit: int = 10) -> list[dict]:
    rows = db.session.execute(
        select(column, func.count(MasterContact.id).label("count"))
        .where(column.is_not(None), column != "")
        .group_by(column)
        .order_by(desc("count"))
        .limit(limit)
    )
    return [{"label": _display(label), "count": int(count)} for label, count in rows]


def _enum_counts(column, enum_type) -> list[dict]:
    counts = dict(db.session.execute(select(column, func.count(MasterContact.id)).group_by(column)).all())
    return [
        {"label": member.value, "count": int(counts.get(member, counts.get(member.value, 0)) or 0)}
        for member in enum_type
    ]


def compute_dashboard_stats() -> dict:
    total = db.session.scalar(select(func.count()).select_from(MasterContact)) or 0
    return {
        "total_contacts": int(total),
        "top_districts": _top(MasterContact.district),
        "top_states": _top(MasterContact.state),
        "gender_counts": _enum_counts(MasterContact.gender, Gender),
        "status_counts": _enum_counts(MasterContact.status, VerificationStatus),
        "profile_type_counts": _enum_counts(MasterContact.profile_type, ProfileType),
        "generated_at": _iso_now(),
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
    }


def _cached_payload() -> dict | None:
    setting = db.session.get(AppSetting, CACHE_KEY)
    return setting.value if setting is not None and isinstance(setting.value, dict) else None


def save_dashboard_stats(payload: dict) -> dict:
    setting = db.session.get(AppSetting, CACHE_KEY)
    if setting is None:
        db.session.add(AppSetting(key=CACHE_KEY, value=payload))
    else:
        setting.value = payload
    db.session.commit()
    return payload


def empty_dashboard_stats() -> dict:
    return {
        "total_contacts": 0,
        "top_districts": [],
        "top_states": [],
        "gender_counts": [{"label": member.value, "count": 0} for member in Gender],
        "status_counts": [{"label": member.value, "count": 0} for member in VerificationStatus],
        "profile_type_counts": [{"label": member.value, "count": 0} for member in ProfileType],
        "generated_at": None,
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
    }


def get_dashboard_stats(*, refresh: bool = False, fast: bool = False) -> dict:
    cached = _cached_payload()
    generated = _parse_time((cached or {}).get("generated_at"))
    is_fresh = generated is not None and datetime.now(timezone.utc) - generated < timedelta(seconds=CACHE_TTL_SECONDS)
    if cached and not refresh and (fast or is_fresh):
        return {**cached, "cached": True}
    if fast and not cached:
        return {**empty_dashboard_stats(), "cached": False}
    payload = compute_dashboard_stats()
    return {**save_dashboard_stats(payload), "cached": False}


def clear_dashboard_cache() -> None:
    setting = db.session.get(AppSetting, CACHE_KEY)
    if setting is not None:
        db.session.delete(setting)
        db.session.commit()
