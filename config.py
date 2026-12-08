import json
import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    MONITOR_API_TOKEN = os.environ.get("MONITOR_API_TOKEN", "")
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in {
        "1",
        "true",
        "yes",
    }
    CPU_ALERT_THRESHOLD = float(os.environ.get("CPU_ALERT_THRESHOLD", "80"))
    MEMORY_ALERT_THRESHOLD = float(os.environ.get("MEMORY_ALERT_THRESHOLD", "85"))
    DISK_ALERT_THRESHOLD = float(os.environ.get("DISK_ALERT_THRESHOLD", "90"))
    HISTORY_LIMIT = int(os.environ.get("HISTORY_LIMIT", "1800"))
    MONITORED_SERVERS = json.loads(os.environ.get("MONITORED_SERVERS", "[]"))
