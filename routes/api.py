from flask import Blueprint, current_app, jsonify


api_bp = Blueprint("api", __name__, url_prefix="/api")


def _monitor():
    return current_app.extensions["server_monitor"]


@api_bp.get("/metrics")
def metrics():
    return jsonify(_monitor().get_metrics())


@api_bp.get("/system")
def system():
    return jsonify(_monitor().get_system_info())


@api_bp.get("/health")
def health():
    return jsonify(_monitor().get_health())


@api_bp.get("/history")
def history():
    return jsonify({"history": _monitor().get_history()})
