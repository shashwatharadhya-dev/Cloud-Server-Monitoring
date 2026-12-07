import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "local-development-only")
    CPU_ALERT_THRESHOLD = float(os.environ.get("CPU_ALERT_THRESHOLD", "80"))
    MEMORY_ALERT_THRESHOLD = float(os.environ.get("MEMORY_ALERT_THRESHOLD", "85"))
    DISK_ALERT_THRESHOLD = float(os.environ.get("DISK_ALERT_THRESHOLD", "90"))
    HISTORY_LIMIT = int(os.environ.get("HISTORY_LIMIT", "60"))
