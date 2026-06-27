from flask import Blueprint, jsonify, render_template, request

from .stats import get_dashboard_stats


bp = Blueprint("dashboard", __name__)


@bp.get("/")
def index():
    return render_template("dashboard/index.html", stats=get_dashboard_stats(fast=True))


@bp.get("/api/dashboard/stats")
def stats():
    refresh = request.args.get("refresh") in {"1", "true", "yes"}
    return jsonify(get_dashboard_stats(refresh=refresh))
