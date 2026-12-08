import hmac
import os
from urllib.parse import urlparse

from flask import Flask, jsonify, redirect, request, session, url_for

from config import Config
from routes.api import api_bp
from routes.pages import pages_bp
from services.monitor import ServerMonitor
from services.store import (
    get_or_create_secret_key,
    get_thresholds,
    has_admin,
    initialize_store,
)


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.config.from_prefixed_env()
    app.config.setdefault("SECRET_KEY", None)
    app.config.setdefault("MONITOR_API_TOKEN", "")
    app.config.setdefault("ADMIN_USERNAME", "")
    app.config.setdefault("ADMIN_PASSWORD", "")
    app.config.setdefault("MONITORED_SERVERS", [])
    admin_username = app.config["ADMIN_USERNAME"]
    admin_password = app.config["ADMIN_PASSWORD"]
    if bool(admin_username) != bool(admin_password):
        raise ValueError("Set both ADMIN_USERNAME and ADMIN_PASSWORD to provision an administrator.")
    if admin_username and (
        len(admin_username) < 3
        or len(admin_username) > 64
        or len(admin_password) < 12
    ):
        raise ValueError(
            "ADMIN_USERNAME must be 3-64 characters and ADMIN_PASSWORD at least 12 characters."
        )
    api_token = app.config["MONITOR_API_TOKEN"]
    if api_token and len(api_token) < 32:
        raise ValueError("MONITOR_API_TOKEN must contain at least 32 characters.")
    _validate_remote_servers(app.config["MONITORED_SERVERS"])
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    initialize_store(app)
    with app.app_context():
        if not app.config["SECRET_KEY"]:
            app.config["SECRET_KEY"] = get_or_create_secret_key()
        thresholds = get_thresholds()
    app.extensions["server_monitor"] = ServerMonitor(
        thresholds=thresholds,
        history_limit=app.config["HISTORY_LIMIT"],
    )
    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)

    @app.before_request
    def require_authentication():
        if (
            app.config.get("AUTH_DISABLED")
            or request.endpoint == "static"
            or request.endpoint in {"pages.login", "pages.setup"}
        ):
            return None
        if session.get("admin"):
            return None
        expected_token = app.config.get("MONITOR_API_TOKEN", "")
        authorization = request.headers.get("Authorization", "")
        supplied_token = authorization[7:] if authorization.startswith("Bearer ") else ""
        if request.path.startswith("/api/"):
            if expected_token and hmac.compare_digest(supplied_token, expected_token):
                return None
            return jsonify({"error": "Authentication required."}), 401
        if has_admin():
            return redirect(url_for("pages.login"))
        return redirect(url_for("pages.setup"))

    return app


def _validate_remote_servers(servers):
    if not isinstance(servers, list):
        raise ValueError("MONITORED_SERVERS must be a JSON array.")
    seen_ids = set()
    for server in servers:
        if not isinstance(server, dict):
            raise ValueError("Each monitored server must be a JSON object.")
        server_id = server.get("id")
        name = server.get("name")
        url = server.get("url")
        token = server.get("token")
        parsed_url = urlparse(url) if isinstance(url, str) else None
        if (
            not isinstance(server_id, str)
            or not server_id
            or server_id == "local"
            or server_id in seen_ids
            or not isinstance(name, str)
            or not name.strip()
            or not parsed_url
            or parsed_url.scheme != "https"
            or not parsed_url.netloc
            or parsed_url.username is not None
            or parsed_url.password is not None
            or parsed_url.query
            or parsed_url.fragment
            or not isinstance(token, str)
            or len(token) < 32
        ):
            raise ValueError(
                "Each monitored server needs a unique id, name, HTTPS URL, and API token of at least 32 characters."
            )
        seen_ids.add(server_id)


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        threaded=True,
    )
