import csv
import hmac
import io
import json
import math
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import Blueprint, current_app, jsonify, make_response, request, session


api_bp = Blueprint("api", __name__, url_prefix="/api")
_THRESHOLD_KEYS = {"cpu", "memory", "disk"}


def _monitor():
    return current_app.extensions["server_monitor"]


def _csrf_is_valid():
    expected = session.get("csrf_token", "")
    supplied = request.headers.get("X-CSRF-Token", "")
    return bool(expected) and hmac.compare_digest(expected, supplied)


def _configured_server(server_id):
    return next(
        (
            item
            for item in current_app.config["MONITORED_SERVERS"]
            if item["id"] == server_id
        ),
        None,
    )


def _fetch_remote_json(server, endpoint):
    class NoRedirectHandler(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, new_url):
            return None

    remote_request = Request(
        f"{server['url'].rstrip('/')}/api/{endpoint}",
        headers={"Accept": "application/json", "Authorization": f"Bearer {server['token']}"},
    )
    with build_opener(NoRedirectHandler()).open(remote_request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Remote API returned an invalid response.")
    return result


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
    entries = _monitor().get_history()
    limit = request.args.get("limit", type=int)
    if limit is not None:
        if limit < 1:
            return jsonify({"error": "limit must be a positive integer."}), 400
        entries = entries[-min(limit, current_app.config["HISTORY_LIMIT"]):]
    return jsonify({"history": entries})


@api_bp.get("/history.csv")
def history_csv():
    return _history_csv(_monitor().get_history())


def _history_csv(entries):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        ["timestamp", "cpu_percent", "memory_percent", "upload_bytes_per_sec", "download_bytes_per_sec"]
    )
    writer.writerows(
        [
            item["timestamp"],
            item["cpu_percent"],
            item["memory_percent"],
            item["upload_bytes_per_sec"],
            item["download_bytes_per_sec"],
        ]
        for item in entries
    )
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="server-metrics.csv"'
    return response


@api_bp.get("/servers")
def servers():
    configured = [
        {"id": server["id"], "name": server["name"]} for server in current_app.config["MONITORED_SERVERS"]
    ]
    return jsonify({"servers": [{"id": "local", "name": "This server"}, *configured]})


@api_bp.get("/servers/<server_id>/snapshot")
def server_snapshot(server_id):
    if server_id == "local":
        return jsonify(
            {"metrics": _monitor().get_metrics(), "system": _monitor().get_system_info()}
        )
    server = _configured_server(server_id)
    if server is None:
        return jsonify({"error": "Unknown monitored server."}), 404
    try:
        return jsonify(
            {
                "metrics": _fetch_remote_json(server, "metrics"),
                "system": _fetch_remote_json(server, "system"),
            }
        )
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        current_app.logger.warning(
            "Unable to collect metrics from configured server %s: %s",
            server["id"],
            error,
        )
        return jsonify({"error": f"Unable to reach monitored server '{server['name']}'."}), 502


@api_bp.get("/servers/<server_id>/history")
def server_history(server_id):
    limit = request.args.get("limit", type=int)
    if limit is not None and limit < 1:
        return jsonify({"error": "limit must be a positive integer."}), 400
    if server_id == "local":
        entries = _monitor().get_history()
        max_entries = current_app.config["HISTORY_LIMIT"]
    else:
        server = _configured_server(server_id)
        if server is None:
            return jsonify({"error": "Unknown monitored server."}), 404
        try:
            result = _fetch_remote_json(server, f"history?limit={limit or current_app.config['HISTORY_LIMIT']}")
            entries = result["history"]
            if not isinstance(entries, list):
                raise ValueError("Remote API returned an invalid history response.")
            max_entries = current_app.config["HISTORY_LIMIT"]
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError) as error:
            current_app.logger.warning(
                "Unable to collect history from configured server %s: %s",
                server["id"],
                error,
            )
            return jsonify({"error": f"Unable to reach monitored server '{server['name']}'."}), 502
    if limit is not None:
        entries = entries[-min(limit, max_entries):]
    return jsonify({"history": entries})


@api_bp.get("/servers/<server_id>/history.csv")
def server_history_csv(server_id):
    response = server_history(server_id)
    if isinstance(response, tuple):
        return response
    if response.status_code != 200:
        return response
    return _history_csv(response.get_json()["history"])


@api_bp.post("/settings/thresholds")
def update_thresholds():
    if not session.get("admin") or not _csrf_is_valid():
        return jsonify({"error": "A valid dashboard session and CSRF token are required."}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != _THRESHOLD_KEYS:
        return jsonify({"error": "Provide cpu, memory, and disk thresholds."}), 400
    thresholds = {}
    for key, value in data.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return jsonify({"error": f"{key} threshold must be a number from 0 to 100."}), 400
        if not math.isfinite(value) or value < 0 or value > 100:
            return jsonify({"error": f"{key} threshold must be a number from 0 to 100."}), 400
        thresholds[key] = float(value)

    from services.store import set_thresholds

    set_thresholds(thresholds)
    _monitor().set_thresholds(thresholds)
    return jsonify({"thresholds": thresholds})
