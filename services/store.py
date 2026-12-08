import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import closing

from flask import current_app


_PASSWORD_ROUNDS = 310000


def _connect():
    connection = sqlite3.connect(current_app.extensions["monitoring_db"])
    connection.row_factory = sqlite3.Row
    return connection


def initialize_store(app):
    database_path = app.config.get("MONITORING_DB_PATH") or os.path.join(
        app.instance_path, "monitoring.sqlite3"
    )
    if database_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(database_path)), exist_ok=True)
    app.extensions["monitoring_db"] = database_path

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "username TEXT NOT NULL UNIQUE, salt TEXT NOT NULL, "
            "password_hash TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        for key, value in {
            "cpu_threshold": app.config["CPU_ALERT_THRESHOLD"],
            "memory_threshold": app.config["MEMORY_ALERT_THRESHOLD"],
            "disk_threshold": app.config["DISK_ALERT_THRESHOLD"],
        }.items():
            connection.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, str(value)),
            )

    if app.config.get("ADMIN_USERNAME") and app.config.get("ADMIN_PASSWORD"):
        with app.app_context():
            if not has_admin():
                create_admin(app.config["ADMIN_USERNAME"], app.config["ADMIN_PASSWORD"])


def has_admin():
    with closing(_connect()) as connection:
        return connection.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def create_admin(username, password):
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ROUNDS
    )
    try:
        with closing(_connect()) as connection, connection:
            connection.execute(
                "INSERT INTO users (id, username, salt, password_hash) VALUES (1, ?, ?, ?)",
                (username, salt.hex(), password_hash.hex()),
            )
    except sqlite3.IntegrityError:
        return False
    return True


def verify_admin(username, password):
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT username, salt, password_hash FROM users WHERE id = 1"
        ).fetchone()
    if row is None or not hmac.compare_digest(row["username"], username):
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(row["salt"]), _PASSWORD_ROUNDS
    )
    return hmac.compare_digest(candidate.hex(), row["password_hash"])


def get_thresholds():
    with closing(_connect()) as connection:
        rows = connection.execute(
            "SELECT key, value FROM settings WHERE key LIKE '%_threshold'"
        ).fetchall()
    return {
        row["key"].removesuffix("_threshold"): float(row["value"]) for row in rows
    }


def get_or_create_secret_key():
    with closing(_connect()) as connection, connection:
        row = connection.execute(
            "SELECT value FROM settings WHERE key = 'session_secret'"
        ).fetchone()
        if row is not None:
            return row["value"]
        connection.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('session_secret', ?)",
            (secrets.token_urlsafe(48),),
        )
        return connection.execute(
            "SELECT value FROM settings WHERE key = 'session_secret'"
        ).fetchone()["value"]


def set_thresholds(thresholds):
    with closing(_connect()) as connection, connection:
        connection.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            [
                (f"{name}_threshold", str(value))
                for name, value in thresholds.items()
            ],
        )
