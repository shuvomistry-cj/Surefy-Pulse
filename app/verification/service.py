from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app
from sqlalchemy import func, or_, select

from app.extensions import db
from app.models import AppSetting, MasterContact, VerificationApiError, VerificationStatus


STATE_KEY = "verification_job_state"
CONFIG_KEY = "verification_api_config"
_worker_lock = threading.Lock()
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_now() -> str:
    return _now().isoformat()


def default_state() -> dict:
    return {
        "job_status": "STOPPED",
        "total_number_checked": 0,
        "total_rows_updated": 0,
        "api_error_count": 0,
        "last_started_at": None,
        "last_stopped_at": None,
        "last_error": None,
    }


def default_config() -> dict:
    return {
        "header_key": current_app.config.get("VERIFICATION_API_HEADER_KEY", ""),
        "header_value": current_app.config.get("VERIFICATION_API_HEADER_VALUE", ""),
    }


def get_api_config() -> dict:
    setting = db.session.get(AppSetting, CONFIG_KEY)
    if setting is None or not isinstance(setting.value, dict):
        return default_config()
    return {**default_config(), **setting.value}


def save_api_config(header_key: str, header_value: str) -> dict:
    config = {
        "header_key": str(header_key or "").strip()[:255],
        "header_value": str(header_value or "").strip()[:2000],
    }
    setting = db.session.get(AppSetting, CONFIG_KEY)
    if setting is None:
        db.session.add(AppSetting(key=CONFIG_KEY, value=config))
    else:
        setting.value = config
    db.session.commit()
    return config


def get_state() -> dict:
    setting = db.session.get(AppSetting, STATE_KEY)
    if setting is None or not isinstance(setting.value, dict):
        return default_state()
    value = {**default_state(), **setting.value}
    # Backward compatibility for older local app_settings values.
    if "cron_run_count" in value:
        value["total_number_checked"] = int(value.get("total_number_checked") or value.get("cron_run_count") or 0)
    if "name_updated_count" in value:
        value["total_rows_updated"] = int(value.get("total_rows_updated") or value.get("name_updated_count") or 0)
    return value


def save_state(**changes) -> dict:
    state = {**get_state(), **changes}
    setting = db.session.get(AppSetting, STATE_KEY)
    if setting is None:
        db.session.add(AppSetting(key=STATE_KEY, value=state))
    else:
        setting.value = state
    db.session.commit()
    return state


def increment_state(*, checked: int = 0, updated: int = 0, api_error: int = 0, last_error: str | None = None) -> dict:
    state = get_state()
    state["total_number_checked"] = int(state.get("total_number_checked") or 0) + checked
    state["total_rows_updated"] = int(state.get("total_rows_updated") or 0) + updated
    state["api_error_count"] = int(state.get("api_error_count") or 0) + api_error
    if last_error is not None:
        state["last_error"] = last_error
    setting = db.session.get(AppSetting, STATE_KEY)
    if setting is None:
        db.session.add(AppSetting(key=STATE_KEY, value=state))
    else:
        setting.value = state
    db.session.commit()
    return state


def dashboard_payload() -> dict:
    rows_with_mobile = db.session.scalar(
        select(func.count()).select_from(MasterContact).where(MasterContact.mobile_number.is_not(None), MasterContact.mobile_number != "")
    ) or 0
    checked_rows = db.session.scalar(
        select(func.count()).select_from(MasterContact).where(MasterContact.checked_verification.is_(True))
    ) or 0
    updated_rows = db.session.scalar(
        select(func.count()).select_from(MasterContact).where(MasterContact.verified_name_updated_at.is_not(None))
    ) or 0
    api_errors = db.session.scalar(select(func.count()).select_from(VerificationApiError)) or 0
    status_rows = dict(db.session.execute(
        select(MasterContact.status, func.count(MasterContact.id)).group_by(MasterContact.status)
    ).all())
    state = get_state()
    api_config = get_api_config()
    return {
        "rows_with_mobile_count": int(rows_with_mobile),
        "api_config": {**api_config, "header_value_set": bool(api_config.get("header_value"))},
        "status_counts": {
            "UNVERIFIED": int(status_rows.get(VerificationStatus.UNVERIFIED, 0) or 0),
            "SEMI_VERIFIED": int(status_rows.get(VerificationStatus.SEMI_VERIFIED, 0) or 0),
            "VERIFIED": int(status_rows.get(VerificationStatus.VERIFIED, 0) or 0),
        },
        **state,
        "total_number_checked": max(int(state.get("total_number_checked") or 0), int(checked_rows)),
        "total_rows_updated": max(int(state.get("total_rows_updated") or 0), int(updated_rows)),
        "api_error_count": max(int(state.get("api_error_count") or 0), int(api_errors)),
        "cron_run_count": max(int(state.get("total_number_checked") or 0), int(checked_rows)),
        "name_updated_count": max(int(state.get("total_rows_updated") or 0), int(updated_rows)),
    }


