from flask import Blueprint, current_app, jsonify, render_template, request

from .service import dashboard_payload, get_state, save_api_config, start_worker, stop_worker


bp = Blueprint("verification", __name__)


@bp.get("/verification-module")
def index():
    return render_template("verification/index.html", stats=dashboard_payload())


@bp.get("/verification/dashboard")
def dashboard():
    return jsonify(dashboard_payload())


@bp.post("/verification/start")
def start():
    return jsonify(start_worker(current_app._get_current_object()))


@bp.post("/verification/stop")
def stop():
    return jsonify(stop_worker())


@bp.get("/verification/status")
def status():
    return jsonify(get_state())


@bp.post("/verification/config")
def config():
    payload = request.get_json(silent=True) or {}
    return jsonify(save_api_config(payload.get("header_key", ""), payload.get("header_value", "")))
