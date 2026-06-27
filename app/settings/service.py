from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models import AppSetting


DEFAULT_WORKER_KEY = "default_worker_count"
DEFAULT_COUNTRY_KEY = "default_country_code"


def _setting_value(key: str, fallback):
    setting = db.session.get(AppSetting, key)
    return setting.value if setting is not None else fallback


def get_default_worker_count() -> int:
    value = _setting_value(DEFAULT_WORKER_KEY, current_app.config["DEFAULT_WORKER_COUNT"])
    try:
        worker_count = int(value)
    except (TypeError, ValueError):
        worker_count = current_app.config["DEFAULT_WORKER_COUNT"]
    return min(max(worker_count, 1), current_app.config["MAX_WORKER_COUNT"])


def get_default_country_code() -> str:
    value = str(_setting_value(DEFAULT_COUNTRY_KEY, current_app.config["DEFAULT_COUNTRY_CODE"])).strip()
    return value[:4] or "+91"


def save_defaults(worker_count: int, country_code: str) -> None:
    if not 1 <= worker_count <= current_app.config["MAX_WORKER_COUNT"]:
        raise ValueError(f"worker_count must be between 1 and {current_app.config['MAX_WORKER_COUNT']}")
    country_code = country_code.strip()[:4] or "+91"
    for key, value in ((DEFAULT_WORKER_KEY, worker_count), (DEFAULT_COUNTRY_KEY, country_code)):
        setting = db.session.get(AppSetting, key)
        if setting is None:
            db.session.add(AppSetting(key=key, value=value))
        else:
            setting.value = value
    db.session.commit()


def settings_payload() -> dict:
    return {
        "default_worker_count": get_default_worker_count(),
        "default_country_code": get_default_country_code(),
        "max_workers": current_app.config["MAX_WORKER_COUNT"],
    }


def app_setting_keys(prefix: str) -> list[str]:
    return list(db.session.scalars(select(AppSetting.key).where(AppSetting.key.like(f"{prefix}%"))))