def next_contact(exclude_ids: set[int] | None = None) -> MasterContact | None:
    query = (
        select(MasterContact)
        .where(
            MasterContact.mobile_number.is_not(None),
            MasterContact.mobile_number != "",
            MasterContact.status == VerificationStatus.UNVERIFIED,
            or_(MasterContact.checked_verification.is_(False), MasterContact.checked_verification.is_(None)),
        )
        .order_by(MasterContact.id)
        .limit(1)
    )
    if exclude_ids:
        query = query.where(MasterContact.id.not_in(exclude_ids))
    return db.session.scalars(query).first()


def call_verification_api(mobile_number: str) -> str | None:
    payload = json.dumps({"mobileNumber": mobile_number}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    config = get_api_config()
    if config.get("header_key") and config.get("header_value"):
        headers[config["header_key"]] = config["header_value"]
    request = Request(
        current_app.config["VERIFICATION_API_URL"],
        data=payload,
        headers=headers,
        method="POST",
    )
    with urlopen(request, timeout=current_app.config["VERIFICATION_REQUEST_TIMEOUT_SECONDS"]) as response:
        data = json.loads(response.read().decode("utf-8"))
    full_name = (((data or {}).get("responseData") or {}).get("fullName") or "").strip()
    return full_name or None


def log_api_error(contact: MasterContact, message: str) -> None:
    current_app.logger.warning("Verification API failed for %s: %s", contact.mobile_number, message)
    db.session.add(
        VerificationApiError(
            master_contact_id=contact.id,
            mobile_number=contact.mobile_number,
            error_message=message[:2000],
        )
    )
    db.session.commit()
    increment_state(api_error=1, last_error=message[:2000])


def process_one(contact: MasterContact, api_client=None) -> tuple[bool, bool]:
    """Return (checked, name_updated). API/network failures return (False, False)."""
    api_client = api_client or call_verification_api
    try:
        full_name = api_client(contact.mobile_number)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        db.session.rollback()
        log_api_error(contact, f"{type(exc).__name__}: {exc}")
        return False, False
    except Exception as exc:
        db.session.rollback()
        log_api_error(contact, f"{type(exc).__name__}: {exc}")
        return False, False

    checked_at = _now()
    name_updated = bool(full_name)
    if full_name:
        contact.full_name = full_name[:1000]
        contact.status = VerificationStatus.SEMI_VERIFIED
        contact.verified_name_updated_at = checked_at
    contact.checked_verification = True
    contact.verification_checked_at = checked_at
    db.session.commit()
    increment_state(checked=1, updated=1 if name_updated else 0)
    return True, name_updated


def worker_loop(app) -> None:
    failed_this_run: set[int] = set()
    with app.app_context():
        try:
            while not _stop_event.is_set():
                contact = next_contact(failed_this_run)
                if contact is None:
                    break
                checked, _updated = process_one(contact)
                if not checked:
                    failed_this_run.add(contact.id)
                if _stop_event.is_set():
                    break
                delay = max(float(current_app.config.get("VERIFICATION_DELAY_SECONDS", 0.5)), 0)
                if delay:
                    time.sleep(delay)
        finally:
            save_state(job_status="STOPPED", last_stopped_at=_iso_now())


def start_worker(app) -> dict:
    global _worker_thread
    with _worker_lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return save_state(job_status="RUNNING")
        _stop_event.clear()
        save_state(job_status="RUNNING", last_started_at=_iso_now(), last_error=None)
        if not app.config.get("VERIFICATION_BACKGROUND_ENABLED", True):
            return get_state()
        _worker_thread = threading.Thread(target=worker_loop, args=(app,), daemon=True, name="surefy-verification")
        _worker_thread.start()
        return get_state()


def stop_worker() -> dict:
    _stop_event.set()
    return save_state(job_status="STOPPED", last_stopped_at=_iso_now())
